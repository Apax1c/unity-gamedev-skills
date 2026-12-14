---
name: roguelike
description: >
  Run-based roguelikes and roguelites in Unity: run structure, permadeath, meta-progression, seeded and
  daily runs, an energy turn scheduler and symmetric field of view in C#. Use for NetHack- or
  Hades-style games, seeds that give different floors, or runs that feel cheap. Not for roguelike
  deckbuilders (`card-game`) or the dungeon algorithms themselves (`procedural-gen`).
---

# Roguelike

Owns the run: what a run contains, what survives death, how turns and seeds work, and what a
generated floor must guarantee. The generators come from `procedural-gen`; this skill decides
what they must produce and checks it.

## When to use

- A game where each run starts fresh, death ends it, and content is regenerated: a
  traditional turn-based grid roguelike or a real-time roguelite.
- Deciding permadeath versus meta-progression, run length and act structure, seeds and daily
  runs, turn scheduling, or FOV.

**Not this skill:** the algorithm that carves rooms or caves, noise, WFC or loot-table rolling
(`procedural-gen`); deckbuilders such as Slay the Spire or Balatro, even roguelike ones
(`card-game`); persistent-character RPGs (`rpg`). For a real-time roguelite also load the
action genre skill (`platformer`, `fps-shooter`) for moment-to-moment control.

## Core workflow

1. **Settle the type with the user.** Traditional (turn-based, grid, strict permadeath, runs
   of hours, knowledge is the progression) or roguelite (real-time or turn-based, runs of
   20-60 minutes, some power or options persist). The Berlin Interpretation (RogueBasin, 2008)
   lists the traditional traits; use it as a vocabulary, not a checklist.
2. **Lay out the run.** 3-4 acts or biomes, each ending in a boss or gate, with a choice
   between paths or rewards at least every few minutes. Plan a first death around 5-15
   minutes in for a new player, and make the death screen show the seed, depth, cause and
   what was unlocked.
3. **Split state** into run state (wiped on death) and profile state (kept). Both are plain C#
   classes, not scattered `PlayerPrefs` keys or fields on a `DontDestroyOnLoad` object. Decide strict
   permadeath (delete the run save on load) or checkpointed runs, and write the rule down.
4. **Seed everything** from one run seed with per-floor, per-purpose sub-seeds (refs §2).
5. **Turn order** (turn-based games): energy scheduler (Pattern 1) with a few discrete speeds.
6. **Generate floors with `procedural-gen`,** then gate each floor with the acceptance checks
   (refs §1) and the spawn budget (refs §4).
7. **Check it** in EditMode tests and report the numbers:
   - same seed twice gives the same hash for floors 1 to N, even after playing floor 1
     differently between the two runs;
   - 500+ seeds per depth pass the acceptance checks, with the reject rate printed;
   - FOV symmetry on random maps (refs §3);
   - speeds 50/100/200 over 1,000 time units give turns in a 1:2:4 ratio;
   - dying deletes or invalidates the run save and leaves the profile file unchanged.

## Design rules and numbers

| Decision | Start here | Why |
|----------|-----------|-----|
| Speeds | 50, 100, 200 (slow, normal, fast) | odd ratios such as 110 give an unexplained extra enemy move every tenth turn |
| Action cost | 100 energy for move, attack and item use | change cost per action (heavy attack 150) rather than adding speeds |
| FOV radius | 6-9 tiles; lit rooms fully visible | small radius adds tension and cuts tactics |
| Out-of-depth spawn | about 5% of spawns, up to 3 levels deeper | rare spikes stay memorable |
| Safe start | no monster within 6-8 tiles of the arrival point | the first turn must not decide the run |
| Meta-progression | new options (characters, items in the pool, starting choices) before flat stat boosts | flat boosts make early acts trivial and turn runs into a grind |
| After the first win | a stacking difficulty ladder (Slay the Spire's Ascension, Hades' Heat) | gives experts a reason to keep playing |
| Daily run | one seed per UTC day, one attempt, shared leaderboard | comparable runs need identical seeds |

## Pattern 1: energy scheduler

