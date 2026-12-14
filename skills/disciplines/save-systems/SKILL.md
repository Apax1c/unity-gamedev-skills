---
name: save-systems
description: >
  Builds save and load in Unity C#: what to serialize, JSON choice, slots and autosave, atomic
  writes in persistentDataPath, backups and versioned migration. Use for save/load or a continue
  button, progress lost on phones, or saves that corrupt after a crash or break after a patch.
  Not for design-time data assets (`unity-scriptableobjects`) or what a genre stores (`rpg`,
  `survival-crafting`, `visual-novel`).
---

# Save systems

A save file is a snapshot of game state that must survive crashes, restarts and patches. The hard
parts are choosing what to save, writing it so a crash cannot destroy it, and reading old saves
after an update. This skill owns the file: format, writes, versioning, slots and location.

## When to use

- Persisting progress: stats, inventory ids, world flags, positions, seeds.
- Save slots, quicksave, autosave, crash-safe writes, backups.
- Old saves failing after a code or content change, or progress lost when a phone kills the app.

**Not this skill:** static game data (`unity-scriptableobjects`), the shape of binding overrides
(`unity-input-system`), save screens (`game-ui-ux`).

## Core workflow

1. **Find what exists.** Grep for `PlayerPrefs`, `persistentDataPath`, `JsonUtility`,
   `JsonConvert`, `BinaryFormatter`, `ES3`. If players already have saves, every change below
   needs a migration.
2. **Save data, not objects.** Plain `[Serializable]` classes holding ids, numbers, flags and the
   RNG seed. Never a `MonoBehaviour`, a `ScriptableObject` reference, an instance id or a scene
   path.
3. **Give content stable string ids** (`"sword_iron"`), looked up in a database asset on load.
4. **Stamp an integer `version`** in every save from the first release.
5. **Pick the serializer**: `JsonUtility` for flat data with lists; Newtonsoft
   (`com.unity.nuget.newtonsoft-json`) for dictionaries, polymorphism, nulls or migrations that
   rename fields.
6. **Write atomically**: temp file, flush to disk, replace, keep the previous save as `.bak`.
7. **Load defensively**: parse, read version, refuse newer saves, migrate older ones step by step,
   validate, then apply. Fall back to the backup and tell the player.
8. **Autosave at safe boundaries** into its own slot, and on `OnApplicationPause(true)`.
9. **Run the checks** below, then ask the user for the quit-and-relaunch test on a device.

## Patterns

### 1. State as plain data

```csharp
using System;
using System.Collections.Generic;

[Serializable]
public class SaveData
{
    public const int CurrentVersion = 3;
    public int version = CurrentVersion;
    public PlayerState player = new();
    public List<ItemStack> inventory = new();
    public List<string> flags = new();        // JsonUtility cannot write HashSet or Dictionary
    public string difficulty = "normal";
    public int seed;                          // regenerate procedural content from this
}

[Serializable] public class PlayerState { public int hp; public float x, y, z; }
[Serializable] public class ItemStack { public string itemId; public int count; }
```

### 2. Atomic, crash-safe write

```csharp
using System;
using System.IO;
using System.Text;
using UnityEngine;

public class NewerSaveException : Exception
{
    public NewerSaveException(int version) : base($"Save version {version} is newer than this build.") { }
}

public static class SaveFile
{
    public static string PathFor(string slot) =>
        Path.Combine(Application.persistentDataPath, $"save_{slot}.json");

    // Throws IOException when the disk is full or read-only: catch it and tell the player.
    public static void Write(string path, string json)
    {
        string tmp = path + ".tmp";
        byte[] bytes = new UTF8Encoding(false).GetBytes(json);
        using (var fs = new FileStream(tmp, FileMode.Create, FileAccess.Write, FileShare.None))
        {
            fs.Write(bytes, 0, bytes.Length);
            fs.Flush(flushToDisk: true);                   // survives a power cut, not only a crash
        }
        if (File.Exists(path)) File.Replace(tmp, path, path + ".bak");
        else File.Move(tmp, path);
    }

    // Tries the save, then the backup. `parse` must throw on bad data.
    public static bool TryRead<T>(string path, Func<string, T> parse, out T result) where T : class
    {
        foreach (string candidate in new[] { path, path + ".bak" })
        {
            if (!File.Exists(candidate)) continue;
            try
            {
                result = parse(File.ReadAllText(candidate));
                if (result != null) return true;
            }
            catch (NewerSaveException) { throw; }          // never fall back to an older backup here
            catch (Exception e) { Debug.LogWarning($"Unreadable save {candidate}: {e.Message}"); }
        }
        result = null;
        return false;
    }
}
// WRONG: File.WriteAllText(path, json): a crash mid-write leaves a truncated save and no backup.
```

