#!/usr/bin/env python3
"""Compile every C# example in the skills against real Unity assemblies.

Each ```csharp block becomes one source file. Blocks from the same Markdown file share a
namespace, and the files of one skill can see each other's types. Blocks without a top-level
type are wrapped in a MonoBehaviour (members) or in a method (statements). Types that an example
takes from "your game" live in tests/csharp-stubs/<skill>.cs.

Needs a Unity Editor and a project that Unity has imported once with the packages the skills use
(see docs/MAINTAINING.md). Compiles with Unity's own Roslyn, so it takes seconds, not minutes.

  python scripts/check-csharp.py --editor "<editor-folder>" --project <path>
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STUBS = ROOT / "tests" / "csharp-stubs"
FENCE = re.compile(r"^```csharp[^\n]*\n(.*?)^```", re.MULTILINE | re.DOTALL)
USING = re.compile(r"^using\s+(?:static\s+)?[\w.]+(?:\s*=\s*[\w.<>, ]+)?;.*$", re.MULTILINE)
TYPE = re.compile(
    r"^(?:\[[^\n]*\]\s*)*(?:(?:public|internal|sealed|static|abstract|partial|readonly)\s+)*"
    r"(?:class|struct|interface|enum|record|delegate)\s+\w", re.MULTILINE)
MEMBER = re.compile(
    r"^(?:\[[^\n]*\]\s*)*(?:(?:public|private|protected|internal|static|override|async|readonly|const)\s+"
    r"|(?:void|IEnumerator|Awaitable|bool|int|float)\s+\w+\s*\([^;]*\)\s*(?:\{|=>|$))", re.MULTILINE)
DEFAULT_USINGS = ("System", "System.Collections", "System.Collections.Generic", "UnityEngine")
# CS0649/CS0169/CS0414: serialized fields set in the Inspector. CS1701/2: assembly unification.
NOWARN = "0649,0169,0414,0067,1701,1702,0219,0168"


def blocks():
    for md in sorted(ROOT.glob("skills/**/*.md")):
        text = md.read_text(encoding="utf-8")
        for n, match in enumerate(FENCE.finditer(text), 1):
            yield md, n, text[: match.start()].count("\n") + 2, match.group(1)


def identifier(text: str) -> str:
    return re.sub(r"\W", "_", text)


def to_source(md: Path, n: int, line: int, code: str) -> str:
    skill = next(p.name for p in md.parents if (p / "SKILL.md").is_file())
    namespace = f"Check.{identifier(skill)}.{identifier(md.stem)}"
    usings = USING.findall(code)
    body = USING.sub("", code)                     # keeps the line count, so errors map to the .md
    folder = next(p for p in md.parents if (p / "SKILL.md").is_file())
    siblings = [f"Check.{identifier(skill)}.{identifier(p.stem)}" for p in folder.rglob("*.md") if p != md]
    visible = " ".join(f"using {s};" for s in siblings)
    declared = " ".join(f"namespace {s} {{ }}" for s in siblings)
    shared = [f"using Stubs.{identifier(skill)};"] if (STUBS / f"{skill}.cs").is_file() else []
    head = "#pragma warning disable CS0105\n" + " ".join(shared + [u.split("//")[0].strip() for u in usings])
    if TYPE.search(body):
        opening, closing = f"{declared} namespace {namespace} {{ {visible}", "}"
    else:
        head += " " + " ".join(f"using {u};" for u in DEFAULT_USINGS)
        head += " using Object = UnityEngine.Object; using Random = UnityEngine.Random;"
        if MEMBER.search(body):
            opening, closing = (f"{declared} namespace {namespace} {{ {visible} public partial class Block{n} "
                                ": MonoBehaviour {"), "}}"
        else:
            opening, closing = (f"{declared} namespace {namespace} {{ {visible} public partial class Block{n} : MonoBehaviour "
                                "{ IEnumerator Example() {"), "yield break; }}}"
    return f'{head}\n{opening}\n#line {line} "{md.relative_to(ROOT).as_posix()}"\n{body}\n#line hidden\n{closing}\n'


def version_defines(project: Path, override: str) -> str:
    """UNITY_x_y_OR_NEWER symbols for the project's version, so #if branches compile as in Unity."""
    text = override or (project / "ProjectSettings" / "ProjectVersion.txt").read_text(encoding="utf-8")
    major, minor = map(int, re.search(r"(\d{4})\.(\d+)", text).groups())
    releases = [(2021, m) for m in range(1, 4)] + [(2022, m) for m in range(1, 4)] + [(2023, 1), (2023, 2)]
    releases += [(6000, m) for m in range(100)]
    names = [f"UNITY_{a}_{b}_OR_NEWER" for a, b in releases if (a, b) <= (major, minor)]
    return ";".join(["UNITY_EDITOR", "UNITY_INCLUDE_TESTS", "ENABLE_INPUT_SYSTEM", *names])