```csharp
using System;
using System.Collections.Generic;

public interface ITurnActor
{
    int Speed { get; }                                     // 100 = normal, 200 = hasted, 50 = slowed
    int Act();                                             // returns the energy cost, usually 100
}

public sealed class TurnScheduler
{
    private const int TurnCost = 100;
    private sealed class Entry { public ITurnActor Actor; public int Energy; }
    private readonly List<Entry> _entries = new();         // stable order: ties resolve the same way

    public long Time { get; private set; }
    public void Add(ITurnActor actor) => _entries.Add(new Entry { Actor = actor });
    public void Remove(ITurnActor actor) => _entries.RemoveAll(e => e.Actor == actor);

    // The actor whose turn it is. Call Spend when its action resolves: the player may take seconds.
    public ITurnActor Next()
    {
        if (_entries.Count == 0 || !_entries.Exists(e => e.Actor.Speed > 0))
            throw new InvalidOperationException("Nobody can ever act.");
        while (true)
        {
            foreach (Entry e in _entries) if (e.Energy >= TurnCost) return e.Actor;       // 1) who is ready?
            foreach (Entry e in _entries) e.Energy += e.Actor.Speed;       // 2) nobody: time passes for all
            Time++;
        }
    }

    public void Spend(ITurnActor actor, int cost) => _entries.Find(e => e.Actor == actor).Energy -= Math.Max(1, cost);
}
```

Grant energy in its own pass. Adding it inside the loop that returns the first ready actor
starves everyone after it: with two speed-100 actors the first acts every time.

Run the scheduler from a coroutine or an `Awaitable` loop: resolve every monster turn at once in data,
then play the animations together. Waiting for each monster's walk animation makes a crowded floor
unbearable.

## Gotchas

- **State leaks into the next run** → static fields or a surviving singleton. Build a new `RunState`
  object per run and drop the old one. With domain reload off, statics also survive between plays.

- **Same seed, different floor 3** → one RNG shared by generation and combat, so the number of
  attacks on floor 1 shifts later floors. Derive a sub-seed per floor and per purpose (refs §2).
- **Seeds differ between runs of the same build** → seeding from `string.GetHashCode()`, which
  is not stable between runtimes, or iterating a `HashSet` or `Dictionary` while generating. Hash
  with a fixed algorithm and iterate in sorted order.
- **One monster never acts** → energy granted inside the "find who is ready" loop (Pattern 1).
- **Double moves or input races** → a real-time loop pretending to be turn-based. Resolve one
  discrete player action, then let the scheduler run until the player is ready again.
- **You see the monster, it does not see you** → classic or ray-cast FOV. Use symmetric
  shadowcasting (refs §3).
- **Stairs behind an unreachable wall, or the key locked behind its own door** → generator
  output accepted without checks (refs §1).
- **Deaths feel unfair** → damage the player could not see coming. Show enemy intent or
  telegraph big hits, and log every damage source in the message log.
- **Permadeath wipes unlocks** → run and profile in one save. Separate them (refs §6).
- **Save-scumming** → the run save survives a load. Delete or invalidate it on load if strict
  permadeath is the design; copying save files cannot be prevented, so do not try.
- **Identification knowledge carries between runs** → fixed appearance names. Shuffle them per
  run (refs §5).

## References

- `references/run-seeds-fov.md`: read when writing floor acceptance checks, sub-seed and
  daily-seed code, symmetric shadowcasting, spawn budgets, per-run identification, or the
  run and profile save split.

## Related skills

- `procedural-gen`: generators, noise, loot tables and the `Rng` class.
- `save-systems`: atomic writes and versioning. `unity-tilemap-2d`: drawing the grid and fog of war.
- `game-ai`: monster behaviour and grid A*. `game-feel`: impact feedback.
- `platformer`, `fps-shooter`: the moment-to-moment layer of an action roguelite.

## Version notes

- Written for Unity 6.3 LTS.
- Berlin Interpretation: https://www.roguebasin.com/index.php/Berlin_Interpretation (2008).
- Symmetric shadowcasting: Albert Ford, 2020, https://www.albertford.com/shadowcasting/.
