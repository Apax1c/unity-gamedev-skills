---
name: unity-vfx
description: >
  Unity particle effects with the Particle System (Shuriken) and VFX Graph: bursts, explosions, trails,
  impacts, pooling, sorting, overdraw and control from C#. Use for muzzle flashes, hit effects, smoke,
  magic, "particles are invisible or pink", or choosing between Shuriken and VFX Graph. Not for writing
  shaders (`shader-programming`) or screen shake and hit-stop (`game-feel`).
---

# Unity VFX

Build effects that read clearly, start on the right frame and stay inside the fill-rate budget. The agent
can create and tune Particle Systems fully from code. VFX Graph assets have no public API for adding
nodes: prepare the C# side and the node list, and ask the user to wire the graph.

## When to use

- A new effect, one that looks wrong (pink, invisible, behind sprites, moving with its owner), hitches on
  the first shot, or a phone that drops frames when smoke fills the screen.
- The project has `ParticleSystem` components, `*.vfx` assets or `com.unity.visualeffectgraph`.

**Not this skill:** particle and surface shaders (`shader-programming`); shake, flash and freeze frames
(`game-feel`); finding the bottleneck first (`performance-optimization`); particles inside uGUI need a
`CanvasRenderer`-based package or a Screen Space - Camera canvas (Gotchas).

## Which system

| | Particle System | VFX Graph |
|---|---|---|
| Simulated on | CPU | GPU (compute shaders) |
| Count that stays cheap | hundreds, a few thousand | tens of thousands and up |
| Render pipeline | Built-in, URP, HDRP | URP and HDRP only; URP needs linear colour space |
| Platforms | all | needs compute shaders and SSBOs; no OpenGL ES; not out of preview on mobile |
| Collides with | physics colliders, per particle messages | depth buffer, SDFs and shapes; no physics callbacks |
| Read particles in C# | yes | no, only output events and an approximate count |
| Built by an agent | yes, all modules are scriptable | no, the graph is edited by hand |

Choose the Particle System for gameplay effects, mobile and Web. Choose VFX Graph for dense ambient or
hero effects on PC and console.

## Core workflow

1. **Read the project first:** render pipeline, colour space, target platforms, and an existing effect
   to copy its scale, materials and sorting layers.
2. **State the message.** One sentence: what happened, how strong, from which direction. The brightest
   frame belongs to the first 50 ms; everything after is decay.
3. **Layer it:** flash, core, debris, smoke, light. Each layer is one Particle System under one root.
   Numbers per layer are in `references/effect-recipes.md`.
4. **Create it from an Editor script** (Pattern 1), so it can be rebuilt and reviewed, then let the user
   tune the prefab.
5. **Play it through a pool** (Pattern 2), or through one shared system for small frequent impacts
   (Pattern 3).
6. **Verify** with the checks below, on the target device when the effect covers much of the screen.

## Pattern 1: build an effect from an Editor script

```csharp
using UnityEditor;
using UnityEngine;

public static class EffectBuilder
{
    [MenuItem("Tools/VFX/Create Spark Burst")]
    public static void CreateSparkBurst() => Build("Assets/VFX_SparkBurst.prefab");

    public static GameObject Build(string path)
    {
        var root = new GameObject("VFX_SparkBurst");
        var ps = root.AddComponent<ParticleSystem>();
        ps.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);      // duration is locked while playing

        ParticleSystem.MainModule main = ps.main;          // modules are structs that write through: no copy back
        main.duration = 0.5f;
        main.loop = false;
        main.startLifetime = new ParticleSystem.MinMaxCurve(0.15f, 0.4f);
        main.startSpeed = new ParticleSystem.MinMaxCurve(4f, 9f);
        main.startSize = new ParticleSystem.MinMaxCurve(0.03f, 0.08f);
        main.startColor = new Color(1f, 0.8f, 0.35f);
        main.gravityModifier = 1.5f;
        main.simulationSpace = ParticleSystemSimulationSpace.World;         // sparks stay behind a moving owner
        main.maxParticles = 64;
        main.stopAction = ParticleSystemStopAction.Callback;                // returns itself to the pool

        ParticleSystem.EmissionModule emission = ps.emission;
        emission.rateOverTime = 0f;
        emission.SetBursts(new[] { new ParticleSystem.Burst(0f, 16, 24) });

        ParticleSystem.ShapeModule shape = ps.shape;
        shape.shapeType = ParticleSystemShapeType.Cone;                     // emits along the root's +Z
        shape.angle = 35f;
        shape.radius = 0.05f;

        ParticleSystem.SizeOverLifetimeModule size = ps.sizeOverLifetime;
        size.enabled = true;                                                // every module except main starts with this flag
        size.size = new ParticleSystem.MinMaxCurve(1f, AnimationCurve.EaseInOut(0f, 1f, 1f, 0f));

        var view = root.GetComponent<ParticleSystemRenderer>();
        view.renderMode = ParticleSystemRenderMode.Stretch;
        view.velocityScale = 0.05f;
        view.lengthScale = 1f;
        view.sharedMaterial = ParticleMaterial(System.IO.Path.ChangeExtension(path, ".mat"));

        GameObject prefab = PrefabUtility.SaveAsPrefabAsset(root, path);
        Object.DestroyImmediate(root);
        return prefab;
    }

    private static Material ParticleMaterial(string path)
    {
        Shader shader = Shader.Find("Universal Render Pipeline/Particles/Unlit");
        if (shader == null) shader = Shader.Find("Particles/Standard Unlit");        // Built-in pipeline
        var material = new Material(shader);
        // Additive. Set these in code as a whole: the Inspector normally does it when you pick a blend mode.
        material.SetFloat("_Surface", 1f);
        material.SetFloat("_Blend", 2f);
        material.SetFloat("_SrcBlend", (float)UnityEngine.Rendering.BlendMode.SrcAlpha);
        material.SetFloat("_DstBlend", (float)UnityEngine.Rendering.BlendMode.One);
        material.SetFloat("_ZWrite", 0f);
        material.EnableKeyword("_SURFACE_TYPE_TRANSPARENT");
        material.renderQueue = (int)UnityEngine.Rendering.RenderQueue.Transparent;
        AssetDatabase.CreateAsset(material, path);
        return material;
    }
}
```

