# Survival needs, crafting trees and building (depth)

Numbers are starting points to tune.

Contents:
1. Needs model
2. Spoilage
3. Progression graph and its check
4. Gathering and respawn
5. Base building
6. Threat escalation
7. Saving a large world
8. Tests

## 1. Needs model

Each need is a value in 0..1 that decays over time and has graded consequences.

| Need | Decays from | At zero | Restored by |
|------|-------------|---------|-------------|
| Hunger | time, activity | HP attrition | eating |
| Thirst | time, 1.5-2x faster than hunger | HP attrition | drinking |
| Temperature | ambient, wetness, night | HP attrition when too cold or hot | fire, shelter, clothing |
| Stamina | sprinting, work | cannot sprint or attack | rest |

```csharp
using System;
using UnityEngine;

[Serializable]
public sealed class Need
{
    public float secondsToEmpty = 1800f;                   // at idle: size it to the day length
    [Range(0f, 1f)] public float warnAt = 0.3f;
    [Range(0f, 1f)] public float value = 1f;

    public event Action<bool> Warning;                     // HUD: show or hide
    public event Action Starving;                          // once per attrition step

    private float _attrition;

    public void Tick(float dt, float activity = 1f, float attritionInterval = 4f)      // 1 idle, 2 sprint
    {
        bool warned = value <= warnAt;
        value = Mathf.Max(0f, value - dt / secondsToEmpty * activity);
        if (value <= warnAt != warned) Warning?.Invoke(!warned);
        if (value > 0f) { _attrition = 0f; return; }
        for (_attrition += dt; _attrition >= attritionInterval; _attrition -= attritionInterval) Starving?.Invoke();
    }

    public void Restore(float amount)
    {
        bool warned = value <= warnAt;
        value = Mathf.Clamp01(value + amount);
        if (warned && value > warnAt) Warning?.Invoke(false);
    }
}
```

When the player sleeps, tick once with the skipped time instead of speeding up `Time.timeScale`.

## 2. Spoilage

Do not tick every food item. Store the game time at which the stack was fresh and compute the rest:

```csharp
public struct Freshness
{
    public double SpoilsAt;                                // game time, saved
    public float Lifetime;                                 // seconds from fresh to rotten

    public float Remaining(double now) => UnityEngine.Mathf.Clamp01((float)((SpoilsAt - now) / Lifetime));

    public static Freshness Merge(Freshness a, int countA, Freshness b, int countB) => new()
    {
        Lifetime = a.Lifetime,
        SpoilsAt = (a.SpoilsAt * countA + b.SpoilsAt * countB) / (countA + countB),     // weighted average
    };
}
```

Moving a stack into cold storage rescales the remaining time: `SpoilsAt = now + (SpoilsAt - now) * 4`.

## 3. Progression graph and its check

Progression is a graph: resource tier, tool, new node type, station, next tier. Each step needs one new
trip outward. This check finds recipes that can never be made:

```csharp
using System.Collections.Generic;
using System.Linq;

public static class RecipeGraph
{
    // `gatherable(owned)` returns what the player can collect with the items and stations owned so far.
    public static HashSet<string> Reachable(IEnumerable<Recipe> recipes,
                                            System.Func<HashSet<string>, IEnumerable<string>> gatherable)
    {
        var owned = new HashSet<string>();
        int before;
        do
        {
            before = owned.Count;
            owned.UnionWith(gatherable(owned));
            foreach (Recipe r in recipes)
                if ((string.IsNullOrEmpty(r.station) || owned.Contains(r.station)) && r.inputs.All(i => owned.Contains(i.item.id)))
                    owned.Add(r.output.item.id);
        }
        while (owned.Count > before);
        return owned;                                      // anything missing is unreachable
    }
}
```

Refining before assembly (log to plank, ore to ingot, then plank and nails to a wall) adds depth without
more raw resources. Show a recipe once the player has picked up one of its ingredients.

## 4. Gathering and respawn

- Nodes need a minimum tool tier and have a weighted drop table (`procedural-gen`). A weak tool gives a
  clear "clink" and no yield, never silence.
- Respawn by timer, or when the player is far away. Store only the time it was gathered.
- Scarcity near the base pushes exploration outward.

## 5. Base building

