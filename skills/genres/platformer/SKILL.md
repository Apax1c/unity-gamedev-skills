---
name: platformer
description: >
  2D platformers in Unity: jump feel (coyote time, jump buffering, variable height, fall gravity,
  corner correction), wall jumps, one-way and moving platforms, with a tested Rigidbody2D controller.
  Use for a Mario- or Celeste-like, or a jump that feels floaty, laggy or sometimes ignored. Not for
  generic input buffering (`input-systems`), juice (`game-feel`) or level layout (`level-design`).
---

# Platformer

Owns how the jump feels and how levels are sized around it. Numbers are in tiles and seconds (one tile
is one Unity unit here), so they survive a change of art scale.

## When to use

- Building a side-view game whose core verb is jumping between surfaces.
- Fixing feel: "floaty", "heavy", "the jump didn't register", "I fell off and couldn't jump", "I bonk
  on corners", short hops that are too tall or too short.

**Not this skill:** top-down movement or 3D characters (`unity-physics`), grid movement (`roguelike`,
`puzzle`), camera deadzones (`camera-systems`).

## Core workflow

1. **Read the controller first.** Find where velocity is written, whether the body is Dynamic or
   Kinematic, the **Fixed Timestep** (0.02 s = 50 Hz by default), the tile size in units and the current
   constants. Ask which game the feel should resemble: "Mario-like" (momentum, heavy fall) and
   "Celeste-like" (instant, precise) need different targets.
2. **Pick targets** from the table, in tiles and seconds.
3. **Derive the constants.** The controller below derives them itself. To explore options without
   opening Unity, run `python scripts/jump_tuner.py --height 3.5 --apex-time 0.35 --run-speed 8
   --max-fall 20` (path relative to this skill). It prints gravity, launch speed, gap reach and
   warnings about lost grace ticks and tunnelling.
4. **Implement the feel core** in this order: buffer, coyote, variable height, apex hang, fall cap, then
   corner correction.
5. **Size the level to the measured reach.** Critical-path platforms sit at least half a tile below the
   reached apex, and gaps at least one tile shorter than the reach.
6. **Run the checks** below, then ask the user to play.

## Feel targets

Starting points. The Celeste column comes from its published `Player.cs` (8 px tiles, 60 Hz).

| Knob | Start here | Range | Celeste |
|------|-----------|-------|---------|
| Full jump height | 3.5 tiles | 2-5 | about 3.5 |
| Time to apex | 0.35 s | 0.25-0.45 | about 0.37 s |
| Full airtime on flat ground | 0.6-0.7 s | 0.5-0.9 | about 0.68 s |
| Tap hop | 30% of full | 15-60% | about 25% |
| Fall gravity | 1.8 x rise | 1.3-2.5 | same as rise, with a low terminal speed |
| Terminal fall speed | 18-25 tiles/s | under half a tile per tick | 20, or 30 with fast-fall |
| Apex hang | half gravity below 40% of launch speed, while held | 0.4-0.6 x | same |
| Coyote time | 0.1 s | 0.06-0.15 | 0.1 s |
| Jump buffer | 0.1-0.15 s | 0.05-0.2 | not in the published file |
| Ground acceleration | top speed in 0.05-0.1 s | instant to 0.2 s | 0.09 s |
| Air control | 0.65 x ground | 0.5-1.0 | 0.65 x |
| Ceiling corner correction | up to 0.3 tile sideways | 1/4-1/2 tile | 4 px |

Floatiness usually comes from a long apex hang, a low terminal speed or a long time to apex. Change one
knob at a time.

## Pattern: the feel core

Dynamic `Rigidbody2D` with Gravity Scale 0, Freeze Rotation Z, Continuous collision, Interpolate, and a
`PhysicsMaterial2D` with friction 0 on the collider. The script owns gravity. Grace windows are counted
in physics ticks, because a float countdown silently loses a tick at some rates.

