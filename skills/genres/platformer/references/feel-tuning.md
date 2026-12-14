# Platformer feel tuning (depth)

Contents:
1. The jump math
2. Variable height: the hold model
3. Fast-fall
4. One-way platforms and drop-through
5. Moving platforms
6. Wall slide and wall jump
7. Teaching and pacing
8. Test fixture

## 1. The jump math

Choose the two values a designer can feel, height `h` and time to apex `t`, and solve for the rest:

```
gravity  g  = 2h / t²
launch   v0 = 2h / t
height   h  = v0² / 2g
```

A higher fall gravity shortens the airtime without changing the height. With an apex hang (gravity times
`a` below speed `k * v0`) the jump gets both higher and longer. `PlatformerController` compensates:
height grows by `1 + k²(1/a - 1)` and time by `1 + k(1/a - 1)`.

These formulas describe continuous motion. Adding gravity to velocity and then moving (what
`Rigidbody2D` gravity does) peaks short by about `v0 * dt / 2`: 5-6% of a 3.5-unit jump at 50 Hz. Half
a step of gravity before the move and half after removes the error.

## 2. Variable height: the hold model

Precision platformers keep the launch speed while the button is held, for a capped time. Tap height
then comes from gravity alone and full height mostly from the hold.

```csharp
// On jump:      _holdTicks = Mathf.RoundToInt(holdTime / Time.fixedDeltaTime);   // Celeste: 0.2 s
// Every tick, after gravity:
public static float ApplyHold(float vy, float launch, bool held, bool hitCeiling, ref int holdTicks)
{
    if (holdTicks <= 0) return vy;
    if (!held || hitCeiling) { holdTicks = 0; return vy; }          // release or bonk ends it for good
    holdTicks--;
    return Mathf.Max(vy, launch);
}
```

Full height is about `launch * holdTime + launch² / 2g`, so solve for `launch` with that instead of
section 1, and remove the release cut.

## 3. Fast-fall

While Down is held and the character is falling, multiply gravity by about 1.5 and raise the fall cap
from 20 to 30 units/s. Show it with a sprite squash, so players can tell it from a normal fall.

## 4. One-way platforms and drop-through

`PlatformEffector2D` with **Use One Way** on the platform, and **Used By Effector** on its collider. Put
these platforms on their own layer, so ceiling checks ignore them.

```csharp
using System.Collections;
using UnityEngine;

public class DropThrough : MonoBehaviour
{
    [SerializeField] private Collider2D body;
    [SerializeField] private LayerMask oneWay;
    private readonly Collider2D[] _hits = new Collider2D[4];

    public void Drop()                                      // Down + Jump
    {
        var filter = new ContactFilter2D();
        filter.SetLayerMask(oneWay);
        int count = body.GetContacts(filter, _hits);
        for (int i = 0; i < count; i++) StartCoroutine(IgnoreUntilClear(_hits[i]));
    }

    private IEnumerator IgnoreUntilClear(Collider2D platform)
    {
        Physics2D.IgnoreCollision(body, platform, true);    // only this pair: others still land on it
        yield return new WaitForSeconds(0.15f);
        while (platform != null && body.bounds.Intersects(platform.bounds)) yield return new WaitForFixedUpdate();
        if (platform != null) Physics2D.IgnoreCollision(body, platform, false);
    }
}
```

The jump press that starts a drop must be consumed, or the character jumps instead.

## 5. Moving platforms

Make the platform a **Kinematic** `Rigidbody2D` and move it with `MovePosition` in `FixedUpdate`. A
controller that writes its own velocity ignores platform friction, so carry the rider explicitly: add
the platform's velocity to the final `linearVelocity`, and keep it out of the stored run speed.

```csharp
using UnityEngine;

public class MovingPlatform2D : MonoBehaviour
{
    [SerializeField] private Vector2 travel = new(4f, 0f);
    [SerializeField] private float period = 4f;
    private Rigidbody2D _body;
    private Vector2 _origin;
    private float _time;
    public Vector2 Velocity { get; private set; }

    private void Awake() { _body = GetComponent<Rigidbody2D>(); _origin = _body.position; }

    private void FixedUpdate()
    {
        _time += Time.fixedDeltaTime;
        float t = 0.5f - 0.5f * Mathf.Cos(_time / period * 2f * Mathf.PI);       // eased ping-pong
        Vector2 next = _origin + travel * t;
        Velocity = (next - _body.position) / Time.fixedDeltaTime;
        _body.MovePosition(next);
    }
}
```

On jump-off add the platform's horizontal velocity once and cap it. Parenting the player to the platform
does not work for a Dynamic body: physics ignores the parent.

## 6. Wall slide and wall jump

Resolve one buffered press in a fixed order: ground or coyote, then wall, then air jump. Only one branch
may fire per press.

| Knob | Starting value |
|---|---|
| Wall-coyote window | 0.08-0.12 s |
| Wall jump height | 0.8 x ground jump |
| Horizontal kick | 1.25 x run speed |
| Steering lock after the kick | 0.10-0.15 s |
| Slide speed cap | 0.2 x terminal speed |
| Air jumps refresh on wall contact | a design choice; write it down |