def references(editor: Path, project: Path) -> list[Path]:
    data = editor / "Data"
    refs = [*(data / "NetStandard" / "ref" / "2.1.0").glob("*.dll"),
            *(data / "NetStandard" / "compat" / "2.1.0" / "shims").rglob("*.dll"),
            *(data / "Managed" / "UnityEngine").glob("*.dll"),
            *(project / "Library" / "ScriptAssemblies").glob("*.dll")]
    cache = project / "Library" / "PackageCache"
    refs += list(cache.glob("com.unity.ext.nunit@*/**/nunit.framework.dll"))
    refs += [p for p in cache.glob("com.unity.nuget.newtonsoft-json@*/Runtime/Newtonsoft.Json.dll")]
    seen: dict[str, Path] = {}
    for ref in refs:
        if ref.name == "SkillExamples.dll":            # left by run-example-tests.py
            continue
        if ref.name in {"UnityEngine.dll", "UnityEditor.dll"} and ref.parent.name != "UnityEngine":
            continue
        seen.setdefault(ref.name, ref)
    return list(seen.values())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--editor", type=Path, required=True, help="the Editor folder that holds Data/")
    parser.add_argument("--project", type=Path, required=True, help="a project Unity has imported")
    parser.add_argument("--only", default="", help="check only Markdown paths that contain this text")
    parser.add_argument("--symbols", default="", metavar="VERSION",
                        help="compile the #if branches of this version, for example 2022.3. Old names then "
                             "give obsolete warnings in a newer Editor; errors are real")
    args = parser.parse_args()

    data, dotnet = args.editor / "Data", "dotnet.exe" if sys.platform == "win32" else "dotnet"
    csc = data / "DotNetSdkRoslyn" / "csc.dll"
    runtime = data / "NetCoreRuntime" / dotnet
    if not csc.is_file():                          # newer Editors ship a full .NET SDK instead
        csc = next(data.glob("DotNetSdk/sdk/*/Roslyn/bincore/csc.dll"), csc)
        runtime = data / "DotNetSdk" / dotnet
    if not csc.is_file() or not (args.project / "Library" / "ScriptAssemblies").is_dir():
        print("Editor compiler or imported project not found; see --help.", file=sys.stderr)
        return 2

    with tempfile.TemporaryDirectory() as tmp:
        sources = []
        for md, n, line, code in blocks():
            rel = md.relative_to(ROOT).as_posix()
            if args.only and args.only not in rel:
                continue
            path = Path(tmp) / f"{identifier(rel)}_{n}.cs"
            path.write_text(to_source(md, n, line, code), encoding="utf-8")
            sources.append(path)
        total = len(sources)
        sources += list(STUBS.glob("*.cs")) if STUBS.is_dir() else []
        response = Path(tmp) / "args.rsp"
        options = ["-nologo", "-noconfig", "-nostdlib+", "-target:library", "-langversion:9.0", "-unsafe+",
                   f"-nowarn:{NOWARN}", f'-out:"{Path(tmp) / "Check.dll"}"',
                   f"-define:{version_defines(args.project, args.symbols)}"]
        options += [f'-r:"{ref}"' for ref in references(args.editor, args.project)]
        options += [f'"{source}"' for source in sources]
        response.write_text("\n".join(options), encoding="utf-8")
        run = subprocess.run([str(runtime), str(csc), f"@{response}"], capture_output=True, text=True,
                             encoding="utf-8", errors="replace")

    lines = sorted(set(re.sub(r"^.*?(skills[\\/]|router[\\/]|tests[\\/])", r"\1", l) for l in run.stdout.splitlines() if l.strip()))
    errors = [l for l in lines if ": error " in l or l.startswith("error")]
    warnings = [l for l in lines if ": warning " in l]
    for l in warnings + errors:
        print(l)
    print(f"Compiled {total} C# block(s): {len(errors)} error(s), {len(warnings)} warning(s).")
    return 1 if run.returncode or errors else 0


if __name__ == "__main__":
    sys.exit(main())
