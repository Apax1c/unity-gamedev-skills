# Unity Gamedev Skills

Agent skills for Claude Code, Codex, Cursor and other AI coding agents, made **only for Unity**. The pack has **40** skills, plus a router that reads your project and picks the ones a task needs.

- **Versions:** Unity 2022.3 LTS, Unity 6 and newer. The examples are not tied to one release; the few APIs that differ are handled in the code or in the router's version table.
- **Checked examples:** every C# block compiles with Unity's own compiler on Unity 6.1, 6.2, 6.3, 6.4 and 6.6, and the examples that come with tests pass on 6.3 and 6.6. For Unity 2022.3 the code was checked with the 2022 package versions, the 2022 `#if` branches and Unity's 2022.3 C# source, but not yet in a 2022.3 Editor.
- **Works beside Unity's official plugin:** the `unity:*` skills cover the running Editor, UI markup, localization, purchases and multiplayer. This pack adds game systems, genres and tested code patterns.

## Install

### Claude Code

```shell
claude plugin marketplace add Apax1c/unity-gamedev-skills
```

```shell
claude plugin install unity-gamedev@unity-gamedev-skills
```

Start a new session afterwards. `unity-gamedev:unity-router`, `unity-gamedev:platformer` and the others should be in the skill list.

| Plugin | Contents |
|---|---|
| `unity-gamedev` | everything |
| `unity-gamedev-core` | the router, Unity systems and techniques, without genres and publishing |

Install **one** of the two, or the skills are listed twice. The full set adds roughly 4,000 tokens of skill descriptions to every session.

### For a whole team, through the game's repository

Add this to the project's `.claude/settings.json`. Claude Code then offers the plugin to everyone who opens and trusts the project:

```json
{
  "extraKnownMarketplaces": {
    "unity-gamedev-skills": { "source": { "source": "github", "repo": "Apax1c/unity-gamedev-skills" } }
  },
  "enabledPlugins": { "unity-gamedev@unity-gamedev-skills": true }
}
```

### Other agents

Copy the skill folders you want (the ones that contain `SKILL.md`) into your agent's skill folder, for example `.agents/skills/` in the project. Each folder works on its own.

### Update and remove

```shell
claude plugin marketplace update unity-gamedev-skills
```

```shell
claude plugin update unity-gamedev@unity-gamedev-skills
```

```shell
claude plugin uninstall unity-gamedev@unity-gamedev-skills
```

## Use

Describe the task and the agent picks a skill:

- "The jump feels floaty, add coyote time and a jump buffer"
- "Make an inventory with stats for my RPG that survives a restart"
- "The game drops to 30 FPS on Android"
- "Our APK is 400 MB, what can we do?"

For a large task, or when you do not know where to start, call the router: `/unity-gamedev:unity-router`.

## Skills

### Unity systems

| Skill | Use it for |
|---|---|
| `unity-csharp-scripting` | scripts, lifecycle, asmdefs, a project checker, tests from the command line |
| `unity-input-system` | Input Actions, `PlayerInput`, moving off the old `Input` class |
| `unity-physics` | rigidbodies, colliders, triggers, raycasts, in 2D and 3D |
| `unity-animation` | Animator, blend trees, IK, root motion |
| `unity-scriptableobjects` | data assets and event channels |
| `unity-tilemap-2d` | tilemaps and Rule Tiles |
| `unity-navmesh` | agent navigation |
| `unity-vfx` | Particle System and VFX Graph, with effect recipes |
| `unity-addressables` | loading and releasing content, remote content, content updates |
| `unity-build-pipeline` | builds, CI, IL2CPP, stripping |
| `unity-build-size` | shrinking a build, with an analysis script |

### Techniques

| Skill | Use it for |
|---|---|
| `game-ai` | state machines, steering, A*, enemy sight and hearing |
| `ai-behavior-trees-utility-ai` | behavior trees and utility AI |
| `camera-systems` | follow, orbit and first-person cameras, Cinemachine |
| `game-feel` | juice: hit-stop, shake, reactions |
| `input-systems` | buffering, rebinding, gamepad, touch |
| `physics-tuning` | jitter, objects passing through walls, floaty physics |
| `performance-optimization` | frame rate, stutter, garbage collection, memory |
| `shader-programming` | HLSL and effects for URP |
| `game-ui-ux` | HUD, menus, safe area, focus |
| `save-systems` | saves, migrations, cloud conflicts |
| `dialogue-systems` | dialogue, Ink, Yarn Spinner |
| `procedural-gen` | dungeons, noise, loot |
| `level-design` | greybox, pacing, locks and keys |
| `audio-design` | mixing, variation, adaptive music |
| `create-game-assets` | sprites, textures, models, import settings |

### Genres

`platformer` · `fps-shooter` · `rpg` · `roguelike` · `card-game` · `puzzle` · `tower-defense` · `survival-crafting` · `visual-novel`

### Process

`prototype-fast` · `game-jam` · `game-docs` · `steam-publish` · `itch-publish`

## Not covered

Netcode, DOTS/ECS, XR, Timeline, Steamworks calls in game code, analytics and ads. The router says so instead of guessing.

## Safety

The plugin has no hooks, MCP servers or background processes. Its bundled scripts are Python and work on local files. The two artwork scripts in `create-game-assets` need Pillow; the rest use only the standard library. As with any third-party plugin, read what you install.

## Maintain

How to add or change a skill and run the checks: [docs/MAINTAINING.md](docs/MAINTAINING.md). Release history: [CHANGELOG.md](CHANGELOG.md).

## Origin and licence

This is a modified derivative of [gamedev-skills/awesome-gamedev-agent-skills](https://github.com/gamedev-skills/awesome-gamedev-agent-skills), Apache License 2.0. Other engines were removed, texts and examples were reworked for Unity, and new skills and checks were added. The licence is the same: see [LICENSE](LICENSE) and [NOTICE](NOTICE), and keep both files when you redistribute the pack.

Unity is a trademark of Unity Technologies. This project is not affiliated with or endorsed by Unity Technologies.
