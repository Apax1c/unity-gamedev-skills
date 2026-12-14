# Card effect resolution and structure (depth)

Detail behind `SKILL.md`. Models how card effects resolve, how
triggers stack, and how deck construction shapes the game.

Contents:
1. Effects as data and an interpreter
2. The resolution queue or stack
3. Triggers and keywords
4. Targeting
5. Deckbuilder versus constructed
6. Shuffle fairness and saving the generator
7. Mana and resource curves
8. Tests

## 1. Effects as data and an interpreter

A small vocabulary of operations covers most cards; every card is a list of them, so adding a card means
adding data. The `Op` enum and the `switch` in `SKILL.md` are the whole interpreter. Grow it like this:

- Add fields to `Effect` (target rule, scaling stat, status id) before adding new ops.
- When ops need different parameters, use `[SerializeReference] List<ICardEffect>` with one small class
  per op. The Inspector needs a type picker for it (a package or a short custom drawer), and renaming a
  class breaks saved assets unless it has `[MovedFrom]`.
- Keep the text in step with the data: build the description from the effects ("Deal {0} damage") and a
  localized template, not by hand.
- Never reorder enum values: assets store the number. Append, or assign explicit numbers.

## 2. The resolution queue or stack

When effects trigger other effects, resolve through an explicit structure so the order is fixed:

- **Queue (first in, first out):** effects resolve in the order they were added. Simple, and enough for
  most PvE deckbuilders. Swap `Stack` for `Queue` and drop the reversed loops.
- **Stack (last in, first out):** the newest effect resolves first. Trading card games use it for
  responses.

Decide simultaneity up front: when several triggers fire at once, order them by a fixed rule (active
player first, then oldest first). The list in `Battle.Triggers` is that order. Cap the number of
resolutions per action and log when the cap is hit.

## 3. Triggers and keywords

- **Triggers:** "when X happens, do Y" (on-play, on-death, on-draw, start/end of turn). Register
  listeners by event; when the event fires, push the triggered effects onto the queue/stack.
- **Keywords:** named, reusable abilities (e.g. taunt/guard, lifesteal, poison/DoT, shield).
  Implement each once as a modifier or trigger and tag cards with it — never re-implement per card.

```csharp
// A keyword is data plus one place in the rules. Lifesteal, for example, hooks the damage step:
public static int ApplyLifesteal(int damageDealt, int hp, int maxHp, bool hasLifesteal) =>
    hasLifesteal ? Mathf.Min(maxHp, hp + damageDealt) : hp;
```

## 4. Targeting

- Resolve targets at the moment of resolution (or at play, per your rules) and **validate** them
  — a target may have left the zone or died before the effect resolves; define "fizzle" behavior.
- Make playing a card **atomic**: validate cost + legal targets first, then pay and commit. A
  cancelled or illegal play must leave zones exactly as they were.

## 5. Deckbuilder vs. constructed

| | Constructed (TCG/CCG) | Deckbuilder (in-run) |
|---|---|---|
| Deck built | Before the game, from a collection | During play (draft/buy cards) |
| Variance | Mulligans, draw order | Reshuffle of a growing deck each "shuffle" |
| Power growth | Fixed deck | Deck thins/grows; combos emerge mid-run |
| Persistence | Collection + decklists | Run state plus a profile of unlocks |

In a roguelike deckbuilder, the deck *is* the build: adding/removing cards mid-run is the core
progression. Keep run state separate from any meta-collection (see `save-systems`); the run
map (paths of fights, elites, shops, rests, events) and post-win difficulty ladders work as in
any roguelite, but the deck itself is the character sheet.

## 6. Shuffle fairness and consistency

- Use a correct **Fisher–Yates** shuffle. Two common hand-rolled versions are biased: sorting
  with a random *comparator* (`sort(cmp=random)`), and swapping each index with any index
  `0..n-1` instead of `0..i`. Both make some deck orders more likely than others.
- Watch the range convention of the RNG call you use (table below). Picking `j` from `0..i-1`
  instead of `0..i` gives Sattolo's algorithm, which never leaves a card in place: also biased.
- Seed the RNG for reproducible runs, replays and undo, and save the generator's **state**, not just
  the seed, so a reload continues the same sequence. `System.Random` cannot export its state: use
  `Unity.Mathematics.Random` (a struct with a public `state`, seed never 0) or the `Rng` from
  `procedural-gen` when a run can be saved mid-battle.
