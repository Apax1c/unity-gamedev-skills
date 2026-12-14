---
name: rpg
description: >
  RPG progression and combat numbers in Unity: stats with a modifier stack, XP curves, damage formulas,
  items and equipment (slots, rarity, affixes) and quests as ScriptableObject data. Use for a JRPG or
  Diablo-style looter, or stats that are wrong after unequipping. Not for crafting and carry weight
  (`survival-crafting`), dialogue (`dialogue-systems`) or save files (`save-systems`).
---

# RPG

Owns the numbers that make a character grow: stats, levels, damage, items and quests. Design by
target outcomes (minutes per level, hits to kill), then derive formulas and tables from them,
and check the tables with a script before anyone plays.

## When to use

- Character progression, combat math, item and equipment systems, loot rarity, quest tracking.
- Symptoms: buff or gear removal leaves the wrong stats, defense stacking makes enemies
  immune, damage numbers explode late, players out-level content, loot is all "+1%".

**Not this skill:** gathering, crafting recipes, stack limits, weight and spoilage
(`survival-crafting`); conversation trees and barks (`dialogue-systems`); save file format and
migration (`save-systems`); permadeath runs (`roguelike`).

## Core workflow

1. **Read what exists:** stat names, item data, enemy tables, the content format
   (ScriptableObjects, JSON, a spreadsheet import). Keep the project's names.
2. **Set pacing targets** and get the user to confirm them: level cap, total hours to cap,
   and minutes per level at a few points. Starting point: about 3-5 minutes per level for the
   first five levels, rising to 30-60 minutes near the cap.
3. **Derive the XP table** from those minutes: `xp_to_next(L) = expected_xp_per_minute(L) *
   minutes_for_level(L)`, where XP per minute comes from the enemies and quests at that
   level. A bare formula such as `100 * L^2` is a fine first fill, but tune against minutes.
4. **Pick one damage family** (below) and set hit targets at equal level: a normal enemy dies
   in 2-4 player hits, the player survives 5-8 normal hits, a boss takes 25-60 hits.
5. **Build stats as base plus a modifier stack** (Pattern 1); items push modifiers.
6. **Define item rarity and affixes** with item level tied to the source's level.
7. **Check it.** Write an EditMode test that prints one row per level (player HP,
   damage, hits to kill a same-level enemy, hits to survive, minutes to next level) and fails
   when a row leaves the targets. Add a test that equips and unequips every item and asserts
   derived stats return exactly to their old values. Run both and report the table's outliers.

## Formulas that hold up

| Choice | Default | Why |
|--------|---------|-----|
| Damage vs defense | ratio: `dmg * K / (K + def)`, K = the defense that should halve damage | each defense point adds the same effective HP (1/K of HP), so defense never makes anyone immune; League of Legends uses K = 100 |
| Subtractive alternative | `max(1, atk - def)` | crisp at small numbers, but stacking defense quickly zeroes damage |
| Resist caps | percentage resists capped (Path of Exile: 75% by default) | stacked percentages reach 100% otherwise |
| Variance | ±10% | wider makes hits-to-kill unpredictable |
| Crit | 5% base chance, 1.5-2x damage | crit builds need room to grow |
| Type multipliers | 0.5 / 1 / 2 | clear tells; stack dual types multiplicatively (0.25-4) |
| XP curve | cubic total XP (Pokemon "Medium Fast": total XP to reach level n is n^3) or a minutes-based table | early levels fast, late ones long |
| Rarity weights | common 60, uncommon 25, rare 10, epic 4, legendary 1 | with a pity counter for the top tier if drops gate progress |
| Item level | the level of the monster or chest that dropped it | keeps loot useful while levelling |

Round once at the end of the damage formula. Sum percentage modifiers of the same kind
(+20% and +30% = +50%); multiply only across deliberately separate layers.

## Pattern 1: base stats plus a modifier stack

