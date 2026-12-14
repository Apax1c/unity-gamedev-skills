# Grid pathfinding: A* and flow fields

Contents:
1. When to write your own
2. A* on a grid
3. Heuristics by movement type
4. Admissibility test
5. Flow field for many agents
6. Performance notes

## 1. When to write your own

Use NavMesh for 3D worlds, arbitrary geometry, agent radius and dynamic avoidance (`unity-navmesh`).
Write grid A* when the world is a tile grid, when moves are turn-based, or when you need full control
of the cost (influence maps, tactics). NavMesh in 2D needs a community package (NavMeshPlus) or a
rotated world. A* Pathfinding Project is the usual paid option for both.

A* keeps a priority queue ordered by `f = g + h`: the known cost so far plus an estimate of the rest.
It is optimal when `h` never overestimates. With `h = 0` it is Dijkstra's algorithm.

## 2. A* on a grid

Unity's .NET profile has no `PriorityQueue<,>`, so this includes a small binary heap. Buffers are
reused between searches; the search stamp avoids clearing them.

```csharp
using System;
using System.Collections.Generic;
using UnityEngine;

public sealed class GridPathfinder
{
    private const float Sqrt2 = 1.41421356f;
    private static readonly Vector2Int[] Steps =
    {
        new(1, 0), new(-1, 0), new(0, 1), new(0, -1), new(1, 1), new(1, -1), new(-1, 1), new(-1, -1),
    };

    private readonly int _width, _height;
    private readonly Func<int, int, float> _cost;       // <= 0 means blocked, else a weight >= 1
    private readonly bool _diagonal;
    private readonly float[] _g;
    private readonly int[] _from, _stamp;
    private readonly List<(float f, int cell)> _heap = new();
    private int _search;

    public int Expanded { get; private set; }           // for the debug overlay
    public float PathCost { get; private set; }

    public GridPathfinder(int width, int height, Func<int, int, float> cost, bool diagonal = true)
    {
        (_width, _height, _cost, _diagonal) = (width, height, cost, diagonal);
        _g = new float[width * height];
        _from = new int[width * height];
        _stamp = new int[width * height];
    }

    // Fills `path` from start to goal. `heuristicScale: 0` turns this into Dijkstra for the test.
    public bool FindPath(Vector2Int start, Vector2Int goal, List<Vector2Int> path,
                         float heuristicScale = 1f, int maxExpanded = int.MaxValue)
    {
        path.Clear();
        Expanded = 0;
        if (!Open(start.x, start.y) || !Open(goal.x, goal.y)) return false;
        _search++;
        _heap.Clear();
        int startCell = Index(start), goalCell = Index(goal);
        Visit(startCell, -1, 0f);
        Push(0f, startCell);

        while (_heap.Count > 0)
        {
            (float f, int cell) = Pop();
            var p = new Vector2Int(cell % _width, cell / _width);
            if (cell == goalCell)                       // test when popping, not when pushing
            {
                PathCost = _g[cell];
                for (int c = cell; c != -1; c = _from[c]) path.Add(new Vector2Int(c % _width, c / _width));
                path.Reverse();
                return true;
            }
            if (f > _g[cell] + Heuristic(p, goal) * heuristicScale + 0.001f) continue;     // stale entry
            if (++Expanded > maxExpanded) return false;

            for (int i = 0; i < (_diagonal ? 8 : 4); i++)
            {
                Vector2Int s = Steps[i], n = p + s;
                if (!Open(n.x, n.y)) continue;
                if (i >= 4 && (!Open(p.x + s.x, p.y) || !Open(p.x, p.y + s.y))) continue;   // no corner cutting
                float g = _g[cell] + (i < 4 ? 1f : Sqrt2) * _cost(n.x, n.y);
                int next = Index(n);
                if (_stamp[next] == _search && g >= _g[next]) continue;
                Visit(next, cell, g);
                Push(g + Heuristic(n, goal) * heuristicScale, next);
            }
        }
        return false;
    }

    private float Heuristic(Vector2Int a, Vector2Int b)
    {
        int dx = Mathf.Abs(a.x - b.x), dy = Mathf.Abs(a.y - b.y);
        return _diagonal ? dx + dy + (Sqrt2 - 2f) * Mathf.Min(dx, dy) : dx + dy;       // octile or Manhattan
    }

    private bool Open(int x, int y) => x >= 0 && y >= 0 && x < _width && y < _height && _cost(x, y) > 0f;
    private int Index(Vector2Int p) => p.y * _width + p.x;
    private void Visit(int cell, int from, float g) { _stamp[cell] = _search; _from[cell] = from; _g[cell] = g; }

    private void Push(float f, int cell)
    {
        _heap.Add((f, cell));
        int i = _heap.Count - 1;
        while (i > 0 && _heap[(i - 1) / 2].f > _heap[i].f)
        {
            (_heap[i], _heap[(i - 1) / 2]) = (_heap[(i - 1) / 2], _heap[i]);
            i = (i - 1) / 2;
        }
    }

    private (float f, int cell) Pop()
    {
        (float, int) top = _heap[0];
        _heap[0] = _heap[^1];
        _heap.RemoveAt(_heap.Count - 1);
        for (int i = 0; ;)
        {
            int l = 2 * i + 1, r = l + 1, m = i;
            if (l < _heap.Count && _heap[l].f < _heap[m].f) m = l;
            if (r < _heap.Count && _heap[r].f < _heap[m].f) m = r;
            if (m == i) return top;
            (_heap[i], _heap[m]) = (_heap[m], _heap[i]);
            i = m;
        }
    }
}
```

