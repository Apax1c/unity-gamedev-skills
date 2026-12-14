---
name: puzzle
description: >
  Grid and logic puzzles in Unity with the rules in plain C#: match-3 cascades, Sokoban pushing,
  unique-solution grids (nonogram, Sudoku), exact undo and solver-checked levels. Use for a Candy
  Crush-like, Sokoban or Picross, or broken cascades, drifting undo or unsolvable levels. Not for
  physics puzzlers (`platformer`, `physics-tuning`) or card games (`card-game`).
---

# Puzzle

Owns discrete board puzzles: the rules engine, resolution order, undo, solvability and level
difficulty. The board model is the only truth; the view replays the list of changes each move
produced.

## When to use

- The player changes a discrete board with moves and the board resolves by rules: matching,
  pushing, sliding, merging, or pure logic deduction.
- Writing a solver or generator, ordering levels by difficulty, fixing undo or soft-locks.

**Not this skill:** physics-driven puzzles and puzzle platformers (`platformer`,
`physics-tuning`); turn-based dungeon runs (`roguelike`); card zones (`card-game`).

## Core workflow

1. **Model the board as plain C# data** (an array of cell values plus counters and RNG state) that
   returns a list of events for each move. No `MonoBehaviour`, no `Transform` positions as truth. The
   view animates the events.
2. **Write the rule resolver** for the family (below) and loop until stable where rules cascade.
3. **Undo from day one:** push a snapshot (or invertible command) before every move, including
   score, move counters and RNG state. Add restart, which thinky puzzles need as much as undo.
4. **Write a solver early** (BFS or A* over states for push and slide puzzles, a line or
   constraint solver for logic grids, move-existence for match-3). It validates every level,
   measures difficulty and powers hints.
5. **Order levels by measured difficulty,** introducing one mechanic at a time: a level that
   teaches it alone, a level that tests it, then one that combines it with a known mechanic.
6. **Check it** in EditMode tests and report the numbers:
   - the solver solves every shipped level; print minimum moves and states explored per level
     and flag levels whose order disagrees with difficulty;
   - logic grids: the solver finds exactly one solution without guessing;
   - undo: hash the full state, make a random move, undo, and compare hashes (1,000 times);
   - match-3: 10,000 random boards after generation have no ready-made match and at least one
     valid move;
   - input during a resolving cascade is ignored or queued, never applied mid-resolution.

## Rule families and numbers

| Family | Rules that matter | Starting numbers |
|--------|------------------|------------------|
| Match-3 | 4 in a line makes a line-clear piece, an L or T of 5 makes an area bomb, 5 in a line makes a colour bomb (Candy Crush naming) | 8x8 or 9x9 board, 5-6 colours (fewer colours, more cascades), hint after about 5 s idle |
| Push (Sokoban) | push one box, never pull; dead squares (non-goal corners, wall edges with no goal) | difficulty from minimum pushes and states explored, not board size |
| Slide (15-puzzle) | half of random arrangements are unsolvable | check inversion parity (reference section 5) |
| Merge (2048) | slide, merge equal neighbours once per move, then spawn | the original spawns a 2 with 90% chance and a 4 with 10% |
| Logic grids | exactly one solution, reachable by deduction alone | grade difficulty by the hardest deduction rule the solver needed |
| Rule-changing (Baba Is You style) | rules are board objects; re-derive the rule set after every move, before win checks | test every rule word against every object type |

No-guess generation is standard for logic puzzles: Simon Tatham's Mines, for example,
ensures by default that the whole grid can be deduced from the first opening.

## Pattern 1: a match-3 board with undo

