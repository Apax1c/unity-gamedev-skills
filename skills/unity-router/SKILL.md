---
name: unity-router
description: >
  The director for work in a Unity project. Load it FIRST for every new Unity task or question, small ones
  included (a bug, "my OnTriggerEnter never fires", a floaty jump, one script, a build problem), before any
  other Unity or gamedev skill and before reading or editing code, even when one skill clearly fits. It
  reads the project's Unity version, packages and project map, sizes the task and picks the few skills that
  fit. Small work it does in the session; for a large task it shows a plan, then runs design,
  implementation, review and docs agents. Not for a follow-up to a task it already directs, not inside an
  agent that was given a brief, and not for work outside Unity.
---

# Unity Router

Read the project, pick the smallest set of skills, load them, work. For a large task, direct it: plan,
delegate to agents, check. This skill gives no Unity code.

## When to use

- Every new task or question in a Unity project, from "my `OnTriggerEnter` never fires" to "make a game".
  When one skill clearly owns the request, routing is short: check the versions, load that skill, work.

**When not to use:** a follow-up to the task in hand (run the router again only when the task changes);
inside an agent, whose brief already names its skills; work outside Unity.

## Workflow

1. **Fingerprint the project** (below). Four facts decide which APIs are right: Unity version, render
   pipeline, input handling, installed packages.
2. **Find the owner** in the routing tables. One owner, plus helpers only for parts the request names.
   Three skills are normal; more than four means the task should be split.
3. **Load them.** By name with the Skill tool where it exists, otherwise read
   `../<category>/<name>/SKILL.md` relative to this folder. Open a skill's `references/` only when its
   text says so.
4. **Say what you found and loaded** in one line: "Unity 2022.3, URP, Input System; loading `platformer`
   and `unity-physics`."
5. **Follow the project's conventions** over any example here: its folders, namespaces, assembly
   definitions, naming, DI container, tween library and async style. `.claude/unity-project-map.md`, when
   it exists, lists them; read it before writing code.
6. **Size the task** before starting work (details in `references/orchestration.md`):
   - **small** (a bug, one script, a question): work here with the loaded skills;
   - **medium** (one system or feature): write it here, then hand the diff to the `unity-reviewer` agent,
     and to `unity-docs-keeper` if the project has docs;
   - **large** (a new mechanic, several systems): make sure the project map is current, show a plan with
     the agents, their model and effort and the checks, wait for a yes, then run it to the end: design and
     searches in parallel, implementation steps one at a time, review, docs, report.

   Pick the smaller size when unsure. Without agents (another tool than Claude Code), do the same steps
   here, in the same order.
7. **Then execute:** write the code here or hand it to agents. If ponytail is installed, it starts here and
   not earlier (below).

## Fingerprint

```powershell
Get-Content ProjectSettings/ProjectVersion.txt -TotalCount 1
Select-String -Path Packages/manifest.json -Pattern 'render-pipelines|inputsystem|cinemachine|addressables|visualeffectgraph|ai.navigation|localization|entities|netcode|test-framework'
Select-String -Path ProjectSettings/ProjectSettings.asset -Pattern 'activeInputHandler|m_ActiveColorSpace|scriptingBackend' -Context 0,3
Select-String -Path ProjectSettings/GraphicsSettings.asset, ProjectSettings/QualitySettings.asset -Pattern 'RenderPipeline'
```

| Fact | Consequence |
|---|---|
| Unity version | the examples fit 2022.3, Unity 6 and newer. Write for the version you found, with the table below |
| URP or HDRP package **and** an assigned pipeline asset | SRP shaders, `Volume` post-processing |
| Pipeline package without an assigned asset | still Built-in; new URP materials show pink |
| `activeInputHandler` 0 / 1 / 2 | old `Input` / Input System only / both. With 1, `Input.GetAxis` throws |