For a Tilemap, read it once into an array at load (`tilemap.GetTilesBlock`) and pass a cost function
that indexes the array; `tilemap.HasTile` per neighbour is slow. Convert the result with
`tilemap.GetCellCenterWorld`.

## 3. Heuristics by movement type

| Allowed moves | Heuristic | Formula |
|---|---|---|
| 4 directions | Manhattan | `dx + dy` |
| 8 directions, diagonal costs √2 | Octile | `dx + dy + (√2 - 2) * min(dx, dy)` |
| 8 directions, diagonal costs 1 | Chebyshev | `max(dx, dy)` |
| Any angle | Euclidean | `sqrt(dx² + dy²)` |

Terrain weights below 1 make every one of these overestimate. Keep the cheapest terrain at 1. Scaling
the heuristic above 1 ("weighted A*") searches faster and returns longer paths; do it only on purpose.

## 4. Admissibility test

Run this whenever the heuristic, step costs or weights change.

```csharp
using System.Collections.Generic;
using NUnit.Framework;
using UnityEngine;

public class GridPathfinderTests
{
    [Test]
    public void AStarCostEqualsDijkstraCost()
    {
        const int size = 20;
        var rng = new System.Random(1);
        var path = new List<Vector2Int>();
        int solved = 0;
        for (int trial = 0; trial < 50; trial++)
        {
            var cost = new float[size, size];
            for (int x = 0; x < size; x++)
                for (int y = 0; y < size; y++) cost[x, y] = rng.NextDouble() < 0.25 ? 0f : 1f + rng.Next(3);
            cost[0, 0] = cost[size - 1, size - 1] = 1f;

            var finder = new GridPathfinder(size, size, (x, y) => cost[x, y]);
            Vector2Int start = Vector2Int.zero, goal = new(size - 1, size - 1);
            bool a = finder.FindPath(start, goal, path);
            float aCost = finder.PathCost;
            bool d = finder.FindPath(start, goal, path, heuristicScale: 0f);
            Assert.AreEqual(d, a);
            if (!d) continue;
            Assert.AreEqual(finder.PathCost, aCost, 0.001f, $"trial {trial}");
            solved++;
        }
        Assert.Greater(solved, 10, "the grids are too dense to test anything");
    }
}
```

## 5. Flow field for many agents

When many agents share a goal (a horde, a tower defense lane), run one breadth-first pass outward from
the goal and let every agent step to the neighbour with the lowest distance.

```csharp
using System.Collections.Generic;
using UnityEngine;

public sealed class FlowField
{
    private static readonly Vector2Int[] Steps = { Vector2Int.right, Vector2Int.left, Vector2Int.up, Vector2Int.down };
    private readonly int[,] _distance;                  // -1 = blocked or unreachable

    public FlowField(bool[,] walkable, Vector2Int goal)
    {
        int w = walkable.GetLength(0), h = walkable.GetLength(1);
        _distance = new int[w, h];
        for (int x = 0; x < w; x++) for (int y = 0; y < h; y++) _distance[x, y] = -1;
        var open = new Queue<Vector2Int>();
        _distance[goal.x, goal.y] = 0;
        open.Enqueue(goal);
        while (open.Count > 0)
        {
            Vector2Int p = open.Dequeue();
            foreach (Vector2Int s in Steps)
            {
                Vector2Int n = p + s;
                if (n.x < 0 || n.y < 0 || n.x >= w || n.y >= h) continue;
                if (!walkable[n.x, n.y] || _distance[n.x, n.y] >= 0) continue;
                _distance[n.x, n.y] = _distance[p.x, p.y] + 1;
                open.Enqueue(n);
            }
        }
    }

    public bool Reachable(Vector2Int p) => _distance[p.x, p.y] >= 0;

    public Vector2Int Next(Vector2Int p)                // the cell to walk to; p itself at the goal
    {
        Vector2Int best = p;
        foreach (Vector2Int s in Steps)
        {
            Vector2Int n = p + s;
            if (n.x < 0 || n.y < 0 || n.x >= _distance.GetLength(0) || n.y >= _distance.GetLength(1)) continue;
            int d = _distance[n.x, n.y];
            if (d >= 0 && d < _distance[best.x, best.y]) best = n;
        }
        return best;
    }
}
```

With terrain weights, use Dijkstra (the pathfinder above) instead of a plain queue. Rebuild only when
the map or the goal changes.

## 6. Performance notes

- Shrink the graph before optimizing the search: waypoints or larger cells.
- Cap searches per frame and queue the rest. `maxExpanded` stops one impossible request from scanning
  the map.
- Smooth grid paths by skipping waypoints that have a clear line to a later one.
- For thousands of searches, move the arrays to `NativeArray` and the search into a Burst job.
