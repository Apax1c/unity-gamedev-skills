---
name: unity-addressables
description: >
  Unity Addressables: grouping assets into bundles, loading and releasing by address or AssetReference,
  scenes, remote content with download size and progress, content updates and CI builds. Use for replacing
  Resources, memory that never goes down, "InvalidKeyException", duplicate assets in bundles or DLC-style
  downloads. Not for player build commands (`unity-build-pipeline`) or size reports (`unity-build-size`).
---

# Unity Addressables

Load assets by address when needed and unload them when not, from local or remote bundles. Two things
decide success: **who releases each handle**, and **how assets are grouped**. Write code against the
Addressables 2.x API; check the installed version in `Packages/manifest.json` first.

## When to use

- `Resources` folders or scene references pull everything into memory, the download is too big, content
  must change without a new store build, or one language or level should load at a time.
- The project has `Assets/AddressableAssetsData/` or `com.unity.addressables`.

**Not this skill:** small projects whose whole content fits in memory, where direct references are simpler
and safer; player build commands and CI runners (`unity-build-pipeline`); reading a size report
(`unity-build-size`); texture and audio compression (`performance-optimization`, `audio-design`).

## Core workflow

1. **Decide whether it is needed.** Name the memory, download or update problem in one sentence. If there
   is none, keep direct references.
2. **Plan groups by lifetime**, not by asset type: what is loaded and released together goes together
   (table below).
3. **Give every load an owner** that releases it: a scope per screen, level or feature (Pattern 1).
4. **Replace direct references that cross groups.** A scene or prefab that still references an asset
   directly pulls a second copy into its own bundle or scene.
5. **Test with the real bundles.** Set *Play Mode Script* to **Use Existing Build** after a content build.
   **Use Asset Database**, the default, hides missing builds, duplicates and load time.
6. **Build content as part of the player build** (Pattern 4) and archive the content state file.
7. **Verify** with the checks below.

## Grouping

| Content | Pack mode | Path |
|---|---|---|
| Needed in every session (UI, player) | Pack Together, one small group | Local |
| A level and the assets only it uses | one group per level, Pack Together | Local or Remote |
| Many items loaded one by one (card art, skins) | Pack Separately | Local or Remote |
| A set loaded by label (language, season) | Pack Together By Label | Remote if optional |
| Shared by several groups (common materials, fonts, shaders) | its own group, referenced by the others | Local |

- A bundle unloads only when **every** asset loaded from it is released. One icon in use keeps a 40 MB
  bundle's loaded content alive.
- An asset that is not Addressable but is used by two bundles is **copied into both**. Make it Addressable
  in a shared group.
- Dependencies count per bundle: if any asset in bundle A references bundle B, loading anything from A
  also loads B.
- Compression: LZ4 for local groups, LZMA for remote ones (Unity recompresses downloads to LZ4 in the
  cache).

## Pattern 1: a scope that owns its handles

```csharp
using System;
using System.Collections.Generic;
using System.Threading;
using System.Threading.Tasks;
using UnityEngine.AddressableAssets;
using UnityEngine.ResourceManagement.AsyncOperations;

public sealed class AssetScope : IDisposable               // one per level, screen or feature
{
    private readonly List<AsyncOperationHandle> _handles = new();
    private bool _disposed;

    public async Task<T> Load<T>(object key, CancellationToken ct = default) where T : class
    {
        if (_disposed) throw new ObjectDisposedException(nameof(AssetScope));
        AsyncOperationHandle<T> handle = Addressables.LoadAssetAsync<T>(key);       // same key twice = one load, two counts
        _handles.Add(handle);
        while (!handle.IsDone)
        {
            await Task.Yield();                                       // next frame, on the main thread
            ct.ThrowIfCancellationRequested();
        }
        if (_disposed) throw new OperationCanceledException();        // closed while loading: do not use the result
        if (handle.Status != AsyncOperationStatus.Succeeded)
            throw new InvalidOperationException($"Could not load '{key}'", handle.OperationException);
        return handle.Result;
    }

    public void Dispose()
    {
        if (_disposed) return;
        _disposed = true;
        foreach (AsyncOperationHandle handle in _handles)
        {
            if (!handle.IsValid()) continue;
            if (handle.IsDone) Addressables.Release(handle);
            else handle.Completed += Addressables.Release;            // let it finish, then release
        }
        _handles.Clear();
    }
}
```

