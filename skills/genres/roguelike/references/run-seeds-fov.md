# Roguelike floors, seeds, FOV and run state (depth)

Generation algorithms and loot tables belong to `procedural-gen`. This file covers what a roguelike
demands of their output.

Contents:
1. Floor acceptance checks
2. Seeds and RNG streams
3. Field of view: symmetric shadowcasting
4. Spawn budgets and out-of-depth threats
5. Per-run item identification
6. Run state and profile state
7. Tests

## 1. Floor acceptance checks

Run these on every generated floor and regenerate with the next sub-seed on failure. Log the reject rate
in a batch run: above a few percent, fix the generator instead.

- The stairs down are reachable from the arrival point.
- Every floor cell is reachable. On caves, keep only the largest connected region.
- No monster stands within 6-8 tiles of the arrival point.
- Every key is reachable while its own door counts as a wall (`LevelGraph.Reachable` in `level-design`
  handles several keys).
- The floor holds at least one thing worth finding: an item, shop or event.

## 2. Seeds and RNG streams

Derive one seed per purpose, so the number of attacks on floor 1 cannot change floor 2.

```csharp
using System;

public static class RunSeeds
{
    // FNV-1a over the text, then one mixing step. Stable on every platform and Unity version.
    public static ulong Derive(ulong runSeed, string purpose, int depth = 0)
    {
        unchecked
        {
            ulong h = 14695981039346656037UL ^ runSeed;
            foreach (char c in purpose) h = (h ^ c) * 1099511628211UL;
            h = (h ^ (uint)depth) * 1099511628211UL;
            h = (h ^ (h >> 30)) * 0xBF58476D1CE4E5B9UL;
            return h ^ (h >> 27);
        }
    }

    public static ulong Daily(DateTime utcNow) => Derive(0, "daily", utcNow.Year * 10000 + utcNow.Month * 100 + utcNow.Day);

    public static ulong FromText(string typed) => Derive(0, typed.Trim().ToUpperInvariant());     // shareable seeds
}
```

Use `Derive(seed, "map", depth)` and `Derive(seed, "spawn", depth)` for generation, and separate
`"combat"` and `"loot"` streams that play consumes. Floor N then depends only on the seed and N. Save
the state of the consumed streams with the run. For daily runs take the date from a server when scores
matter; the device clock can be changed.

## 3. Field of view: symmetric shadowcasting

You want symmetry (if floor A sees floor B, B sees A), no blind corners, and walls that light up as you
walk along them. Albert Ford's version gets there with one rule: a floor tile is visible only if its
centre is inside the visible range, a wall if any part of it is. Slopes are exact fractions, because
float comparisons at tile edges flicker.

```csharp
using System;
using System.Collections.Generic;
using UnityEngine;

public static class FieldOfView
{
    public static HashSet<Vector2Int> Compute(Vector2Int origin, int radius, Func<Vector2Int, bool> blocks)
    {
        var visible = new HashSet<Vector2Int> { origin };
        for (int quadrant = 0; quadrant < 4; quadrant++)
            Scan(origin, quadrant, radius, blocks, visible, 1, (-1, 1), (1, 1));
        return visible;
    }

    private static void Scan(Vector2Int origin, int quadrant, int radius, Func<Vector2Int, bool> blocks,
                             HashSet<Vector2Int> visible, int depth, (int n, int d) start, (int n, int d) end)
    {
        while (depth <= radius)
        {
            bool? previousWall = null;
            int first = FloorDiv(2 * depth * start.n + start.d, 2 * start.d);          // round half up
            int last = -FloorDiv(-(2 * depth * end.n - end.d), 2 * end.d);              // round half down
            for (int col = first; col <= last; col++)
            {
                Vector2Int cell = origin + Map(quadrant, depth, col);
                bool wall = blocks(cell);
                bool centreInside = col * start.d >= depth * start.n && col * end.d <= depth * end.n;
                if ((wall || centreInside) && depth * depth + col * col <= radius * radius) visible.Add(cell);
                if (previousWall == true && !wall) start = (2 * col - 1, 2 * depth);
                if (previousWall == false && wall)
                    Scan(origin, quadrant, radius, blocks, visible, depth + 1, start, (2 * col - 1, 2 * depth));
                previousWall = wall;
            }
            if (previousWall != false) return;             // the row ended on a wall
            depth++;                                       // it ended on floor: continue outward
        }
    }

    private static Vector2Int Map(int quadrant, int depth, int col) => quadrant switch
    {
        0 => new(col, depth), 1 => new(depth, col), 2 => new(col, -depth), _ => new(-depth, col),
    };

    private static int FloorDiv(int a, int b) => a / b - (a % b != 0 && (a < 0) != (b < 0) ? 1 : 0);
}
```

