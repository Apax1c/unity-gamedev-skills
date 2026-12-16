# ARCHITECTURE template

Copy into `ARCHITECTURE.md` next to the GDD once the code has structure that more than one feature depends on (a save format, an event bus, a scene flow), or when the user asks. Until then, the Unity version is one line in the GDD summary. If the GDD has another file name, change the `[GDD](GDD.md)` link to match; with no GDD (mode G writes `docs/tech/ARCHITECTURE.md`), drop the link. A feature's own modules, data and events go in its `implementation.md`, which links back here for the shared parts. A shared system too big for its row or bullet gets a note in `systems/<slug>.md` (from the system note template) and keeps one line and a link here.

**Describe the code as it is**: read the repo and use real paths and names. Leave out a section with nothing in it yet. Text in *italics* is guidance; don't copy it.

~~~markdown
# <Title> — Architecture

**Updated:** <YYYY-MM-DD> · [GDD](GDD.md)

## 1. Stack
| | |
|---|---|
| Unity | <exact version from ProjectVersion.txt> |
| Render pipeline | <URP / HDRP / Built-in> |
| Scripting backend | <IL2CPP / Mono, per platform> |
| Target platforms | <devices, OS versions> |
| Key packages and plugins | <Input System, Addressables, DOTween, ...> |
| Hosting / distribution | |

## 2. Structure
*Scenes/states and how control moves between them; the main loop (fixed vs variable step); who owns the game state.*
```
<diagram: e.g. Boot → Title → Play ⇄ Pause → Results, or a module dependency sketch>
```

## 3. Module map
| Module / folder | Responsibility | Used by features |
|---|---|---|
| `Assets/Scripts/Run/RunSim.cs` (asmdef `Game.Run`) | one run as pure logic, no rendering | [combo](features/combo/implementation.md), … |

## 4. Cross-cutting conventions
- **Events / messaging:** *(bus or direct calls; the list of shared event names and payloads; who may emit)*
- **Config and tuning:** *(which ScriptableObjects hold tunables; naming; how design.md numbers map to fields)*
- **Data / content:** *(ScriptableObjects, JSON or CSV import; where content lives; Addressables groups)*
- **Persistence:** *(save format, storage, current save version, migration rule)*
- **Randomness:** *(seeded RNG? where seeds come from; determinism requirements)*
- **Rendering / UI layering:** *(uGUI or UI Toolkit, reference resolution, sorting layers, safe areas)*
- **Input:** *(Input Actions asset, action maps, devices, rebinding)*
- **Assets:** *(folder rules, naming, import presets, budgets)*

## 5. File layout
```
<tree with a short note per folder>
```

## 6. Performance budget
*Target and floor FPS on named devices; SetPass calls, memory and download-size limits; the "no per-frame allocation" kind of rules.*

## 7. Testing and tooling
*Test runner and how to run it; test folder layout; bots / simulations; debug keys and flags; the manual device check routine. Each feature's testing.md points at specific files.*

## 8. Build and release
*Build method and command line; scripting defines; versioning and build numbers; CI; store and upload steps.*

## 9. Open questions and tech risks
~~~