## Pattern 2: pooled one-shot effects

```csharp
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Pool;

public class VfxPool : MonoBehaviour
{
    private readonly Dictionary<ParticleSystem, ObjectPool<ParticleSystem>> _pools = new();

    public ParticleSystem Play(ParticleSystem prefab, Vector3 position, Vector3 direction)
    {
        if (!_pools.TryGetValue(prefab, out ObjectPool<ParticleSystem> pool))
        {
            pool = new ObjectPool<ParticleSystem>(
                createFunc: () => Create(prefab),
                actionOnGet: p => p.gameObject.SetActive(true),
                actionOnRelease: p => p.gameObject.SetActive(false),
                actionOnDestroy: p => { if (p) Destroy(p.gameObject); },
                maxSize: 64);
            _pools.Add(prefab, pool);
        }
        ParticleSystem ps = pool.Get();
        ps.transform.SetPositionAndRotation(position, direction == Vector3.zero ? Quaternion.identity : Quaternion.LookRotation(direction));
        ps.Play(withChildren: true);
        return ps;
    }

    private ParticleSystem Create(ParticleSystem prefab)
    {
        ParticleSystem ps = Instantiate(prefab, transform);
        ParticleSystem.MainModule main = ps.main;
        main.playOnAwake = false;                          // Play comes after the transform is set
        main.stopAction = ParticleSystemStopAction.Callback;
        ps.gameObject.AddComponent<ReturnToPool>().Init(() => _pools[prefab].Release(ps));
        return ps;
    }
}

public class ReturnToPool : MonoBehaviour
{
    private System.Action _release;
    public void Init(System.Action release) => _release = release;

    // Sent when the system and all its children have finished, if stopAction is Callback.
    private void OnParticleSystemStopped() => _release?.Invoke();
}
```

The callback waits for child systems too, so put one `Callback` on the root only. A looping system never
stops by itself. Warm the pool during loading: the first use of an effect also compiles its shader variant and
uploads its texture.

## Pattern 3: one shared system for many small impacts

Hundreds of objects for tiny dust puffs cost more than the particles. Keep one world-space system per
surface type and emit into it:

```csharp
using UnityEngine;

public class ImpactEmitter : MonoBehaviour
{
    [SerializeField] private ParticleSystem system;        // World simulation, emission rate 0, not looping needed

    public void Emit(Vector3 point, Vector3 normal, int count)
    {
        ParticleSystem.ShapeModule shape = system.shape;
        shape.position = system.transform.InverseTransformPoint(point);
        shape.rotation = (Quaternion.Inverse(system.transform.rotation) * Quaternion.LookRotation(normal)).eulerAngles;
        system.Emit(count);                                // uses the shape and random ranges
        if (!system.isPlaying) system.Play();
    }

    // For exact control per particle: fields that you set override the module values.
    public void EmitAt(Vector3 position, Vector3 velocity, Color32 colour) =>
        system.Emit(new ParticleSystem.EmitParams { position = position, velocity = velocity, startColor = colour }, 1);
}
```

## Pattern 4: drive a VFX Graph

The graph exposes properties on its Blackboard and has an Event context named `OnHit`.

