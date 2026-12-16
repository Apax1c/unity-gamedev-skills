---
name: physics-tuning
description: >
  Tunes Unity physics behaviour with checks that prove it: fixed timestep and interpolation,
  collision detection modes against tunnelling, damping, solver iterations and the layer matrix.
  Use when bodies jitter, fast objects pass through walls, stacks explode or physics feels
  floaty. Not for the physics API, callbacks or raycasts (`unity-physics`) or jump feel
  (`platformer`).
---

# Physics tuning

Most "bad physics" is a mismatch between the fixed-rate simulation and the variable-rate render
loop, or untuned collision detection, mass, damping and layers. This skill owns those decisions and
the checks that prove them; `unity-physics` owns bodies, colliders, callbacks and queries.

## When to use

- Motion jitters, bodies tunnel through walls, stacks explode, joints shake, or speed depends on
  frame rate.
- Deciding what runs in `FixedUpdate` and what in `Update`, and how to interpolate.
- Tuning gravity, mass, damping, bounciness, solver iterations, sleeping and the layer matrix.

**Not this skill:** API and setup (`unity-physics`), jump arcs and forgiveness windows
(`platformer`), camera smoothing (`camera-systems`), finding out that physics is the CPU cost
(`performance-optimization`).

## Core workflow

1. **Read the current settings first**: `ProjectSettings/TimeManager.asset` (Fixed Timestep,
   Maximum Allowed Timestep), `DynamicsManager.asset` and `Physics2DSettings.asset`. Change one knob
   at a time.
2. **Simulate in `FixedUpdate`.** Forces, velocities and `MovePosition` go there. Read input in
   `Update` and store it.
3. **Interpolate rendering**: `Interpolate` on the player and every body the camera looks at closely.
4. **Stop tunnelling**: keep `speed * fixedDeltaTime` below the thinnest wall, or set a continuous
   mode on the small fast bodies, or use a ray or sphere cast for bullets.
5. **Tune the body, not the scene**: mass for relative weight, damping for drag, per-body gravity,
   bounciness and friction in a physics material.
6. **Stabilize stacks and joints** with modest mass ratios, more solver iterations and sleeping.
7. **Plan the layer matrix** as a named table and turn off every pair that never needs contact.
8. **Run the checks** below, then ask the user to judge feel with specific questions.

## Patterns

### 1. Fixed step for simulation, interpolation for display

```csharp
using UnityEngine;

[RequireComponent(typeof(Rigidbody))]
public class HeavyFallBody : MonoBehaviour
{
    [SerializeField] private float gravityScale = 2f;      // 3D has no gravityScale; 2D does
    [SerializeField] private float maxSpeed = 40f;
    private Rigidbody _body;

    private void Awake()
    {
        _body = GetComponent<Rigidbody>();
        _body.interpolation = RigidbodyInterpolation.Interpolate;
        _body.collisionDetectionMode = CollisionDetectionMode.ContinuousSpeculative;
    }

    private void FixedUpdate()
    {
        // Acceleration mode ignores mass and applies the fixed step for you.
        _body.AddForce(Physics.gravity * (gravityScale - 1f), ForceMode.Acceleration);
        _body.SetVelocity(Vector3.ClampMagnitude(_body.GetVelocity(), maxSpeed));
    }
}
// WRONG: AddForce or transform.position in Update: the result depends on frame rate, and writing
// the transform of an interpolated body makes it stutter.
```

`GetVelocity` and `SetVelocity` come from this helper. Skip it when the project supports one Unity version
and use that version's property directly:

```csharp
using UnityEngine;

public static class BodyVelocity        // Unity 6 renamed velocity to linearVelocity; this compiles on both
{
#if UNITY_6000_0_OR_NEWER
    public static Vector3 GetVelocity(this Rigidbody body) => body.linearVelocity;
    public static void SetVelocity(this Rigidbody body, Vector3 value) => body.linearVelocity = value;
#else
    public static Vector3 GetVelocity(this Rigidbody body) => body.velocity;
    public static void SetVelocity(this Rigidbody body, Vector3 value) => body.velocity = value;
#endif
}
```

### 2. Choosing a collision detection mode

| Case | 3D `Rigidbody` | 2D `Rigidbody2D` |
|------|----------------|------------------|
| Slow or large bodies | Discrete | Discrete |
| Fast body, static walls | Continuous | Continuous |
| Fast body against moving bodies | Continuous Dynamic | Continuous |
| Fast rotation, or kinematic movers | Continuous Speculative | not available |
| Bullets | raycast from last to new position | `Physics2D.Raycast` |

`ContinuousSpeculative` is cheaper than the sweeping modes but can cause ghost contacts on flat
seams.

### 3. Teleport without smearing

```csharp
using UnityEngine;

public static class Teleport
{
    public static void To(Rigidbody body, Vector3 position, Quaternion rotation)
    {
        body.position = position;               // not MovePosition: that moves through the space
        body.rotation = rotation;               // between and pushes what it meets
        if (body.isKinematic) return;
        body.SetVelocity(Vector3.zero);
        body.angularVelocity = Vector3.zero;
    }
}
```

Then snap the camera (`camera-systems`) and clear trails.

### 4. Tunnel test (PlayMode)

