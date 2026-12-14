---
name: procedural-gen
description: >
  Procedural generation in Unity C#: seeded RNG, dungeon layouts, caves, wave function collapse,
  noise terrain and loot tables, with a seed-sweep test. Use for a dungeon generator, WFC or Perlin
  terrain, or the same seed giving different maps. Not for roguelike run structure (`roguelike`),
  deckbuilders (`card-game`) or painting tiles (`unity-tilemap-2d`).
---

# Procedural generation

Generate levels, terrain and drops from rules and a seed. The property that matters most is
**determinism**: one seed reproduces one world, so bugs replay and players can share seeds. This skill
owns the algorithms and their validation; genre skills decide what to generate and when.

## When to use

- Map, dungeon, cave, terrain or item-drop generators.
- Results that must reproduce from a seed (debugging, daily challenges, shareable worlds).
- Validating generated content: reachable rooms, a safe spawn, a path to the exit.

**Not this skill:** run structure and meta-progression (`roguelike`), card pools (`card-game`),
drawing tiles (`unity-tilemap-2d`), pathfinding over the result (`game-ai`, `unity-navmesh`),
hand-paced levels (`level-design`).

## Core workflow

1. **Own the randomness.** Create one seeded RNG object and pass it to every function that makes a
   choice. `UnityEngine.Random` is one global stream that particles, AI and every other script draw
   from, so results change with call order.
2. **Pick the technique for the content.** Continuous terrain: noise. Rooms and corridors: placement
   or BSP. Caves: random walk or cellular automata. Tile adjacency rules: WFC. Rarities: weighted
   tables.
3. **Generate into plain data** (`int[,]`, a list of rooms) in classes without `MonoBehaviour`, so it
   runs in an EditMode test and on a background thread.
4. **Validate every result**: flood-fill from the spawn, spawn safety, a path to the exit, key order.
   Reject and regenerate with a derived seed, or repair.
5. **Tune with the seed fixed**, then sweep many seeds to check the distribution and failure rate.
6. **Render last**: `Tilemap.SetTilesBlock` or pooled prefabs, spread across frames for big maps
   (`performance-optimization`), then rebake the NavMesh if agents need it.

## Patterns

### 1. An RNG whose sequence you own

```csharp
using System;
using System.Collections.Generic;

// SplitMix64: same seed, same numbers, on every platform, Unity version and scripting backend.
public sealed class Rng
{
    private ulong _state;
    public Rng(ulong seed) => _state = seed;

    public ulong Next()
    {
        unchecked
        {
            ulong z = _state += 0x9E3779B97F4A7C15UL;
            z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9UL;
            z = (z ^ (z >> 27)) * 0x94D049BB133111EBUL;
            return z ^ (z >> 31);
        }
    }

    public int Range(int min, int maxExclusive)             // without modulo bias
    {
        if (maxExclusive <= min) throw new ArgumentOutOfRangeException(nameof(maxExclusive));
        ulong n = (ulong)((long)maxExclusive - min);
        ulong limit = ulong.MaxValue - (ulong.MaxValue % n + 1) % n;
        ulong x;
        do x = Next(); while (x > limit);
        return (int)((long)(x % n) + min);
    }

    public double Value() => (Next() >> 11) * (1.0 / (1UL << 53));          // 0 <= v < 1
    public Rng Fork() => new(Next());                       // one child stream per system

    public void Shuffle<T>(IList<T> list)
    {
        for (int i = list.Count - 1; i > 0; i--)
        {
            int j = Range(0, i + 1);
            (list[i], list[j]) = (list[j], list[i]);
        }
    }

    public T Pick<T>(IReadOnlyList<(T item, double weight)> table)          // weights are relative
    {
        double total = 0;
        foreach ((_, double w) in table) total += w;
        double roll = Value() * total;
        foreach ((T item, double w) in table)
        {
            if (roll < w) return item;
            roll -= w;
        }
        for (int i = table.Count - 1; i >= 0; i--) if (table[i].weight > 0) return table[i].item;
        throw new ArgumentException("The table has no positive weight.", nameof(table));
    }
}
```

Fork one stream per system (layout, loot, decoration), in a fixed order, so adding a decoration roll
does not reshuffle the layout. For a text seed, hash it yourself (FNV-1a): `string.GetHashCode()` can
differ between runtimes. `new System.Random(seed)` is fine when seeds never leave one build;
`Unity.Mathematics.Random` is the choice inside Burst jobs (its seed must not be 0).

### 2. Rooms and corridors

```csharp
using System.Collections.Generic;
using UnityEngine;

public static class RoomsAndCorridors
{
    // 0 = wall, 1 = floor; the border stays solid. map[x, y].
    public static int[,] Generate(int width, int height, Rng rng, out List<RectInt> rooms,
                                  int attempts = 200, int minSize = 4, int maxSize = 9)
    {
        var map = new int[width, height];
        rooms = new List<RectInt>();
        for (int a = 0; a < attempts; a++)                  // bounded: never "until N rooms fit"
        {
            int w = rng.Range(minSize, maxSize + 1), h = rng.Range(minSize, maxSize + 1);
            if (w > width - 2 || h > height - 2) continue;
            var room = new RectInt(rng.Range(1, width - w), rng.Range(1, height - h), w, h);
            var padded = new RectInt(room.x - 1, room.y - 1, w + 2, h + 2);
            if (rooms.Exists(r => r.Overlaps(padded))) continue;     // at least one wall between rooms

            foreach (Vector2Int p in room.allPositionsWithin) map[p.x, p.y] = 1;
            if (rooms.Count > 0) Corridor(map, Centre(rooms[^1]), Centre(room));
            rooms.Add(room);
        }
        return map;
    }

    public static Vector2Int Centre(RectInt r) => new(r.x + r.width / 2, r.y + r.height / 2);

    private static void Corridor(int[,] map, Vector2Int from, Vector2Int to)     // L-shaped
    {
        for (int x = Mathf.Min(from.x, to.x); x <= Mathf.Max(from.x, to.x); x++) map[x, from.y] = 1;
        for (int y = Mathf.Min(from.y, to.y); y <= Mathf.Max(from.y, to.y); y++) map[to.x, y] = 1;
    }
}
```

