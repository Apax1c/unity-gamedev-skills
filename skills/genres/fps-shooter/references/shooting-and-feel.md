# FPS shooting model and feel (depth)

Detail behind `SKILL.md`.

Contents:
1. Hitscan versus projectile
2. Query rules that drop hits, and projectiles
3. Damage falloff
4. Spread and recoil
5. Time-to-kill
6. Hit registration and lag compensation
7. Enemy AI states (single-player)
8. Fire timer test

## 1. Hitscan vs. projectile

| | Hitscan | Projectile |
|---|---|---|
| Travel | Instant ray to target | Object flies over time |
| Player skill | Pure aim/flick | Leading, prediction, arcs |
| Feel | Crisp, precise (rifles, pistols) | Dodgeable, readable (rockets, plasma) |
| Cost | One raycast per shot | Spawn + per-frame move + collision |
| Range design | Add damage falloff to limit reach | Speed/lifetime limit reach naturally |
| Counterplay | Cover, peeking | Dodging, sidestepping |

Many shooters mix both: hitscan for hip-fire/automatics, projectiles for heavies and lobs.
Slow projectiles enable big readable fights; hitscan rewards precision but can feel "unfair"
at long range without falloff.

## 2. Query rules that drop hits, and projectiles

The hitscan code is Pattern 3 in `SKILL.md`. Check these before tuning anything:

- **The shooter's own collider** is hit first. Leave the player layer out of the mask.
- **Triggers** are hit while **Queries Hit Triggers** is on in Physics settings (the default). Pass
  `QueryTriggerInteraction` explicitly on every shot.
- **A ray that starts inside a collider** does not report that collider, so a muzzle pushed into a wall
  shoots through it. Start the ray at the camera, or cast camera to muzzle first.
- **Animated hitboxes lag** behind the visuals: transforms moved by the Animator reach the physics scene
  at the next simulation step. Call `Physics.SyncTransforms()` once before server-side hit tests.
- **Scaled characters:** a headshot box on a bone with non-uniform scale is not where it looks. Draw
  hitboxes with gizmos.

A projectile moves further than its own size in one step, so sweep it instead of relying on collisions:

```csharp
using System;
using UnityEngine;

public class Projectile : MonoBehaviour
{
    [SerializeField] private float speed = 60f, radius = 0.05f, gravity = 0f, lifetime = 5f;
    [SerializeField] private LayerMask hitMask;
    private Vector3 _velocity;
    private float _age;
    private Action<Projectile> _release;                   // back to the pool

    public event Action<RaycastHit> Hit;

    public void Launch(Vector3 position, Vector3 direction, Action<Projectile> release)
    {
        transform.SetPositionAndRotation(position, Quaternion.LookRotation(direction));
        (_velocity, _age, _release) = (direction.normalized * speed, 0f, release);
    }

    private void Update()
    {
        float dt = Time.deltaTime;
        _velocity += Vector3.down * (gravity * dt);
        Vector3 step = _velocity * dt;
        if (Physics.SphereCast(transform.position, radius, step, out RaycastHit hit, step.magnitude, hitMask, QueryTriggerInteraction.Ignore))
        {
            transform.position = hit.point;
            Hit?.Invoke(hit);
            _release?.Invoke(this);
            return;
        }
        transform.position += step;
        if ((_age += dt) > lifetime) _release?.Invoke(this);
    }
}
```

Spawn the visual at the muzzle but let the sweep start from the camera line for the first metres, or
shots next to cover explode in the player's face.

## 3. Damage falloff (range limiting for hitscan)

```csharp
// Full damage up to `near`, then a straight line down to `floor` at `far`.
public static float Falloff(float distance, float near = 20f, float far = 60f, float floor = 0.4f) =>
    Mathf.Lerp(1f, floor, Mathf.InverseLerp(near, far, distance));
```

An `AnimationCurve` on the weapon asset does the same and lets designers shape it.

## 4. Spread and recoil

- **Spread** is randomized inaccuracy (a cone). It grows while firing/moving and shrinks while
  still/aiming. Good for automatics; keep the first shot accurate so single taps feel precise.
- **Recoil** is a (often patterned) camera kick. A *fixed* pattern is learnable and skill-based;
  pure random recoil feels bad. Recover toward the original aim over time.

