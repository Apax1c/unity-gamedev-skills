# Dungeon and level generation

Contents: A. BSP; B. random-walk and cellular caves; C. wave function collapse; D. loot and spawn
distribution.

All generators write into `int[,]` (`0` = wall, `1` = floor, or tile ids for WFC) and take the `Rng`
from `SKILL.md`. Rooms and corridors, the flood fill and the seed sweep are there too. Run the flood
fill on every result.

## A. BSP (binary space partitioning)

Splits the map recursively, so rooms never overlap and fill the space evenly. Good for building-like
dungeons. Joining siblings as the recursion unwinds keeps the whole tree connected.

```csharp
using UnityEngine;

public static class BspDungeon
{
    public static int[,] Generate(int width, int height, Rng rng, int minLeaf = 8)
    {
        var map = new int[width, height];
        Split(map, new RectInt(1, 1, width - 2, height - 2), rng, minLeaf);
        return map;
    }

    // Returns a floor cell inside `area`, which the caller uses to connect siblings.
    private static Vector2Int Split(int[,] map, RectInt area, Rng rng, int min)
    {
        bool canX = area.width >= min * 2, canY = area.height >= min * 2;
        if (!canX && !canY) return CarveRoom(map, area, rng);

        bool alongX = canX && (!canY || area.width >= area.height);      // split the longer side
        RectInt a, b;
        if (alongX)
        {
            int cut = rng.Range(min, area.width - min + 1);
            a = new RectInt(area.x, area.y, cut, area.height);
            b = new RectInt(area.x + cut, area.y, area.width - cut, area.height);
        }
        else
        {
            int cut = rng.Range(min, area.height - min + 1);
            a = new RectInt(area.x, area.y, area.width, cut);
            b = new RectInt(area.x, area.y + cut, area.width, area.height - cut);
        }
        Vector2Int from = Split(map, a, rng, min), to = Split(map, b, rng, min);
        for (int x = Mathf.Min(from.x, to.x); x <= Mathf.Max(from.x, to.x); x++) map[x, from.y] = 1;
        for (int y = Mathf.Min(from.y, to.y); y <= Mathf.Max(from.y, to.y); y++) map[to.x, y] = 1;
        return rng.Range(0, 2) == 0 ? from : to;
    }

    private static Vector2Int CarveRoom(int[,] map, RectInt area, Rng rng)
    {
        int w = rng.Range(Mathf.Max(3, area.width / 2), area.width);     // leaves a wall on one side
        int h = rng.Range(Mathf.Max(3, area.height / 2), area.height);
        int x0 = area.x + rng.Range(0, area.width - w), y0 = area.y + rng.Range(0, area.height - h);
        for (int x = x0; x < x0 + w; x++)
            for (int y = y0; y < y0 + h; y++) map[x, y] = 1;
        return new Vector2Int(x0 + w / 2, y0 + h / 2);
    }
}
```

## B. Random-walk and cellular caves

```csharp
using System;

public static class Caves
{
    // Drunkard's walk: carves until `targetRatio` of the map is open. Always connected.
    public static int[,] Walk(int width, int height, Rng rng, double targetRatio = 0.45)
    {
        int interior = (width - 2) * (height - 2), goal = (int)(width * height * targetRatio);
        if (width < 3 || height < 3 || goal > interior)
            throw new ArgumentException("The target exceeds the carveable interior.");
        var map = new int[width, height];
        int x = width / 2, y = height / 2, carved = 0;
        for (int step = 0; step < interior * 100; step++)
        {
            if (map[x, y] == 0) { map[x, y] = 1; carved++; }
            if (carved >= goal) return map;
            switch (rng.Range(0, 4))                        // cardinal steps keep it 4-connected
            {
                case 0: x = Math.Min(x + 1, width - 2); break;
                case 1: x = Math.Max(x - 1, 1); break;
                case 2: y = Math.Min(y + 1, height - 2); break;
                default: y = Math.Max(y - 1, 1); break;
            }
        }
        throw new InvalidOperationException("Step budget spent; retry with a forked seed.");
    }

    // Random fill, then smoothing: a cell becomes wall when 5 of the 9 cells around it are walls.
    // Can leave separate pockets: keep the largest region or tunnel between them.
    public static int[,] Cellular(int width, int height, Rng rng, double wallChance = 0.45, int passes = 4)
    {
        var map = new int[width, height];
        for (int x = 1; x < width - 1; x++)
            for (int y = 1; y < height - 1; y++) map[x, y] = rng.Value() < wallChance ? 0 : 1;

        for (int p = 0; p < passes; p++)
        {
            var next = new int[width, height];              // read the old map, write a new one
            for (int x = 1; x < width - 1; x++)
                for (int y = 1; y < height - 1; y++)
                {
                    int walls = 0;
                    for (int dx = -1; dx <= 1; dx++)
                        for (int dy = -1; dy <= 1; dy++) if (map[x + dx, y + dy] == 0) walls++;
                    next[x, y] = walls >= 5 ? 0 : 1;
                }
            map = next;
        }
        return map;
    }
}
```

## C. Wave function collapse (tile adjacency rules)

