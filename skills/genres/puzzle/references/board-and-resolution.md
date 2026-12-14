# Puzzle boards and resolution (depth)

Detail behind `SKILL.md`. Boards are indexed `[x, y]` with row 0 at the bottom, as in Unity space.

Contents:
1. Match-3 details
2. Sokoban: pushing, dead squares and a solver
3. Logic grids
4. Undo strategies
5. Solvable generation
6. Input and presentation
7. Tests

## 1. Match-3 details

- **Refill policy.** `MatchBoard` lets new pieces cascade. To stop free cascades, reject a colour that
  would complete a line at its landing cell, or weight the colours per level.
- **Deadlock.** The sample fills a fresh board. A kinder rule keeps the piece counts and shuffles until
  there is a move and no ready match, with an attempt cap.
- **Scoring.** Linear in the chain (`cells * 10 * chain`) is predictable. Doubling per chain makes luck
  dominate.
- **Hints.** After about 5 s idle, show one move. `HasMove` can return the swap it found.
- **Fairness.** Compare levels by a bot that plays random legal moves and a greedy one: the gap between
  them shows how much skill matters.

## 2. Sokoban: pushing, dead squares and a solver

The state is the player cell plus the set of boxes; walls and goals never change. A breadth-first search
over pushes finds the minimum number of pushes, proves that a level is solvable, and gives a difficulty
measure (states explored).

```csharp
using System.Collections.Generic;
using System.Linq;
using UnityEngine;

public sealed class Sokoban
{
    private static readonly Vector2Int[] Dirs = { Vector2Int.up, Vector2Int.right, Vector2Int.down, Vector2Int.left };
    private readonly HashSet<Vector2Int> _walls = new(), _goals = new();
    public readonly Vector2Int Player;
    public readonly HashSet<Vector2Int> Boxes = new();

    // '#' wall, '.' goal, '$' box, '*' box on goal, '@' player, '+' player on goal. First line = top row.
    public Sokoban(params string[] rows)
    {
        for (int r = 0; r < rows.Length; r++)
            for (int x = 0; x < rows[r].Length; x++)
            {
                var cell = new Vector2Int(x, rows.Length - 1 - r);
                char c = rows[r][x];
                if (c == '#') _walls.Add(cell);
                if (c is '.' or '*' or '+') _goals.Add(cell);
                if (c is '$' or '*') Boxes.Add(cell);
                if (c is '@' or '+') Player = cell;
            }
    }

    public bool TryMove(ref Vector2Int player, HashSet<Vector2Int> boxes, Vector2Int dir)
    {
        Vector2Int ahead = player + dir, beyond = ahead + dir;
        if (_walls.Contains(ahead)) return false;
        if (boxes.Contains(ahead))
        {
            if (_walls.Contains(beyond) || boxes.Contains(beyond)) return false;      // one box at a time
            boxes.Remove(ahead);
            boxes.Add(beyond);
        }
        player = ahead;
        return true;
    }

    public bool Solved(HashSet<Vector2Int> boxes) => boxes.All(_goals.Contains);

    // A box in a corner that is not a goal never moves again: restart hint, and a big solver speed-up.
    public bool Dead(Vector2Int c) => !_goals.Contains(c)
        && (_walls.Contains(c + Vector2Int.up) || _walls.Contains(c + Vector2Int.down))
        && (_walls.Contains(c + Vector2Int.left) || _walls.Contains(c + Vector2Int.right));

    // Returns the minimum number of pushes, or -1 when unsolvable or over the limit.
    public int Solve(out int explored, int limit = 200_000)
    {
        var seen = new HashSet<string>();
        var open = new Queue<(Vector2Int player, HashSet<Vector2Int> boxes, int pushes)>();
        open.Enqueue((Player, new HashSet<Vector2Int>(Boxes), 0));
        explored = 0;
        while (open.Count > 0 && explored < limit)
        {
            (Vector2Int player, HashSet<Vector2Int> boxes, int pushes) = open.Dequeue();
            HashSet<Vector2Int> area = Walkable(player, boxes);
            // Same boxes and same walkable area = same state, wherever the player stands in it.
            Vector2Int corner = area.OrderBy(c => c.y).ThenBy(c => c.x).First();
            if (!seen.Add(corner + ":" + string.Join(";", boxes.OrderBy(b => b.y).ThenBy(b => b.x)))) continue;
            explored++;
            if (Solved(boxes)) return pushes;
            foreach (Vector2Int box in boxes)
                foreach (Vector2Int dir in Dirs)
                {
                    Vector2Int to = box + dir;
                    if (!area.Contains(box - dir) || _walls.Contains(to) || boxes.Contains(to) || Dead(to)) continue;
                    var next = new HashSet<Vector2Int>(boxes);
                    next.Remove(box);
                    next.Add(to);
                    open.Enqueue((box, next, pushes + 1));
                }
        }
        return -1;
    }

    private HashSet<Vector2Int> Walkable(Vector2Int from, HashSet<Vector2Int> boxes)
    {
        var area = new HashSet<Vector2Int> { from };
        var open = new Stack<Vector2Int>(area);
        while (open.Count > 0)
        {
            Vector2Int p = open.Pop();
            foreach (Vector2Int d in Dirs)
                if (!_walls.Contains(p + d) && !boxes.Contains(p + d) && area.Add(p + d)) open.Push(p + d);
        }
        return area;                                       // the level must be closed by walls
    }
}
```

## 3. Logic grids

