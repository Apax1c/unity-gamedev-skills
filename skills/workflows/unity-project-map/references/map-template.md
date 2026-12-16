# Project map template

Contents: Rules for the map · Template · Example lines

## Rules for the map

- One line per rule: what to do, and one real example as `path:line`.
- Backticks mean "this exists in the code", and the checker verifies them. Plain words for anything that
  does not exist ("not DOTween", "no DI container").
- Only what is specific to this project. Generic Unity advice lives in the skills.
- Mark what you could not confirm with `[CHECK]` and say why.
- Leave out a section the project does not have. Do not write "none" in ten sections.

## Template

```markdown
# Project map

Mapped at commit <hash> on <YYYY-MM-DD>. Check: `python3 <skill>/scripts/check_project_map.py .claude/unity-project-map.md`

## Snapshot
- Unity <version>, <URP | HDRP | Built-in>, <Input System | old Input | both>, <2D | 3D>, platforms: <list>
- Key packages and libraries: <name version, ...> (manifest and Assets/Plugins)
- Entry point: <first scene>, bootstrap: `<Type>` in `<path:line>`

## Code layout
- Assemblies: `<Name>` (<what is inside>) → references `<Other>`. New gameplay code goes in `<Name>`.
- Folders: <where scripts, configs, prefabs, scenes and tests live>
- Namespaces: <rule>, e.g. `<Root.Feature>`

## How systems talk
- <event bus / C# events / ScriptableObject channels / UnityEvent>: `<Api>` (`<path:line>`).
  Subscribe in <OnEnable>, unsubscribe in <OnDisable>.

## Services and lifetime
- <DI container | singletons | service locator>: `<Api>` (`<path:line>`). New services: <how to register>.
- Scene flow and loading: `<Api>` (`<path:line>`).

## Spawning and pools
- Spawn through `<Api>` (`<path:line>`), never `Instantiate` directly for <what>.

## Data and config
- Configs: <ScriptableObject | JSON | sheets> in <folder>, read via `<Api>` (`<path:line>`).
- Save: `<Api>` (`<path:line>`), format <...>.

## Gameplay patterns
- Base classes to derive from: `<Type>` for <what> (`<path:line>`).
- AI / state machines: <how> (`<path:line>`).
- Damage, health, interaction: <how> (`<path:line>`).

## Presentation
- Audio: `<Api>` with `<IdType>` (`<path:line>`).
- Tweens and animation: <library>, e.g. `<Api>` (`<path:line>`).
- UI: <uGUI | UI Toolkit>, screens via `<Api>` (`<path:line>`).
- VFX: <how> (`<path:line>`).

## Networking
- <library>: authority rule, how state syncs, RPC naming (`<path:line>`).

## Conventions
- Fields: <`[SerializeField] private` with `_camelCase` | ...> (`<path:line>`).
- Inspector: <Odin | attributes> (`<path:line>`).
- Async: <coroutines | UniTask | Task | Awaitable> (`<path:line>`).
- Logging, null checks, comments: <rule>.

## Tests
- <framework>, in `<folder>`, assembly `<Name>`. Run: <command>.

## Do not
- <project-specific traps, each with the reason>
```

## Example lines

Good: specific, checked, short.

```markdown
- Events: `EventBus.Push(new DoorOpened(id))`, listeners implement `IEventListener<T>` (`Assets/Scripts/Core/EventBus.cs:12`).
- Tweens: PrimeTween, `Tween.Scale(...)` (`Assets/Scripts/UI/PopupView.cs:48`). One legacy DOTween script; do not copy it.
```

Bad: generic, unchecked or copied.

```markdown
- Use events to decouple systems.            (generic; which events?)
- Play sounds with AudioService.PlaySfx.     (no backticks, so not checked, and the name is wrong)
- [40 lines of the EventBus class pasted]    (drifts; link to the file)
```