```csharp
using UnityEngine;

public class BuildPreview : MonoBehaviour
{
    [SerializeField] private Vector3 halfExtents = new(0.95f, 0.95f, 0.95f);      // slightly inside one cell
    [SerializeField] private float cell = 2f, reach = 8f;
    [SerializeField] private LayerMask ground, blockers;   // blockers: structures, characters, props
    [SerializeField] private Renderer ghost;
    private MaterialPropertyBlock _tint;

    public bool Valid { get; private set; }

    private void Awake() => _tint = new MaterialPropertyBlock();

    public void Aim(Ray ray)
    {
        Valid = false;
        if (!Physics.Raycast(ray, out RaycastHit hit, reach, ground, QueryTriggerInteraction.Ignore)) return;
        Vector3 p = hit.point;
        transform.position = new Vector3(Mathf.Round(p.x / cell) * cell, p.y + halfExtents.y + 0.05f, Mathf.Round(p.z / cell) * cell);
        Valid = !Physics.CheckBox(transform.position, halfExtents, transform.rotation, blockers, QueryTriggerInteraction.Ignore);
        _tint.SetColor("_BaseColor", Valid ? new Color(0f, 1f, 0f, 0.4f) : new Color(1f, 0f, 0f, 0.4f));
        ghost.SetPropertyBlock(_tint);
    }
}
```

On confirm, check `Valid` again, take the cost and place the structure as one step. Pieces snap to the
sockets of their neighbours; a support rule (distance to the ground through connected pieces) adds depth
and cost, so add it only when it serves the fantasy. Merge finished structures by chunk for rendering.

## 6. Threat escalation

Day for gathering, night for defense. Ramp by progress (tech tier, bosses, base size), not only by days,
so a slow player is not punished. Announce a large raid at least a day ahead. New threats should arrive
about when the player unlocks the answer to them.

## 7. Saving a large world

Regenerate the base world from its seed and save only the differences, per chunk: gathered nodes,
structures, containers. Write a chunk when it unloads or on autosave, if it changed. Autosave when the
player sleeps or the day changes, never mid-combat, and serialize off the main thread. File format,
versioning and atomic writes are in `save-systems`.

## 8. Tests

```csharp
using System.Collections.Generic;
using System.Linq;
using NUnit.Framework;
using UnityEngine;

public class CraftingTests
{
    private static CraftItem Item(string id, int stack = 10)
    {
        var item = ScriptableObject.CreateInstance<CraftItem>();
        (item.id, item.maxStack) = (id, stack);
        return item;
    }

    private static Recipe Make(CraftItem output, int count, string station, params (CraftItem item, int n)[] inputs)
    {
        var recipe = ScriptableObject.CreateInstance<Recipe>();
        recipe.inputs = inputs.Select(i => new ItemAmount { item = i.item, count = i.n }).ToList();
        recipe.output = new ItemAmount { item = output, count = count };
        recipe.station = station;
        return recipe;
    }

    [Test]
    public void CraftingIntoAFullBagEitherFitsOrChangesNothing()
    {
        CraftItem wood = Item("wood"), axe = Item("axe", 1);
        var none = new HashSet<string>();
        var bag = new Inventory(1);
        Assert.IsTrue(bag.TryAdd(wood, 5));
        Assert.IsFalse(bag.TryAdd(axe, 1));
        Assert.AreEqual(CraftResult.NoRoom, bag.TryCraft(Make(axe, 1, "", (wood, 3)), none, ""));
        Assert.AreEqual(5, bag.Count(wood));
        Assert.AreEqual(CraftResult.Ok, bag.TryCraft(Make(axe, 1, "", (wood, 5)), none, ""));          // frees the slot
        Assert.AreEqual(1, bag.Count(axe));
        Assert.AreEqual(0, bag.Count(wood));
    }

    [Test]
    public void AnUnreachableRecipeIsFound()
    {
        CraftItem wood = Item("wood"), bench = Item("bench"), ore = Item("ore"), pick = Item("pick"), ingot = Item("ingot");
        var recipes = new[] { Make(bench, 1, "", (wood, 4)), Make(pick, 1, "bench", (wood, 2), (ingot, 1)), Make(ingot, 1, "bench", (ore, 1)) };
        HashSet<string> got = RecipeGraph.Reachable(recipes, owned => owned.Contains("pick") ? new[] { "wood", "ore" } : new[] { "wood" });
        Assert.IsTrue(got.Contains("bench"));
        Assert.IsFalse(got.Contains("pick"), "the pick needs ore, and ore needs the pick");
    }

    [Test]
    public void AFullBarEmptiesOnScheduleAndWarnsOnce()
    {
        var hunger = new Need { secondsToEmpty = 100f };
        int warnings = 0, hits = 0;
        hunger.Warning += on => warnings += on ? 1 : 0;
        hunger.Starving += () => hits++;
        for (int i = 0; i < 1090; i++) hunger.Tick(0.1f);
        Assert.AreEqual(0f, hunger.value);
        Assert.AreEqual(1, warnings);
        Assert.AreEqual(2, hits);                          // 9 s of starvation at one hit per 4 s
    }
}
```