```csharp
using System;
using System.Collections.Generic;
using UnityEngine;

public enum BoardEventType { Swap, Clear, Fall, Spawn, Shuffle }

public readonly struct BoardEvent
{
    public readonly BoardEventType Type;
    public readonly Vector2Int From, To;
    public readonly int Piece, Chain;
    public BoardEvent(BoardEventType type, Vector2Int from, Vector2Int to, int piece, int chain = 0)
    { Type = type; From = from; To = to; Piece = piece; Chain = chain; }
}

public sealed class MatchBoard
{
    public readonly int Width, Height, Colours;
    public int[,] Pieces { get; private set; }
    public int Score { get; private set; }
    public int MovesLeft { get; private set; }
    private uint _rng;                                     // part of the state, so undo cannot reroll
    private readonly Stack<(int[,] pieces, int score, int moves, uint rng)> _undo = new();

    public MatchBoard(int width, int height, int colours, int moves, uint seed)
    {
        (Width, Height, Colours, MovesLeft, _rng) = (width, height, colours, moves, seed == 0 ? 1 : seed);
        Pieces = new int[width, height];
        FillPlayable();
    }

    // Returns false and changes nothing when the swap is illegal.
    public bool TrySwap(Vector2Int a, Vector2Int b, List<BoardEvent> events)
    {
        events.Clear();
        if (MovesLeft <= 0 || !Inside(a) || !Inside(b) || (a - b).sqrMagnitude != 1) return false;
        (int[,], int, int, uint) before = ((int[,])Pieces.Clone(), Score, MovesLeft, _rng);
        Swap(a, b);
        if (FindMatches().Count == 0) { Swap(a, b); return false; }
        _undo.Push(before);
        MovesLeft--;
        events.Add(new BoardEvent(BoardEventType.Swap, a, b, Pieces[b.x, b.y]));
        Resolve(events);
        return true;
    }

    public bool Undo()
    {
        if (_undo.Count == 0) return false;
        (Pieces, Score, MovesLeft, _rng) = _undo.Pop();
        return true;
    }

    private void Resolve(List<BoardEvent> events)
    {
        for (int chain = 1; ; chain++)                     // loop until stable
        {
            HashSet<Vector2Int> matches = FindMatches();
            if (matches.Count == 0) break;
            foreach (Vector2Int c in matches)
            {
                events.Add(new BoardEvent(BoardEventType.Clear, c, c, Pieces[c.x, c.y], chain));
                Pieces[c.x, c.y] = 0;
            }
            Score += matches.Count * 10 * chain;
            Fall(events);
        }
        if (!HasMove()) { FillPlayable(); events.Add(new BoardEvent(BoardEventType.Shuffle, default, default, 0)); }
    }

    private void Fall(List<BoardEvent> events)
    {
        var spawns = new List<BoardEvent>();
        for (int x = 0; x < Width; x++)
        {
            int write = 0;
            for (int y = 0; y < Height; y++)
            {
                if (Pieces[x, y] == 0) continue;
                if (y != write)
                {
                    (Pieces[x, write], Pieces[x, y]) = (Pieces[x, y], 0);
                    events.Add(new BoardEvent(BoardEventType.Fall, new(x, y), new(x, write), Pieces[x, write]));
                }
                write++;
            }
            for (int above = Height; write < Height; write++, above++)
            {
                Pieces[x, write] = NextColour();
                spawns.Add(new BoardEvent(BoardEventType.Spawn, new(x, above), new(x, write), Pieces[x, write]));
            }
        }
        events.AddRange(spawns);
    }

    public HashSet<Vector2Int> FindMatches()
    {
        var found = new HashSet<Vector2Int>();
        foreach (Vector2Int dir in new[] { Vector2Int.right, Vector2Int.up })
            for (int x = 0; x < Width; x++)
                for (int y = 0; y < Height; y++)
                {
                    var start = new Vector2Int(x, y);
                    int piece = Pieces[x, y], length = 1;
                    if (piece == 0 || At(start - dir) == piece) continue;              // not the start of a run
                    while (At(start + dir * length) == piece) length++;
                    if (length < 3) continue;
                    for (int i = 0; i < length; i++) found.Add(start + dir * i);
                }
        return found;
    }

    public bool HasMove()
    {
        for (int x = 0; x < Width; x++)
            for (int y = 0; y < Height; y++)
                foreach (Vector2Int dir in new[] { Vector2Int.right, Vector2Int.up })
                {
                    Vector2Int a = new(x, y), b = a + dir;
                    if (!Inside(b)) continue;
                    Swap(a, b);
                    bool works = FindMatches().Count > 0;
                    Swap(a, b);
                    if (works) return true;
                }
        return false;
    }

    private void FillPlayable()                            // no ready match, at least one move
    {
        for (int attempt = 0; attempt < 1000; attempt++)
        {
            for (int x = 0; x < Width; x++)
                for (int y = 0; y < Height; y++)
                    do Pieces[x, y] = NextColour();
                    while ((x > 1 && Pieces[x - 1, y] == Pieces[x, y] && Pieces[x - 2, y] == Pieces[x, y]) ||
                           (y > 1 && Pieces[x, y - 1] == Pieces[x, y] && Pieces[x, y - 2] == Pieces[x, y]));
            if (HasMove()) return;
        }
        throw new InvalidOperationException("No playable board; use more cells or fewer colours.");
    }

    private int NextColour()                               // xorshift32: the state is one uint
    {
        _rng ^= _rng << 13; _rng ^= _rng >> 17; _rng ^= _rng << 5;
        return 1 + (int)(_rng % (uint)Colours);
    }

    private bool Inside(Vector2Int c) => c.x >= 0 && c.y >= 0 && c.x < Width && c.y < Height;
    private int At(Vector2Int c) => Inside(c) ? Pieces[c.x, c.y] : -1;
    private void Swap(Vector2Int a, Vector2Int b) =>
        (Pieces[a.x, a.y], Pieces[b.x, b.y]) = (Pieces[b.x, b.y], Pieces[a.x, a.y]);
}
```

