# Changelog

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
