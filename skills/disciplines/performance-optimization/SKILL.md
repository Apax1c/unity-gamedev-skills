---
name: performance-optimization
description: >
  Finds and fixes Unity frame-rate problems by measurement: CPU- vs GPU-bound, then the biggest
  fix (draw calls, pooling, GC spikes, canvas rebuilds, overdraw, physics). Use for low FPS,
  stutter, a first-use hitch, heating phones, memory growth, or requests to optimize or profile.
  Not for build size (`unity-build-size`) or physics jitter (`physics-tuning`).
---

# Performance optimization

The loop: **set a budget, measure, find the one bottleneck, fix it, measure again, report the
numbers.** Guesses usually target the wrong system, so nothing changes until the Profiler or a
frame-time capture says where the time goes.

## When to use

- The frame rate is low or uneven, or a target (60 FPS desktop, 30 or 60 on mobile) is missed.
- Hitches: first-time effects, loading mid-game, periodic GC pauses, big fights.
- A phone gets hot and slows down after some minutes.
- Choosing what to optimize, setting budgets, or adding a performance check to CI.

**Not this skill:** physics stability (`physics-tuning`), download size (`unity-build-size`),
loading and memory of remote content (`unity-addressables`), shader maths (`shader-programming`).

## Core workflow

1. **Turn the complaint into a number.** 60 FPS is 16.67 ms, 30 is 33.3 ms, 120 is 8.33 ms. Find a
   repeatable worst-case scene and save it (a test scene, a fixed seed).
2. **Uncap before measuring on desktop**: `QualitySettings.vSyncCount = 0` and
   `Application.targetFrameRate = -1`. On phones the display caps you, so read CPU and GPU ms, not
   FPS.
3. **Profile a Development build on the target device** (Build Profiles, Development Build and
   Autoconnect Profiler). The Editor adds its own cost; use it only to find allocations.
4. **Split CPU from GPU.** Compare main-thread, render-thread and GPU time. The side closest to the
   frame time is the bottleneck. `Gfx.WaitForPresentOnGfxThread` high on the main thread means the
   CPU is waiting for the GPU or VSync.
5. **Fix the single biggest cost**, preferring less work (cache, run less often, cull) over
   polishing a hot line.
6. **Re-measure the same scene on the same device**, three runs each, and keep or revert on the
   numbers.
7. **Set budgets** per subsystem and per asset so the fix stays fixed.
8. **Report** the scene, device, build type, before and after (average and p95 frame time), the
   bottleneck and the fix. Say what was measured in the Editor and what still needs the user's
   device.

If an Editor connection (the `unity` CLI with `com.unity.pipeline`, or an MCP server) is available,
read profiler data through it; otherwise ask for a Profiler screenshot of the worst frame in
Hierarchy view, sorted by Time ms and then by GC Alloc.

## What the Profiler marker means

| Marker near the top | Usual cause | First fix |
|---|---|---|
| `BehaviourUpdate`, your methods | per-frame script work | cache, throttle, time-slice |
| `GC.Collect`, high GC Alloc | per-frame garbage | pattern 2 |
| `Physics.Simulate`, `FixedUpdate` several times a frame | too many contacts, or a spiral after a slow frame | layer matrix, simpler colliders, Maximum Allowed Timestep |
| `Canvas.BuildBatch`, `Canvas.SendWillRenderCanvases` | UI rebuilt every frame | split canvases (`game-ui-ux`) |
| `Animators.Update` | many Animators, or on UI | Culling Mode, tweens for UI, remove idle Animators |
| `RenderLoop`, culling, SetPass calls | draw submission | pattern 4 |
| `Instantiate`, `Loading.*`, `Shader.CreateGPUProgram` | spawning or first use in play | pools, preloading, prewarming |
| `Gfx.WaitForPresentOnGfxThread` | GPU-bound or VSync | resolution, overdraw, shadows, post-processing |

## Patterns

### 1. Measure frame time in a build

