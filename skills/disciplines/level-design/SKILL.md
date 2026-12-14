---
name: level-design
description: >
  Level design for Unity games with checks: player metrics measured from the real controller, key
  and ability gating with a soft-lock check, and pacing as data. Use when laying out a level or
  metroidvania gates, or players get lost or a key sits behind its own door. Not for generation
  (`procedural-gen`), painting tiles (`unity-tilemap-2d`) or jump tuning (`platformer`).
---

# Level design

A level is a sequence of intended experiences delivered through space. The order that works:
measure the character, block out with primitives, check reachability and pacing, get playtest
reports, then dress.

## When to use

- Planning a level's structure: critical path, optional branches, gating order, encounters, and
  where a mechanic is taught versus tested.
- Building a blockout and checking that every required jump and gate is possible.
- Reviewing a level that confuses, bores or soft-locks players.

**Not this skill:** layout generators (`procedural-gen`), jump and movement tuning (`platformer`,
`unity-physics`), enemy behaviour in the space (`game-ai`), camera framing (`camera-systems`).

## Core workflow

1. **Measure the metrics from the game, not from memory.** Read the movement constants from the
   player prefab, then run the jump measurement (pattern 1) to get the real apex, reach and airtime.
   Size every gap, ledge and corridor in those units.
2. **Block out the whole level** at true scale: ProBuilder (`com.unity.probuilder`) or cubes in 3D,
   a plain grey tile in 2D. Use one prefab per blockout piece, so dressing later means swapping
   prefabs, not rebuilding the scene.
3. **Write the room graph** (rooms, exits, what each exit needs, what each room grants) and the beat
   list as ScriptableObjects or plain C# data next to the level. The checks below read them.
4. **Lay the critical path, then the golden path** (the route most players will take), then optional
   branches that rejoin it.
5. **Pace and teach.** Intensity rises in a sawtooth with a rest before each spike. Each mechanic
   appears first where failure is cheap, then under pressure.
6. **Gate with intent** using keys, abilities and one-way drops. Guide with light, leading lines and
   landmarks rather than walls.
7. **Run the checks** (see "Check it"), fix the blockout, and only then ask the user for a playtest
   with specific questions.
8. **Dress last**, and re-run the checks after any geometry change.

## Patterns

### 1. Measure the real jump (PlayMode test)

```csharp
using System.Collections;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.TestTools;

// Let the player controller read movement through this, so tests and replays can drive it.
public interface IMoveInput { float Horizontal { get; } bool JumpHeld { get; } }

public class ScriptedInput : IMoveInput
{
    public float Horizontal { get; set; }
    public bool JumpHeld { get; set; }
}

public abstract class JumpMetricsTest
{
    protected abstract Rigidbody2D SpawnPlayer(IMoveInput input);    // instantiate your player prefab
    protected abstract bool IsGrounded(Rigidbody2D player);

    [UnityTest]
    public IEnumerator MeasureJump()
    {
        var ground = new GameObject("Ground");
        ground.layer = LayerMask.NameToLayer("Default");              // a layer your ground check sees
        ground.AddComponent<BoxCollider2D>().size = new Vector2(500f, 1f);
        var input = new ScriptedInput();
        Rigidbody2D player = SpawnPlayer(input);
        player.position = new Vector2(0f, 3f);

        for (int i = 0; i < 100; i++) yield return new WaitForFixedUpdate();     // land and settle
        input.Horizontal = 1f;
        for (int i = 0; i < 50; i++) yield return new WaitForFixedUpdate();      // full run speed

        Vector2 start = player.position;
        input.JumpHeld = true;
        float apex = 0f;
        int steps = 0;
        bool airborne = false;
        while (steps++ < 500)
        {
            yield return new WaitForFixedUpdate();
            apex = Mathf.Max(apex, player.position.y - start.y);
            if (!IsGrounded(player)) airborne = true;
            else if (airborne) break;                                  // landed at the same height
        }
        Debug.Log($"JUMP apex={apex:F2} reach={player.position.x - start.x:F2} " +
                  $"airtime={steps * Time.fixedDeltaTime:F2}s");
        Object.Destroy(ground);
        Object.Destroy(player.gameObject);
        Assert.IsTrue(airborne, "the player never left the ground");
    }
}
```

The formulas `h = v² / 2g` and `d = runSpeed * 2v / g` are only the ideal arc: fall gravity, air
control, collider width and the fixed step all change it. Size required gaps at about 0.7 of the
measured reach and keep gaps near 0.95 for optional challenges.

### 2. Gating and the critical path (a small graph)