For better flow, connect room centres with a minimum spanning tree and add back a few extra edges for
loops.

### 3. Connectivity check

```csharp
using System.Collections.Generic;
using UnityEngine;

public static class FloodFill
{
    private static readonly Vector2Int[] Steps =
        { Vector2Int.right, Vector2Int.left, Vector2Int.up, Vector2Int.down };

    public static HashSet<Vector2Int> Reachable(int[,] map, Vector2Int start)
    {
        var seen = new HashSet<Vector2Int>();
        var pending = new Stack<Vector2Int>();
        pending.Push(start);
        while (pending.Count > 0)
        {
            Vector2Int p = pending.Pop();
            if (p.x < 0 || p.y < 0 || p.x >= map.GetLength(0) || p.y >= map.GetLength(1)) continue;
            if (map[p.x, p.y] == 0 || !seen.Add(p)) continue;
            foreach (Vector2Int s in Steps) pending.Push(p + s);
        }
        return seen;                                        // compare Count with the total floor count
    }
}
```

### 4. Seed sweep (EditMode)

```csharp
using System.Collections.Generic;
using System.Linq;
using NUnit.Framework;
using UnityEngine;

public class GeneratorSweepTests
{
    [Test]
    public void EverySeedIsDeterministicAndConnected()
    {
        var distinct = new HashSet<string>();
        for (ulong seed = 0; seed < 200; seed++)
        {
            int[,] map = RoomsAndCorridors.Generate(48, 32, new Rng(seed), out List<RectInt> rooms);
            int[,] again = RoomsAndCorridors.Generate(48, 32, new Rng(seed), out _);
            CollectionAssert.AreEqual(map, again, $"seed {seed} is not deterministic");
            Assert.GreaterOrEqual(rooms.Count, 3, $"seed {seed} has too few rooms");

            int floor = map.Cast<int>().Count(v => v == 1);
            int reached = FloodFill.Reachable(map, RoomsAndCorridors.Centre(rooms[0])).Count;
            Assert.AreEqual(floor, reached, $"seed {seed} has unreachable floor");
            distinct.Add(string.Concat(map.Cast<int>()));
        }
        Assert.Greater(distinct.Count, 190, "the seed does not reach the generator");
    }

    [Test]
    public void RngSequenceIsPinned()                       // a refactor must not change shared seeds
    {
        var rng = new Rng(0);
        Assert.AreEqual(0xE220A8397B1DCDAFUL, rng.Next());
        Assert.AreEqual(0x6E789E6AA1B965F4UL, rng.Next());
        Assert.AreEqual(0x06C45D188009454FUL, rng.Next());
    }
}
```

Add the checks your game needs: spawn not in a hazard, exit reachable, key before its door.

## Check it

1. Run the sweep: zero failures over at least 200 seeds.
2. If seeds are shared between platforms, log a hash of the map for a few seeds on the device (IL2CPP)
   and compare it with the Editor.
3. Ask the user to play a handful of named seeds and report any map that felt broken, samey or unfair,
   with its seed.

## Gotchas

- **`UnityEngine.Random` inside generation** breaks reproducibility as soon as call order changes.
  `Random.InitState` also reseeds it for everyone else.
- **Iterating a `HashSet` or `Dictionary` to make choices** has no guaranteed order. Use a list, or
  sort first.
- **Seeds that stop matching after an update**: saved seeds also depend on your generator code. Store a
  generator version next to the seed, or save the result.
- **One stream for everything**: one new roll reshuffles every later room. Fork.
- **`float` maths in decisions** can round differently between Mono, IL2CPP and Burst. Decide on
  integers where seeds must match across devices.
- **`Mathf.PerlinNoise` returns a constant**: it is flat at integer coordinates. Multiply by a
  non-integer frequency. It has no seed: add a per-seed offset of at most a few thousand.
- **Correlated noise fields**: elevation and moisture with the same offset make biomes line up in bands.
- **No connectivity check** after a smoothing pass, which can split regions.
- **Unbounded placement loops** freeze the Editor on a small grid. Cap attempts.
- **`SetTile` in a double loop** for a big map takes seconds. Fill an array and call `SetTilesBlock`.

## References

- `references/dungeon-generation.md`: read when implementing BSP, drunkard's walk or cellular caves,
  wave function collapse, or bag and pity distributions for loot.
- `references/noise.md`: read when building terrain or biomes: frequency, octaves, redistribution,
  biome lookup, island shaping, scatter placement, Unity Terrain heights and wraparound.

## Related skills

- `roguelike`, `survival-crafting`: genres that decide what to generate and when.
- `level-design`: authored pacing that generation complements, and the key-order check.
- `unity-tilemap-2d`: painting the grid; `unity-navmesh`: runtime bake; `game-ai`: grid pathfinding.
- `save-systems`: storing the seed and generator version, or the generated result.