```csharp
using Unity.Profiling;
using UnityEngine;

// Drop into the worst-case scene. Enable Player Settings > Frame Timing Stats for release builds.
public class FrameReport : MonoBehaviour
{
    [SerializeField] private int warmupFrames = 60, frames = 600;
    [SerializeField] private float budgetMs = 16.67f;

    private readonly FrameTiming[] _timing = new FrameTiming[1];
    private ProfilerRecorder _gc, _drawCalls;
    private float[] _cpu;
    private double _gpuSum;
    private long _gcSum;
    private int _seen, _gpuSamples;

    private void OnEnable()
    {
        _cpu = new float[frames];
        _gc = ProfilerRecorder.StartNew(ProfilerCategory.Memory, "GC Allocated In Frame");
        _drawCalls = ProfilerRecorder.StartNew(ProfilerCategory.Render, "Draw Calls Count");
    }

    private void OnDisable() { _gc.Dispose(); _drawCalls.Dispose(); }

    private void Update()
    {
        FrameTimingManager.CaptureFrameTimings();
        if (_seen++ < warmupFrames) return;                  // skip loading and first-use spikes
        int i = _seen - warmupFrames - 1;
        if (i >= frames) return;

        _cpu[i] = Time.unscaledDeltaTime * 1000f;
        _gcSum += _gc.LastValue;
        if (FrameTimingManager.GetLatestTimings(1, _timing) > 0 && _timing[0].gpuFrameTime > 0)
        {
            _gpuSum += _timing[0].gpuFrameTime;
            _gpuSamples++;
        }
        if (i == frames - 1) Report();
    }

    private void Report()
    {
        System.Array.Sort(_cpu);
        float sum = 0f;
        int over = 0;
        foreach (float ms in _cpu) { sum += ms; if (ms > budgetMs) over++; }
        string gpu = _gpuSamples > 0 ? $"{_gpuSum / _gpuSamples:F2}ms" : "n/a";
        Debug.Log($"FRAME avg={sum / frames:F2}ms p95={_cpu[(int)(frames * 0.95f)]:F2}ms " +
                  $"max={_cpu[frames - 1]:F2}ms over={over}/{frames} gpu={gpu} " +
                  $"gc/frame={_gcSum / frames}B draws={_drawCalls.LastValue}");
    }
}
```

The GC and draw-call counters need a Development build.

### 2. No garbage in steady state

```csharp
using System.Collections.Generic;
using UnityEngine;

public class NearestEnemy : MonoBehaviour
{
    [SerializeField] private LayerMask enemies;
    [SerializeField] private float radius = 10f;
    private readonly Collider[] _hits = new Collider[64];      // reused; a full buffer drops hits
    private readonly List<Renderer> _renderers = new();

    public Collider Find()
    {
        int count = Physics.OverlapSphereNonAlloc(transform.position, radius, _hits, enemies);
        Collider best = null;
        float bestSqr = float.PositiveInfinity;
        for (int i = 0; i < count; i++)                        // no LINQ, no lambdas in hot paths
        {
            float sqr = (_hits[i].transform.position - transform.position).sqrMagnitude;
            if (sqr >= bestSqr) continue;
            bestSqr = sqr;
            best = _hits[i];
        }
        return best;
    }

    public void SetVisible(bool on)
    {
        GetComponentsInChildren(true, _renderers);             // the List overload reuses memory
        foreach (Renderer r in _renderers) r.enabled = on;
    }
}
```

Other common sources: string concatenation for labels (use `TMP_Text.SetText("{0}", n)`), `new
WaitForSeconds` inside loops, `foreach` over an interface type, `GameObject.tag ==` (use
`CompareTag`), animator parameters by string (use `Animator.StringToHash`), and boxing in `Debug.Log`
calls.

### 3. Pool what spawns often

