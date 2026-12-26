# Changelog

## 1.4.1 (2026-12-26)

- **Installing through Claude:** the README has a text to paste into Claude Code. Claude installs the pack, then asks whether to add ponytail and turn off its automatic start. It adds nothing without a yes.
- The README also covers adding ponytail by hand and a team setup that turns off its automatic start for one game only.
- No changes to the skills or agents.

## 1.4.0 (2026-12-26)

- **The router takes every new Unity task first**, small ones included. Before, a task that one skill clearly owned went straight to that skill, without sizing and without ponytail. Small work is still done in the session, without agents. The README has a `CLAUDE.md` line for projects that want to be sure.
- Tried with plain requests on a small throwaway project, one run each: 1.3.0 loaded the router in 0 of 4, 1.4.0 in 6 of 6, and not for a request outside Unity. The same four requests cost about a quarter more with the router.

## 1.3.0 (2026-12-26)

- **The router works with the ponytail plugin** (optional). The director analyses, sizes and plans without it. Ponytail starts only when code is written: the session loads it before its first edit, or an implementer agent loads it at the level in its brief (`full`, `lite` or `ultra`). A level the user sets wins, and so do the project map and the pack's Unity checks.
- `unity-implementer` loads the level in its brief; `unity-designer` and `unity-reviewer` keep their own rules and format when ponytail is active.
- The README shows how to stop ponytail from starting on its own, so that only the router starts it.
- Tried with ponytail 5.4.0 on a small throwaway project: the session loaded it right before its own edit, only the implementer loaded it in a run with agents, and a question loaded nothing. Not yet tried on a real game, and the code from those runs was not compiled.

## 1.2.0 (2026-12-16)

Large tasks can now be planned and delegated, and every project gets a checked map of its own patterns.

- **The router directs large tasks.** It sizes each task: small work stays in the session; a feature in one system gets a review afterwards; a large task gets a plan with the agents, the model and effort for each step and the checks, and after a yes runs design, implementation one step at a time, review and docs, then reports what was and was not verified. Details in `skills/unity-router/references/orchestration.md`.
- **Five role agents** (Claude Code only): `unity-project-mapper`, `unity-designer`, `unity-implementer`, `unity-reviewer`, `unity-docs-keeper`, in both plugins.
- The core plugin now also has `game-docs` and `unity-project-map`, which its agents use.
- **New skill `unity-project-map`:** writes `.claude/unity-project-map.md` from the code, with a `path:line` for every rule. `check_project_map.py` reports classes, members and paths in a map, a `CLAUDE.md` or a project's own skills that no longer exist in the code.
- **`game-docs` keeps technical docs too:** mode G syncs `ARCHITECTURE.md` and system notes after a code change, with or without a GDD, and `check_docs.py` reports file paths in technical docs that do not exist (`missing-code-path`).
- `validate-skills.py` checks the agents: fields Claude Code supports for plugin agents, model and effort values, no agent that starts agents, and that every plugin has the skills its agents load.
- Not yet verified: the agents load in Claude Code, but the full cycle (plan, agents, review, docs) has not been run end to end on a real task, and it is not yet measured whether it beats one session.

## 1.1.0 (2026-12-14)

The pack no longer targets one Unity release. It supports Unity 2022.3 LTS, Unity 6 and newer.

- Examples no longer need Unity 6 (not yet compiled in a 2022.3 Editor, see the README): `Task` instead of `Awaitable`, a velocity helper for the `linearVelocity` rename, an `InputActionAsset` field instead of `InputSystem.actions`, and a cast-based kinematic 2D mover instead of `Rigidbody2D.Slide`.
- The router has a table of the APIs that differ between Unity 2022 and Unity 6.
- Addressables examples no longer use the handle's `.Task`, which does not work on the Web platform.
- `check-csharp.py` takes the version symbols from the project, has `--symbols` to compile another version's `#if` branches, and supports the folder layout of newer Editors.

## 1.0.0 (2026-12-14)

First release, for Unity only, based on `awesome-gamedev-agent-skills` (Apache-2.0).

**Removed:** the skills for Godot, Unreal, Phaser, PixiJS, three.js, Ebitengine, Bevy, Defold, LÖVE, pygame and Roblox; the custom-engine reference, the website, sponsor material, and the tests and evaluation data for other engines.

**Reworked:** 15 techniques, 9 genres and 5 process skills for Unity 6.3 LTS. Pseudocode, GDScript and Python examples became C# with Unity APIs, and key examples gained tests.

**Added:** `unity-vfx`, `unity-addressables`, a new `unity-router`, a compile check for the C# examples (`check-csharp.py`) and a runner for them in Unity (`run-example-tests.py`).
