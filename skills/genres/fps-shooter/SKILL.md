---
name: fps-shooter
description: >
  First-person shooter combat in Unity: hitscan and projectiles, time-to-kill tables, damage falloff,
  recoil and spread, fire rate that survives low FPS, ADS sensitivity and lag-compensated hits. Use for
  a Doom- or Counter-Strike-like, or guns that feel weak or shots that do not register. Not for the
  camera rig (`camera-systems`), shake and hit-stop (`game-feel`) or general raycasts (`unity-physics`).
---

# FPS shooter

Owns how shooting works and feels: the shot model, the damage and TTK numbers, recoil and
spread, fire timing, aim scaling and how enemies fight back.

## When to use

- First-person games whose core verb is aim and shoot; also third-person shooters for the
  shot model and numbers.
- Tuning TTK, recoil, spread, falloff, fire rate or aim feel, or fixing shots that miss.

**Not this skill:** camera follow and look smoothing (`camera-systems`); juice (`game-feel`); the
raycast API and layers (`unity-physics`); netcode setup, which Unity's official plugin covers with
`setup-multiplayer-services`.

## Core workflow

1. **Name the reference shooter** and its TTK band: fast (tactical; body kills in about
   0.3 s, one-shot headshots on rifles), mid (military; about 0.2-0.5 s), slow (arena and hero
   shooters; about 0.8 s and up, so tracking and movement matter).
2. **Write every weapon as a ScriptableObject** (damage, falloff curve, head and limb multipliers,
   fire rate, magazine, reload, spread, recoil pattern) and generate a TTK table per weapon against
   each target HP (Pattern 2). Tune the table, not individual numbers.
3. **Shot model:** hitscan from the camera for bullets; projectiles for rockets, grenades and
   anything the target should dodge. Third person: ray from the camera to find the aim point,
   then from the muzzle to that point so cover in front of the gun still blocks.
4. **Fire timing on a scheduled clock** (Pattern 1), not "if enough time passed".
5. **Aim scaling:** expose FOV and sensitivity; scale sensitivity when zoomed (below).
6. **Enemies (PvE):** a reaction delay before the first shot, telegraphed attacks and
   deliberate early misses (refs §7).
7. **Check it.** Write and run tests and report the numbers:
   - the TTK table for every weapon and HP value, flagging weapons outside the chosen band;
   - fire 10 s of full-auto at a simulated 30, 60 and 144 FPS; the round counts must match
     `fire_rate * 10` within 1;
   - a shot fired from inside the player's own collider at a wall 1 m away hits the wall;
   - a shot through a trigger volume (pickup, zone) still hits the target behind it;
   - ADS sensitivity: a mouse movement that turns X degrees at hip turns X * ratio when zoomed.

## Numbers that matter

| Knob | Start here | Notes |
|------|-----------|-------|
| Headshot multiplier | 2-4x | Valorant's Vandal: 160 head, 40 body, 34 legs, no falloff, 9.75 rounds/s |
| Falloff | full to 20-30 m, floor 50-70% by 50-60 m (rifles) | shotguns and SMGs fall off much earlier |
| First-shot spread | near zero | taps must feel exact; spread grows per shot and with movement |
| Recoil | fixed pattern, mostly up then sideways, resets after ~0.3-0.5 s of no fire | learnable beats random |
| Pitch clamp | ±89° | stops the view flipping |
| FOV | 90° horizontal on PC, 70-80° on TV | `Camera.fieldOfView` and the Cinemachine lens are **vertical** |
| Enemy reaction | 0.3-0.6 s before the first shot after spotting the player | human reaction is about 0.2-0.25 s |
| Lag compensation window | cap the rewind | Source's `sv_maxunlag` defaults to 1 s |

Worked TTK: the Vandal against 150 HP kills in 4 body shots, so `(4 - 1) / 9.75 = 0.31 s`,
or one headshot at any range.

**Vertical and horizontal FOV:** `h = 2 * atan(tan(v / 2) * aspect)`. Unity's default
vertical 60° is about 91.5° horizontal at 16:9. Store the player's FOV setting as horizontal
at a reference aspect and convert with
`Camera.HorizontalToVerticalFieldOfView`, or ultrawide players get a zoomed-in view.

**ADS sensitivity:** multiply look speed by `tan(ads_fov / 2) / tan(hip_fov / 2)` (both the
same axis). The crosshair then moves across targets at the same rate on screen near the centre.

## Pattern 1: fire rate that survives low FPS

```csharp
using UnityEngine;

public sealed class FireTimer
{
    private readonly double _interval;
    private double _next = double.NegativeInfinity;
    public FireTimer(float roundsPerSecond) => _interval = 1.0 / roundsPerSecond;

    // How many rounds leave the barrel this frame. Pass Time.timeAsDouble.
    public int Tick(double now, bool triggerHeld, int ammo)
    {
        if (!triggerHeld) return 0;
        if (_next < now - _interval) _next = now;          // idle gap: do not bank shots
        int shots = 0;
        while (_next <= now && shots < ammo) { shots++; _next += _interval; }     // a long frame fires several
        return shots;
    }
}
```

Resetting with `last_shot = now` throws away the remainder each frame, so a 600 rpm gun fires
at about 450-600 rpm depending on frame rate.

## Pattern 2: TTK table