```csharp
using UnityEngine;
using UnityEngine.Pool;

public class BulletPool : MonoBehaviour
{
    [SerializeField] private Rigidbody prefab;
    [SerializeField] private int prewarm = 32, maxSize = 256;
    private ObjectPool<Rigidbody> _pool;

    private void Awake()
    {
        _pool = new ObjectPool<Rigidbody>(
            createFunc: () => Instantiate(prefab, transform),
            actionOnGet: b => b.gameObject.SetActive(true),
            actionOnRelease: ResetBody,
            actionOnDestroy: b => { if (b) Destroy(b.gameObject); },
            collectionCheck: Application.isEditor,               // catches a double release
            defaultCapacity: prewarm, maxSize: maxSize);

        var warm = new Rigidbody[prewarm];                       // ObjectPool does not prewarm itself
        for (int i = 0; i < prewarm; i++) warm[i] = _pool.Get();
        foreach (Rigidbody b in warm) _pool.Release(b);
    }

    public Rigidbody Get() => _pool.Get();
    public void Release(Rigidbody b) => _pool.Release(b);

    private static void ResetBody(Rigidbody b)                   // stale state is the usual pool bug
    {
        b.linearVelocity = Vector3.zero;                         // Unity 2022 and older: velocity
        b.angularVelocity = Vector3.zero;
        if (b.TryGetComponent(out TrailRenderer trail)) trail.Clear();
        b.gameObject.SetActive(false);
    }
}
```

### 4. Cut draw calls and GPU cost

```text
CPU side (SetPass calls, RenderLoop)
- URP/HDRP: keep the SRP Batcher on and shaders compatible; many materials are fine, many shader
  variants are not. MaterialPropertyBlock takes a renderer out of SRP batching.
- Built-in pipeline: share materials, static batching, GPU instancing for identical meshes.
- Many identical meshes in URP: GPU Resident Drawer (Forward+, compute-capable API, not OpenGL ES).
- 2D and UI: Sprite Atlases, so neighbours share a texture.
GPU side (GPU ms falls when you lower resolution)
- URP Render Scale 0.7-0.85 on phones is the quickest large win.
- Overdraw: full-screen transparent UI, smoke particles, alpha-tested foliage.
- Shadows: distance, cascades, resolution; bake static lights.
- Post-processing: Bloom and Depth of Field cost most on mobile.
```

## Gotchas

- **Unity mobile runs at 30 FPS by default.** Set `Application.targetFrameRate = 60` deliberately
  before calling it a performance problem, and lower it in menus to save battery.
- **`targetFrameRate` ignored**: `vSyncCount` is not 0 on desktop.
- **Measuring with VSync on.** Fixes look like they did nothing until the frame is under budget.
- **Deep Profile or Editor numbers reported as results.** Both distort timings; quote a build.
- **Fixing the wrong side.** Script work does nothing for a GPU-bound frame, and the reverse.
- **First-use hitches** when an effect or enemy first appears, gone on the second run. Preload and
  spawn it once behind the loading screen; warm shader variants (`ShaderVariantCollection`), or
  trace PSOs with `GraphicsStateCollection` on Vulkan, Metal and DX12.
- **Incremental GC hides, not fixes** allocations: it spreads the pause but the work remains.
- **Thermal throttling**: 60 FPS for two minutes, then a drop. Keep 20-30 % headroom and ask for a
  15-minute session on the device.
- **`Debug.Log` in a release build** still formats the string and may capture a stack trace. Wrap
  logs in a method with `[Conditional("UNITY_EDITOR")]` or a define.
- **Empty `Update` methods** cost a native-to-managed call each. Delete them; with thousands of
  objects use one manager loop.
- **Enabling GPU Instancing under URP does nothing** for SRP Batcher compatible shaders. Check the
  Frame Debugger.
- **`Resources` folder**: everything in it ships and is indexed at startup. Large folders slow the
  launch on phones.
- **Optimizing a prototype** before it is fun adds complexity that may be thrown away.

## References

- `references/profiling-and-budgets.md`: read when you need the triage steps in detail, a memory
  leak hunt, time-slicing, jobs and Burst guidance, or starting budgets for assets on desktop and
  mobile.

## Related skills

- `physics-tuning`: fixed-step cost, sleeping bodies, layers.
- `unity-vfx`: particle overdraw; `shader-programming`: per-pixel cost.
- `unity-addressables`: load and release of big assets.
- `unity-build-pipeline`: making the Development and release builds you profile.

## Version notes

- Written for Unity 6.3 LTS; `ObjectPool` needs 2021.1+, `linearVelocity` needs Unity 6.
- Mobile default frame rate:
  https://docs.unity.com/en-us/engine/6000.3/script-reference/unityengine/application/targetframerate
