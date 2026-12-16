# System note template

Copy into `systems/<slug>.md` next to `ARCHITECTURE.md` when one shared system (save, event bus, spawning, scene flow, a service) is too big for its section there, or when other code plugs into it. `ARCHITECTURE.md` keeps a one-line summary and a link to the note; the detail lives only here. A feature's own code stays in its `implementation.md`.

**Describe the code as it is**: read the repo and use real type, event and file names. Aim for under a screen; leave out a section with nothing in it. Write file paths in backticks, from the project root, so the checker can find the ones that moved (`missing-code-path`). Text in *italics* is guidance; don't copy it.

~~~markdown
# Save system

**Updated:** <YYYY-MM-DD> · [Architecture](../ARCHITECTURE.md)

## Purpose
*One or two sentences: what it does for the rest of the game, and what it deliberately doesn't do.*

## Extension points
*How other code plugs in: an interface to implement, a ScriptableObject to create, a registration call. One line each.*
- Implement `ISaveable` and call `SaveSystem.Register(this)` in `OnEnable` to be saved and loaded.

## Events
| Event | Raised by | Consumed by | Payload |
|---|---|---|---|
| `SaveSystem.Loaded` | `SaveSystem.Load` | `HudView`, `RunManager` | `SaveData` |

## Config
*The assets and fields that tune it, and the current data version.*
- `SaveSettings` asset: slot count 3, autosave every 60 s. Save version 2; older files migrate in `SaveMigrations.Upgrade`.

## Key files
- `Assets/Scripts/Save/SaveSystem.cs`: entry point, slots and file I/O.
- `Assets/Scripts/Save/SaveData.cs`: the serialized shape; bump the version when it changes.

## Known limits
*What breaks, doesn't scale or isn't handled yet, and why that is fine for now.*
- No cloud sync; one machine only.
~~~