```csharp
using System.Collections;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.TestTools;

public class TunnelTests
{
    private const float Speed = 80f;          // the fastest body in the game
    private const float Wall = 0.1f;          // the thinnest wall it must not cross
    private const float Radius = 0.1f;

    [UnityTest]
    public IEnumerator FastBodyStaysInsideThinWall()
    {
        var wall = new GameObject("Wall");
        wall.transform.position = new Vector3(10f, 0f, 0f);
        wall.AddComponent<BoxCollider>().size = new Vector3(Wall, 10f, 10f);

        var ball = new GameObject("Ball");
        ball.transform.position = new Vector3(0.37f, 0f, 0f);   // not a multiple of the step distance
        ball.AddComponent<SphereCollider>().radius = Radius;
        var body = ball.AddComponent<Rigidbody>();
        body.useGravity = false;
        body.collisionDetectionMode = CollisionDetectionMode.Continuous;   // the mode the game uses
        body.AddForce(Vector3.right * Speed, ForceMode.VelocityChange);

        for (int i = 0; i < 50; i++) yield return new WaitForFixedUpdate();

        float x = ball.transform.position.x;
        Object.Destroy(wall);
        Object.Destroy(ball);
        Assert.Less(x, 10f, $"crossed the wall, ended at x = {x:F2}");
    }
}
```

### 5. Layer matrix as data

```csharp
using UnityEngine;

// Names must exist in Tags and Layers. Run at startup, or copy the result into the matrix.
public static class CollisionRules
{
    private static readonly string[] Layers = { "Player", "Enemy", "PlayerShot", "EnemyShot", "Pickup" };
    private static readonly (string, string)[] Colliding =
    {
        ("Player", "Enemy"), ("Player", "EnemyShot"), ("Player", "Pickup"), ("Enemy", "PlayerShot"),
    };

    public static void Apply()                // 2D has its own matrix: Physics2D.IgnoreLayerCollision
    {
        foreach (string a in Layers)
            foreach (string b in Layers)
                Physics.IgnoreLayerCollision(Id(a), Id(b), true);
        foreach ((string a, string b) in Colliding)
            Physics.IgnoreLayerCollision(Id(a), Id(b), false);
    }

    private static int Id(string layer)
    {
        int id = LayerMask.NameToLayer(layer);
        if (id < 0) throw new System.InvalidOperationException($"Layer '{layer}' is missing.");
        return id;
    }
}
```

## Check it

1. Run the tunnel test with the game's fastest body and thinnest wall.
2. Move the player for 2 s with `Application.targetFrameRate` at 30 and then 144 and the same
   scripted input: the end positions must match closely. A large difference means simulation code
   uses the frame `deltaTime`.
3. Grep for `AddForce`, `SetVelocity`, `linearVelocity =`, `velocity =` and `MovePosition` in `Update` methods;
   move them to `FixedUpdate`.
4. Ask the user to play capped at 30 and uncapped, throw the fastest object at the thinnest wall,
   stack ten crates and push them, and report jitter, pass-through or explosions, and whether motion
   feels floaty or heavy.

## Gotchas

- **Jitter with a fixed step** usually means no interpolation: 50 Hz physics against a 60 or 144 Hz
  display.
- **Interpolation seems off**: something writes `transform.position`, the body is a child of a moving
  transform, or an Animator moves it (use Animate Physics and root motion, or animate a child).
- **Expecting heavier objects to fall faster.** Mass changes collision response only. Use gravity
  scale.
- **Floaty feel** is usually scale: a 10-unit-tall character falls correctly and looks slow. Keep
  1 unit = 1 metre, or raise gravity.
- **Exploding stacks and jittery joints**: mass ratios beyond about 1:10, or too few iterations
  (3D defaults: `solverIterations` 6, `solverVelocityIterations` 1).
- **A hitch turns into a longer hitch**: Maximum Allowed Timestep (default 0.333 s) lets one slow
  frame run many physics steps. Lower it to about 0.1; the price is game time slowing down.
- **Lower Fixed Timestep "to fix jitter"** multiplies CPU cost. Try interpolation first.
- **Bodies that never sleep** burn CPU: constant tiny forces, or Sleeping Mode Never Sleep.
- **Bouncing stops at low speed**: below Bounce Threshold (3D and 2D physics settings) contacts are
  inelastic. Lower it for billiards or pong.
- **Player sticks to walls in 2D**: friction. Use a zero-friction physics material on the body.
- **Catching on tile seams**: use a Composite Collider 2D, or a capsule or edge radius on the player.

## References

- `references/timestep-and-ccd.md`: read when you need how the step loop works and the clamp
  trade-off, interpolation vs extrapolation, solver settings, sleeping, or the stability checklist.

## Related skills

- `unity-physics`: bodies, colliders, callbacks, joints and queries.
- `platformer`: jump arcs, coyote time and jump buffering on top of this tuning.
- `camera-systems`: following an interpolated body without jitter.
- `performance-optimization`: when the physics step itself is too slow.

## Version notes

- Unity 6 renamed `velocity`, `drag` and `angularDrag` to `linearVelocity`, `linearDamping` and
  `angularDamping`. Nothing else here depends on the version.
