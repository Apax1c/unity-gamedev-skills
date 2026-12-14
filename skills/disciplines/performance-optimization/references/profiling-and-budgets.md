# Profiling and budgets

Contents:
1. CPU-vs-GPU triage
2. Unity tools and when to open each
3. Memory growth and leaks
4. Do-less techniques, with time-slicing
5. Jobs and Burst
6. Asset budgets

## 1. CPU-vs-GPU triage

```text
1. Read frame time vs budget (16.67 ms at 60).
2. Compare CPU main, CPU render thread and GPU time:
     GPU highest    -> halve the render scale. Time falls: fill rate, overdraw, post, shadows.
                       Time stays: vertex count, shadow passes, or too many passes.
     Main highest   -> Profiler Hierarchy sorted by Time ms: scripts, physics, UI, animation, GC.
     Render highest -> SetPass calls, draw calls, shader variants: Frame Debugger.
     All under budget but uneven -> Timeline view of the worst frame: GC, loading, shader compile.
3. Fix the top item only. Re-measure. If the frame time did not move, revert and re-triage.
```

## 2. Unity tools and when to open each

| Tool | Answers |
|------|---------|
| Profiler (CPU, Timeline view) | which thread is waiting, what happened in the spike |
| Profiler with GC.Alloc call stacks on | who allocates, without Deep Profile |
| Frame Debugger | why objects do not batch, what each pass draws |
| Rendering Debugger (URP/HDRP) | overdraw view, mipmaps, frame stats on device |
| Memory Profiler package | what is loaded and who references it; compare two snapshots |
| Profile Analyzer package | median of many frames, before against after |
| Project Auditor | static scan for costly code, settings and assets |
| Android GPU Inspector, Xcode GPU capture, RenderDoc | real GPU cost per draw |

Add your own markers; they compile to almost nothing in release builds:

```csharp
using Unity.Profiling;

public class EnemyDirector
{
    private static readonly ProfilerMarker ThinkMarker = new("EnemyDirector.Think");

    public void Think()
    {
        using (ThinkMarker.Auto())
        {
            // work measured as one line in the Profiler
        }
    }
}
```

## 3. Memory growth and leaks

1. Take a Memory Profiler snapshot in the menu, play a level, return to the menu, snapshot again and
   compare. Objects that stayed are the leak.
2. Usual causes: static lists and events that still hold destroyed objects, `renderer.material`
   copies, textures or meshes made in code and never destroyed, Addressables handles never released,
   `DontDestroyOnLoad` duplicates.
3. "Leaked Managed Shell" means your C# still references a destroyed Unity object: clear the field or
   unsubscribe the event.
4. On phones the OS kills the app without an exception. Subscribe to `Application.lowMemory`, and
   treat roughly half the device's RAM as your ceiling.

## 4. Do-less techniques, with time-slicing

- Run AI senses, target selection and distant animation every 0.1-0.5 s, not every frame, and spread
  the agents so they do not all run on the same frame.
- Keep objects in a grid or use physics layers, so queries touch only neighbours.
- LOD Groups, occlusion culling for indoor scenes, camera far plane and per-layer cull distances.
- Cache derived data and invalidate it on change.
- Spread generation and loading across frames with a time budget:

```csharp
using System;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;

public static class TimeSliced
{
    // StartCoroutine(TimeSliced.Run(items, Spawn, 3)): about 3 ms of work per frame.
    public static IEnumerator Run<T>(IReadOnlyList<T> items, Action<T> work, double budgetMs)
    {
        var clock = Stopwatch.StartNew();
        for (int i = 0; i < items.Count; i++)
        {
            work(items[i]);
            if (clock.Elapsed.TotalMilliseconds < budgetMs) continue;
            yield return null;
            clock.Restart();
        }
    }
}
```

## 5. Jobs and Burst

Reach for the Job System when thousands of items need the same maths every frame (flocking, custom
culling, mesh or grid generation). A job touches only blittable data in `NativeArray`; no
`GameObject`, no managed lists. Add `[BurstCompile]` (package `com.unity.burst`), schedule early in
the frame, `Complete()` late, and dispose what you allocate. Below a few hundred items the scheduling
overhead can cost more than it saves: measure both.

## 6. Asset budgets

Starting points; adjust to the weakest device you support.

| Asset | Desktop | Mobile | Notes |
|-------|---------|--------|-------|
| Texture max size | 2048-4096 | 512-2048 | mipmaps in 3D; ASTC on mobile, BC7 on desktop |
| Character triangles | 30k-80k | 3k-20k | LODs for distance |
| Triangles per frame | a few million | 100k-500k | shadows draw them again |
| SetPass calls | under 1000 | under 100-150 | matters more than draw calls under SRP |
| Bones per character | under 150 | 30-60 | Optimize Game Objects in the import settings |
| Real-time lights | a few | 1 plus baked | bake the rest |
| Particles on screen | thousands | a few hundred | large transparent ones cost most |

Mobile frame budget at 60 FPS: aim for about 11-12 ms of work, not 16, so the device stays cool.
