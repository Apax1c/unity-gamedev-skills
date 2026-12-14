---
name: card-game
description: >
  Card games and deckbuilders in Unity: cards as ScriptableObject data with one effect interpreter, deck
  zones, a trigger stack, seeded shuffles and a rules engine that runs without a scene. Use for a Slay
  the Spire- or Balatro-like or a TCG, or cards that duplicate, vanish or resolve in the wrong order.
  Not for grid crawlers (`roguelike`) or board matching (`puzzle`).
---

# Card game

Owns the rules engine of a card game: zones, draw, costs, effect resolution, rewards and
balance math, including the run structure of a roguelike deckbuilder. The rules are plain C# with no
`MonoBehaviour`; the scene only shows them.

## When to use

- The core objects are cards moving between zones: deckbuilder, roguelike deckbuilder,
  TCG/CCG, solitaire, poker-hand scorer, card battler.
- Designing costs, draw, rewards, triggers, enemy intents or a scoring formula, or fixing
  cards that duplicate, vanish or resolve in the wrong order.

**Not this skill:** grid dungeon runs (`roguelike`); board games with matching or pushing
rules (`puzzle`); an RPG with a small card minigame (start in `rpg`).

## Core workflow

1. **Name the reference game and fix the frame.** Write the numbers down before any card:
   deck size, hand size, draw per turn, resource per turn, what happens to the hand at end of
   turn, copy limits. Reference frames are in the table below.
2. **Model zones and cards as data.** Every card instance has a unique id and lives in exactly
   one zone. A card definition is a ScriptableObject whose effects are data for one interpreter
   (Pattern 1). Runtime state never goes into the asset.
3. **Pick the resolution model:** a stack (last in resolves first, for response-heavy TCGs) or
   a queue (first in first, simpler for PvE deckbuilders). Write the order for simultaneous
   triggers (active player first, then by timestamp).
4. **Write a power budget** for one resource and price every card against it (below).
5. **Build the reward loop** (deckbuilders): after each fight offer 3 cards, pick 1 or skip,
   with rarity weighted by act; give removal at shops or events.
6. **Keep the view separate.** The rules produce events ("card 12 moved from hand to discard"); the
   view queues and animates them. Never wait for a tween inside the rules.
7. **Check it.** Write and run these as tests and report the results:
   - 10,000 random legal turns with a bot: after every action each card id appears in exactly
     one zone and the total count never changes;
   - shuffle uniformity: shuffle a 4-card deck 24,000 times; each of the 24 orders should
     land near 1,000 (a chi-square statistic above about 41.6 at 23 degrees of freedom means
     bias, p < 0.01);
   - same seed and same inputs replay to the same final state hash;
   - a trigger loop (A draws when B is drawn, B when A) stops at the depth cap with a log line;
   - a greedy bot plays the starter deck for 1,000 turns; print damage and block per turn and
     size the first enemies from it (about 3-4 turns of starter damage is a common start).

## Reference frames

| Game | Deck | Hand and draw | Resource | End of turn |
|------|------|---------------|----------|-------------|
| Slay the Spire | 10-card starter (Ironclad: 5 Strike, 4 Defend, Bash) | draw 5 | 3 energy | discard hand |
| Balatro | 52 playing cards | hand size 8, play up to 5 | 4 hands, 3 discards per blind | redraw to 8 |
| Hearthstone | 30 cards | hand cap 10, extra draws are destroyed | mana 1 to 10, +1 per turn | keep hand |
| Magic: the Gathering | 60+ constructed, 40+ limited, max 4 copies | 7-card opening hand, draw 1 | lands | discard to 7 |

Balatro's run is 8 antes of three blinds (small 1x, big 1.5x, boss mostly 2x the ante's base
score). Slay the Spire's enemies show their next action (intent), which is what makes a PvE
card game a planning puzzle rather than a guess. Copy the idea, never the cards.

## Power budget and deck math

- **Budget per resource.** Pick a baseline and price everything against it. Slay the Spire's
  starters set 1 energy = 6 damage (Strike) or 5 block (Defend), and an upgrade adds about
  half again (Strike+ deals 9). Rares may exceed the budget; zero-cost cards need a drawback
  or a small effect.
- **Every added card dilutes the deck.** The chance a specific single card is in a 5-card
  hand is 5/deck size: 50% in a 10-card deck, 33% at 15, 25% at 20. That is why skipping a
  reward or removing a Strike is often the strongest pick, and why removal belongs in the
  reward economy.
- **Copies in constructed.** A 4-of in a 60-card deck is in the opening 7 about 40% of the
  time and in the first 10 cards about 53% (hypergeometric). Use the same formula to tune
  any draw consistency.
- **Cycle time** is deck size / draw per turn: a 10-card deck drawing 5 sees every card every
  2 turns. Draw and deck thinning shorten it; that is where infinite combos come from.
