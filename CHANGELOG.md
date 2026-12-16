# Changelog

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