```csharp
using System;
using System.Collections.Generic;
using UnityEngine;

public enum StatId { MaxHp = 0, Attack = 1, Defense = 2, CritChance = 3, Speed = 4 }        // append only
public enum ModKind { Flat = 0, Percent = 1, More = 2 }

[Serializable]
public struct StatMod
{
    public StatId stat;
    public ModKind kind;
    public float value;                                    // Percent and More: 0.2 = +20%
}

public sealed class StatBlock
{
    private readonly Dictionary<StatId, float> _base = new();        // the only stored truth
    private readonly List<(StatMod mod, object source)> _mods = new();
    private readonly Dictionary<StatId, float> _cache = new();
    public event Action Changed;

    public void SetBase(StatId stat, float value) { _base[stat] = value; Invalidate(); }

    public void Add(object source, IEnumerable<StatMod> mods)        // source: item instance, buff, skill
    {
        foreach (StatMod m in mods) _mods.Add((m, source));
        Invalidate();
    }

    public void RemoveFrom(object source) { _mods.RemoveAll(m => ReferenceEquals(m.source, source)); Invalidate(); }

    public float this[StatId stat]
    {
        get
        {
            if (_cache.TryGetValue(stat, out float cached)) return cached;
            float flat = _base.GetValueOrDefault(stat), percent = 0f, more = 1f;
            foreach ((StatMod m, _) in _mods)
            {
                if (m.stat != stat) continue;
                if (m.kind == ModKind.Flat) flat += m.value;
                else if (m.kind == ModKind.Percent) percent += m.value;        // +20% and +30% = +50%
                else more *= 1f + m.value;                                     // rare, separate layer
            }
            float value = flat * (1f + percent) * more;
            value = stat == StatId.CritChance ? Mathf.Clamp(value, 0f, 0.5f) : Mathf.Max(0f, value);
            return _cache[stat] = value;
        }
    }

    private void Invalidate() { _cache.Clear(); Changed?.Invoke(); }
}
```

When max HP changes, decide whether current HP keeps its value or its ratio, and apply the
same rule everywhere; otherwise swapping gear becomes a free heal.

`Mathf.RoundToInt` rounds halves to even (2.5 becomes 2). For damage numbers that players check by hand,
use `Mathf.FloorToInt(x + 0.5f)`.

## Gotchas

- **Every sword shares one durability** → item state written into the ScriptableObject. The asset is the
  definition; an `ItemInstance` holds rolls, durability and a unique id.
- **Saved items vanish after a rename** → the save stores an asset name or index. Store a stable string id
  and resolve it through a database asset.

- **Stats wrong after a buff ends or gear comes off** → the buff edited base stats, or the
  modifier was removed by value instead of by source. Remove by source id (Pattern 1).
- **Unequip and re-equip heals to full** → current HP reset to the new max. Keep absolute HP
  (clamped) or the ratio, one rule for all cases.
- **Enemies become immune** → subtractive formula or uncapped percentage resists. Use the
  ratio formula or cap resists.
- **Late-game numbers explode** → exponential XP or damage growth with multiplicative
  modifiers stacking. Sum modifiers within a layer; check the per-level table.
- **Players out-level everything, or grind** → XP only from kills. Give quest XP sized to the
  minutes target so the critical path keeps the player near the content's level.
- **Progression feels pointless** → enemies scaled fully to the player's level. Scale within
  regional bands, or scale only part of the stats, so growth is visible.
- **Loot feels flat** → affix rolls with tiny ranges or too many affix types per item. Fewer,
  larger affixes per rarity tier read better.
- **Quest breaks on reload** → only "completed" is saved. Save quest state and objective
  counters (`save-systems`).
- **Displayed numbers disagree with combat** → UI rounds differently from the formula. Format
  from the same rounded value the combat code uses.

## References

- `references/stats-combat-quests.md`: read when writing the stat block and modifier layers,
  the two damage families in code, XP curve variants, turn-based versus ATB timelines, item and
  equipment data shapes, or the quest state model.

## Related skills

- `unity-scriptableobjects`: items, enemies and quests as assets. `save-systems`: characters by id.
- `dialogue-systems`: conversations gated on quest state. `game-ai`: enemy behaviour.
- `roguelike`: its energy scheduler is the base of CTB and ATB turn order.
- `game-ui-ux`: inventory and character screens.

## Version notes

- Written for Unity 6.3 LTS.
- League of Legends armor multiplier 100 / (100 + armor) and linear effective HP:
  https://wiki.leagueoflegends.com/en-us/Armor.
- Pokemon experience groups (Medium Fast = n^3, 1,000,000 XP at level 100):
  https://bulbapedia.bulbagarden.net/wiki/Experience.
- Path of Exile default maximum resistance 75%: https://www.poewiki.net/wiki/Resistance.
- Pacing minutes, hits-to-kill bands and rarity weights are design starting points, not
  measured from a specific game.
