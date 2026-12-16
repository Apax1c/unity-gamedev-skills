# Reading a Unity project

Contents:
1. Is this the Unity project root
2. Version and Editor
3. Render pipeline and colour space
4. Input handling
5. 2D or 3D, and platforms
6. Packages and libraries that change the advice
7. Conventions to copy
8. Scenes and entry point

## 1. Is this the Unity project root

The root has `Assets/`, `Packages/manifest.json` and `ProjectSettings/ProjectVersion.txt`. In a monorepo
it may be a subfolder: search for `ProjectVersion.txt`. A folder with only `package.json` and `Runtime/`
is a package, not a project.

Never read or edit `Library/`, `Temp/`, `Logs/` or `obj/`. Package sources are in
`Library/PackageCache/` and are useful to check an API, but changes there are lost.

## 2. Version and Editor

`m_EditorVersion: 6000.<minor>` is Unity 6.<minor>; `2022.3` is Unity 2022 LTS. Do not upgrade a
project unless asked. Unity Hub keeps each installed Editor in its own
`Hub/Editor/<version>` folder; the location can be changed in the Hub.

`Temp/UnityLockfile` usually means the project is open in an Editor. Batch mode then fails; do not close
the user's Editor.

## 3. Render pipeline and colour space

- The package shows what is installed. The assigned asset decides what is active: `m_CustomRenderPipeline`
  in `GraphicsSettings.asset` and `customRenderPipeline` per level in `QualitySettings.asset`.
  `{fileID: 0}` in all of them means Built-in.
- `m_ActiveColorSpace: 1` is Linear, `0` is Gamma. VFX Graph in URP needs Linear.

## 4. Input handling

`activeInputHandler`: 0 = old Input Manager, 1 = Input System, 2 = both. Look for `*.inputactions` and for
`Input.Get` in scripts to see what the code really uses. Do not mix both in one feature.

## 5. 2D or 3D, and platforms

- 2D: `com.unity.feature.2d` or `com.unity.2d.*` packages, `Rigidbody2D` in scripts, an orthographic main
  camera, a URP asset with a 2D Renderer. Many projects have both.
- Platforms: `applicationIdentifier` entries, `AndroidMinSdkVersion`, folders `Assets/Plugins/Android` and
  `iOS`, Build Profiles in `Assets/Settings/Build Profiles` (Unity 6). Mobile changes the advice on shaders,
  particles, textures and touch targets.

## 6. Packages and libraries that change the advice

| Found | Then |
|---|---|
| `com.unity.entities` | DOTS: MonoBehaviour patterns here do not apply to ECS code |
| `com.unity.netcode.gameobjects`, Mirror, Fusion, FishNet | state changes need authority; single-player patterns must run on the server |
| `com.cysharp.unitask` | use `UniTask` instead of `Awaitable` |
| DOTween, PrimeTween, LitMotion | use it for tweens; do not write coroutines for them |
| VContainer, Zenject, Reflex | register services there; do not add singletons |
| Odin Inspector | serialization may differ (`SerializedMonoBehaviour`) |
| `com.unity.addressables` | load through it; `unity-addressables` |
| `com.unity.localization` | player text goes through string tables |
| FMOD or Wwise | audio events there, not `AudioSource` |
| Cinemachine 2 or 3 | different API: `CinemachineVirtualCamera` or `CinemachineCamera` |

Asset Store libraries sit in `Assets/` or `Assets/Plugins/` and are not in the manifest.

## 7. Conventions to copy

Read two or three existing scripts of the same kind before writing one: folder and namespace, `*.asmdef`
boundaries, field prefix (`_x`, `m_X`), event style (C# events, UnityEvent, ScriptableObject channels),
async style, comments. Also `.editorconfig`, `CLAUDE.md`, `AGENTS.md` and the README. Commit `.meta` files
with every new asset.

## 8. Scenes and entry point

`EditorBuildSettings.asset` lists the scenes in build order; the first is the entry point. Look for a
bootstrap scene or `[RuntimeInitializeOnLoadMethod]` to learn how the game starts. A scene file can be
searched as text for a script's GUID (from its `.meta`) to find where a component is used.