There is no cascade: after each move, compute solved, unsolved or invalid as a pure function. A level is
good when exactly one solution exists and deduction alone reaches it.

```csharp
using System.Collections.Generic;

public static class Nonogram
{
    // Every way to place the runs in a line, as bit masks. Bit 0 is the first cell.
    public static List<uint> Lines(int length, int[] runs)
    {
        var lines = new List<uint>();
        void Place(int run, int from, uint mask)
        {
            if (run == runs.Length) { lines.Add(mask); return; }
            for (int at = from; at + runs[run] <= length; at++)
                Place(run + 1, at + runs[run] + 1, mask | (((1u << runs[run]) - 1) << at));
        }
        Place(0, 0, 0);
        return lines;
    }

    // Counts solutions and stops at `limit`, so limit 2 answers "is it unique?".
    public static int CountSolutions(int[][] rows, int[][] columns, int limit = 2)
    {
        int width = columns.Length, found = 0;
        List<uint>[] rowLines = System.Array.ConvertAll(rows, r => Lines(width, r));
        List<uint>[] columnLines = System.Array.ConvertAll(columns, c => Lines(rows.Length, c));
        void Row(int y, List<uint>[] open)
        {
            if (found >= limit) return;
            if (y == rows.Length) { found++; return; }
            foreach (uint row in rowLines[y])
            {
                var next = new List<uint>[width];
                bool ok = true;
                for (int x = 0; x < width && ok; x++)
                {
                    next[x] = open[x].FindAll(c => (c >> y & 1) == (row >> x & 1));
                    ok = next[x].Count > 0;
                }
                if (ok) Row(y + 1, next);
            }
        }
        Row(0, columnLines);
        return found;
    }
}
```

This is fast enough up to about 15x15. To prove that no guessing is needed, write a line solver that only
marks cells which agree in all remaining placements, and reject levels where it gets stuck.

## 4. Undo strategies

| Strategy | Stores | Good | Bad |
|----------|--------|------|-----|
| Snapshot | board, counters and RNG state per move | trivial and exact | memory on big boards |
| Command | the move and its inverse data | compact | an inverse per rule |

Start with snapshots: a 9x9 board is a few hundred bytes. Undo must restore everything that affects
play. Restart is one more snapshot, the first.

## 5. Solvable generation

- **Generate and verify:** make a candidate, run the solver, keep it when it is inside the move budget.
  Store the seed and the difficulty with the level.
- **Reverse generation:** start solved and apply random inverse moves. For Sokoban the inverse is a pull:
  the player steps back and drags the box.
- **Sliding tiles:** a random arrangement is unsolvable half of the time. Count inversions (pairs in the
  wrong order, row by row from the top, ignoring the blank), with the blank's goal in the bottom right.
  Odd width: solvable if inversions are even. Even width: solvable if inversions plus the blank's row
  counted from the bottom (1 = bottom) is odd. Swapping any two tiles flips it.
- Run generators in the Editor and ship the levels as assets. Generate on the device only when endless
  content is a feature, and off the main thread (the rules have no Unity calls that forbid it).

## 6. Input and presentation

The model resolves at once; the animation replays it. Ignore or queue input while the view is busy.
Convert the pointer to a cell with `Camera.ScreenToWorldPoint` and `Grid.WorldToCell`. A swipe shorter
than about a third of a cell is a tap. Give colours distinct shapes as well, for colour-blind players.

## 7. Tests

```csharp
using System.Collections.Generic;
using System.Linq;
using NUnit.Framework;
using UnityEngine;

public class PuzzleTests
{
    [Test]
    public void RandomPlayStaysStableAndUndoIsExact()
    {
        for (uint seed = 1; seed <= 20; seed++)
        {
            var board = new MatchBoard(8, 8, 6, moves: 1000, seed);
            var rng = new System.Random((int)seed);
            var events = new List<BoardEvent>();
            for (int i = 0; i < 400; i++)
            {
                string before = Snapshot(board);
                Vector2Int a = new(rng.Next(8), rng.Next(8)), b = a + (rng.Next(2) == 0 ? Vector2Int.right : Vector2Int.up);
                if (!board.TrySwap(a, b, events)) { Assert.AreEqual(before, Snapshot(board)); continue; }
                string after = Snapshot(board);
                Assert.IsEmpty(board.FindMatches());
                Assert.IsFalse(board.Pieces.Cast<int>().Any(p => p == 0));
                board.Undo();
                Assert.AreEqual(before, Snapshot(board));
                board.TrySwap(a, b, events);
                Assert.AreEqual(after, Snapshot(board), "undo changed the refill");
            }
        }
    }

    [Test]
    public void SokobanSolverFindsTheShortestSolutionAndRejectsADeadLevel()
    {
        var level = new Sokoban("#######", "#@ $ .#", "#######");
        Assert.AreEqual(2, level.Solve(out _));
        Assert.AreEqual(-1, new Sokoban("#####", "#$ .#", "# @ #", "#####").Solve(out _));
    }

    [Test]
    public void NonogramUniqueness()
    {
        int[] one = { 1 };
        Assert.AreEqual(2, Nonogram.CountSolutions(new[] { one, one }, new[] { one, one }));          // a diagonal
        Assert.AreEqual(1, Nonogram.CountSolutions(new[] { new[] { 2 }, one }, new[] { new[] { 2 }, one }));
    }

    private static string Snapshot(MatchBoard b) => string.Concat(b.Pieces.Cast<int>()) + b.Score + "/" + b.MovesLeft;
}
```
