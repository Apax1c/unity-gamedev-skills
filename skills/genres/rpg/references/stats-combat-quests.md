# RPG stats, combat and quests (depth)

Treat every number as a starting point to tune against playtests.

Contents:
1. Attributes and derived stats
2. Damage formulas
3. Levelling curves
4. Turn-based and action timelines
5. Items and equipment
6. Quests
7. Tests

## 1. Attributes and derived stats

Keep attributes (strength, vitality) apart from combat stats (max HP, attack). Levelling changes the
attributes; a pure function turns them into base values for the `StatBlock` in `SKILL.md`:

```csharp
public static void ApplyAttributes(StatBlock stats, int strength, int agility, int vitality)
{
    stats.SetBase(StatId.MaxHp, 20 + vitality * 8);
    stats.SetBase(StatId.Attack, strength * 2);
    stats.SetBase(StatId.Defense, vitality + agility * 0.5f);
    stats.SetBase(StatId.CritChance, 0.05f + agility * 0.005f);
    stats.SetBase(StatId.Speed, agility);
}
```

The order is fixed: base, flat, summed percent, separate "more" layers, clamp. Summing percents keeps
growth linear. Multiplying them compounds and runs away when many buffs stack.

## 2. Damage formulas

| | Subtractive | Ratio |
|---|---|---|
| Formula | `max(1, attack - defense)` | `attack * K / (K + defense)` |
| Feel | crisp and tactical at small numbers | smooth at any scale |
| Risk | stacked defense makes hits trivial | defense never feels like a wall |

```csharp
using UnityEngine;

public readonly struct DamageResult
{
    public readonly int Amount; public readonly bool Crit;
    public DamageResult(int amount, bool crit) { Amount = amount; Crit = crit; }
}

public static class DamageFormula
{
    public const float K = 100f;                           // the defense that halves damage

    public static DamageResult Roll(StatBlock attacker, StatBlock defender, float skill, float typeMultiplier, System.Random rng)
    {
        float damage = attacker[StatId.Attack] * skill * K / (K + defender[StatId.Defense]);
        damage *= 0.9f + 0.2f * (float)rng.NextDouble();   // +-10%
        bool crit = rng.NextDouble() < attacker[StatId.CritChance];
        if (crit) damage *= 1.5f;
        damage *= typeMultiplier;                          // 0.5, 1 or 2
        return new DamageResult(Mathf.Max(1, Mathf.FloorToInt(damage + 0.5f)), crit);       // round once
    }
}
```

Pass the generator in. Tests and replays need the same rolls, and tools can average thousands of them.

## 3. Levelling curves

| Curve | XP to the next level | Feel |
|---|---|---|
| Linear | `base * level` | gentle |
| Quadratic | `base * level²` | classic |
| Exponential | `base * 1.2..1.5^level` | steep; walls late |
| Minutes-based | `expected XP per minute * target minutes` | what you actually want; needs the enemy table |

An `AnimationCurve` is hard to read past 20 levels and impossible to review in a diff. Use a table asset
(`int[] xpToNext`) that an Editor script fills from the formula, so designers can override single rows.

Grant several level-ups from one large reward in a loop, carry the remainder, and raise one event per
level.

## 4. Turn-based and action timelines

| | Turn-based | Action |
|---|---|---|
| Time | pauses to choose | real time |
| Order | speed stat or a filling gauge (ATB) | cooldowns and animation timing |
| Build with | the scheduler in `roguelike` | `unity-animation` events, `unity-physics` hitboxes |

In a turn-based battle resolve the whole action in data first, then play animations from the result. If
the damage is applied by an animation event, a skipped or interrupted clip loses the hit.

## 5. Items and equipment