- **Scoring pipelines** (Balatro-style): fix the order and write it down, for example base
  chips, then added chips, then added mult, then multiplying mult, applied left to right in
  slot order. Additive and multiplicative stages in the wrong order change scores by orders
  of magnitude.

## Pattern 1: a rules engine without a scene

```csharp
using System;
using System.Collections.Generic;
using System.Linq;
using UnityEngine;

public enum Zone { Draw, Hand, Resolving, Discard, Exhaust }
public enum Op { Damage, Block, Draw, GainEnergy }
public enum When { CardDrawn, CardPlayed, CardDiscarded }

[Serializable] public struct Effect { public Op op; public int amount; }
[Serializable] public struct Trigger { public When when; public Effect effect; }

[CreateAssetMenu(menuName = "Game/Card")]
public class CardDefinition : ScriptableObject
{
    public string nameKey;                                 // localization key
    public Sprite art;
    public int cost = 1;
    public bool exhaust;
    public List<Effect> effects = new();
}

public sealed class Card                                   // one physical card in this run
{
    public readonly int Id;
    public readonly CardDefinition Def;
    public int CostChange;                                 // run state lives here, not in the asset
    public Zone Zone { get; internal set; }
    public int Cost => Mathf.Max(0, Def.cost + CostChange);
    public Card(int id, CardDefinition def) { Id = id; Def = def; }
}

public sealed class Battle
{
    public const int HandCap = 10, MaxResolutions = 100;
    private readonly Dictionary<Zone, List<Card>> _zones = new();
    private readonly Stack<Effect> _stack = new();
    private readonly System.Random _rng;                   // only the deck uses it
    public readonly List<Trigger> Triggers = new();        // relics and powers, in the order gained

    public int Energy, EnemyHp = 50, Block;
    public bool LoopStopped { get; private set; }
    public event Action<Card, Zone, Zone> Moved;

    public Battle(IEnumerable<CardDefinition> deck, int seed)
    {
        _rng = new System.Random(seed);
        foreach (Zone z in Enum.GetValues(typeof(Zone))) _zones[z] = new List<Card>();
        int id = 0;
        foreach (CardDefinition def in deck) _zones[Zone.Draw].Add(new Card(id++, def));
        Shuffle(_zones[Zone.Draw]);
    }

    public IReadOnlyList<Card> In(Zone zone) => _zones[zone];

    public void StartTurn(int energy = 3, int draw = 5) { Energy = energy; Block = 0; Draw(draw); Resolve(); }

    public void EndTurn()
    {
        foreach (Card card in _zones[Zone.Hand].ToList()) { Move(card, Zone.Discard); Fire(When.CardDiscarded); }
        Resolve();
    }

    public bool Play(Card card)
    {
        if (card.Zone != Zone.Hand || Energy < card.Cost) return false;       // nothing changed yet
        Energy -= card.Cost;
        Move(card, Zone.Resolving);
        Fire(When.CardPlayed);
        for (int i = card.Def.effects.Count - 1; i >= 0; i--) _stack.Push(card.Def.effects[i]);
        Resolve();                                         // own effects first, then "card played" triggers
        Move(card, card.Def.exhaust ? Zone.Exhaust : Zone.Discard);
        return true;
    }

    private void Draw(int count)
    {
        for (int i = 0; i < count; i++)
        {
            List<Card> pile = _zones[Zone.Draw];
            if (pile.Count == 0)
            {
                foreach (Card c in _zones[Zone.Discard].ToList()) Move(c, Zone.Draw);
                Shuffle(pile);
                if (pile.Count == 0) return;               // everything is in hand, or exhausted
            }
            bool full = _zones[Zone.Hand].Count >= HandCap;
            Move(pile[^1], full ? Zone.Discard : Zone.Hand);                  // overdraw rule, made explicit
            if (!full) Fire(When.CardDrawn);
        }
    }

    private void Fire(When when)                           // pushed in reverse, so the oldest resolves first
    {
        for (int i = Triggers.Count - 1; i >= 0; i--) if (Triggers[i].when == when) _stack.Push(Triggers[i].effect);
    }

    private void Resolve()
    {
        for (int n = 0; _stack.Count > 0; n++)
        {
            if (n >= MaxResolutions) { _stack.Clear(); LoopStopped = true; Debug.LogWarning("Trigger loop stopped."); return; }
            Effect e = _stack.Pop();                       // last in, first out
            switch (e.op)
            {
                case Op.Damage: EnemyHp = Mathf.Max(0, EnemyHp - e.amount); break;
                case Op.Block: Block += e.amount; break;
                case Op.Draw: Draw(e.amount); break;       // may push more triggers
                case Op.GainEnergy: Energy += e.amount; break;
            }
        }
    }

    private void Move(Card card, Zone to)
    {
        Zone from = card.Zone;
        if (!_zones[from].Remove(card)) throw new InvalidOperationException($"card {card.Id} is not in {from}");
        _zones[to].Add(card);
        card.Zone = to;
        Moved?.Invoke(card, from, to);
    }

    private void Shuffle(List<Card> cards)                 // Fisher-Yates
    {
        for (int i = cards.Count - 1; i > 0; i--)
        {
            int j = _rng.Next(0, i + 1);                   // upper bound excluded, so j is 0..i
            (cards[i], cards[j]) = (cards[j], cards[i]);
        }
    }
}
```

