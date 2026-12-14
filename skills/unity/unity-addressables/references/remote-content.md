# Remote content, updates and migration (depth)

Contents:
1. Local or remote
2. Set up remote content
3. Test hosting on your machine
4. Check for new content at startup
5. Ship a content update
6. Move from `Resources` or direct references
7. Size and duplicate checks

## 1. Local or remote

Keep content local until a limit forces it out: store size limits, long patches, or events between
releases. Remote content adds a server, a failure mode on every load, and a compatibility promise to old
players. On Steam and consoles the platform already patches files: ship everything local there and make
a new content build for every release.

On Android, Play Asset Delivery can carry groups without your own server, through the *Addressables for
Android* package.

## 2. Set up remote content

1. *Window → Asset Management → Addressables → Profiles*: create one profile per environment
   (Development, Staging, Production) and set `Remote.LoadPath`, for example
   `https://cdn.example.com/mygame/[BuildTarget]/v1`. Use HTTPS; plain HTTP is blocked by default.
2. *Addressables Settings*: turn on **Build Remote Catalog** with the *Remote* paths. Set **Player Version
   Override** to a value you control (`1.4`), so every build of that player line reads the same catalog
   file name.
3. On each remote group set *Build & Load Paths* to Remote. Turn **Prevent Updates** on for large groups
   that rarely change and off for small ones that change often.
4. Build, then upload the whole `ServerData/<BuildTarget>` folder. Upload bundles first and the catalog and
   hash last, so nobody reads a catalog that points to missing files.
5. Server cache rules: bundle names contain a hash, so cache them for a year. The `.hash` and catalog files
   keep their names, so cache them for a minute at most.

Never put secrets in a load path or a bundle. Players can open both.

## 3. Test hosting on your machine

The *Addressables Hosting* window serves the build from the Editor, with a speed limit for slow network
tests. Or serve the folder yourself with a Development profile that points to `http://localhost:8080`
(allow HTTP for development builds only, in Player Settings):

```powershell
python -m http.server 8080 --bind 127.0.0.1 --directory ServerData
```

## 4. Check for new content at startup

Addressables checks the remote catalog once during initialization. For a check that you control, turn on
**Only update catalogs manually** and run this before anything remote is loaded:

```csharp
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.AddressableAssets;
using UnityEngine.ResourceManagement.AsyncOperations;

public static class ContentUpdate
{
    // Returns true when a new catalog was applied. Offline or on failure the game keeps the old one.
    public static async Awaitable<bool> Apply()
    {
        AsyncOperationHandle<List<string>> check = Addressables.CheckForCatalogUpdates(false);
        while (!check.IsDone) await Awaitable.NextFrameAsync();
        bool found = check.Status == AsyncOperationStatus.Succeeded && check.Result.Count > 0;
        List<string> catalogs = found ? new List<string>(check.Result) : null;
        Addressables.Release(check);
        if (!found) return false;

        // First argument: also delete cached bundles that no catalog uses any more.
        var update = Addressables.UpdateCatalogs(true, catalogs, false);
        while (!update.IsDone) await Awaitable.NextFrameAsync();
        bool ok = update.Status == AsyncOperationStatus.Succeeded;
        Addressables.Release(update);
        return ok;
    }
}
```

Updating the catalog while old bundles are loaded causes conflicts. Do it on the title screen, or enable
**Unique Bundle IDs** and accept larger updates.

## 5. Ship a content update

1. With each store release, archive `Assets/AddressableAssetsData/<Platform>/addressables_content_state.bin`
   together with the player build, per platform. Without it, players download everything again.
2. Branch from the release commit. Use the same Unity version and the same packages.
3. *Groups window → Tools → Check for Content Update Restrictions*. It moves changed assets out of
   *Prevent Updates* groups into a new remote group.
4. *Build → Update a Previous Build* with the archived file, or from code:

```csharp
using UnityEditor.AddressableAssets;
using UnityEditor.AddressableAssets.Build;

public static class ContentUpdateBuild
{
    public static void Build(string archivedStateFile)
    {
        AddressablesPlayerBuildResult result =
            ContentUpdateScript.BuildContentUpdate(AddressableAssetSettingsDefaultObject.Settings, archivedStateFile);
        if (result == null || !string.IsNullOrEmpty(result.Error))
            throw new System.Exception(result?.Error ?? "Content update failed, see the Console");
    }
}
```

5. Upload to staging, start the **released** player against it, then upload to production.

Content updates carry assets, not code. A changed serialized field, class name, namespace or assembly
definition makes old players load broken data: that needs a new player version with its own *Player Version
Override*. Keep the old catalog online while old players exist.

## 6. Move from `Resources` or direct references

1. Measure first: memory after loading the first scene, and the build report.
2. Mark an asset under `Resources` as Addressable; Unity moves it to `Resources_moved`. Give it a short
   address that does not contain the folder.
3. Replace `Resources.Load` with a scope load. The call becomes asynchronous, so move it to a loading step
   instead of making gameplay code wait.
4. `Resources.LoadAll` becomes a label and `Addressables.LoadAssetsAsync`.
5. Search for direct references that remain: each one keeps a copy in the player.
6. Migrate one feature at a time and compare the measurements.

`Resources.UnloadUnusedAssets` still matters for assets that code created or that came from scenes. It does
not unload bundles.

## 7. Size and duplicate checks

- Turn on *Preferences → Addressables → Debug Build Layout*. The *Addressables Report* window then shows
  each bundle's size, its content, why an asset was included and what is duplicated.
- Targets: local start-up bundles as few as possible; on-demand bundles of roughly 1-20 MB. Thousands of
  tiny bundles make the catalog and the memory overhead grow.
- A bundle that contains everything usually has one hub asset: a database ScriptableObject with direct
  references to all prefabs. Change its fields to `AssetReference`.
