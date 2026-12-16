# Full routing table

Contents: Unity systems · Techniques · Genres · Process · Worked examples

## Unity systems (`../unity/`)

| Skill | Words and symptoms that select it |
|---|---|
| `unity-csharp-scripting` | MonoBehaviour, `Awake`/`Start` order, coroutine, "Missing script", field not in the Inspector, GUID and `.meta`, asmdef, domain reload, run tests from the command line |
| `unity-input-system` | `.inputactions`, action map, `PlayerInput`, `FindAction` returns null, action never fires, porting `Input.GetAxis` |
| `unity-physics` | `Rigidbody`, `Rigidbody2D`, `OnTriggerEnter` never fires, raycast misses, joints, `CharacterController`, one-way platforms, `linearVelocity` |
| `unity-animation` | Animator, transition delay, blend tree, Avatar Mask, root motion, foot IK, animation events, `*.controller` |
| `unity-scriptableobjects` | config assets, event channel, replacing singletons, values persist after Play mode |
| `unity-tilemap-2d` | Tile Palette, Rule Tile, `SetTile`, seams between tiles, hex or isometric grid |
| `unity-navmesh` | `NavMeshSurface`, agent does not move, off-mesh links, "Bake tab is missing" |
| `unity-vfx` | Particle System, VFX Graph, muzzle flash, explosion, smoke, trail, pink or invisible particles, overdraw |
| `unity-addressables` | `AssetReference`, `InvalidKeyException`, memory does not drop, replacing `Resources`, remote content, DLC, content update, duplicate bundles |
| `unity-build-pipeline` | Build Profiles, `BuildPipeline.BuildPlayer`, CI, IL2CPP, stripping removed my class, signing |
| `unity-build-size` | APK, AAB, IPA or Web build too large, `sharedassets*.resS`, what takes space |

## Techniques (`../disciplines/`)

| Skill | Words and symptoms that select it |
|---|---|
| `game-ai` | enemy AI, patrol and chase, FSM, steering, A*, "sees through walls", stuck on corners |
| `ai-behavior-trees-utility-ai` | behavior tree, blackboard, decorator, utility scoring, AI flip-flops or restarts its action |
| `camera-systems` | follow camera, dead zone, look-ahead, orbit, camera clips through walls, Cinemachine, jitter |
| `game-feel` | juice, punchy, hit-stop, shake, squash and stretch, floaty, weightless hits |
| `input-systems` | rebinding, gamepad, stick drift, dropped presses, input buffer, touch controls, prompts |
| `physics-tuning` | jitter, tunnelling, unstable stacks, fixed timestep, interpolation, floaty jump |
| `performance-optimization` | low FPS, stutter, GC spikes, draw calls, gets slower over time, memory, profiler |
| `shader-programming` | HLSL, Shader Graph maths, dissolve, outline, rim, porting Built-in shaders to URP |
| `game-ui-ux` | HUD, menu layout, safe area, scaling, focus navigation, readability, accessibility |
| `save-systems` | save slots, autosave, corrupt save, migration, cloud conflict |
| `dialogue-systems` | branching dialogue, Ink, Yarn Spinner, barks, conditions |
| `procedural-gen` | dungeon, caves, WFC, noise terrain, loot tables, different maps from one seed |
| `level-design` | greybox, player metrics, pacing, gates and keys, players get lost |
| `audio-design` | mix, ducking, volume sliders, repetitive footsteps, adaptive music |
| `create-game-assets` | art direction, sprite sheets, tiles, textures, icons, models, import settings, generated art |

## Genres (`../genres/`)

| Skill | Words that select it | First helpers |
|---|---|---|
| `platformer` | Celeste- or Mario-like, coyote time, wall jump, dash | `unity-physics`, `camera-systems` |
| `fps-shooter` | hitscan, recoil, spread, TTK, weapon switching | `unity-physics`, `game-feel` |
| `rpg` | stats, XP curve, damage formula, equipment, quests | `unity-scriptableobjects`, `save-systems` |
| `roguelike` | permadeath, meta-progression, daily seed, turn scheduler, field of view | `procedural-gen`, `save-systems` |
| `card-game` | deckbuilder, TCG, hand, triggers, effect order | `unity-scriptableobjects`, `game-ui-ux` |
| `puzzle` | match-3, Sokoban, nonogram, undo, unsolvable level | `unity-tilemap-2d`, `game-feel` |
| `tower-defense` | waves, lanes, maze, targeting, gold economy | `game-ai`, `unity-scriptableobjects` |
| `survival-crafting` | recipes, hunger, spoilage, base building | `save-systems`, `procedural-gen` |
| `visual-novel` | routes, endings, backlog, skip read text | `dialogue-systems`, `unity-addressables` |

## Process (`../workflows/`)

| Skill | Words that select it |
|---|---|
| `prototype-fast` | "prototype this", "is this fun", throwaway, one-hour test |
| `game-jam` | Ludum Dare, GMTK, 48 hours, "what do we cut" |
| `game-docs` | GDD, feature spec, update docs after a playtest, sync ARCHITECTURE.md or system notes after a code change |
| `unity-project-map` | "map this project", project conventions, onboarding to a codebase, "is our CLAUDE.md still right", stale project skills |
| `steam-publish` | SteamPipe, depot, `app_build.vdf`, review, Coming Soon |
| `itch-publish` | itch.io, butler, channel, HTML5 page |

## Worked examples

| Request | Load |
|---|---|
| "add a double jump" in a 2D project | `platformer`, then `unity-physics` if the ground check is wrong |
| "make an inventory for my RPG" | `rpg`, `unity-scriptableobjects`; `save-systems` when it must persist |
| "the Rigidbody2D falls through the floor" | `unity-physics`; `physics-tuning` if it is fast |
| "hits feel weak" | `game-feel`, then `unity-vfx` and `audio-design` for the layers it asks for |
| "30 FPS on Android" | `performance-optimization` first; the profiler decides what comes next |
| "our APK is 400 MB" | `unity-build-size`, then `unity-addressables` |
| "enemy should flank and take cover" | `game-ai`, `unity-navmesh` |
| "make a vampire-survivors-like" | `unity-csharp-scripting`, `performance-optimization` (pooling), `game-feel`; no genre skill fits exactly, say so |
| "put a demo on Steam" | `steam-publish`, `unity-build-pipeline` |
| "add a stealth enemy with vision cone, alert UI and sounds" (large) | the orchestration cycle: map, `unity-designer` with `game-ai`, implementers per system, review, docs |
