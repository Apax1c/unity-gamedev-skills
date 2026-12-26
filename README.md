# Unity Gamedev Skills

Agent skills for Claude Code, Codex, Cursor and other AI coding agents, made **only for Unity**. The pack has **41** skills, a router that reads your project and picks the ones a task needs, and, in Claude Code, five role agents the router can hand a large task to.

- **Versions:** Unity 2022.3 LTS, Unity 6 and newer. The examples are not tied to one release; the few APIs that differ are handled in the code or in the router's version table.
- **Checked examples:** every C# block compiles with Unity's own compiler on Unity 6.1, 6.2, 6.3, 6.4 and 6.6, and the examples that come with tests pass on 6.3 and 6.6. For Unity 2022.3 the code was checked with the 2022 package versions, the 2022 `#if` branches and Unity's 2022.3 C# source, but not yet in a 2022.3 Editor.
- **Works beside Unity's official plugin:** the `unity:*` skills cover the running Editor, UI markup, localization, purchases and multiplayer. This pack adds game systems, genres and tested code patterns.

## Install

### Let Claude do it

Paste this into Claude Code:

```text
Install the Unity skills pack for me. Read https://raw.githubusercontent.com/Apax1c/unity-gamedev-skills/main/README.md and follow its section "Steps for Claude". Ask me before you install anything besides the pack.
```

