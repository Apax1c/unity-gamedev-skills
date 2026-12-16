---
name: unity-project-map
description: >
  Writes and checks a Unity project map: one file with the project's version, packages, assemblies and
  the house patterns new code must follow (event bus, spawning and pools, audio, tweens, services or
  DI, networking, save, UI, naming), each with a real file and line, verified against the code by a
  script. Use to map a project before larger work, when the map is missing or behind, or to check a
  CLAUDE.md or a project's own skills for classes and calls that no longer exist. Not for picking
  skills for a task (`unity-router`) or for game design docs (`game-docs`).
---

# Unity project map

Every agent that writes code in a project has to learn its patterns first: how systems talk, how things
spawn, which tween library, which base class. Reading that again in every session costs time, and notes
written by hand drift from the code. The map is one short file, made from the code, in which every claim
is checked by `scripts/check_project_map.py`.

## When to use

- No `.claude/unity-project-map.md` yet and the work is larger than a small fix, or the router asks.
- The checker reports `map-behind` or errors on the existing map: update it.
- "Check our CLAUDE.md / project skills": run the checker on them and report. Change nothing unless asked.

## Workflow

1. **Find the project root**: the folder with `Assets/`, `Packages/manifest.json` and
   `ProjectSettings/ProjectVersion.txt`. Read the existing map, `CLAUDE.md`, `AGENTS.md`, the README and
   the project's own `.claude/skills/` first: they say what people consider the rules. Facts in them still
   need a source in the code.
2. **Read the facts** (commands are read-only):
   - version and packages: `ProjectSettings/ProjectVersion.txt`, `Packages/manifest.json`; Asset Store
     libraries in `Assets/Plugins/` and other top folders under `Assets/`;
   - assemblies: every `*.asmdef` and what it references;
   - entry point: the first scene in `ProjectSettings/EditorBuildSettings.asset`, bootstrap code,
     `[RuntimeInitializeOnLoadMethod]`;
   - each pattern in the template: find it by searching, then read two or three real uses. Count uses
     (`grep -c`) when two ways compete, and record the one most code uses as the rule.
3. **Write** `.claude/unity-project-map.md` from [references/map-template.md](references/map-template.md).
   Fill only sections the project has. Every rule names one real example as `path:line`. Name a library
   or API the project does not use in plain words, never in backticks: backticks mean "this exists".
   Keep it under about 150 lines; link to files rather than copying code.
4. **Check** and fix every error, then rerun until it is clean:
   ```bash
   python3 scripts/check_project_map.py <project>/.claude/unity-project-map.md --project <project>
   ```
   Add `--editor "<Editor folder>"` when an Editor is installed, so Unity API names count as known.
   `missing-file`: fix the path or line. `unknown-symbol` / `unknown-member`: the name is wrong or gone;
   find the real one. `member-elsewhere`: confirm by reading the type (an extension method is fine).
   Exit 0 means every name and path exists; it does not prove the rule is right, so step 2 matters.
5. **Link it** with one line in the project's `CLAUDE.md` (create the file only if the user agrees):
   `Project map: .claude/unity-project-map.md. Read it before writing code; it wins over generic advice.`
   Suggest committing the map so the whole team gets it. Do not commit yourself.
6. **Report** in a few lines: what the map says in short, what was unclear (marked `[CHECK]` in the map),
   and the checker's result.

## Checking notes without writing a map

Run the checker on any Markdown, files or folders (a folder means every `.md` inside):

```bash
python3 scripts/check_project_map.py <project>/CLAUDE.md <project>/.claude/skills --project <project>
```

Report the errors grouped by file, with the real name next to each wrong one when you can find it
("`EventBus.Invoke` → the code uses `EventBus.Push`, 19 files"). Placeholders such as `OnEventName` are
reported too; say which are placeholders. Edit those files only when the user asks.

## Updating

Rerun step 2 only for what changed: `git diff --stat <map commit>..HEAD -- "*.cs" "*.asmdef"
Packages/manifest.json` shows it. Change the affected lines, update the commit and date at the top, rerun
the checker. Rewrite the map only when most of it is wrong.

## Gotchas

- **A rule from the notes, not the code.** `CLAUDE.md` says `EventBus.Invoke`, the code calls `Push`.
  Take names from the code and count uses; the checker catches names, not wrong advice.
- **The first example found becomes the rule.** One old script uses DOTween, 48 newer ones use PrimeTween.
  Count before writing the rule, and note the legacy one as legacy in plain words.
- **"Library X is not used" in backticks** is reported as unknown. Write the name without backticks.
- **The map grew into documentation.** Code copied into the map drifts. One line per rule and a
  `path:line` to the real example.
- **Generic advice in the map.** "Cache `GetComponent`" is true everywhere and belongs in skills. The map
  holds only what is specific to this project.
- **Slow first run.** The checker reads `Library/PackageCache` too; that takes seconds to a minute on a big
  project. `--no-package-cache` is faster but reports names from packages as unknown.
- **No `Library/` yet** (fresh clone): package names cannot be checked. Open the project once, or pass
  `--ignore` for the names you confirmed by hand.

## Resources

- [references/map-template.md](references/map-template.md): the map's sections and what goes in each.
  Read before writing or updating a map.
- `scripts/check_project_map.py`: read-only checker. `--help` lists the issue codes; `--json` and `--out`
  for tools.

## Related skills

- `$unity-router`: reads the map before routing, and starts this skill when the map is missing or behind.
- `$unity-csharp-scripting`: generic C# rules; the map's conventions win where they differ.
- `$game-docs`: design docs and technical notes about systems; the map is only what code must follow.