```csharp
using System;
using System.Collections.Generic;
using System.Linq;
using UnityEngine;

public enum EquipSlot { None = 0, Weapon = 1, Head = 2, Body = 3, Ring = 4 }

[CreateAssetMenu(menuName = "Game/Item")]
public class ItemDefinition : ScriptableObject
{
    public string id;                                      // "iron_sword": stable, saved, never renamed
    public string nameKey;
    public Sprite icon;
    public EquipSlot slot;
    public int maxStack = 1;
    public List<StatMod> mods = new();
}

public sealed class ItemInstance                           // one item in this save
{
    public readonly ItemDefinition Def;
    public readonly Guid Id = Guid.NewGuid();
    public readonly List<StatMod> Rolled = new();          // affixes rolled on drop
    public ItemInstance(ItemDefinition def) => Def = def;
    public IEnumerable<StatMod> Mods => Def.mods.Concat(Rolled);
}

public sealed class Equipment
{
    private readonly Dictionary<EquipSlot, ItemInstance> _slots = new();
    private readonly StatBlock _stats;
    public Equipment(StatBlock stats) => _stats = stats;

    public ItemInstance Equip(ItemInstance item)           // returns the replaced item
    {
        if (item.Def.slot == EquipSlot.None) throw new ArgumentException($"{item.Def.id} is not equipment");
        ItemInstance old = Unequip(item.Def.slot);
        _slots[item.Def.slot] = item;
        _stats.Add(item, item.Mods);
        return old;
    }

    public ItemInstance Unequip(EquipSlot slot)
    {
        if (!_slots.Remove(slot, out ItemInstance item)) return null;
        _stats.RemoveFrom(item);                           // exactly this item, whatever it rolled
        return item;
    }
}
```

When max HP changes, keep the absolute HP (clamped) or the ratio. Use one rule everywhere, or swapping
gear becomes a free heal. Save `id`, the rolled affixes and the stack count; never the asset itself.

## 6. Quests

Definitions are assets; progress is data in the save.

```csharp
using System;
using System.Collections.Generic;
using UnityEngine;

public enum QuestState { Available = 0, Active = 1, Complete = 2, TurnedIn = 3 }

[Serializable] public struct Objective { public string eventId; public int needed; }       // "kill:rat", 5

[CreateAssetMenu(menuName = "Game/Quest")]
public class QuestDefinition : ScriptableObject
{
    public string id;
    public List<Objective> objectives = new();
    public int xp, gold;
}

[Serializable]
public sealed class QuestProgress                          // saved
{
    public string questId;
    public QuestState state;
    public int[] counts = Array.Empty<int>();

    public void Start(QuestDefinition def) { questId = def.id; counts = new int[def.objectives.Count]; state = QuestState.Active; }

    // Gameplay reports facts ("kill:rat"); it does not know which quests listen.
    public bool Report(QuestDefinition def, string eventId, int amount = 1)
    {
        if (state != QuestState.Active) return false;
        bool changed = false, done = true;
        for (int i = 0; i < counts.Length; i++)
        {
            Objective o = def.objectives[i];
            if (o.eventId == eventId && counts[i] < o.needed) { counts[i] = Mathf.Min(o.needed, counts[i] + amount); changed = true; }
            done &= counts[i] >= o.needed;
        }
        if (done) state = QuestState.Complete;
        return changed;
    }
}
```

"Collect" objectives must look at the current inventory when the quest starts, or items the player
already has do not count. Turn in once: set the state before granting the rewards.

## 7. Tests

```csharp
using System.Collections.Generic;
using NUnit.Framework;
using UnityEngine;

public class RpgTests
{
    [Test]
    public void EquippingAndUnequippingRestoresEveryStat()
    {
        var stats = new StatBlock();
        stats.SetBase(StatId.Attack, 10f);
        var equipment = new Equipment(stats);
        var sword = ScriptableObject.CreateInstance<ItemDefinition>();
        sword.slot = EquipSlot.Weapon;
        sword.mods = new List<StatMod> { new() { stat = StatId.Attack, kind = ModKind.Flat, value = 5f },
                                         new() { stat = StatId.Attack, kind = ModKind.Percent, value = 0.2f } };
        ItemInstance a = new(sword), b = new(sword);       // two copies of one definition
        equipment.Equip(a);
        Assert.AreEqual(18f, stats[StatId.Attack], 0.001f);
        Assert.AreSame(a, equipment.Equip(b));
        Assert.AreEqual(18f, stats[StatId.Attack], 0.001f);
        equipment.Unequip(EquipSlot.Weapon);
        Assert.AreEqual(10f, stats[StatId.Attack]);
    }

    [Test]
    public void DefenseEqualToKHalvesDamage()
    {
        StatBlock attacker = new(), defender = new();
        attacker.SetBase(StatId.Attack, 1000f);
        defender.SetBase(StatId.Defense, DamageFormula.K);
        var rng = new System.Random(1);
        double total = 0;
        for (int i = 0; i < 5000; i++) total += DamageFormula.Roll(attacker, defender, 1f, 1f, rng).Amount;
        Assert.AreEqual(500, total / 5000, 5);
    }
}
```

Add the per-level balance table here too: loop over the levels, print HP, damage, hits to kill and
minutes to the next level, and assert the bands.