```csharp
using UnityEngine;

public sealed class WallJump
{
    public float Kick = 10f, JumpHeight = 2.8f, SlideSpeed = 4f;
    public int CoyoteTicks = 5, LockTicks = 6;
    private int _wallTick = -1_000_000, _lockUntil = -1_000_000, _side;

    public bool SteeringLocked(int tick) => tick <= _lockUntil;       // skip run steering while true
    public void Clear() => _wallTick = _lockUntil = -1_000_000;        // on landing, respawn, teleport

    // side: -1 wall on the left, +1 on the right, 0 none. Call once per physics tick.
    public void Touch(int side, int tick)
    {
        if (side == 0 || SteeringLocked(tick)) return;
        (_side, _wallTick) = (side, tick);
    }

    public bool TryJump(int tick, float riseGravity, out Vector2 velocity)
    {
        velocity = default;
        if (tick - _wallTick > CoyoteTicks || SteeringLocked(tick)) return false;
        velocity = new Vector2(-_side * Kick, Mathf.Sqrt(2f * riseGravity * JumpHeight));
        _lockUntil = tick + LockTicks;
        _wallTick = -1_000_000;
        return true;
    }

    // Only while pushing into a wall that is touched right now, and only when falling.
    public float Slide(float vy, int side, float moveX) =>
        side != 0 && moveX * side > 0f ? Mathf.Max(vy, -SlideSpeed) : vy;
}
```

Find the wall with `Physics2D.OverlapBox` on a thin box beside the collider, slightly shorter than it,
so floors and ceilings do not count. A weak kick usually means steering overwrote its x velocity in the
next tick. A launch long after leaving a wall means the remembered side was never cleared.

## 7. Teaching and pacing

Introduce one mechanic alone, let the player practice safely, then combine it. Put the first instance of
a lethal hazard near a checkpoint. Keep segments short early. Respawn within half a second, without
reloading the scene. Details are in the `level-design` skill.

## 8. Test fixture

```csharp
using System.Collections;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.TestTools;

public class PlatformerFeelTests
{
    private PlatformerController _player;
    private Rigidbody2D _body;
    private GameObject _ground;

    [UnitySetUp]
    public IEnumerator SetUp()
    {
        _ground = new GameObject("Ground");
        _ground.AddComponent<BoxCollider2D>().size = new Vector2(20f, 1f);       // top at y 0.5, edge at x 10
        var go = new GameObject("Player") { transform = { position = new Vector3(0f, 1.05f, 0f) } };
        go.layer = LayerMask.NameToLayer("Ignore Raycast");                      // not on the solid layer
        go.AddComponent<BoxCollider2D>().sharedMaterial = new PhysicsMaterial2D { friction = 0f };
        _body = go.AddComponent<Rigidbody2D>();
        _body.freezeRotation = true;
        _body.collisionDetectionMode = CollisionDetectionMode2D.Continuous;
        _player = go.AddComponent<PlatformerController>();
        yield return Ticks(20);
        Assert.IsTrue(_player.Grounded, "the player should have settled");
    }

    [TearDown]
    public void TearDown() { Object.Destroy(_player.gameObject); Object.Destroy(_ground); }

    [UnityTest]
    public IEnumerator HeldJumpReachesTheTarget()
    {
        float start = _body.position.y, apex = 0f;
        int apexTick = 0;
        _player.PressJump();
        for (int i = 1; i <= 40; i++)
        {
            yield return new WaitForFixedUpdate();
            float y = _body.position.y - start;
            if (y > apex) (apex, apexTick) = (y, i);
        }
        Assert.AreEqual(3.5f, apex, 3.5f * 0.05f);
        Assert.AreEqual(0.35f, apexTick * Time.fixedDeltaTime, 0.03f);
    }

    [UnityTest]
    public IEnumerator CoyoteAllowsALateJumpButNotAVeryLateOne([Values(3, 12)] int ticksAfterLedge)
    {
        _player.Move(1f);
        while (_player.Grounded) yield return new WaitForFixedUpdate();
        yield return Ticks(ticksAfterLedge - 1);
        _player.PressJump();
        yield return Ticks(2);
        Assert.AreEqual(ticksAfterLedge == 3, _body.linearVelocity.y > 1f);
    }

    [UnityTest]
    public IEnumerator BufferedTapIsAShortHop()
    {
        _player.PressJump();
        yield return Ticks(3);
        while (_body.linearVelocity.y > -5f || _body.position.y > 1.6f) yield return new WaitForFixedUpdate();
        float start = 1f, apex = 0f;                       // resting height: ground top 0.5 + half a unit
        _player.PressJump();                               // still in the air, just above the ground
        _player.ReleaseJump();
        for (int i = 0; i < 30; i++)
        {
            yield return new WaitForFixedUpdate();
            if (i > 8) apex = Mathf.Max(apex, _body.position.y - start);
        }
        Assert.Greater(apex, 0.4f, "the buffered press was lost");
        Assert.Less(apex, 2.1f, "the hop should be short");
    }

    private static IEnumerator Ticks(int n) { for (int i = 0; i < n; i++) yield return new WaitForFixedUpdate(); }
}
```