```csharp
using UnityEngine;
using UnityEngine.AddressableAssets;

public class EnemyWave : MonoBehaviour
{
    [SerializeField] private AssetReferenceGameObject enemy;        // the Inspector shows only Addressable prefabs
    private readonly AssetScope _assets = new();

    private async void Start()
    {
        try
        {
            GameObject prefab = await _assets.Load<GameObject>(enemy, destroyCancellationToken);
            for (int i = 0; i < 10; i++) Instantiate(prefab, transform);      // load once, instantiate normally
        }
        catch (System.OperationCanceledException) { }                         // left the scene while loading
        catch (System.Exception e) { Debug.LogException(e, this); }
    }

    private void OnDestroy() => _assets.Dispose();                  // after the instances: they are our children
}
```

These examples use `Task` so that they run on every Unity version, and poll `IsDone` because the handle's
`.Task` does not work on the Web platform. If the project has UniTask, or supports only Unity 6 and newer,
use `UniTask` or `Awaitable` (`Awaitable.NextFrameAsync(ct)`) instead: fewer allocations.

Release the prefab only when all its instances are gone, or their textures turn black or pink.
`Addressables.InstantiateAsync` ties one count to each instance, but then every instance must end with
`Addressables.ReleaseInstance`; for anything spawned often, the pattern above is simpler and works with a
pool.

## Pattern 2: scenes

```csharp
using System.Threading.Tasks;
using UnityEngine;
using UnityEngine.AddressableAssets;
using UnityEngine.ResourceManagement.AsyncOperations;
using UnityEngine.ResourceManagement.ResourceProviders;
using UnityEngine.SceneManagement;

public class LevelLoader : MonoBehaviour                    // lives in a bootstrap scene that stays loaded
{
    private AsyncOperationHandle<SceneInstance> _current;

    public async Task Load(string address, System.Action<float> progress)
    {
        if (_current.IsValid())                             // frees the old level before the new one needs memory
        {
            var unload = Addressables.UnloadSceneAsync(_current, false);
            while (!unload.IsDone) await Task.Yield();
            Addressables.Release(unload);
        }
        _current = Addressables.LoadSceneAsync(address, LoadSceneMode.Additive);
        while (!_current.IsDone) { progress?.Invoke(_current.PercentComplete); await Task.Yield(); }
        if (_current.Status != AsyncOperationStatus.Succeeded) throw _current.OperationException;
        SceneManager.SetActiveScene(_current.Result.Scene);
    }
}
```

Addressable scenes must not be in the build scene list too, or they ship twice. Only the bootstrap scene
belongs there.

## Pattern 3: download with consent and progress

```csharp
using System;
using System.Threading.Tasks;
using UnityEngine;
using UnityEngine.AddressableAssets;
using UnityEngine.ResourceManagement.AsyncOperations;

public static class ContentDownload
{
    public static async Task<long> MissingBytes(string label)
    {
        AsyncOperationHandle<long> size = Addressables.GetDownloadSizeAsync(label);
        while (!size.IsDone) await Task.Yield();
        bool ok = size.Status == AsyncOperationStatus.Succeeded;
        long bytes = ok ? size.Result : -1;                 // -1: unknown, probably offline
        Addressables.Release(size);
        return bytes;
    }

    // Finished bundles stay in the cache, so a retry continues with the rest.
    public static async Task<bool> Download(string label, Action<float> progress, int attempts = 3)
    {
        for (int i = 0; i < attempts; i++)
        {
            float resume = Time.realtimeSinceStartup + (i == 0 ? 0 : 1 << i);       // back off: 0, 2, 4 s
            while (Time.realtimeSinceStartup < resume) await Task.Yield();          // Task.Delay stalls on Web
            AsyncOperationHandle handle = Addressables.DownloadDependenciesAsync(label);
            while (!handle.IsDone)
            {
                progress?.Invoke(handle.GetDownloadStatus().Percent);       // bytes; PercentComplete counts operations
                await Task.Yield();
            }
            bool ok = handle.Status == AsyncOperationStatus.Succeeded;
            Addressables.Release(handle);                   // otherwise the bundles stay loaded in memory
            if (ok) return true;
        }
        return false;
    }
}
```

Check free disk space and ask before a large download on mobile data. Everything needed to show the error
and retry screen must be local.

## Pattern 4: build content before the player