```csharp
using UnityEngine;

public class RecoilAndSpread : MonoBehaviour
{
    [SerializeField] private Transform pitchPivot;         // the camera, child of the yaw body
    [SerializeField] private Vector2[] pattern = { new(0f, 0.6f), new(0.1f, 0.7f), new(-0.2f, 0.7f), new(0.35f, 0.5f) };
    [SerializeField] private float recoverPerSecond = 8f, patternReset = 0.35f;
    [SerializeField] private float baseSpread = 0.1f, spreadPerShot = 0.25f, maxSpread = 3f, spreadRecover = 4f;

    private Vector2 _offset;                               // degrees, on top of the player's own look
    private float _lookPitch, _spread, _lastShot = float.NegativeInfinity;
    private int _shot;

    public void Look(float pitchDelta) => _lookPitch = Mathf.Clamp(_lookPitch + pitchDelta, -89f, 89f);

    public Vector3 NextShotDirection()                     // call once per round
    {
        // A uniform disc, then a cone. Independent yaw and pitch would fill a square.
        Vector2 disc = Random.insideUnitCircle * Mathf.Tan(_spread * Mathf.Deg2Rad);
        Vector3 direction = pitchPivot.TransformDirection(new Vector3(disc.x, disc.y, 1f)).normalized;

        _offset += pattern[Mathf.Min(_shot++, pattern.Length - 1)];
        _spread = Mathf.Min(_spread + spreadPerShot, maxSpread);
        _lastShot = Time.time;
        return direction;
    }

    private void LateUpdate()
    {
        _spread = Mathf.MoveTowards(_spread, baseSpread, spreadRecover * Time.deltaTime);
        if (Time.time - _lastShot > patternReset) _shot = 0;
        if (Time.time - _lastShot > 0.1f) _offset = Vector2.MoveTowards(_offset, Vector2.zero, recoverPerSecond * Time.deltaTime);
        // Positive look pitch is up; Unity's x rotation is positive down.
        pitchPivot.localRotation = Quaternion.Euler(-Mathf.Clamp(_lookPitch + _offset.y, -89f, 89f), _offset.x, 0f);
    }
}
```

## 5. Time-to-kill (TTK) — the master balance lever

```
shots_to_kill = ceil(target_hp / damage_per_shot)
TTK_seconds   = (shots_to_kill - 1) / fire_rate_per_second   # first shot at t=0
```

- **Low TTK** (fast kills): positioning/first-shot advantage dominate; twitchy, less forgiving.
- **High TTK**: tracking/sustained aim and team play matter; more time to react and reposition.
- Tune `damage_per_shot`, `fire_rate`, and `target_hp` together — they are one system. Headshot
  multipliers create a skill-based *faster* TTK without lowering the body TTK.

## 6. Hit registration and (multiplayer) lag

- **Single-player:** raycast on the same frame as input; no networking concerns.
- **Multiplayer:** the shooter and the target see slightly different worlds. Common server-side
  approach is **lag compensation** — the server rewinds other actors to where the shooter saw
  them (using the shooter's timestamp/ping) before testing the hit. In Netcode for GameObjects, keep about a
  second of hitbox transforms per player on the server, move copies to the rewound pose, raycast, and
  restore. Netcode for Entities and Photon Fusion have lag compensation built in. Cap the rewind, and
  keep authority on the server.

## 7. Enemy AI states (single-player)

A small state machine covers most PvE shooters:

```
IDLE/PATROL --(sees player)--> ALERT --(in range)--> ATTACK
ATTACK --(lost line of sight)--> SEARCH(last known pos) --(timeout)--> PATROL
any --(took damage from unseen)--> ALERT (turn toward source)
```

Use cover queries, burst-fire with reload pauses, and a reaction delay so enemies feel fair.
Make the first one or two shots of an engagement miss on purpose (offset the aim point by a
shrinking amount), and telegraph heavy attacks with a wind-up sound or flash, so the player
learns where damage comes from instead of dying to a sudden perfect burst.
Implement the decisions with `game-ai` and movement with `unity-navmesh`.

## 8. Fire timer test

```csharp
using NUnit.Framework;

public class FireTimerTests
{
    [TestCase(30)] [TestCase(60)] [TestCase(144)]
    public void RoundCountDoesNotDependOnFrameRate(int fps)
    {
        var timer = new FireTimer(10f);
        int rounds = 0;
        for (int frame = 0; frame < fps * 10; frame++) rounds += timer.Tick(frame / (double)fps, true, 1000);
        Assert.That(rounds, Is.InRange(99, 101));
    }

    [Test]
    public void VandalNumbersGiveTheKnownTimeToKill()
    {
        (int shots, float seconds) = WeaponData.TimeToKill(150f, 40f, 9.75f);
        Assert.AreEqual(4, shots);
        Assert.AreEqual(0.31f, seconds, 0.005f);
    }
}
```