- A small-state PRNG cannot reach every order of a large deck (52 cards have about 2^226
  orderings; a 64-bit state reaches at most 2^64). That is fine for games; it only matters if you
  promise "every shuffle equally likely" for money or tournaments.
- For digital games, players perceive true-random as "streaky". Some games use a *pity* /
  smoothing system (e.g. bound how long before a needed resource appears). Decide intentionally;
  document it so balance math accounts for it.

```csharp
// Unity.Mathematics.Random is a struct: pass it by ref, or the state never advances.
public static void Shuffle<T>(List<T> cards, ref Unity.Mathematics.Random rng)
{
    for (int i = cards.Count - 1; i > 0; i--)
    {
        int j = rng.NextInt(0, i + 1);                     // upper bound excluded
        (cards[i], cards[j]) = (cards[j], cards[i]);
    }
}
```

`UnityEngine.Random` is one global generator. Anything else that calls it (particles, AI) consumes
values and breaks replay, so give the deck its own.

## 7. Mana / resource curves

- The **resource curve** (how much you can spend by turn N) paces power. Cheap cards early,
  expensive payoffs later.
- A deck's **cost distribution** (its "curve") determines consistency: too top-heavy and you
  can't act early; too cheap and you run out of gas. Balance card power against cost so a
  higher cost reliably buys more impact, with rarer cards bending the rule.

## 8. Tests

```csharp
using System.Collections.Generic;
using System.Linq;
using NUnit.Framework;
using UnityEngine;

public class BattleTests
{
    private static CardDefinition Make(int cost, params Effect[] effects)
    {
        var def = ScriptableObject.CreateInstance<CardDefinition>();
        (def.cost, def.effects) = (cost, effects.ToList());
        return def;
    }

    private static List<CardDefinition> Deck()
    {
        CardDefinition strike = Make(1, new Effect { op = Op.Damage, amount = 6 });
        CardDefinition defend = Make(1, new Effect { op = Op.Block, amount = 5 });
        CardDefinition peek = Make(0, new Effect { op = Op.Draw, amount = 2 });
        return Enumerable.Repeat(strike, 5).Concat(Enumerable.Repeat(defend, 4)).Append(peek).ToList();
    }

    [Test]
    public void EveryCardIsAlwaysInExactlyOneZone()
    {
        var battle = new Battle(Deck(), seed: 7);
        var bot = new System.Random(1);
        Zone[] zones = (Zone[])System.Enum.GetValues(typeof(Zone));
        for (int turn = 0; turn < 2000; turn++)
        {
            battle.StartTurn();
            while (true)
            {
                List<Card> playable = battle.In(Zone.Hand).Where(c => c.Cost <= battle.Energy).ToList();
                if (playable.Count == 0 || bot.Next(6) == 0) break;
                Assert.IsTrue(battle.Play(playable[bot.Next(playable.Count)]));
                int[] ids = zones.SelectMany(z => battle.In(z)).Select(c => c.Id).OrderBy(i => i).ToArray();
                CollectionAssert.AreEqual(Enumerable.Range(0, 10), ids);
            }
            battle.EndTurn();
        }
    }

    [Test]
    public void ShuffleIsUniform()                         // 24 orders of 4 cards, chi-square at p = 0.001
    {
        var counts = new Dictionary<string, int>();
        List<CardDefinition> four = Enumerable.Range(0, 4).Select(_ => Make(1)).ToList();
        for (int seed = 0; seed < 24000; seed++)
        {
            string order = string.Concat(new Battle(four, seed).In(Zone.Draw).Select(c => c.Id));
            counts[order] = counts.GetValueOrDefault(order) + 1;
        }
        Assert.AreEqual(24, counts.Count);
        Assert.Less(counts.Values.Sum(n => (n - 1000.0) * (n - 1000.0) / 1000.0), 49.7);
    }

    [Test]
    public void ChainedDrawTriggersEndAtTheHandCap()
    {
        var battle = new Battle(Enumerable.Repeat(Make(0), 30), seed: 1);
        battle.Triggers.Add(new Trigger { when = When.CardDrawn, effect = new Effect { op = Op.Draw, amount = 1 } });
        battle.StartTurn();
        Assert.AreEqual(Battle.HandCap, battle.In(Zone.Hand).Count);
        Assert.AreEqual(30, System.Enum.GetValues(typeof(Zone)).Cast<Zone>().Sum(z => battle.In(z).Count));
    }
}
```