```csharp
using UnityEditor;
using UnityEditor.AddressableAssets;
using UnityEditor.AddressableAssets.Build;
using UnityEditor.AddressableAssets.Settings;

public static class ContentBuild
{
    // Call before BuildPipeline.BuildPlayer. Throws, so a CI job stops instead of shipping old bundles.
    [MenuItem("Tools/Build/Addressables")]
    public static void Build()
    {
        AddressableAssetSettings settings = AddressableAssetSettingsDefaultObject.Settings
            ?? throw new BuildFailedInfo("No Addressables settings in this project");
        AddressableAssetSettings.CleanPlayerContent(settings.ActivePlayerDataBuilder);
        AddressableAssetSettings.BuildPlayerContent(out AddressablesPlayerBuildResult result);
        if (!string.IsNullOrEmpty(result.Error)) throw new BuildFailedInfo(result.Error);
        UnityEngine.Debug.Log($"Addressables: {result.LocationCount} locations in {result.Duration:0.0}s");
    }

    // Editor setup from code: put an asset into a group with a stable address.
    public static AddressableAssetEntry MakeAddressable(string assetPath, string group, string address, params string[] labels)
    {
        AddressableAssetSettings settings = AddressableAssetSettingsDefaultObject.GetSettings(create: true);
        AddressableAssetGroup target = settings.FindGroup(group)
            ?? settings.CreateGroup(group, false, false, true, settings.DefaultGroup.Schemas);
        AddressableAssetEntry entry = settings.CreateOrMoveEntry(AssetDatabase.AssetPathToGUID(assetPath), target);
        entry.address = address;                            // "enemies/orc": not the file path, which changes
        foreach (string label in labels) entry.SetLabel(label, true, force: true);
        return entry;
    }

    private sealed class BuildFailedInfo : System.Exception { public BuildFailedInfo(string m) : base(m) { } }
}
```

*Build Addressables on Player Build* in the settings can do the same automatically. Use one of the two:
with both, content is built twice. Bundles are per platform, so switch the build target first.

## Verify

1. **Every load has a release.** Enter and leave the level or screen five times, then open the Addressables
   Profiler module: counts return to the same numbers, and the Memory Profiler total does not climb.
2. **No duplicates.** Run *Window → Asset Management → Addressables → Analyze → Check Duplicate Bundle
   Dependencies*, or read the Build Layout Report. Fix the large ones.
3. **Real build.** Play with *Use Existing Build*, then in a player. Log load times per level.
4. **Offline and interrupted.** Turn the network off before and during a download: the game shows a message
   and recovers.

## Gotchas

- **`InvalidKeyException`** → the address is misspelled, the entry has another type (a `Sprite` inside a
  `Texture2D` needs `LoadAssetAsync<Sprite>`), or content was not rebuilt after adding it.
- **Works in the Editor, fails in the player** → content was not built for this platform, or *Use Asset
  Database* hid the problem.
- **Memory does not go down after Release** → another asset of the same bundle is still in use, or a static
  field, event or material copy holds it. Look at the bundle's count in the profiler.
- **"Attempting to use an invalid operation handle"** → released twice, or used after a release. Keep
  handles in one owner.
- **`AssetReference` fails on the second load** → `AssetReference.LoadAssetAsync` allows one load per
  reference object. Pass the reference as a key to `Addressables.LoadAssetAsync`, as in Pattern 1.
- **The game hangs on Web** → `WaitForCompletion` is not supported there. Elsewhere it blocks the main
  thread and finishes **all** active loads, and can deadlock with scene loading.
- **Textures duplicated between a scene and a bundle** → a scene in the build list, a `Resources` folder or
  the player references the asset directly. Those copies are separate from the bundle's.
- **A singleton asset exists twice** → a ScriptableObject reached directly from a built-in scene and also by
  address gives two instances. Event channels then do not connect. Reach it one way only.
- **First use of an effect stutters** → shaders load with each bundle. Put shared shaders and materials in
  one local group and warm them up.
- **A small content update makes players download everything** → it was a new build instead of *Update a
  Previous Build*, or the Unity or package version changed in between. Keep both fixed per release line.

## References

- `references/remote-content.md`: read before hosting content on a server, setting up profiles and the
  remote catalog, shipping a content update, testing hosting locally, or moving from `Resources`.

## Related skills

- `unity-build-pipeline`: command-line and CI player builds. `unity-build-size`: what the bundles contain.
- `unity-scriptableobjects`: databases that hold `AssetReference`s. `save-systems`: save addresses, not assets.
- `performance-optimization`: memory captures and load-time profiling.

## Version notes

- The code compiles with Addressables 1.22 (usual on Unity 2022) and 2.x (Unity 6). Differences: 2.x writes
  binary catalogs by default, 1.x writes JSON; 1.x also has a third Play Mode script, *Simulate Groups*.
- Sources: [Addressables 2.8 manual](https://docs.unity3d.com/Packages/com.unity.addressables@2.8/manual/index.html).