### 3. Versioned load with migration

Migrate the raw `JObject`, before it becomes a typed object. `JsonUtility` drops fields the class
no longer has, so it cannot migrate a rename or a type change.

```csharp
using System;
using System.Collections.Generic;
using System.Linq;
using Newtonsoft.Json.Linq;

public static class SaveMigrations
{
    private static readonly Dictionary<int, Action<JObject>> Steps = new()
    {
        [1] = d =>                                          // 1 -> 2: quests became flags
        {
            var quests = d["completedQuests"] as JArray ?? new JArray();
            d["flags"] = new JArray(quests.Select(q => "quest_" + (string)q));
            d.Remove("completedQuests");
        },
        [2] = d => d["difficulty"] ??= "normal",            // 2 -> 3: old saves get a default
    };

    public static SaveData Load(string json)                // pass this to SaveFile.TryRead
    {
        JObject data = JObject.Parse(json);
        int v = (int?)data["version"] ?? 1;                 // no field = the first shipped schema
        if (v > SaveData.CurrentVersion) throw new NewerSaveException(v);
        for (; v < SaveData.CurrentVersion; v++)
        {
            Steps[v](data);
            data["version"] = v + 1;
        }
        var save = data.ToObject<SaveData>();
        if (save.player == null || save.player.hp < 0) throw new FormatException("Invalid player state.");
        return save;
    }
}
```

Keep every migration forever; deleting one strands every save of that version.

### 4. Autosave that also survives mobile

```csharp
using System;
using UnityEngine;

public class Autosaver : MonoBehaviour
{
    [SerializeField] private float minInterval = 60f;
    private float _last;

    public Func<bool> IsSafe = () => true;      // false in combat, cutscenes, level loading
    public Action Save = () => { };             // writes the dedicated "auto" slot

    private void Start() => _last = Time.unscaledTime;
    private void Update() => TrySave(force: false);
    public void OnCheckpoint() => TrySave(force: true);

    // Android and iOS kill suspended apps without calling OnApplicationQuit.
    private void OnApplicationPause(bool paused) { if (paused) TrySave(force: true); }
    private void OnApplicationQuit() => TrySave(force: true);

    private void TrySave(bool force)
    {
        if (!IsSafe()) return;
        if (!force && Time.unscaledTime - _last < minInterval) return;
        _last = Time.unscaledTime;
        Save();
    }
}
```

For a large save, build the JSON on the main thread and move only the file write to a background
thread (`await Awaitable.BackgroundThreadAsync()`). Read `persistentDataPath` first: it is
main-thread only. In `OnApplicationPause` write synchronously.

### 5. Round-trip and corruption test (EditMode)