`blocks` must return true outside the map. Recompute only when the viewer moves or a door changes. Keep
an `explored` set and draw explored but unseen cells dimmed: one fog `Tilemap` on top, changed with
`SetTile` or `SetColor` (clear the tile's `LockColor` flag first).

## 4. Spawn budgets and out-of-depth threats

Give each floor a threat budget that grows with depth instead of a fixed monster count.

```csharp
using System.Collections.Generic;
using UnityEngine;

[CreateAssetMenu(menuName = "Game/Monster")]
public class MonsterData : ScriptableObject { public int threat = 1, minDepth = 1; public float weight = 1f; }

public static class Spawner
{
    public static List<MonsterData> Pick(IReadOnlyList<MonsterData> all, int depth, System.Random rng,
                                         int baseThreat = 4, int threatPerDepth = 3, double outOfDepth = 0.05)
    {
        var picked = new List<MonsterData>();
        int budget = baseThreat + threatPerDepth * depth;
        while (true)
        {
            int maxDepth = rng.NextDouble() < outOfDepth ? depth + 3 : depth;          // a rare spike
            List<MonsterData> choices = new();
            float total = 0f;
            foreach (MonsterData m in all)
                if (m.threat > 0 && m.minDepth <= maxDepth && m.threat <= budget) { choices.Add(m); total += m.weight; }
            if (choices.Count == 0) return picked;
            float roll = (float)rng.NextDouble() * total;
            MonsterData pick = choices[^1];
            foreach (MonsterData m in choices) { if (roll < m.weight) { pick = m; break; } roll -= m.weight; }
            picked.Add(pick);
            budget -= pick.threat;
        }
    }
}
```

Give items their own budget, so loot does not shrink when a floor rolls tough monsters.

## 5. Per-run item identification

Shuffle unidentified appearances per run with `Derive(seed, "id")`: pair each potion kind with a shuffled
appearance ("murky", "fizzing", "violet") and save the table with the run. Using the item, a scroll or a
shop price reveals its kind. Give at least one cheap, low-risk way to identify, or players stop using
unknown items.

## 6. Run state and profile state

- **Run state** (floor, HP, inventory, seed, stream states, identification table) exists only during the
  run. For strict permadeath, delete or invalidate the run save as soon as it is loaded, and write it
  again on save and quit. On mobile also write it in `OnApplicationPause(true)`, or a killed app loses
  the run.
- **Profile state** (unlocks, best scores, history, meta currency, difficulty level) survives death.
- Keep them in separate files, so a wiped run never touches the profile.

## 7. Tests

```csharp
using System.Collections.Generic;
using NUnit.Framework;
using UnityEngine;

public class RoguelikeTests
{
    private sealed class Dummy : ITurnActor { public int Speed { get; set; } public int Turns; public int Act() { Turns++; return 100; } }

    [Test]
    public void SpeedsGiveProportionalTurns()
    {
        var scheduler = new TurnScheduler();
        Dummy slow = new() { Speed = 50 }, normal = new() { Speed = 100 }, fast = new() { Speed = 200 };
        foreach (Dummy d in new[] { slow, normal, fast }) scheduler.Add(d);
        while (scheduler.Time < 1000) { ITurnActor a = scheduler.Next(); scheduler.Spend(a, a.Act()); }
        Assert.AreEqual(1000, normal.Turns, 2);
        Assert.AreEqual(500, slow.Turns, 2);
        Assert.AreEqual(2000, fast.Turns, 3);
    }

    [Test]
    public void SightIsSymmetric()
    {
        const int size = 16;
        for (int seed = 0; seed < 20; seed++)
        {
            var rng = new System.Random(seed);
            var wall = new bool[size, size];
            for (int x = 0; x < size; x++) for (int y = 0; y < size; y++) wall[x, y] = rng.NextDouble() < 0.3;
            bool Blocks(Vector2Int c) => c.x < 0 || c.y < 0 || c.x >= size || c.y >= size || wall[c.x, c.y];
            var sight = new Dictionary<Vector2Int, HashSet<Vector2Int>>();
            for (int x = 0; x < size; x++) for (int y = 0; y < size; y++)
                if (!wall[x, y]) sight[new(x, y)] = FieldOfView.Compute(new(x, y), 8, Blocks);
            foreach ((Vector2Int a, HashSet<Vector2Int> seen) in sight)
                foreach (Vector2Int b in seen)
                    if (sight.TryGetValue(b, out HashSet<Vector2Int> back)) Assert.IsTrue(back.Contains(a), $"{a} sees {b}, seed {seed}");
        }
    }

    [Test]
    public void SubSeedsAreStableAndDistinct()
    {
        Assert.AreEqual(RunSeeds.Derive(42, "map", 3), RunSeeds.Derive(42, "map", 3));
        var seen = new HashSet<ulong>();
        for (int depth = 0; depth < 100; depth++)
            foreach (string purpose in new[] { "map", "spawn", "loot" }) Assert.IsTrue(seen.Add(RunSeeds.Derive(42, purpose, depth)));
    }
}
```