```csharp
using UnityEngine;

[RequireComponent(typeof(Rigidbody2D), typeof(BoxCollider2D))]
public class PlatformerController : MonoBehaviour
{
    [Header("Jump, in units and seconds")]
    [SerializeField] private float height = 3.5f;
    [SerializeField] private float timeToApex = 0.35f;
    [SerializeField] private float fallMultiplier = 1.8f, maxFall = 20f;
    [SerializeField, Range(0f, 1f)] private float jumpCut = 0.5f;
    [SerializeField, Range(0.1f, 1f)] private float hangGravity = 0.5f;    // 1 = no apex hang
    [SerializeField, Range(0f, 1f)] private float hangBelow = 0.4f;        // share of launch speed
    [SerializeField] private float coyoteTime = 0.1f, bufferTime = 0.12f, cornerNudge = 0.3f;
    [Header("Run")]
    [SerializeField] private float runSpeed = 8f, timeToTopSpeed = 0.08f, airControl = 0.65f;
    [Header("Layers")]
    [SerializeField] private LayerMask solid = 1, oneWay;

    private const int Never = -1_000_000;
    private Rigidbody2D _body;
    private BoxCollider2D _box;
    private ContactFilter2D _floor, _ceiling;
    private int _tick, _groundTick = Never, _pressTick = Never;
    private bool _held, _released;
    private float _moveX, _vy;

    public bool Grounded { get; private set; }

    public Vector2 Velocity                       // renamed in Unity 6; this compiles on both
    {
#if UNITY_6000_0_OR_NEWER
        get => _body.linearVelocity;
        private set => _body.linearVelocity = value;
#else
        get => _body.velocity;
        private set => _body.velocity = value;
#endif
    }

    private void Awake()
    {
        _body = GetComponent<Rigidbody2D>();
        _box = GetComponent<BoxCollider2D>();
        _body.gravityScale = 0f;
        _floor.SetLayerMask(solid | oneWay);
        _floor.SetNormalAngle(50f, 130f);                  // surfaces that face up: up to 40 degree slopes
        _ceiling.SetLayerMask(solid);                      // one-way platforms never block the head
        _ceiling.SetNormalAngle(225f, 315f);
    }

    // Call these from Update: actions seen there are consumed by the next physics tick.
    public void Move(float x) => _moveX = Mathf.Clamp(x, -1f, 1f);
    public void PressJump() { _held = true; _released = false; _pressTick = _tick + 1; }
    public void ReleaseJump() { _held = false; _released = true; }

    private void FixedUpdate()
    {
        float dt = Time.fixedDeltaTime;
        _tick++;

        // Solve gravity and launch speed so height and time stay true with the apex hang included.
        float extra = 1f / hangGravity - 1f;
        float time = 1f + hangBelow * extra, reach = 1f + hangBelow * hangBelow * extra;
        float gravity = 2f * height * time * time / (reach * timeToApex * timeToApex);
        float launch = gravity * timeToApex / time;

        Grounded = _vy <= 0.01f && _body.IsTouching(_floor);      // never while rising
        if (Grounded) { _groundTick = _tick; _vy = 0f; }

        bool buffered = _tick - _pressTick <= Mathf.RoundToInt(bufferTime / dt);
        bool coyote = _tick - _groundTick <= Mathf.RoundToInt(coyoteTime / dt);
        if (buffered && coyote)
        {
            _vy = _held ? launch : launch * jumpCut;       // already released: short hop
            _pressTick = _groundTick = Never;              // consume both, or coyote gives a double jump
            Grounded = false;
        }
        else if (_released && _vy > 0f) _vy *= jumpCut;
        _released = false;

        if (_vy > 0f && BlockedAbove(_vy * dt)) _vy = 0f;

        float g = _vy > 0f ? gravity : gravity * fallMultiplier;
        if (_held && Mathf.Abs(_vy) < hangBelow * launch) g = gravity * hangGravity;
        float stepVelocity = _vy - 0.5f * g * dt;          // half-step: reaches the designed height
        _vy = Mathf.Max(_vy - g * dt, -maxFall);

        float acceleration = runSpeed / timeToTopSpeed * (Grounded ? 1f : airControl);
        float vx = Mathf.MoveTowards(Velocity.x, _moveX * runSpeed, acceleration * dt);
        Velocity = new Vector2(vx, Mathf.Max(stepVelocity, -maxFall));
    }

    // Slides the body past a corner that only clips its edge. Returns true under a real ceiling.
    private bool BlockedAbove(float distance)
    {
        Vector2 centre = _box.bounds.center, size = (Vector2)_box.bounds.size - Vector2.one * 0.02f;
        bool Free(Vector2 at) => !Physics2D.OverlapBox(at, size, 0f, solid);
        Vector2 up = Vector2.up * (distance + 0.03f);
        if (Free(centre + up)) return false;
        for (float nudge = 0.05f; nudge <= cornerNudge + 0.001f; nudge += 0.05f)
            foreach (int side in new[] { -1, 1 })
            {
                Vector2 shift = Vector2.right * (side * nudge);
                if (!Free(centre + shift) || !Free(centre + shift + up)) continue;
                _body.position += shift;
                return false;                              // keep rising
            }
        return _body.IsTouching(_ceiling) || !Free(centre + Vector2.up * 0.03f);
    }
}
```