```csharp
using System;
using System.Collections.Generic;
using System.Linq;

[Serializable] public class RoomExit { public string to; public string needs; }   // needs: "" = open
[Serializable] public class Room { public string id; public string grants; public List<RoomExit> exits = new(); }

public static class LevelGraph
{
    // Searches (room, held keys) states, so keys from mutually exclusive one-way branches are never
    // combined. Keys are not consumed and doors do not re-lock. States grow exponentially with the
    // number of keys: fine for hand-built graphs.
    public static bool Reachable(IEnumerable<Room> rooms, string start, string goal)
    {
        Dictionary<string, Room> byId = rooms.ToDictionary(r => r.id);
        var visited = new HashSet<string>();
        var pending = new Stack<(string room, SortedSet<string> keys)>();
        pending.Push((start, new SortedSet<string>()));
        while (pending.Count > 0)
        {
            (string id, SortedSet<string> held) = pending.Pop();
            Room room = byId[id];                                      // throws on a typo in the data
            var keys = new SortedSet<string>(held);
            if (!string.IsNullOrEmpty(room.grants)) keys.Add(room.grants);
            if (!visited.Add(id + "|" + string.Join(",", keys))) continue;
            if (id == goal) return true;
            foreach (RoomExit exit in room.exits)
                if (string.IsNullOrEmpty(exit.needs) || keys.Contains(exit.needs))
                    pending.Push((exit.to, keys));
        }
        return false;
    }
}
```

Exits are one-way: write both directions for a normal door and one for a drop. If the level must
never trap the player, also call `Reachable` from the landing room of every one-way drop, back to a
save or exit.

### 3. Pacing as data, with a check

```csharp
using System;
using System.Collections.Generic;

public enum BeatType { Teach, Combat, Puzzle, Rest, Climax }
[Serializable] public struct Beat { public string room; public BeatType type; public float intensity; }

public static class Pacing
{
    public static List<string> Problems(IReadOnlyList<Beat> beats, float high = 0.7f, int maxHighRun = 2)
    {
        var problems = new List<string>();
        int run = 0;
        for (int i = 0; i < beats.Count; i++)
        {
            Beat b = beats[i];
            run = b.intensity >= high ? run + 1 : 0;
            if (run > maxHighRun) problems.Add($"{b.room}: {run} high-intensity beats in a row");
            if (b.type == BeatType.Climax && (i == 0 || beats[i - 1].type != BeatType.Rest))
                problems.Add($"{b.room}: no rest beat right before the climax");
        }
        if (beats.Count > 0 && beats[0].type != BeatType.Teach)
            problems.Add($"{beats[0].room}: the level does not open with a teach beat");
        return problems;
    }
}
```

Drive spawn density and music intensity from the same table, so the built level matches the plan.

## Check it

1. **Reachability:** an EditMode test calls `Reachable` from start to goal, and from each one-way
   drop's landing room. Any `false` is a soft-lock to fix before anything else.
2. **Metrics:** run pattern 1 after every movement change and compare each required gap and ledge
   with the measured reach.
3. **Pacing:** `Pacing.Problems` is empty, or each remaining line is a deliberate choice.
4. **Playtest by proxy.** Ask the user for specific reports: "Play from the start to the boss once
   without help. Tell me where you were unsure where to go, any jump you failed more than three times,
   any room that felt like a chore, and how long the run took." Fix the blockout, not the art.

## Gotchas

- **Dressing before it plays.** Art on an unvalidated blockout is the most expensive work on the
  layout most likely to change.
- **Metrics from formulas only.** Measure the real controller.
- **Validating connectivity but not order.** A flood fill says every room is connected while the key
  still sits behind its own door.
- **Flat pacing.** Alternate, and put a rest and a save before the climax.
- **Testing a mechanic before teaching it.** The first meeting with a hazard should be safe.
- **Guidance by wall.** Lost players usually need a sightline, light or landmark, not a barrier.
- **One-way drops with no signposting** strand or surprise players.
- **Two people editing one scene** means merge conflicts that cannot be resolved by hand. Split a
  level into additive scenes or prefabs per area, and set up UnityYAMLMerge.
- **Scaled ProBuilder or cube blockouts** with non-uniform scale break child colliders and lightmap
  density when art replaces them. Change mesh size, not transform scale.

## References

- `references/pacing-and-flow.md`: read when shaping the tension curve, designing the
  introduce-develop-twist-test loop for a new mechanic, choosing gating tools, guiding players
  through 2D or 3D space, or running a blockout review.

## Related skills

- `platformer`: jump tuning that produces the metrics; re-measure after it changes.
- `procedural-gen`: generated layouts that complement authored structure.
- `unity-tilemap-2d`: painting the 2D grid; `unity-navmesh`: baking the walkable space.
- `game-ai`: enemies that navigate the space; `camera-systems`: what the player can see.