It installs the pack, then asks whether you also want [ponytail](#with-ponytail), set up so that the router controls it.

<details>
<summary><b>Steps for Claude</b></summary>

1. Run `claude plugin list`. If neither `unity-gamedev` nor `unity-gamedev-core` is installed, install `unity-gamedev` with the two commands under "By hand".
2. Ask the user whether to add ponytail too, and wait for the answer. Tell them:
   - it is an optional plugin by another author that keeps code changes small; the pack works without it;
   - it runs its own hooks, which read every prompt;
   - the setup turns off its automatic start in **all** projects, so the router starts it only when Unity code is written. Elsewhere they can type `/ponytail full`.

   If ponytail is already installed, ask only about turning off its automatic start.
3. Only after a yes, run the commands under "Add ponytail" that are still needed. Then add `"PONYTAIL_DEFAULT_MODE": "off"` to `env` in the user's `~/.claude/settings.json`. Keep everything else in that file. If the variable already has another value, ask before changing it.
4. Run `claude plugin list` again, report what was installed and changed, and tell the user to start a new session.

</details>

### By hand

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
| `unity-gamedev-core` | the router, Unity systems, techniques, docs and the project map, without genres, jams and publishing; all five agents |

Install **one** of the two, or the skills are listed twice. The full set adds roughly 4,800 tokens of skill and agent descriptions to every session, the core set about 3,500.

### Add ponytail (optional)

The pack works well with [ponytail](https://github.com/DietrichGebert/ponytail), a plugin by another author that keeps code changes small. [What it does here](#with-ponytail).

```shell
claude plugin marketplace add DietrichGebert/ponytail
```

```shell
claude plugin install ponytail@ponytail
```

The installer mentions options that are not set. You can leave them empty.

Then stop it from starting on its own, so that the router starts it only when code is written. Add this to `~/.claude/settings.json`, next to what is already there:

```json
{ "env": { "PONYTAIL_DEFAULT_MODE": "off" } }
```

This applies to all your projects. Outside the router, type `/ponytail full` when you want it.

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

With ponytail, set up for this game only:

```json
{
  "extraKnownMarketplaces": {
    "unity-gamedev-skills": { "source": { "source": "github", "repo": "Apax1c/unity-gamedev-skills" } },
    "ponytail": { "source": { "source": "github", "repo": "DietrichGebert/ponytail" } }
  },
  "enabledPlugins": {
    "unity-gamedev@unity-gamedev-skills": true,
    "ponytail@ponytail": true
  },
  "env": { "PONYTAIL_DEFAULT_MODE": "off" }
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

Describe the task. The router takes it first, sizes it and picks the skills:

- "The jump feels floaty, add coyote time and a jump buffer"
- "Make an inventory with stats for my RPG that survives a restart"
- "The game drops to 30 FPS on Android"
- "Our APK is 400 MB, what can we do?"

Claude chooses skills by their descriptions, so this is very likely but not guaranteed. To be sure, call the router yourself (`/unity-gamedev:unity-router`) or add a line to the game's `CLAUDE.md`:

```markdown
Start every new Unity task with the `unity-gamedev:unity-router` skill, before other skills and before reading code.
```

### Large tasks

The router sizes each task. A bug or a single script is done in the session with the right skills. For a feature in one system, the session writes the code and then hands the change to a reviewer agent (and to the docs keeper when the project has docs). For a large task, such as a new mechanic across several systems, it:

1. checks the project map (`.claude/unity-project-map.md`) and has it written or updated if it is missing or behind;
2. shows a plan: the steps, the agent for each, the model and effort chosen for that step, and the checks;
3. after your yes, runs it to the end: design and code searches in parallel, implementation steps one at a time (Unity compiles everything together, so two writers would break each other), review, docs, and a report of what was and was not verified.

| Agent | Does | Default model, effort |
|---|---|---|
| `unity-project-mapper` | writes and checks the project map | sonnet, medium |
| `unity-designer` | designs a mechanic: feel, rules, counterplay, numbers, playtest checks; no code | session's, medium |
| `unity-implementer` | implements one step, compiles, runs tests | session's, high |
| `unity-reviewer` | reviews the diff for bugs, Unity traps and map violations; read-only | session's, medium |
| `unity-docs-keeper` | updates design and technical docs for what changed | sonnet, low |

The defaults are only a starting point: the router picks the model and effort for each call by how hard that step is, and never a stronger model than the session's unless you ask. Each agent starts fresh and re-reads the project, so the full cycle costs noticeably more tokens than one session; the router keeps it for work that needs it. You can also ask for it ("plan this and use agents") or call an agent yourself (`@agent-unity-gamedev:unity-reviewer`). Agents exist only in Claude Code; in other tools the router runs the same steps in one session.

### With ponytail

If you [added ponytail](#add-ponytail-optional), the router uses it only while code is written. The director reads the task, sizes it and plans without it. Then whoever writes the code, the session itself or an implementer agent, loads ponytail at the level the router picked:

| The code is | Level |
|---|---|
| a bug, a tweak, one script, a small feature, a prototype | `full` |
| a new mechanic, game feel, an agreed design | `lite` |
| a cleanup of over-engineered code | `ultra` |

Design, review and docs run without ponytail. A level you set yourself (`/ponytail lite`) wins. Without ponytail nothing changes.

### The project map

`unity-project-map` reads the code and writes one short file with the project's version, packages, assemblies and the patterns new code must follow (event bus, spawning, audio, tweens, services, naming), each with a real `path:line`. Its script checks that every class, member and path named in the map exists in the code, so the map cannot quietly drift. It also checks a `CLAUDE.md` or a project's own skills: "check our project skills against the code".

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

`prototype-fast` · `game-jam` · `game-docs` (design and technical docs) · `unity-project-map` · `steam-publish` · `itch-publish`

## Not covered

Netcode, DOTS/ECS, XR, Timeline, Steamworks calls in game code, analytics and ads. The router says so instead of guessing.

## Safety

The plugin has no hooks, MCP servers or background processes. Its agents run inside your session, with your session's permissions. Its bundled scripts are Python and work on local files. The two artwork scripts in `create-game-assets` need Pillow; the rest use only the standard library. As with any third-party plugin, read what you install.

## Maintain

How to add or change a skill and run the checks: [docs/MAINTAINING.md](docs/MAINTAINING.md). Release history: [CHANGELOG.md](CHANGELOG.md).

## Origin and licence

This is a modified derivative of [gamedev-skills/awesome-gamedev-agent-skills](https://github.com/gamedev-skills/awesome-gamedev-agent-skills), Apache License 2.0. Other engines were removed, texts and examples were reworked for Unity, and new skills and checks were added. The licence is the same: see [LICENSE](LICENSE) and [NOTICE](NOTICE), and keep both files when you redistribute the pack.

Unity is a trademark of Unity Technologies. This project is not affiliated with or endorsed by Unity Technologies.
