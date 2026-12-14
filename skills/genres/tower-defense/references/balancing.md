# Tower defense balancing and pathing (depth)

Math and structures behind `SKILL.md`. The numbers are starting points; tune against playtests.

Contents:
1. Representing the path (waypoints, maze placement check)
2. Tower targeting modes
3. DPS and "can this lane hold?"
4. Enemy scaling across waves
5. Economy
6. Leak and lives model
7. Wave pacing
8. Tests

## 1. Representing the path

Three common approaches:

- **Fixed waypoints (lanes):** an ordered list of points; enemies steer toward the next one.
  Simplest, fully authored, ideal for lane defense. Most TD games use this.
- **Grid + pathfinding (A\*):** enemies path from spawn to goal over a walkable grid. Enables
  **maze TD**, where placing towers reshapes the path. Recompute paths when towers change and
  forbid placements that fully block the goal.
- **Flow field:** precompute one direction per tile pointing toward the goal; every enemy reads
  it. Scales to huge crowds (one computation for all enemies) — see `game-ai`.

```csharp
using System;
using UnityEngine;

public sealed class LanePath
{
    private readonly Vector3[] _points;
    private readonly float[] _distance;                    // along the path, at each point
    public float Length => _distance[^1];

    public LanePath(Vector3[] points)
    {
        if (points.Length < 2) throw new ArgumentException("A path needs two points.");
        _points = points;
        _distance = new float[points.Length];
        for (int i = 1; i < points.Length; i++)
            _distance[i] = _distance[i - 1] + Vector3.Distance(points[i - 1], points[i]);
    }

    // Position at a distance from the start. Corners cost nothing, whatever the speed.
    public Vector3 At(float distance)
    {
        int i = Array.BinarySearch(_distance, distance);
        if (i < 0) i = ~i;
        if (i <= 0) return _points[0];
        if (i >= _points.Length) return _points[^1];
        return Vector3.Lerp(_points[i - 1], _points[i], (distance - _distance[i - 1]) / (_distance[i] - _distance[i - 1]));
    }
}

// Per enemy, per frame:
//   progress += speed * slow * Time.deltaTime;
//   if (progress >= path.Length) Leak(enemy); else enemy.position = path.At(progress) + laneOffset;
```

One float per enemy is the whole movement state; "first" and "last" targeting read it (section 2). For
curved lanes the Splines package (`com.unity.splines`) gives the same thing: sample the spline by
distance into a polyline once, and feed the points to `LanePath`.

**Maze TD placement check.** Before committing a tower, mark its cell blocked and run one
breadth-first search (or flow-field build) from the goal. Reject the placement if the spawn
**or any enemy currently on the field** can no longer reach the goal; otherwise keep it and
re-path the enemies. `FlowField` in the `game-ai` skill is that
search: build it with the cell blocked and check `Reachable` for the spawn and every enemy cell.

## 2. Tower targeting modes

Expose a per-tower targeting priority; it changes optimal play more than raw stats:

| Mode | Picks | Good for |
|------|-------|----------|
| First | enemy furthest along the path | default; stops leaks |
| Last | enemy least far along | feeding another tower / slows |
| Closest | nearest to the tower | short-range/splash towers |
| Strongest | highest current/max HP | focus tanks |
| Weakest | lowest HP | last-hit / efficiency |

```csharp
using System.Collections.Generic;
using UnityEngine;

public enum TargetMode { First, Last, Closest, Strongest, Weakest }

public sealed class EnemyUnit { public Vector3 Position; public float Progress, Hp; public bool Alive = true, Flying; }

public static class Targeting
{
    public static EnemyUnit Acquire(Vector3 tower, float range, bool canHitAir, List<EnemyUnit> enemies, TargetMode mode)
    {
        EnemyUnit best = null;
        float bestScore = float.NegativeInfinity;
        foreach (EnemyUnit e in enemies)                   // no LINQ: this runs for every tower
        {
            if (!e.Alive || (e.Flying && !canHitAir)) continue;
            float distance = (e.Position - tower).sqrMagnitude;
            if (distance > range * range) continue;
            float score = mode switch
            {
                TargetMode.First => e.Progress,
                TargetMode.Last => -e.Progress,
                TargetMode.Closest => -distance,
                TargetMode.Strongest => e.Hp,
                _ => -e.Hp,
            };
            if (score > bestScore) (best, bestScore) = (e, score);
        }
        return best;
    }
}
```

## 3. DPS and "can this lane hold?"