```csharp
using System.Collections.Generic;
using System.Text;
using UnityEngine;

[CreateAssetMenu(menuName = "Game/Weapon")]
public class WeaponData : ScriptableObject
{
    public float damage = 40f, headMultiplier = 4f, legMultiplier = 0.85f, roundsPerSecond = 9.75f;
    public AnimationCurve falloff = AnimationCurve.Linear(20f, 1f, 60f, 0.6f);      // metres -> multiplier

    public static (int shots, float seconds) TimeToKill(float hp, float damagePerShot, float rate)
    {
        int shots = Mathf.CeilToInt(hp / damagePerShot - 0.0001f);
        return (shots, (shots - 1) / rate);                // the first shot lands at t = 0
    }

    public string Table(IEnumerable<float> targetHp, float distance)
    {
        var text = new StringBuilder($"{name} at {distance} m\n");
        foreach (float hp in targetHp)
            foreach ((string zone, float m) in new[] { ("head", headMultiplier), ("body", 1f), ("legs", legMultiplier) })
            {
                (int shots, float seconds) = TimeToKill(hp, damage * m * falloff.Evaluate(distance), roundsPerSecond);
                text.AppendLine($"{hp,5} hp  {zone}: {shots} shots, {seconds:F2} s");
            }
        return text.ToString();
    }
}
```

Call `Table` from a `[ContextMenu]` or an EditMode test that fails when a weapon leaves its band.

## Pattern 3: the hitscan shot

```csharp
using UnityEngine;

public interface IDamageable { void TakeDamage(float amount, Vector3 point, Vector3 direction); }

public class Hitbox : MonoBehaviour                        // one per body part, on a Hitbox layer
{
    public float multiplier = 1f;                          // head 4, body 1, legs 0.85
    public IDamageable Owner { get; private set; }
    private void Awake() => Owner = GetComponentInParent<IDamageable>();
}

public class HitscanWeapon : MonoBehaviour
{
    [SerializeField] private WeaponData data;
    [SerializeField] private Camera view;
    [SerializeField] private Transform muzzle;
    [SerializeField] private LayerMask hitMask;            // world + Hitbox; never the shooter's own layer
    [SerializeField] private float range = 200f;

    public void Fire(Vector3 direction)
    {
        Vector3 origin = view.transform.position;
        // Aim from the camera, then check from the muzzle, so cover in front of the gun blocks the shot.
        Vector3 aim = Physics.Raycast(origin, direction, out RaycastHit hit, range, hitMask, QueryTriggerInteraction.Ignore)
            ? hit.point : origin + direction * range;
        Vector3 fromMuzzle = aim - muzzle.position;
        if (!Physics.Raycast(muzzle.position, fromMuzzle, out hit, fromMuzzle.magnitude + 0.05f, hitMask, QueryTriggerInteraction.Ignore))
            return;
        if (hit.collider.TryGetComponent(out Hitbox box) && box.Owner != null)
            box.Owner.TakeDamage(data.damage * box.multiplier * data.falloff.Evaluate(hit.distance), hit.point, direction);
    }
}
```

`QueryTriggerInteraction.Ignore` matters: by default rays hit triggers, so a pickup zone stops bullets.
If the hitboxes themselves are triggers, pass `Collide` and leave zone layers out of the mask. Use
`direction` with spread and recoil already applied (reference section 4).

## Gotchas

- **Fire rate lower at low FPS** → timer reset to "now" each shot (Pattern 1).
- **Shots do nothing** → the ray hits the shooter, ignores hitboxes built from trigger or area
  volumes, or stops on an invisible trigger zone. Use a layer mask and
  `QueryTriggerInteraction` on every shot (Pattern 3).
- **Sensitivity changes with frame rate** → mouse delta multiplied by `Time.deltaTime`. Mouse delta is
  already a distance; only stick input is a rate that needs it.
- **Recoil recovery fights the player** → recoil written into the look angle. Keep it as an
  offset that decays to zero (refs §4).
- **Square spread pattern** → yaw and pitch randomised independently. Sample a disc (refs §4).
- **Zoomed aim feels too fast** → sensitivity not scaled with FOV (formula above).
- **Ultrawide players see less** → vertical FOV setting treated as horizontal, or the reverse.
- **"I shot first"** → client-side hit authority. The server rewinds targets to the shooter's
  view time, capped (refs §6), and decides.
- **Enemies feel like aimbots** → instant reaction and perfect first shots. Add reaction delay,
  telegraphs and early misses.

## References

- `references/shooting-and-feel.md`: read when comparing hitscan and projectiles, choosing the query
  settings, writing spread and recoil code, TTK trade-offs, lag compensation, or the PvE enemy state machine.

## Related skills

- `camera-systems` and `game-feel`: view model, shake, hit-stop. `input-systems`: rebinding, aim assist.
- `game-ai`: enemy decisions. `audio-design`: weapon and hit sounds. `unity-vfx`: muzzle flash, impacts.
- `performance-optimization`: pooling projectiles, decals and shells.

## Version notes

- Written for Unity 6.3 LTS.
- Valorant Vandal damage (160/40/34, no falloff) and 9.75 rounds/s:
  https://playvalorant.com/en-us/news/dev/valorant-data-drop-phantom-vs-vandal and
  https://valohub.co/weapons/compare. Weapon numbers change with patches.
- Source `sv_maxunlag` default and maximum 1 s:
  https://developer.valvesoftware.com/wiki/Lag_Compensation.
- TTK bands, falloff and reaction ranges are design starting points.