```csharp
using UnityEngine;
using UnityEngine.InputSystem;

[RequireComponent(typeof(PlatformerController))]
public class PlatformerInput : MonoBehaviour
{
    [SerializeField] private InputActionReference move, jump;
    private PlatformerController _controller;

    private void Awake() => _controller = GetComponent<PlatformerController>();
    private void OnEnable() { move.action.Enable(); jump.action.Enable(); }
    private void OnDisable() { move.action.Disable(); jump.action.Disable(); }

    private void Update()
    {
        _controller.Move(move.action.ReadValue<Vector2>().x);
        if (jump.action.WasPressedThisFrame()) _controller.PressJump();
        if (jump.action.WasReleasedThisFrame()) _controller.ReleaseJump();
    }
}
```

Variable height has three models. Use the release cut above by default. For a precision platformer use
the hold model in the reference. The third raises gravity while rising with the button up. Pick one:
mixing two doubles the effect.

## Check it

Run these as PlayMode tests; `references/feel-tuning.md` section 8 has the fixture.

1. A held jump reaches the target height and time to apex within 5%.
2. A press N ticks after walking off a ledge jumps (N = coyote ticks), and a press at N + 2 does not.
3. A press just before landing fires on landing. If the button was released meanwhile, it is a short hop.
4. A tap reaches 15-60% of the full height.
5. Then ask the user to play for five minutes and report: any jump that did not register, any that felt
   late, and whether the landing spot is where they aimed.

## Gotchas

- **Presses lost or doubled:** `WasPressedThisFrame` polled in `FixedUpdate`. Sample in `Update`.
- **Double jump inside the coyote window:** coyote not consumed on jump, or refreshed on the first
  rising tick.
- **Buffered jump is always full height:** the release happened before landing. Check the held state
  when the buffered jump fires.
- **Jump height changes with the frame rate:** velocity integrated in `Update`.
- **Player sticks to walls in the air:** friction on the collider. Use a zero-friction material.
- **Snagging on tile seams:** Tilemap Collider 2D without a Composite Collider 2D. Merge the colliders
  and use a box with a small Edge Radius, or a capsule.
- **Falling through thin floors:** more than half a tile per tick. Cap the fall and use Continuous.
- **Jittery sprite with a smooth camera:** Interpolate is off, or the camera follows in `FixedUpdate`.
- **Writing `transform.position`** teleports the body and skips collision. Use the body.
- **Player flung off a moving platform:** platform velocity added twice. See reference section 5.

## References

- `references/feel-tuning.md`: read when you need the jump math, the hold model, fast-fall, one-way
  drop-through, moving platforms, wall slide and wall jump, or the test fixture.
- `scripts/jump_tuner.py --help`: every option, including `--log` to check a recorded jump.

## Related skills

- `unity-physics`: Rigidbody2D basics. `unity-tilemap-2d`: level colliders and Rule Tiles.
- `level-design`: teaching order and measured gap sizes. `camera-systems`: look-ahead and deadzone.
- `game-feel`: landing dust, squash and hit-stop. `input-systems`: rebinding and gamepads.

## Version notes

- Celeste numbers come from `Source/Player/Player.cs` in https://github.com/NoelFB/Celeste (MIT).
- Jump from height and time: Kyle Pittman, "Building a Better Jump", GDC 2016.
