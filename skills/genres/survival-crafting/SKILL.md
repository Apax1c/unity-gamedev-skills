---
name: survival-crafting
description: >
  Survival-crafting loops in Unity: gathering, recipes and tech trees, atomic crafting, carry weight,
  spoilage, hunger and temperature, and base building. Use for a Minecraft-, Valheim- or Don't
  Starve-like, crafting that eats materials, or needs that feel like chores. Not for RPG equipment stats
  (`rpg`), terrain generation (`procedural-gen`) or save files (`save-systems`).
---

# Survival crafting

Owns the gather, craft, build and survive loop and the pressure systems around it: needs,
scarcity, logistics and escalating threats. Each tier of tools must open the next tier of
resources; when that ladder breaks, the game turns into chores.

## When to use

- The player gathers resources, crafts tools and structures, manages needs and builds a base
  against rising threats: survival sandbox, crafting game, colony or base builder.
- Tuning needs, recipes, carry limits, spoilage, building rules or raid pacing.

**Not this skill:** weapon and armour stat systems, rarity and affixes (`rpg`); world and
biome generation (`procedural-gen`); save file format and migration (`save-systems`).

## Core workflow

1. **Choose the needs model with the user** (it sets the tone):
   - *Attrition:* an empty bar causes damage. Minecraft: 20 hunger points; at 0 the player loses
     1 HP every 4 s, stopping at 10 HP on Easy and 1 HP on Normal, and it can kill on Hard.
   - *Buff:* food raises maximums instead. Valheim: up to 3 different foods at once, each
     adding max health and stamina for about 10-50 minutes; nobody starves. Better for
     co-op and building-focused games.
2. **Set the clock.** Pick day length (Minecraft: 20 minutes, 10 of them full day) and size
   needs to it: a full hunger bar lasts about 1-2 days of normal activity, thirst drains about
   1.5-2x faster than hunger, warnings appear at 25-30%, and activity (sprint, cold, carrying
   weight) speeds the drain.
3. **Draw the progression ladder** as a graph: resource tier → tool → new node type → station
   → next resource tier. Each step needs one new trip outward from the base.
4. **Define recipes as ScriptableObjects** with a station and tech requirement (Pattern 1), and choose how
   they are discovered: show a recipe once the player has picked up one of its ingredients, so
   the menu teaches the next goal without a wiki.
5. **Set logistics limits:** slots with stack sizes (Minecraft stacks most items to 64), or
   weight (Valheim starts at 300). Storage and crafting from nearby chests relieve them at base.
6. **Pace threats by progress** (bosses killed, tech tier, base size), not by wall-clock time
   alone, and telegraph big raids at least a day ahead.
7. **Check it** in EditMode tests and report the results:
   - every craftable item is reachable from the starting resources through the recipe and tech
     graph, and no recipe needs its own output (or a later tier) to be made;
   - crafting with a full inventory either fits the output or changes nothing;
   - simulated needs: minutes from full to warning and to empty at idle and at sprint, printed
     against the day length;
   - spoilage moves food through each freshness tier at the expected time;
   - save, change one chunk and a container, reload: the change and the contents survive.

## Spoilage

Track freshness per stack (`0..1`, merged as a count-weighted average) and apply tiers.
Don't Starve's tiers are a tested reference: fresh (50-100%) gives full value; stale
(20-50%) gives 2/3 of the hunger, 1/3 of the health and no sanity; spoiled (under 20%) gives
1/2 the hunger, no health and costs 10 sanity, then the item rots. Cooking halves the spoilage
so far. Cold storage slows the clock. Show the tier on the icon.

## Pattern 1: atomic crafting