| Job | Unity 2022 | Unity 6 and newer |
|---|---|---|
| rigidbody speed and damping | `velocity`, `drag`, `angularDrag` | `linearVelocity`, `linearDamping`, `angularDamping` |
| 3D physics material | `PhysicMaterial` | `PhysicsMaterial` |
| tilemap collider merge | `usedByComposite = true` | `compositeOperation = Merge` |
| async waits | `Task`, coroutine, UniTask | the same, plus `Awaitable` |
| custom URP pass | `Execute` with a `CommandBuffer` | Render Graph, `RecordRenderGraph` |
| platform setups | Build Settings, a build script | Build Profiles |
| find all of a type | `FindObjectsByType<T>(FindObjectsSortMode.None)` | the same up to 6.3; `FindObjectsByType<T>()` from 6.4 |
| object identity at runtime | `GetInstanceID()` | the same up to 6.3; `GetEntityId()` from 6.4 |

Use one column when the project has one version. Use `#if UNITY_6000_0_OR_NEWER` only in code shared by
several versions. Versions older than 2022.3 are not covered: check each API in their documentation.

More signals (2D or 3D, DOTS, networking, team libraries, reading an unfamiliar project) are in
`references/project-detection.md`.

## Routing: Unity systems

| Request | Skill |
|---|---|
| scripts, lifecycle, asmdef, missing script, command-line compile and tests | `unity-csharp-scripting` |
| input actions, `PlayerInput`, reading devices | `unity-input-system` |
| rigidbodies, colliders, triggers, raycasts, 2D and 3D | `unity-physics` |
| Animator, blend trees, IK, root motion | `unity-animation` |
| data assets, event channels | `unity-scriptableobjects` |
| tilemaps, rule tiles | `unity-tilemap-2d` |
| NavMesh, agents | `unity-navmesh` |
| particles, VFX Graph | `unity-vfx` |
| loading and releasing content, remote content | `unity-addressables` |
| player builds, CI, IL2CPP, stripping | `unity-build-pipeline` |
| the build is too big | `unity-build-size` |

## Routing: techniques

| Request | Skill | Often with |
|---|---|---|
| enemy behaviour, state machines, steering, A*, perception | `game-ai` | `unity-navmesh` |
| behavior trees, utility AI | `ai-behavior-trees-utility-ai` | `game-ai` |
| follow, shake-safe, orbit and first-person cameras | `camera-systems` | `game-feel` |
| juice, hit-stop, screen shake | `game-feel` | `unity-vfx`, `audio-design` |
| buffering, rebinding, gamepad, touch | `input-systems` | `unity-input-system` |
| jitter, tunnelling, floaty movement | `physics-tuning` | `unity-physics` |
| low FPS, stutter, garbage, memory | `performance-optimization` | `unity-addressables` |
| HLSL, dissolve, outline | `shader-programming` | `unity-vfx` |
| HUD and menu design, scaling, safe area, focus | `game-ui-ux` | Unity's UI skills |
| saves, migration, cloud conflicts | `save-systems` | `unity-scriptableobjects` |
| branching dialogue, Ink, Yarn | `dialogue-systems` | `game-ui-ux` |
| generated levels, noise, loot tables | `procedural-gen` | `unity-tilemap-2d` |
| layouts, greybox, pacing | `level-design` | genre skill |
| mix, adaptive music, variation | `audio-design` | `game-feel` |
| sprites, textures, models, icons, import settings | `create-game-assets` | `unity-tilemap-2d` |

## Routing: genres and process

Genres: `platformer`, `fps-shooter`, `rpg`, `roguelike`, `card-game`, `puzzle`, `tower-defense`,
`survival-crafting`, `visual-novel`. Load one genre as the plan, plus the Unity skill for the part being
built now.

