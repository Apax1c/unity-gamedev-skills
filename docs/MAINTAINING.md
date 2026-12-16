# Maintaining the pack

Contents: Layout · Skill rules · Checks · Adding a skill · A new Unity version · Releasing

## Layout

```text
skills/unity-router/          the router: picks skills from the project and the request
skills/unity/                 Unity systems
skills/disciplines/           techniques
skills/genres/                genres
skills/workflows/             process and publishing
scripts/                      checks for this repository
tests/                        tests for the scripts; csharp-stubs/ stands in for third-party libraries
.claude-plugin/marketplace.json   two plugins: full and core
```

A skill folder contains `SKILL.md` and, when needed, `references/`, `scripts/`, `assets/` and `agents/`. Nothing else belongs there.

## Skill rules

- The frontmatter has only `name` (same as the folder) and `description`, up to 1,024 characters, without angle brackets.
- The `description` is all an agent sees before it chooses. Start with the job and Unity, then the words people really type (APIs, symptoms), and end with `Not for ...` that names the neighbouring skill.
- Keep `SKILL.md` under 500 lines. Move rarely needed detail to `references/` and link it from `SKILL.md`, saying when to read it. A reference over 100 lines starts with a contents list. References do not link to each other.
- `## Gotchas` is required: symptom → cause → fix.
- Do not tie a skill to one Unity release. Examples must compile on Unity 2022.3, Unity 6 and newer: prefer an API that all of them have, and use `#if UNITY_6000_0_OR_NEWER` where a name changed. Say "Unity 6 and newer" for a feature that Unity 2022 does not have.
- Every workflow ends with a check the agent can run itself.
- Leave out what the model already knows. Write down version traps, numbers, and the decisions it gets wrong.

## Checks

You need Python 3.10 or newer. Structure, links, router and marketplace:

```shell
python scripts/validate-skills.py --strict
```

Tests for the scripts (the artwork tests need Pillow):

```shell
python -m unittest discover -s tests
```

Compile every `csharp` block with Unity's compiler. This needs a throwaway project with the packages listed below. Do **not** use a real game. `<editor-folder>` is the `Editor` folder of an installed Unity version (the one that holds `Data/`), and `<throwaway-project>` is that project's root:

```shell
python scripts/check-csharp.py --editor "<editor-folder>" --project "<throwaway-project>"
```

Check the oldest and the newest Editor you have, each with its own project. Without a 2022.3 Editor, `--symbols 2022.3` compiles the old `#if` branches in a newer one; its obsolete warnings are expected. This does not prove that the examples compile in Unity 2022.3 itself.

Run the examples that contain `[Test]` or `[UnityTest]` in Play Mode, in the same project. Close it in the Editor first:

```shell
python scripts/run-example-tests.py --editor "<editor-folder>" --project "<throwaway-project>"
```

Both scripts accept `--only <part of the path>`, for example `--only platformer`.

The throwaway project is an empty URP project that was opened once in the Editor, with these packages: Input System, Cinemachine 3, Addressables, AI Navigation, 2D Tilemap Extras, Visual Effect Graph, Localization, Test Framework, uGUI, Timeline, Newtonsoft Json and the built-in Terrain module.

How the scripts read the examples:

- blocks of one skill compile together and see each other's types; different skills are isolated;
- a block can be a whole file or a fragment (members or statements), and a fragment is wrapped in a class;
- types from third-party libraries (Ink, at the moment) are stubbed in `tests/csharp-stubs/`.

## Adding a skill

1. Create `skills/<category>/<name>/SKILL.md`.
2. Add a row to `skills/unity-router/SKILL.md` and to `skills/unity-router/references/routing-table.md`.
3. Add the path to `.claude-plugin/marketplace.json`: to `unity-gamedev`, and for `unity` and `disciplines` also to `unity-gamedev-core`.
4. Update the table and the skill count in `README.md`.
5. Run all the checks, then try the skill on two or three real requests in a new session.

## A new Unity version

1. Open the throwaway project in the new Editor, then compile and test the examples. Obsolete-API warnings show what to change.
2. Read the official upgrade guide for every version in between.
3. Fix what no longer compiles so that it works on the old versions too. Update `## Version notes` in the affected skills, the version table in the router and the tested versions in `README.md`.

## Releasing

1. Describe the changes in `CHANGELOG.md`.
2. Raise `version` for both plugins in `marketplace.json`. Installed copies are cached by version.
3. Users update with the commands in the README.

Changes in the original repository do not arrive automatically. Compare by hand and take what is useful.