```csharp
using UnityEngine;
using UnityEngine.VFX;

public class HitVfx : MonoBehaviour
{
    private static readonly int OnHit = Shader.PropertyToID("OnHit");
    private static readonly int Intensity = Shader.PropertyToID("Intensity");            // exposed property
    private static readonly int Position = Shader.PropertyToID("position");              // built-in attributes
    private static readonly int Direction = Shader.PropertyToID("direction");
    [SerializeField] private VisualEffect effect;
    private VFXEventAttribute _payload;

    private void Awake()
    {
        _payload = effect.CreateVFXEventAttribute();       // once; creating it per hit allocates
        if (!effect.HasFloat(Intensity)) Debug.LogError($"{effect.visualEffectAsset} has no exposed float 'Intensity'", this);
    }

    private void OnDestroy() => _payload?.Dispose();

    public void Play(Vector3 point, Vector3 normal, float intensity)
    {
        effect.SetFloat(Intensity, intensity);             // shared by the whole instance
        _payload.SetVector3(Position, point);              // carried by this event's particles
        _payload.SetVector3(Direction, normal);
        effect.SendEvent(OnHit, _payload);
    }
}
```

In the graph, *Initialize* must read the payload: an **Inherit Source Position** block, or *Get Attribute*
with Location = Source. Without it the payload is ignored silently. A Single Burst spawner handles one
event per frame; for several hits in one frame connect the event directly to *Initialize* (and set
`spawnCount` in the payload).

## Verify

1. Trigger the effect ten times quickly: the pool count stays flat in the Hierarchy and the Profiler shows
   no `Instantiate` and 0 B GC per play.
2. Watch it at `Time.timeScale = 0.1`: the flash is on the frame of the hit, nothing pops in late.
3. Scene view **Overdraw** mode (Built-in) or the Rendering Debugger (URP): large soft layers do not stack
   over most of the screen. Then measure GPU time on the target device with the effect on and off.
4. Move and rotate the owner while it plays: trails stay in the world, an engine flame follows.

## Gotchas

- **Pink particles** → the material's shader does not belong to the active render pipeline. Assign a URP
  particle shader; the default particle material of the Built-in pipeline does not convert itself.
- **Works in the Editor, pink or missing in the build** → the shader is only found with `Shader.Find` at
  runtime, so it was stripped. Reference the material from a prefab.
- **`duration` change throws an error** → the system is playing. Stop and clear it first (Pattern 1).
- **Looping effect pauses or jumps when it comes back on screen** → culling mode *Automatic* pauses
  looping systems that are out of view. Use *Always Simulate* only where it matters.
- **Scaling the object does not scale the effect** → `main.scalingMode` is Local by default. Use
  Hierarchy.
- **Effect freezes in hit-stop or pause** → it runs on scaled time. Set `main.useUnscaledTime` for menu
  and hit-stop layers.
- **Particles behind sprites or the wrong layer** → sorting layer and order are on the renderer, per
  system. Use a `SortingGroup` on the root, and `sortingFudge` between 3D transparent systems.
- **Hard line where smoke meets the ground** → enable soft particles; URP also needs Depth Texture on in
  the URP asset, which costs bandwidth on mobile.
- **Particles do not show on a Canvas** → a Screen Space - Overlay canvas draws over everything. Use a
  Screen Space - Camera canvas with sorting, or a package that renders particles through
  `CanvasRenderer`.
- **VFX Graph effect vanishes at some camera angles** → its bounds are too small, so it is culled. Set or
  record bounds in *Initialize*; *Automatic* bounds cost a GPU pass.
- **VFX Graph shows nothing on a phone or in WebGL2** → no compute shader support. Check
  `SystemInfo.supportsComputeShaders` and ship a Particle System fallback.
- **VFX Graph uses far too much memory** → *Capacity* allocates for the maximum. Fit it to the alive count
  in the graph's debug panel.

## References

- `references/effect-recipes.md`: read when building a concrete effect (explosion, impact, muzzle flash,
  fire, smoke, pickup, trail, rain), setting a mobile budget, or writing the tests.

## Related skills

- `game-feel`: when to play it, plus shake, flash and hit-stop. `audio-design`: the sound on the same frame.
- `shader-programming`: dissolve, distortion and custom particle shaders with vertex streams.
- `performance-optimization`: frame captures and pooling. `create-game-assets`: flipbooks and textures.

## Version notes

- VFX Graph ships with the Editor: 14.x on Unity 2022, 17.x on Unity 6. The Particle System API is the same.
- Platform and pipeline limits are from the
  [VFX Graph requirements page](https://docs.unity3d.com/Packages/com.unity.visualeffectgraph@17.3/manual/System-Requirements.html).