Process: `prototype-fast` (is this fun?), `game-jam` (deadline), `game-docs` (only when docs were asked
for, a GDD exists, or code changed and technical docs need a sync), `unity-project-map` (map the
project's patterns, or check `CLAUDE.md` and project skills against the code), `steam-publish`,
`itch-publish`.

## Who leads when two fit

| Request | Leads | The other one |
|---|---|---|
| coyote time, jump buffer, variable jump | `platformer` | `input-systems` for generic buffering |
| roguelike deckbuilder | `card-game` | `roguelike` for run structure |
| dungeon algorithm | `procedural-gen` | `roguelike` for acceptance checks, seeds and sight |
| inventory with stats and gear | `rpg` | `survival-crafting` for recipes, weight and spoilage |
| trigger or collision does not fire | `unity-physics` | `physics-tuning` for jitter and tunnelling |
| effect looks wrong | `unity-vfx` | `shader-programming` when the material is the cause |
| build too big or slow to load | `unity-build-size` | `unity-addressables` when content must leave the build |

## With Unity's own plugin and Editor connections

Unity publishes an official agent plugin (skills with a `unity:` prefix), and projects may have an Editor
connection (Unity's Pipeline package, an MCP server). If the session has them, split the work:

- **Theirs:** driving the running Editor, and topics this pack leaves out: uGUI and UI Toolkit markup,
  URP post-processing, Localization, In-App Purchases, ads, multiplayer and voice services, sprite
  slicing and atlases, Web build tuning, migration to URP.
- **Ours:** game systems, genre design, code patterns with tests, and the checks each skill ends with.

Never install a plugin, package or server without asking. Without them, work through files, Editor scripts
and batch mode, and say what could not be checked.

## With ponytail

Ponytail is an optional plugin that keeps code changes small. It is installed when the session lists the
skill `ponytail:ponytail`. Without it, or after the user turned it off in this session, skip this section and
do not suggest it.

**Directing comes first, without ponytail.** Reading the request, sizing it, choosing skills, agents, models
and checks, planning, judging results and reporting follow this router only. If ponytail's rules are already
in the context, do not apply them to those decisions: they are no reason for a smaller size, a skipped review
or map, or a part missing from the plan. An idea for cutting scope is a line in the plan that the user
decides on.

**Ponytail starts when code is written.** Pick the level for that piece of work:

| The code is | Level |
|---|---|
| a bug, a tweak, one script, a feature with clear limits, a prototype or jam build | `full` |
| a new mechanic, game feel, a step that builds an agreed design, a system the user wants to extend | `lite` |
| a cleanup, "this is over-engineered", cutting scope | `ultra` |

- **You write it:** after the analysis and before the first edit, load `ponytail:ponytail` with the Skill tool
  and the level as its argument. Its rules hold for that code only; when the code is done, direct again
  without them.
- **An agent writes it:** do not load ponytail here. Put the level in the brief, and the implementer loads it.
- **Nobody writes game code** (design, search, review, the map, docs, a question): no ponytail.
- **The user's level wins** (`/ponytail lite`, or in words) for all code in the session. A level that was only
  set by default at session start is not a choice.
- **The project map and this pack's Unity rules and checks win over ponytail.** Smaller is never a reason to
  drop an unsubscribe, a null check on a destroyed object, a save migration, a test or a house pattern.
- Name the level when that code starts or in the plan. Do not edit ponytail's files or settings.

## Gaps

No skill here covers Netcode, DOTS/ECS, XR, Timeline, Steamworks or other store SDK calls in game code,
analytics, or ads. Say so, use the official documentation for the installed version, and still apply the
related skills (`save-systems`, `performance-optimization`).

## Gotchas

- **Loading everything that could help** fills the context and mixes advice. Start with the owner.
- **Agents for a small task.** Each agent starts cold and re-reads the project; a one-file fix becomes
  slower and dearer. Size first.
- **Two implementers at once** in one Unity project break each other's compile. Only reading runs in
  parallel.
- **A plan from a stale map.** The map says `EventBus.Invoke`, the code calls `Push`: run the map checker
  before planning large work.
- **A genre skill alone for a bug.** "My enemies get stuck" in a tower defense game is `game-ai` or
  `unity-navmesh`, not `tower-defense`.
- **Code for the wrong version or pipeline.** Most wrong answers about Unity come from skipping the
  fingerprint.
- **Adding a package to solve a small task.** Check what the project already has, then ask.
- **Editing `.unity`, `.prefab` or `.asset` files as text while the Editor is open** → the Editor can
  overwrite them, and a wrong `fileID` breaks references. Use an Editor script or the connection.

## References

- `references/project-detection.md`: read for an unfamiliar or unusual project, or before larger work.
- `references/routing-table.md`: read when the tables above do not settle it: every skill with the words
  and symptoms that select it, and worked examples.
- `references/orchestration.md`: read for medium and large tasks: sizing, the plan format, running agents,
  model and effort per step, Unity rules for agents, failures and the final report.