Holding the card in the `Resolving` zone keeps a draw effect from shuffling the card that is being
played back into the draw pile. `Moved` events carry everything the view needs: card, zones and order.

## Pattern 2: the view plays events

```csharp
using System.Collections;
using System.Collections.Generic;
using UnityEngine;

public class BattleView : MonoBehaviour
{
    [SerializeField] private float moveTime = 0.15f;
    private readonly Queue<(Card card, Zone to)> _moves = new();
    private Battle _battle;
    public bool Busy { get; private set; }                 // input waits for this; the rules do not

    public void Show(Battle battle)
    {
        _battle = battle;
        battle.Moved += (card, _, to) => { _moves.Enqueue((card, to)); if (!Busy) StartCoroutine(Play()); };
    }

    private IEnumerator Play()
    {
        Busy = true;
        while (_moves.Count > 0)
        {
            (Card card, Zone to) = _moves.Dequeue();
            // Find the view object for card.Id and tween it to the anchor of `to`.
            yield return new WaitForSeconds(moveTime);
        }
        Busy = false;
    }
}
```

## Gotchas

- **Play-mode changes stay in the card asset** → code wrote a runtime value (cost reduction, upgrades)
  into the ScriptableObject. Keep it on the `Card` instance.
- **Dragged card snaps back or blocks raycasts** → the card under the pointer receives the drop. Turn off
  `CanvasGroup.blocksRaycasts` while dragging.
- **Hand jitters while a Layout Group and a tween both move the cards** → compute fan positions in code.

- **A card in two zones, or gone** → move done as add-then-remove, or removing by value when two
  copies exist. Give every instance an id and assert the invariant after each action.
- **Draw effect shuffles the played card back in** → the card went to discard before its
  effects resolved. Resolve from a limbo zone (Pattern 1).
- **Triggers loop forever** → A triggers B triggers A. Cap resolution depth (for example 100
  pushes per action), stop with a log line, and add a test for the known loop.
- **Order changes between runs** → triggers collected from a hash map or unordered set. Sort
  by a fixed key (controller, then timestamp) before pushing.
- **Biased shuffle** → sort with a random comparator, or swap with any index instead of
  `0..i`. Use Fisher-Yates; `Random.Range(0, i + 1)` and `rnd.Next(0, i + 1)` exclude the upper bound
  (refs §6).
- **Replays and undo drift** → shuffle uses `UnityEngine.Random`, which particles and AI also
  consume. Give the deck its own seeded generator and save its state.
- **"The shuffle is streaky"** → players misread true randomness. A shuffled deck is already a
  bag randomiser; resist hidden pity rules in deck draws, and add visible tools instead
  (scry, mulligan, retain).
- **Cancelled targeting leaves the board half-changed** → paid before validating. Validate
  cost and targets first, then commit (Pattern 1).
- **Starter deck dies to the first fight or trivialises act 1** → enemy HP set by feel. Size it
  from the bot's measured damage per turn (Core workflow step 7).

## References

- `references/effect-resolution.md`: read when writing the op interpreter, the stack or queue,
  triggers and keywords, targeting and fizzle rules, deckbuilder versus constructed structure,
  shuffle details, or cost curves.

## Related skills

- `unity-scriptableobjects`: card assets and databases. `save-systems`: run and collection saves.
- `game-ui-ux`: hand layout and targeting. Unity's official plugin has `ui-ugui` for the Canvas itself.
- `game-ai`: opponent choice. `game-feel`: card hover, play and hit feedback.
- `unity-addressables`: loading art for hundreds of cards on demand.

## Version notes

- Written for Unity 6.3 LTS.
- Slay the Spire Ironclad starter deck and 2-turn cycle time:
  https://slaythespire.wiki.gg/wiki/Slay_the_Spire_2:Ironclad and
  https://sts2.untapped.gg/en/articles/core-deckbuilding-concepts-in-slay-the-spire
  (the same 10-card starter in the first game and in Slay the Spire 2).
- Balatro blinds and antes: https://balatrowiki.org/w/Blinds_and_Antes.
- Hearthstone hand cap and overdraw: https://hearthstone.wiki.gg/wiki/Hand.
- Magic deck limits: Comprehensive Rules section 100.2 (https://magic.wizards.com/en/rules).
- Hypergeometric figures computed with `math.comb` (60 cards, 4 copies: 39.9% in 7, 52.8% in 10).