```csharp
using System;
using System.Collections.Generic;
using UnityEngine;

[CreateAssetMenu(menuName = "Game/Resource Item")]
public class CraftItem : ScriptableObject { public string id; public int maxStack = 64; public float weight = 1f; }

[Serializable] public struct ItemAmount { public CraftItem item; public int count; }

[CreateAssetMenu(menuName = "Game/Recipe")]
public class Recipe : ScriptableObject
{
    public List<ItemAmount> inputs = new();
    public ItemAmount output;
    public string station, tech;                           // empty = none needed
}

public enum CraftResult { Ok, Locked, WrongStation, MissingMaterials, NoRoom }

public sealed class Inventory
{
    private ItemAmount[] _slots;                           // item null = empty slot
    public event Action Changed;
    public Inventory(int slots) => _slots = new ItemAmount[slots];

    public int Count(CraftItem item) => Count(_slots, item);

    public bool TryAdd(CraftItem item, int count)          // all of it, or nothing
    {
        ItemAmount[] copy = (ItemAmount[])_slots.Clone();
        if (!Add(copy, item, count)) return false;
        Commit(copy);
        return true;
    }

    public CraftResult TryCraft(Recipe recipe, ISet<string> tech, string station)
    {
        if (!string.IsNullOrEmpty(recipe.tech) && !tech.Contains(recipe.tech)) return CraftResult.Locked;
        if (!string.IsNullOrEmpty(recipe.station) && recipe.station != station) return CraftResult.WrongStation;
        ItemAmount[] copy = (ItemAmount[])_slots.Clone();
        foreach (ItemAmount input in recipe.inputs)
            if (!Remove(copy, input.item, input.count)) return CraftResult.MissingMaterials;
        if (!Add(copy, recipe.output.item, recipe.output.count)) return CraftResult.NoRoom;     // freed slots count
        Commit(copy);
        return CraftResult.Ok;
    }

    private void Commit(ItemAmount[] slots) { _slots = slots; Changed?.Invoke(); }

    private static int Count(ItemAmount[] slots, CraftItem item)
    {
        int n = 0;
        foreach (ItemAmount s in slots) if (s.item == item) n += s.count;
        return n;
    }

    private static bool Remove(ItemAmount[] slots, CraftItem item, int count)
    {
        if (Count(slots, item) < count) return false;
        for (int i = slots.Length - 1; i >= 0 && count > 0; i--)
        {
            if (slots[i].item != item) continue;
            int take = Mathf.Min(count, slots[i].count);
            count -= take;
            slots[i].count -= take;
            if (slots[i].count == 0) slots[i].item = null;
        }
        return true;
    }

    private static bool Add(ItemAmount[] slots, CraftItem item, int count)
    {
        for (int pass = 0; pass < 2; pass++)               // top up existing stacks, then use empty slots
            for (int i = 0; i < slots.Length && count > 0; i++)
            {
                if (pass == 0 ? slots[i].item != item : slots[i].item != null) continue;
                int put = Mathf.Min(count, item.maxStack - slots[i].count);
                slots[i] = new ItemAmount { item = item, count = slots[i].count + put };
                count -= put;
            }
        return count == 0;
    }
}
```

`TryCraft` works on a copy and swaps it in only on success, so there is no state in which the inputs are
gone and the output is missing. In multiplayer run it on the server only.

## Gotchas

- **One GameObject per tree and rock** → tens of thousands of objects with colliders. Draw them instanced
  by chunk and create an interactive prefab only near the player.
- **Runtime building breaks the NavMesh** → rebuild only the changed area (`NavMeshSurface.UpdateNavMesh`)
  or use carving `NavMeshObstacle`s on walls.

- **Inputs consumed, nothing crafted** → output added after removal into a full bag, or an
  exception between the two steps. Check space including freed slots first (Pattern 1); if
  "drop on the ground" is the rule, do it inside the same step.
- **Needs feel like chores** → bars that drain fast with small refills. Fewer, larger meals,
  meal variety that rewards effort, or the buff model.
- **Instant deaths from needs** → binary failure. Warn, then attrition with time to recover.
- **Map stripped, players quit** → no regrowth. Respawn nodes on a timer or when the player is
  far away, and keep rare nodes scarce near base so exploration stays the answer.
- **Inventory always full** → weight or slots with no base-side relief. Add storage, crafting
  from nearby containers and a deposit-all action.
- **Mid-game stalls** → a tier needs a resource with no hint where to find it. Every tier's key
  resource must be visible or hinted before the player needs it.
- **Spoilage doubles or resets when stacks merge** → freshness kept per item but merged by
  taking the newest. Merge by count-weighted average.
- **Needs drain differently on fast machines** → per-frame decay without `Time.deltaTime`.
  Tick needs on the game clock, once per second is enough.
- **Huge, slow saves or lost bases** → saving the whole world each time. Save changed chunks
  and structures incrementally, autosave on sleep or day rollover, never mid-combat
  (`save-systems`).

## References

- `references/needs-and-crafting.md`: read when writing the needs model and thresholds, the
  tech tree as a graph, multi-step recipe chains, gather and respawn rules, build placement
  and stability, threat escalation or incremental world saves.

## Related skills

- `rpg`: gear stats and loot rarity. `procedural-gen`: biomes and resource placement.
- `save-systems`: versioning and atomic writes. `game-ai`: creatures and raiders.
- `game-ui-ux`: inventory, crafting menu and needs HUD. `unity-tilemap-2d`: 2D build grids.
- `unity-addressables`: streaming a large world. `performance-optimization`: thousands of props.

## Version notes

- Written for Unity 6.3 LTS.
- Minecraft hunger (20 points, starvation 1 HP per 4 s, difficulty floors 10/1/0 HP):
  https://minecraft.wiki/w/Food and https://minecraft.wiki/w/Damage. Day length 24,000
  ticks = 20 minutes: https://minecraft.wiki/w/Daylight_cycle.
- Don't Starve freshness tiers and cooking halving spoilage: https://dontstarve.wiki.gg/wiki/Food.
- Valheim: 3 food slots adding max health and stamina, base carry weight 300 (community
  guides, for example https://eip.gg/valheim/guides/carry-weight).
- Pacing ratios (bar length in days, thirst versus hunger, warning thresholds) are design
  starting points.