`Pieces` use 0 for empty and 1..N for colours. Row 0 is the bottom row, as in Unity space. Specials (line
clears, bombs) go between `FindMatches` and clearing: decide them from the match shape and the swapped
cell, then place them after the clear.

## Pattern 2: the view plays the events

```csharp
using System.Collections;
using System.Collections.Generic;
using UnityEngine;

public class BoardView : MonoBehaviour
{
    [SerializeField] private float fallTime = 0.08f, popTime = 0.12f;
    public bool Busy { get; private set; }                 // swipe input is ignored while true

    public void Play(List<BoardEvent> events) => StartCoroutine(Run(events));

    private IEnumerator Run(List<BoardEvent> events)
    {
        Busy = true;
        for (int i = 0; i < events.Count;)
        {
            BoardEventType type = events[i].Type;
            int longest = 0;
            for (; i < events.Count && events[i].Type == type; i++)          // same-type events play together
                longest = Mathf.Max(longest, Mathf.Abs(events[i].From.y - events[i].To.y));
            // Start a pop, or a fall from From to To, for each of them here. Pool the piece objects.
            yield return new WaitForSeconds(type == BoardEventType.Clear ? popTime : fallTime * longest);
        }
        Busy = false;
    }
}
```

## Gotchas

- **Board logic reads `transform.position`** → a tween is still running, so the rules see old cells. The
  model is the truth; views only follow it.
- **Cascades miss matches** → resolution ran once. Loop until no matches (Pattern 1).
- **Special piece appears in the wrong cell** → specials decided after clearing. Decide from
  the match shape and the swapped cell first.
- **Undo rerolls the refill** → RNG state not in the snapshot; players learn to undo for better
  pieces. Snapshot board, score, counters and RNG state together.
- **Visuals desync from the board** → animation code reads a half-updated board. Animate the
  event list; lock or queue input until it finishes.
- **Soft-lock with no moves** → no deadlock check. Detect and reshuffle (keep piece counts, no
  free matches) or end the level.
- **Unsolvable generated level** → random scramble with no check. Generate backwards from the
  solved state with inverse moves (pull for Sokoban), or generate and solve, with the seed kept.
- **Two valid answers in a logic grid** → generator never checked uniqueness. Run the solver
  for a second solution and reject or add a clue.
- **Difficulty jumps** → levels ordered by designer guess. Order by solver effort and teach one
  mechanic at a time.
- **Box pushed into a dead corner with no hint** → no dead-square detection. Precompute dead
  squares and offer restart or flag them.

## References

- `references/board-and-resolution.md`: read when tuning match-3 refill and hints, writing a Sokoban or
  nonogram solver, choosing an undo strategy, generating solvable levels, checking sliding-tile parity,
  or writing the tests.

## Related skills

- `level-design`: teaching order. `procedural-gen`: seeded generators.
- `save-systems`: progress and daily seeds. `game-feel`: match pops and chain feedback.
- `unity-tilemap-2d`: drawing boards that do not animate per cell. `input-systems`: swipe and drag.

## Version notes

- Written for Unity 6.3 LTS.
- 2048 spawn odds: `Math.random() < 0.9 ? 2 : 4` in
  https://github.com/gabrielecirulli/2048/blob/master/js/game_manager.js.
- Simon Tatham's Mines "Ensure solubility" option, on by default:
  https://www.chiark.greenend.org.uk/~sgtatham/puzzles/doc/mines.html.
- Match-3 board size, colour count and hint delay are common practice, not measured.