```csharp
using System.IO;
using Newtonsoft.Json.Linq;
using NUnit.Framework;

public class SaveFileTests
{
    private string _dir;

    [SetUp]
    public void SetUp()
    {
        _dir = Path.Combine(Path.GetTempPath(), Path.GetRandomFileName());
        Directory.CreateDirectory(_dir);
    }

    [TearDown]
    public void TearDown() => Directory.Delete(_dir, true);

    [Test]
    public void TruncatedSaveFallsBackToBackup()
    {
        string path = Path.Combine(_dir, "save.json");
        SaveFile.Write(path, "{\"hp\":7}");
        SaveFile.Write(path, "{\"hp\":4}");                   // the first write is now .bak
        File.WriteAllText(path, "{\"hp\":");                  // simulate a truncated primary
        Assert.IsTrue(SaveFile.TryRead(path, JObject.Parse, out JObject data));
        Assert.AreEqual(7, (int)data["hp"]);
    }

    [Test]
    public void OldestSaveMigrates()
    {
        SaveData save = SaveMigrations.Load("{\"player\":{\"hp\":5},\"completedQuests\":[\"rats\"]}");
        Assert.AreEqual(SaveData.CurrentVersion, save.version);
        CollectionAssert.AreEqual(new[] { "quest_rats" }, save.flags);
        Assert.AreEqual("normal", save.difficulty);
    }

    [Test]
    public void NewerSaveIsRefused() =>
        Assert.Throws<NewerSaveException>(() => SaveMigrations.Load("{\"version\":99}"));
}
```

## Check it

1. Run the tests above (commands in `unity-csharp-scripting`, its agent-checks reference).
2. Keep one real save per shipped version as a fixture and load each through the migration chain
   in a test after every schema change.
3. Grep the save classes for `GameObject`, `Transform` and `ScriptableObject` fields: there should
   be none.
4. Ask the user to save mid-level, kill the app from the task switcher on a device, relaunch, load
   and report what differs.

## Gotchas

- **`JsonUtility` silently skips** dictionaries, `HashSet`, properties, polymorphic fields and
  top-level arrays. The field is just missing after load.
- **IL2CPP strips constructors** that only Newtonsoft uses: "Unable to find a constructor" on
  device but not in the Editor. Add `[Preserve]` or a `link.xml` entry.
- **Newtonsoft on `Vector3`** hits a self-referencing loop (`normalized`). Store floats or add a
  converter.
- **Newtonsoft appends to lists** that the class already filled in its initializer. Keep list
  initializers empty, or set `ObjectCreationHandling.Replace`.
- **`BinaryFormatter`** can run code from the file and is obsolete. Migrate away from it.
- **`TypeNameHandling.All` / `Auto`** lets a shared save create arbitrary types. Keep it off and
  map a string id to a type yourself.
- **`PlayerPrefs` as the save file**: registry on Windows, about 1 MB on Web, no backup and no
  version. Use it for settings only, and call `PlayerPrefs.Save()` on pause.
- **Changing Company or Product Name** moves `persistentDataPath` on desktop: players lose their
  saves. Set both before release.
- **Web**: files live in IndexedDB and are flushed asynchronously; a closed tab can lose the last
  write. Save earlier than at quit.
- **Autosave clobbering a manual save**, or firing mid-combat. Use its own slot and `IsSafe`.
- **`float.ToString()` in hand-built text** writes a comma decimal in some locales (Ukrainian,
  German). Use the JSON library or `CultureInfo.InvariantCulture`.
- **Trusting local saves** for paid currency or leaderboards. The player can edit them; validate
  on a server.

## References

- `references/versioning-and-migration.md`: read when evolving a schema, keeping a save corpus,
  rotating backups, choosing JSON vs binary, writing load-time validation, finding where saves
  live per platform, or setting up Steam Cloud.

## Related skills

- `unity-scriptableobjects`: the item and quest definitions that saved ids point to.
- `procedural-gen`: saving the seed and generator version instead of the world.
- `rpg`, `survival-crafting`, `visual-novel`: what each genre puts in the save.
- `steam-publish`: the Steamworks pages where Steam Cloud is configured.

## Version notes

- Written for Unity 6.3 LTS with the Newtonsoft package 3.2. `Awaitable` needs Unity 2023.1+; on
  2021 and 2022 use `Task.Run` for the file write.
- `File.Replace` needs the temp file on the same volume as the save.