Every cell starts with all tiles possible. Repeat: pick the undecided cell with the fewest options,
collapse it by weight, then propagate to neighbours until nothing changes. An empty cell is a
contradiction: restart. Options are bit masks here, so it supports up to 31 tiles and stays fast.

```csharp
using System;
using System.Collections.Generic;

public sealed class Wfc
{
    private static readonly (int dx, int dy)[] Dirs = { (1, 0), (-1, 0), (0, 1), (0, -1) };
    private readonly double[] _weights;
    private readonly int[,] _allowed;                       // [tile, dir] = mask of allowed neighbours

    public Wfc(double[] weights)
    {
        if (weights.Length > 31) throw new ArgumentException("At most 31 tiles.");
        _weights = weights;
        _allowed = new int[weights.Length, 4];
    }

    // b may sit to the right of a (and so a to the left of b). Symmetry is built in, because
    // one-sided rules are the usual reason for endless contradictions.
    public void AllowHorizontal(int a, int b) { _allowed[a, 0] |= 1 << b; _allowed[b, 1] |= 1 << a; }
    public void AllowVertical(int below, int above) { _allowed[below, 2] |= 1 << above; _allowed[above, 3] |= 1 << below; }

    public int[,] Generate(int width, int height, Rng rng, int maxRestarts = 20)
    {
        for (int attempt = 0; attempt < maxRestarts; attempt++)
            if (TryGenerate(width, height, rng, out int[,] result)) return result;
        throw new InvalidOperationException("No solution within maxRestarts; check the rules.");
    }

    private bool TryGenerate(int width, int height, Rng rng, out int[,] result)
    {
        result = null;
        var cells = new int[width, height];
        var dirty = new Stack<(int, int)>();
        for (int x = 0; x < width; x++)
            for (int y = 0; y < height; y++) { cells[x, y] = (1 << _weights.Length) - 1; dirty.Push((x, y)); }

        while (true)
        {
            if (!Propagate(cells, dirty)) return false;
            if (!FindFewestOptions(cells, rng, out int cx, out int cy)) break;
            cells[cx, cy] = 1 << Choose(cells[cx, cy], rng);
            dirty.Push((cx, cy));
        }
        result = new int[width, height];
        for (int x = 0; x < width; x++)
            for (int y = 0; y < height; y++)
                while ((cells[x, y] >> result[x, y] & 1) == 0) result[x, y]++;
        return true;
    }

    private bool Propagate(int[,] cells, Stack<(int, int)> dirty)
    {
        while (dirty.Count > 0)
        {
            (int x, int y) = dirty.Pop();
            for (int d = 0; d < 4; d++)
            {
                int nx = x + Dirs[d].dx, ny = y + Dirs[d].dy;
                if (nx < 0 || ny < 0 || nx >= cells.GetLength(0) || ny >= cells.GetLength(1)) continue;
                int support = 0;
                for (int t = 0; t < _weights.Length; t++)
                    if ((cells[x, y] >> t & 1) != 0) support |= _allowed[t, d];
                int narrowed = cells[nx, ny] & support;
                if (narrowed == cells[nx, ny]) continue;
                if (narrowed == 0) return false;
                cells[nx, ny] = narrowed;
                dirty.Push((nx, ny));
            }
        }
        return true;
    }

    private static bool FindFewestOptions(int[,] cells, Rng rng, out int cx, out int cy)
    {
        cx = cy = -1;
        int best = int.MaxValue, ties = 0;
        for (int x = 0; x < cells.GetLength(0); x++)
            for (int y = 0; y < cells.GetLength(1); y++)
            {
                int n = 0;
                for (int m = cells[x, y]; m != 0; m &= m - 1) n++;
                if (n < 2 || n > best) continue;
                ties = n < best ? 1 : ties + 1;
                best = n;
                if (rng.Range(0, ties) == 0) { cx = x; cy = y; }          // uniform among ties
            }
        return cx >= 0;
    }

    private int Choose(int mask, Rng rng)
    {
        var options = new List<(int, double)>();
        for (int t = 0; t < _weights.Length; t++)
            if ((mask >> t & 1) != 0) options.Add((t, _weights[t]));
        return rng.Pick(options);
    }
}
```

- Weights decide the overall mix. Pre-collapse fixed cells (border, entrance) before the loop to steer
  layouts.
- WFC guarantees local rules only. Flood-fill the result like any other generator.
- Rule Tiles (`unity-tilemap-2d`) already pick corner and edge art. Use WFC for layout, not for that.

## D. Loot and spawn distribution

Pure weighted rolls produce streaks. Two fixes:

- **Bag:** fill a list with items in proportion to weights, shuffle, draw without replacement, refill
  when empty. Guarantees the rate over a window.
- **Pity timer:** count rolls since the last rare and raise its chance, up to a guaranteed hit.

```csharp
public sealed class PityRoll
{
    private readonly double _baseChance, _step;
    private int _misses;
    public PityRoll(double baseChance, double step) { _baseChance = baseChance; _step = step; }

    public bool Roll(Rng rng)
    {
        bool hit = rng.Value() < _baseChance + _step * _misses;
        _misses = hit ? 0 : _misses + 1;                    // save _misses with the player
        return hit;
    }
}
```

Paid random items need published odds on the App Store and Google Play; some countries restrict them.
