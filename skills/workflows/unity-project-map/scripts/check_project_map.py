#!/usr/bin/env python3
"""Check that the code names in a project map (or any project notes) exist in the code.

A project map, a CLAUDE.md or a project's own skills name classes, methods,
files and libraries. When the code changes and the notes do not, an agent
follows the notes and writes calls that do not compile. This script finds
those names before an agent does.

What counts as a claim:
  - an inline code span that is a dotted name (`EventBus.Push`,
    `AudioService.Instance.PlayAt(...)`), a code-like single name (`SoundID`,
    `IEnemyState`, `PlaySfx()`), or a path (`Assets/Scripts/Player.cs:40`,
    `Player.cs`, `Assets/Prefabs/`);
  - in ```csharp / ```cs blocks: dotted names, `new Type`, generic arguments
    `<Type>` and base types after `:`.
Plain words are not claims. Name a library the project does NOT use in plain
text ("tweens use PrimeTween, not DOTween"), never in backticks.

ERRORS
  unknown-symbol   A name that appears nowhere in the project: not in the code
                   of Assets/, embedded or local packages and the package cache,
                   not in the project's DLLs, and not an asset, folder, tag or
                   layer name.
  unknown-member   `Type.Member` where Type is declared in the project's sources
                   and neither it, its base types nor any other project type
                   declares Member; or a later part of a dotted name that
                   appears nowhere.
  missing-file     A path that does not exist, or a `path:line` past the end of
                   the file.

WARNINGS
  member-elsewhere `Type.Member` where Member is declared in the project, but not
                   in Type or its base types (an extension method, or the wrong
                   type).

NOTES
  map-behind       The map names the commit it was made at, and C# files,
                   asmdefs or the package manifest have changed since then.

Names declared in the checked document's own code blocks count as known, so a
template class does not report itself. A line that contains
`<!-- map-check: ignore -->` is skipped, and --ignore NAME skips a name.
Spans with placeholders (`<Level>`, `{a,b}`, `*`) are skipped.

Standard library only. Read-only: the project and the notes are never written;
--out writes the report to a file you name.
Exit codes: 0 no errors, 1 errors found, 2 bad arguments.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

TOOL = "check_project_map"
SCHEMA = 1

SKIP_DIRS = frozenset({"Library", "Temp", "Logs", "obj", "UserSettings"})
IGNORE_MARK = "<!-- map-check: ignore -->"
PATH_ROOTS = ("Assets/", "Packages/", "ProjectSettings/", "docs/", ".claude/", "./")
CS_FENCES = frozenset({"csharp", "cs", "c#"})

IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
DLL_NAME_RE = re.compile(rb"[A-Za-z_][A-Za-z0-9_]{2,}")
INLINE_CODE_RE = re.compile(r"(?<!`)`([^`\n]+)`(?!`)")
FENCE_RE = re.compile(r"^\s*(```|~~~)\s*([\w#+-]*)")
TYPE_DECL_RE = re.compile(r"\b(?:class|struct|interface|enum|record)\s+([A-Za-z_]\w*)")
DELEGATE_RE = re.compile(r"\bdelegate\s+[\w<>\[\],.?\s]+?\s+([A-Za-z_]\w*)\s*(?:<[^<>]*>)?\s*\(")
BASES_RE = re.compile(r"\b(?:class|struct|interface|record)\s+(\w+)\s*(?:<[^{:]*?>)?\s*:\s*([^{;]+?)\s*(?:\bwhere\b|\{)")
NAMESPACE_RE = re.compile(r"\bnamespace\s+([A-Za-z_][\w.]*)")
CHAIN_RE = re.compile(r"(?<![\w.])[A-Za-z_]\w*(?:\s*(?:<[^<>()]*>)?\s*\.\s*[A-Za-z_]\w*)+")
GENERIC_OR_SPACE_RE = re.compile(r"<[^<>()]*>|\s+")
NEW_RE = re.compile(r"\bnew\s+([A-Z][A-Za-z0-9_]*)")
GENERIC_ARG_RE = re.compile(r"<\s*([A-Z][A-Za-z0-9_]*)\s*[,>]")
BASE_RE = re.compile(r"\b(?:class|struct|interface|record)\s+\w+[^:{\n]*:\s*([A-Z][A-Za-z0-9_]*)")
PATH_LINE_RE = re.compile(r"^(?P<path>[^\s:*?\"<>|(){},]+?)(?::(?P<line>\d+)(?:[-–]\d+)?)?$")
EXTENSION_RE = re.compile(r"\.([A-Za-z][A-Za-z0-9]{0,11})$")
MAP_COMMIT_RE = re.compile(r"(?i)\bcommit\b[^0-9a-f\n]{0,20}\b([0-9a-f]{7,40})\b")
TAG_LINE_RE = re.compile(r"^\s*-\s*(?:name:\s*)?([^\n]+?)\s*$")

# Words that can stand before a call without declaring anything.
NOT_A_TYPE = frozenset({
    "return", "await", "new", "throw", "else", "in", "yield", "case", "goto", "is", "as", "out", "ref",
    "params", "using", "var", "nameof", "typeof", "sizeof", "default", "when", "and", "or", "not",
})
# Extensions a bare file name (`Player.cs`, no folder) is checked for. Other bare names are often
# files a tool writes (`shot.png`, `report.json`) and are not claims about the project.
BARE_NAME_EXTENSIONS = frozenset({
    "cs", "asmdef", "asmref", "asset", "prefab", "unity", "inputactions", "uxml", "uss", "shader", "hlsl",
    "shadergraph", "mat", "controller", "anim",
})
# File extensions that end a dotted name that is really a file (`ProjectVersion.txt`).
FILE_EXTENSIONS = frozenset({
    "cs", "asmdef", "asmref", "asset", "prefab", "unity", "json", "md", "txt", "yaml", "yml", "inputactions",
    "uxml", "uss", "shader", "hlsl", "cginc", "shadergraph", "mat", "controller", "anim", "meta", "dll", "py",
    "png", "jpg", "psd", "fbx", "wav", "ogg", "mp3", "vdf", "xml", "csv", "ps1", "sh", "exe", "html",
})


@dataclass
class Issue:
    level: str
    code: str
    doc: str
    line: int
    name: str
    message: str

    def as_dict(self) -> dict:
        return self.__dict__.copy()


@dataclass
class Claim:
    line: int
    kind: str  # "name", "chain", "path"
    parts: tuple[str, ...]
    line_ref: str = ""


@dataclass
class CodeIndex:
    words: set[str] = field(default_factory=set)
    asset_names: set[str] = field(default_factory=set)
    file_names: set[str] = field(default_factory=set)
    namespaces: set[str] = field(default_factory=set)
    type_files: dict[str, list[Path]] = field(default_factory=dict)
    type_bases: dict[str, set[str]] = field(default_factory=dict)
    project_sources: list[Path] = field(default_factory=list)
    source_count: int = 0
    dll_count: int = 0
    _file_members: dict[Path, set[str]] = field(default_factory=dict)
    _member_owners: dict[str, set[str]] | None = None

    def known(self, name: str) -> bool:
        if name in self.words or name in self.asset_names:
            return True
        if name.endswith("_"):  # a prefix such as `Cave_`
            return any(w.startswith(name) for w in self.asset_names) or any(w.startswith(name) for w in self.words)
        return False

    def declared_in(self, path: Path) -> set[str]:
        if path not in self._file_members:
            self._file_members[path] = declared_members(read_text(path))
        return self._file_members[path]

    def declares(self, type_name: str, member: str) -> bool:
        """Member is declared by the type or one of its base types."""
        seen: set[str] = set()
        queue = [type_name]
        while queue and len(seen) < 16:
            current = queue.pop()
            if current in seen:
                continue
            seen.add(current)
            if any(member in self.declared_in(path) for path in self.type_files.get(current, ())):
                return True
            queue.extend(self.type_bases.get(current, ()))
        return False

    def member_owners(self, member: str) -> set[str]:
        """Project types (Assets/ and packages in Packages/) that declare the member."""
        if self._member_owners is None:
            owners: dict[str, set[str]] = {}
            for path in self.project_sources:
                clean = strip_comments_and_strings(read_text(path))
                types = [m.group(1) for m in TYPE_DECL_RE.finditer(clean)]
                for name in self.declared_in(path):
                    owners.setdefault(name, set()).update(types)
            self._member_owners = owners
        return self._member_owners.get(member, set())


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return ""


def strip_comments_and_strings(code: str) -> str:
    code = re.sub(r"/\*.*?\*/", " ", code, flags=re.S)
    code = re.sub(r"//[^\n]*", " ", code)
    code = re.sub(r'@"(?:[^"]|"")*"', '""', code)
    code = re.sub(r'\$?"(?:\\.|[^"\\\n])*"', '""', code)
    return code


def declared_members(code: str) -> set[str]:
    """Names declared as methods, properties, fields, events, enum values or nested types."""
    code = strip_comments_and_strings(code)
    names: set[str] = set()
    for match in re.finditer(
        r"(?<![.\w])([A-Za-z_][\w<>\[\],.?]*)\s+([A-Za-z_]\w*)\s*(?:<[^<>()]*>)?\s*(\(|;|=>|=|\{)", code
    ):
        if match.group(1) not in NOT_A_TYPE:
            names.add(match.group(2))
    names.update(m.group(1) for m in TYPE_DECL_RE.finditer(code))
    names.update(m.group(1) for m in DELEGATE_RE.finditer(code))
    for body in re.finditer(r"\benum\s+\w+[^{]*\{([^}]*)\}", code):
        for item in body.group(1).split(","):
            m = IDENT_RE.match(item.strip())
            if m:
                names.add(m.group(0))
    return names


def base_names(text: str) -> list[str]:
    while True:
        stripped = re.sub(r"<[^<>]*>", "", text)
        if stripped == text:
            break
        text = stripped
    return [part.strip().split(".")[-1] for part in text.split(",") if part.strip()]


def walk(root: Path, suffixes: tuple[str, ...] | None):
    """Files under root with one of the suffixes (all files when None), skipping what Unity ignores."""
    if not root.is_dir():
        return
    stack = [root]
    while stack:
        folder = stack.pop()
        try:
            entries = list(folder.iterdir())
        except OSError:
            continue
        for entry in entries:
            if entry.name.startswith(".") or entry.name.endswith("~"):
                continue
            if entry.is_dir():
                if entry.name not in SKIP_DIRS:
                    stack.append(entry)
            elif suffixes is None or entry.suffix.lower() in suffixes:
                yield entry


def local_packages(project: Path) -> list[Path]:
    manifest = project / "Packages" / "manifest.json"
    found: list[Path] = []
    try:
        deps = json.loads(read_text(manifest)).get("dependencies", {})
    except (json.JSONDecodeError, AttributeError):
        return found
    for value in deps.values():
        if isinstance(value, str) and value.startswith("file:"):
            target = (manifest.parent / value[5:]).resolve()
            if target.is_dir():
                found.append(target)
    return found


def index_source(index: CodeIndex, path: Path) -> None:
    clean = strip_comments_and_strings(read_text(path))
    index.source_count += 1
    index.words.update(IDENT_RE.findall(clean))
    for match in TYPE_DECL_RE.finditer(clean):
        index.type_files.setdefault(match.group(1), []).append(path)
    for match in BASES_RE.finditer(clean):
        index.type_bases.setdefault(match.group(1), set()).update(base_names(match.group(2)))
    for match in NAMESPACE_RE.finditer(clean):
        parts = match.group(1).split(".")
        index.namespaces.update(".".join(parts[: i + 1]) for i in range(len(parts)))


def add_dll(index: CodeIndex, path: Path) -> None:
    try:
        data = path.read_bytes()
    except OSError:
        return
    index.dll_count += 1
    index.words.update(m.decode("ascii") for m in DLL_NAME_RE.findall(data))


def add_tags_and_layers(index: CodeIndex, project: Path) -> None:
    text = read_text(project / "ProjectSettings" / "TagManager.asset")
    for line in text.splitlines():
        match = TAG_LINE_RE.match(line)
        if match:
            index.asset_names.add(match.group(1).strip())


def build_index(project: Path, include_cache: bool, extra_dlls: list[Path]) -> CodeIndex:
    index = CodeIndex()
    own_roots = [project / "Assets", project / "Packages", *local_packages(project)]
    for root in own_roots:
        for path in walk(root, None):
            suffix = path.suffix.lower()
            if suffix == ".cs":
                index_source(index, path)
                index.project_sources.append(path)
            elif suffix == ".dll":
                add_dll(index, path)
            if suffix != ".meta":
                index.file_names.add(path.name)
                index.asset_names.add(path.stem)
                index.asset_names.add(path.parent.name)
    if include_cache:
        cache = project / "Library" / "PackageCache"
        for path in walk(cache, (".cs", ".dll")):
            if path.suffix.lower() == ".cs":
                index_source(index, path)
            else:
                add_dll(index, path)
    for dll in extra_dlls:
        add_dll(index, dll)
    add_tags_and_layers(index, project)
    return index


def editor_dlls(editor: Path) -> list[Path]:
    managed = editor / "Data" / "Managed"
    found = sorted((managed / "UnityEngine").glob("*.dll")) if (managed / "UnityEngine").is_dir() else []
    found += [p for p in (managed / "UnityEngine.dll", managed / "UnityEditor.dll") if p.is_file()]
    return found


def is_code_like(name: str) -> bool:
    """A single word that reads as a code name, not prose: `SoundID`, `IEnemy`, `Level_2`, `PlaySfx`."""
    if len(name) < 3 or not name[0].isupper():
        return False
    if re.fullmatch(r"[0-9A-F]{6}(?:[0-9A-F]{2})?", name):
        return False  # a colour such as `ECD6AA`
    if re.match(r"My[A-Z]", name):
        return False  # a placeholder such as `MyFeature`
    if "_" in name or any(c.isdigit() for c in name):
        return True
    if re.match(r"I[A-Z][a-z]", name):
        return True
    return sum(1 for c in name[1:] if c.isupper()) >= 1 and any(c.islower() for c in name)


def chain_claims(text: str, line: int) -> list[Claim]:
    found: list[Claim] = []
    for match in CHAIN_RE.finditer(text):
        parts = tuple(p for p in GENERIC_OR_SPACE_RE.sub("", match.group(0)).split(".") if p)
        if len(parts) < 2 or parts[-1].lower() in FILE_EXTENSIONS or not parts[0][0].isupper():
            continue
        found.append(Claim(line, "chain", parts))
    return found


def claims_from_span(span: str, line: int) -> list[Claim]:
    span = span.strip()
    if re.search(r"[<{*][A-Za-z,.]*[>}]|\*", span) and "(" not in span:
        return []  # a placeholder such as `<Level>.prefab` or `*.asset`
    as_path = PATH_LINE_RE.match(span.replace("\\", "/"))
    if as_path:
        raw = as_path.group("path")
        extension = EXTENSION_RE.search(raw)
        extension = extension.group(1).lower() if extension else ""
        rooted = raw.startswith(PATH_ROOTS)
        if rooted or ("/" in raw and extension in FILE_EXTENSIONS) or extension in BARE_NAME_EXTENSIONS:
            return [Claim(line, "path", (raw.rstrip("/"),), as_path.group("line") or "")]
        if "/" in raw:
            return []  # `UI/UX`, `Top/Side`: words, not a path
    found = chain_claims(span, line)
    if re.search(r"\s", span):
        found += [Claim(line, "name", (m.group(1),)) for m in NEW_RE.finditer(span) if is_code_like(m.group(1))]
        return found
    in_chains = {part for claim in found for part in claim.parts}
    for name in IDENT_RE.findall(span):
        if name not in in_chains and is_code_like(name):
            found.append(Claim(line, "name", (name,)))
    return found


def claims_from_code(code: str, first_line: int) -> list[Claim]:
    found: list[Claim] = []
    clean = strip_comments_and_strings(code)
    for offset, text in enumerate(clean.split("\n")):
        line = first_line + offset
        found += chain_claims(text, line)
        for regex in (NEW_RE, GENERIC_ARG_RE, BASE_RE):
            for match in regex.finditer(text):
                if len(match.group(1)) >= 3:
                    found.append(Claim(line, "name", (match.group(1),)))
    return found


def read_claims(text: str) -> tuple[list[Claim], set[str]]:
    """Claims in a Markdown document, and the names its own code blocks declare."""
    claims: list[Claim] = []
    local: set[str] = set()
    lines = text.split("\n")
    i = 0
    while i < len(lines):
        fence = FENCE_RE.match(lines[i])
        if fence:
            marker, lang = fence.group(1), fence.group(2).lower()
            start = i + 1
            j = start
            while j < len(lines) and not lines[j].lstrip().startswith(marker):
                j += 1
            block = "\n".join(lines[start:j])
            if lang in CS_FENCES and IGNORE_MARK not in lines[i]:
                local |= declared_members(block)
                claims += claims_from_code(block, start + 1)
            i = j + 1
            continue
        if IGNORE_MARK not in lines[i]:
            for match in INLINE_CODE_RE.finditer(lines[i]):
                claims += claims_from_span(match.group(1), i + 1)
        i += 1
    return claims, local


def resolve_path(project: Path, doc: Path, raw: str, index: CodeIndex) -> Path | None:
    relative = Path(raw)
    for base in (project, project / "Assets", doc.parent):
        if (base / relative).exists():
            return base / relative
    if "/" not in raw and relative.name in index.file_names:
        return relative  # found somewhere under Assets/ or Packages/
    return None


def check_document(doc: Path, project: Path, index: CodeIndex, ignore: set[str]) -> list[Issue]:
    claims, local = read_claims(read_text(doc))
    issues: list[Issue] = []
    reported: set[tuple[str, str]] = set()
    shown = doc.as_posix()

    def report(level: str, code: str, claim: Claim, name: str, message: str) -> None:
        if (code, name) in reported:
            return
        reported.add((code, name))
        issues.append(Issue(level, code, shown, claim.line, name, message))

    def known(name: str) -> bool:
        return name in ignore or name in local or index.known(name)

    for claim in claims:
        if claim.kind == "path":
            raw = claim.parts[0]
            target = resolve_path(project, doc, raw, index)
            if target is None:
                report("ERROR", "missing-file", claim, raw, f"`{raw}` does not exist")
            elif claim.line_ref and target.is_absolute() and target.is_file():
                count = read_text(target).count("\n") + 1
                if int(claim.line_ref) > count:
                    report("ERROR", "missing-file", claim, f"{raw}:{claim.line_ref}",
                           f"`{raw}` has {count} lines, the note points at line {claim.line_ref}")
            continue

        if claim.kind == "name":
            name = claim.parts[0]
            if not known(name):
                report("ERROR", "unknown-symbol", claim, name, f"`{name}` appears nowhere in the project")
            continue

        parts = claim.parts
        chain = ".".join(parts)
        if any(part in ignore for part in parts):
            continue
        # skip a leading namespace: `Game.Audio.AudioService.Play`
        start = 0
        for i in range(len(parts) - 1, 0, -1):
            if ".".join(parts[:i]) in index.namespaces:
                start = i
                break
        parts = parts[start:]
        head = parts[0]
        if head in local:
            continue
        if not known(head):
            report("ERROR", "unknown-symbol", claim, head, f"`{head}` appears nowhere in the project")
            continue
        for later in parts[2:]:
            if not known(later):
                report("ERROR", "unknown-member", claim, chain, f"`{later}` in `{chain}` appears nowhere in the project")
        if len(parts) < 2 or head not in index.type_files:
            continue
        member = parts[1]
        if len(member) < 2 or member in local or index.declares(head, member):
            continue
        owners = index.member_owners(member)
        if owners:
            where = ", ".join(sorted(owners)[:3])
            report("WARNING", "member-elsewhere", claim, f"{head}.{member}",
                   f"`{head}` and its base types do not declare `{member}`; {where} does")
        elif not known(member) or member not in index.words:
            report("ERROR", "unknown-member", claim, f"{head}.{member}",
                   f"`{head}` is declared in the project, but nothing declares `{member}`")
    return issues


def map_behind(doc: Path, project: Path) -> Issue | None:
    match = MAP_COMMIT_RE.search(read_text(doc))
    if not match:
        return None
    commit = match.group(1)
    try:
        result = subprocess.run(
            ["git", "-C", str(project), "diff", "--name-only", commit, "--",
             "*.cs", "*.asmdef", "Packages/manifest.json"],
            capture_output=True, text=True, timeout=60,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return None
    changed = [line for line in result.stdout.splitlines() if line.strip()]
    if not changed:
        return None
    return Issue("NOTE", "map-behind", doc.as_posix(), 0, commit,
                 f"{len(changed)} C#, asmdef or manifest files changed since commit {commit}")


def find_project(start: Path) -> Path | None:
    for folder in [start, *start.parents]:
        if (folder / "Assets").is_dir() and (folder / "ProjectSettings").is_dir():
            return folder
    return None


def collect_docs(paths: list[Path]) -> list[Path]:
    docs: list[Path] = []
    for path in paths:
        if path.is_dir():
            docs += sorted(p for p in path.rglob("*.md") if p.is_file())
        elif path.is_file():
            docs.append(path)
    return docs


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Check that names, members and paths in project notes exist in a Unity project.",
        epilog="Issue codes:\nERRORS" + __doc__.split("ERRORS", 1)[1].split("Names declared", 1)[0],
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("docs", nargs="+", type=Path,
                        help="Markdown files or folders (a folder means every .md inside it)")
    parser.add_argument("--project", type=Path, help="Unity project root (default: found above the first doc)")
    parser.add_argument("--editor", type=Path, help="Unity Editor folder (the one holding Data/), to know engine names")
    parser.add_argument("--no-package-cache", action="store_true", help="do not read Library/PackageCache (faster)")
    parser.add_argument("--ignore", action="append", default=[], metavar="NAME", help="a name not to report")
    parser.add_argument("--json", action="store_true", help="print JSON")
    parser.add_argument("--out", type=Path, help="also write the report to this file")
    args = parser.parse_args(argv)

    missing = [str(p) for p in args.docs if not p.exists()]
    if missing:
        parser.error(f"not found: {', '.join(missing)}")
    project = args.project or find_project(args.docs[0].resolve())
    if project is None or not (project / "Assets").is_dir():
        parser.error("no Unity project found; pass --project <folder with Assets/ and ProjectSettings/>")
    docs = collect_docs(args.docs)
    if not docs:
        parser.error("no Markdown files to check")

    extra = editor_dlls(args.editor) if args.editor else []
    index = build_index(project, include_cache=not args.no_package_cache, extra_dlls=extra)
    issues: list[Issue] = []
    for doc in docs:
        issues += check_document(doc, project, index, set(args.ignore))
        behind = map_behind(doc, project)
        if behind:
            issues.append(behind)

    errors = sum(1 for i in issues if i.level == "ERROR")
    warnings = sum(1 for i in issues if i.level == "WARNING")
    if args.json:
        report = json.dumps({
            "tool": TOOL, "schema": SCHEMA, "project": project.as_posix(),
            "docs": [d.as_posix() for d in docs], "sources": index.source_count, "dlls": index.dll_count,
            "engine_names": bool(extra), "errors": errors, "warnings": warnings,
            "issues": [i.as_dict() for i in issues],
        }, indent=2)
    else:
        lines = [f"{i.level} {i.code} {i.doc}:{i.line} {i.message}" for i in issues]
        engine = "with" if extra else "without"
        lines.append(
            f"{len(docs)} docs, {index.source_count} C# files, {index.dll_count} DLLs, {engine} engine names: "
            f"{errors} errors, {warnings} warnings"
        )
        report = "\n".join(lines)
    print(report)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(report + "\n", encoding="utf-8")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
