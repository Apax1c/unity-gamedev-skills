---
name: tower-defense
description: >
  Tower defense games in Unity: lane and maze pathing, wave pacing, targeting priorities, armoured and
  flying counters and the gold economy, with a wave-curve checker. Use for a Bloons- or Kingdom
  Rush-like, late waves that are impossible or trivial, or one dominant tower. Not for pathfinding code
  (`game-ai`) or survival base building (`survival-crafting`).
---

# Tower defense

Owns the TD loop: paths, waves, towers, targeting and the economy that links them. The core
balance question is whether the DPS the player can afford keeps pace with the HP each wave
sends, so design both curves together and check them with the script before playtesting.

## When to use

- Towers attack waves on their own, the player spends earned currency to build, upgrade and
  sell, and leaks cost lives. Includes lane defense, mazing TD and TD-action hybrids.
- Balancing waves and economy, choosing targeting modes, adding enemy types, fixing pathing.

**Not this skill:** the player shoots directly (`fps-shooter`); free-form base building with
needs (`survival-crafting`); the A* or flow-field code itself (`game-ai`).

## Core workflow

1. **Pick the map model:** fixed lanes (most TDs; full control of pacing), maze (towers shape
   the path; needs placement validation) or open field with flow fields (large crowds).
2. **Write towers, enemies and waves as ScriptableObjects.** Each tower has a role (single-target DPS,
   splash, slow, anti-air, armour pierce, support) and each enemy type exists to counter one
   lazy build: fast (beats slow single-target), armoured (beats rapid low-damage), flying
   (skips ground-only), swarm (beats single-target), boss (HP spike), regenerating or shielded
   (punish slow DPS).
3. **Set the curves:** enemy HP per wave grows geometrically (start near 1.12-1.18x per wave)
   and income grows from bounty growth plus enemy count. The two compound against each other,
   so small changes matter: in the script's example, HP growth 1.15 holds for 30 waves while
   1.25 walls by wave 2.
4. **Run the curve check** (path relative to this skill folder):
   `python scripts/td_curve_check.py waves.json`. It buys a reference tower with all gold
   before each wave and prints each wave's pressure (needed DPS / owned DPS x efficiency).
   Errors are walls (pressure above 1.0); warnings are runs of trivial waves. Aim for 0.6-0.95
   with breathers between spikes. `--help` shows the spec format; `--json` for tooling.
5. **Pace the session:** a short build phase between waves, a next-wave preview, an early-call
   bonus for confident players and a 2-3x fast-forward toggle.
6. **Check it.** Run the curve check and these tests, then report the numbers:
   - a fast enemy (speed x 10) on a path with sharp corners keeps its total travel time within
     one tick of `path_length / speed` (refs §1);
   - maze maps: every placement that would cut the spawn or any walking enemy off from the goal
     is refused (refs §1);
   - targeting "first" picks the enemy with the most path progress even when another is
     closer to the tower.

## Economy rules

| Lever | Start here | Why |
|-------|-----------|-----|
| Wave 1 | beatable with starting gold at pressure about 0.5-0.7 | the first wave teaches, it does not test |
| Kill bounty | most income early; wave-clear bonus grows later | late income should reward survival, not farming |
| Leaks | cost lives and the bounty | otherwise leaking can be optimal |
| Sell refund | 50-80% of money spent | repositioning possible, never free |
| Interest | optional, capped | rewards saving but snowballs |
| Upgrades | competitive gold-per-DPS with new towers, with diminishing tiers | "tall" and "wide" both viable |
| Early call | gold bonus scaled by time skipped | speeds the game for experts |
| Targeting | per tower: first (default), last, strongest, weakest, closest | changes play more than raw stats |

## Pattern 1: wave data

```csharp
using System;
using System.Collections.Generic;
using UnityEngine;

[CreateAssetMenu(menuName = "Game/TD Enemy")]
public class EnemyData : ScriptableObject
{
    public float hp = 40f, speed = 2f;
    [Range(0f, 0.9f)] public float armor;                  // share of damage removed
    public int bounty = 6, lives = 1;
    public bool flying;
}

[Serializable] public struct WaveGroup { public EnemyData enemy; public int count; public float spacing, delay; }

[CreateAssetMenu(menuName = "Game/TD Wave")]
public class WaveData : ScriptableObject { public List<WaveGroup> groups = new(); public int clearBonus = 30; }

public sealed class WaveSpawner
{
    private readonly List<(float time, EnemyData enemy)> _queue = new();
    private int _next;
    private float _clock;
    public bool Finished => _next >= _queue.Count;

    public WaveSpawner(WaveData wave)                      // groups run one after another
    {
        float t = 0f;
        foreach (WaveGroup g in wave.groups)
        {
            t += g.delay;
            for (int i = 0; i < g.count; i++, t += g.spacing) _queue.Add((t, g.enemy));
        }
    }

    public void Tick(float dt, Action<EnemyData, float> spawn)       // late = seconds it should have walked
    {
        _clock += dt;
        while (_next < _queue.Count && _queue[_next].time <= _clock)
            spawn(_queue[_next].enemy, _clock - _queue[_next++].time);
    }
}
```

Telegraph every new enemy type a wave ahead, and introduce it alone before mixing it with
others, so the counter feels learnable rather than random.

Export the assets to the checker's JSON with a small Editor menu item, so the balance check always reads
the real data.

## Gotchas

- **Hundreds of enemies cost more than the towers** → a `NavMeshAgent`, Animator and Rigidbody on each.
  Move them in one manager loop along the path; give them trigger colliders only if something needs them.
- **`OnTriggerEnter` target lists keep dead enemies** → pooled objects are disabled without an exit event.
  Query the enemy manager by distance instead.

- **Late game impossible or trivial** → HP growth and income growth set separately. Tune them
  together with the curve check; geometric HP needs geometric income or upgrade efficiency.
- **One tower wins everything** → no enemy counters it. Add the counter type (step 2) and
  diminishing upgrade returns.
- **Enemies stuck, or the goal unreachable** → a maze placement severed the path. Validate with
  one search from the goal before committing (refs §1).
- **Fast enemies slow down at corners or overshoot** → movement stops at each waypoint. Carry
  the leftover distance (refs §1).
- **Towers ignore the enemy about to leak** → "closest" used as the default. Default to
  "first" by path progress.
- **Wave timers drift on slow machines** → spawn spacing counted in frames. Use game time and
  spawn several when a long frame covers several (Pattern 1). Fast-forward with `Time.timeScale`, but
  above about 3x raise `Time.fixedDeltaTime` or physics cost grows with it.
- **Specials feel unfair** → no preview. Show the next wave's composition.
- **Monotonic ramp exhausts players** → every wave harder than the last. Spike, breather,
  spike.

## References

- `references/balancing.md`: read when choosing path representations and writing waypoint or
  maze validation code, targeting mode code, DPS and "can this lane hold" math, HP scaling,
  economy details, lives and wave pacing.
- `scripts/td_curve_check.py --help`: spec format and the pressure model's limits.

## Related skills

- `game-ai`: grid A* and the flow field. `unity-tilemap-2d`: grid maps.
- `unity-scriptableobjects`: tower and wave data. `performance-optimization`: pooling hundreds of enemies.
- `game-ui-ux`: build menu, wave preview and HUD. `level-design`: map layouts.

## Version notes

- Written for Unity 6.3 LTS.
- Curve figures (1.15 holds, 1.25 walls) come from running the bundled checker on its `--help`
  example (the same spec the tests use), not from a shipped game.