```
tower_dps        = damage * fire_rate            # shots/sec
effective_dps    = tower_dps * (1 - target.armor_reduction)
time_in_range    = path_length_in_range / enemy_speed
damage_dealt     = effective_dps * time_in_range  # what one tower does to one passing enemy
```

A lane holds a wave if the **sum of damage_dealt across all covering towers** ≥ enemy HP for
each enemy, accounting for how many enemies overlap in range at once (a single tower can only
shoot one target at a time unless it has splash/multi-shot).

## 4. Enemy scaling across waves

```csharp
public static float WaveHp(float baseHp, int wave, float growth = 1.15f) => baseHp * Mathf.Pow(growth, wave);

// Mix enemy types so one tower build cannot answer everything:
//   fast and weak (beats slow single shots), armoured (beats low-damage rapid fire),
//   flying (needs anti-air), swarm (needs splash), boss (a huge HP spike).
```

Geometric HP growth (~1.1–1.2× per wave) paired with a linear-ish income curve forces
upgrades. If HP grows slower than the player's income/DPS, the game trivializes; faster, and
it walls. Tune the two curves against each other.

## 5. Economy

Income sources and sinks must be balanced so the player is *almost* able to cover each wave:

```
income_per_wave = kill_bounty * enemies_killed + wave_clear_bonus (+ interest, optional)
spend           = tower_costs + upgrade_costs
```

- **Kill bounty:** gold per enemy. Leaks should cost income *and* lives so leaking hurts twice.
- **Upgrade vs. build curve:** make upgrades cost-efficient enough that "tall" (few upgraded
  towers) competes with "wide" (many cheap towers). Diminishing upgrade returns prevent one
  god-tower.
- **Interest/banking (optional):** rewards saving but can snowball; cap it.
- **Sell refund:** partial (e.g. 70%) so repositioning is possible but not free.

## 6. Leak / lives model

- Each enemy reaching the goal removes lives (often 1, bosses more). Game over at 0.
- Show a clear "lives" counter and telegraph the next wave's composition so players can prepare.
- A short build/prep phase between waves (or a "start next wave early" bonus) gives agency and
  pacing control.

## 7. Wave pacing

- Alternate pressure: a hard wave, then a breather, then a spike. Pure monotonic ramps exhaust.
- Telegraph specials (flying/boss) one wave ahead via UI so the counter feels fair, not random.
- Let players trigger the next wave early for an economy bonus — rewards confidence and speeds
  pacing for experts without punishing newcomers.

## 8. Tests

```csharp
using System.Collections.Generic;
using NUnit.Framework;
using UnityEngine;

public class TowerDefenseTests
{
    [Test]
    public void CornersDoNotSlowAFastEnemy()
    {
        var path = new LanePath(new Vector3[] { new(0, 0), new(3, 0), new(3, 4), new(0, 4) });
        Assert.AreEqual(10f, path.Length);
        Assert.AreEqual(new Vector3(3f, 1f), path.At(4f));
        float progress = 0f, time = 0f;
        while (progress < path.Length) { progress += 20f / 60f; time += 1f / 60f; }
        Assert.AreEqual(path.Length / 20f, time, 1f / 60f + 0.001f);
    }

    [Test]
    public void FirstMeansMostProgressNotClosest()
    {
        var near = new EnemyUnit { Position = Vector3.right, Progress = 2f, Hp = 10f };
        var ahead = new EnemyUnit { Position = Vector3.right * 4f, Progress = 9f, Hp = 10f };
        var all = new List<EnemyUnit> { near, ahead };
        Assert.AreSame(ahead, Targeting.Acquire(Vector3.zero, 5f, false, all, TargetMode.First));
        Assert.AreSame(near, Targeting.Acquire(Vector3.zero, 5f, false, all, TargetMode.Closest));
    }

    [TestCase(10)] [TestCase(144)]
    public void SpawnCountAndTimingDoNotDependOnFrameRate(int fps)
    {
        var wave = ScriptableObject.CreateInstance<WaveData>();
        wave.groups.Add(new WaveGroup { enemy = ScriptableObject.CreateInstance<EnemyData>(), count = 20, spacing = 0.03f });
        var spawner = new WaveSpawner(wave);
        int spawned = 0;
        for (int i = 0; i < fps; i++) spawner.Tick(1f / fps, (_, late) => { spawned++; Assert.Less(late, 1f / fps + 0.001f); });
        Assert.AreEqual(20, spawned);
        Assert.IsTrue(spawner.Finished);
    }
}
```
