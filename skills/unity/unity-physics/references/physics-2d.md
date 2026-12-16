# 2D physics patterns (Rigidbody2D)

Depth for `unity-physics`. All types are in `UnityEngine`. Checked against the
Scripting API (`Rigidbody2D`, `Physics2D`, `ContactFilter2D`, `PlatformEffector2D`) and the
C# reference source at tag 6000.3.28f1.

## Contents

- Pick the body type
- 1. Dynamic platformer mover
- 2. Ground check with a contact filter
- 3. Kinematic character that slides along surfaces
- 4. One-way platform
- 5. Layers and simulation settings in code
- Read-back checks

## Pick the body type

| `bodyType` | Moved by | Use for |
|---|---|---|
| `Dynamic` | forces, gravity, collisions | players and props that react physically |
| `Kinematic` | your code (`MovePosition`, velocity) | moving platforms, scripted characters |
| `Static` | never | level geometry (a `Collider2D` with no `Rigidbody2D` is also static) |

A collider that moves every frame should sit on a `Kinematic` body rather than be static:
moving a static collider forces the engine to rebuild it.

## 1. Dynamic platformer mover

```csharp
using UnityEngine;

[RequireComponent(typeof(Rigidbody2D))]
public class Runner2D : MonoBehaviour
{
    [SerializeField] private float speed = 6f, jumpSpeed = 12f;
    private Rigidbody2D _rb;
    private float _moveX;        // set from input in Update
    private bool _jumpQueued;    // set from input in Update, consumed once

    private void Awake()
    {
        _rb = GetComponent<Rigidbody2D>();
        _rb.interpolation = RigidbodyInterpolation2D.Interpolate;  // smooth under a following camera
        _rb.freezeRotation = true;                                 // no tipping over
    }

    private void FixedUpdate()
    {
        // Keep Y so gravity still applies, unless a jump starts.
        Velocity = new Vector2(_moveX * speed, _jumpQueued ? jumpSpeed : Velocity.y);
        _jumpQueued = false;
    }

    private Vector2 Velocity                       // renamed in Unity 6; this compiles on both
    {
#if UNITY_6000_0_OR_NEWER
        get => _rb.linearVelocity;
        set => _rb.linearVelocity = value;
#else
        get => _rb.velocity;
        set => _rb.velocity = value;
#endif
    }
}
```

## 2. Ground check with a contact filter

`IsTouching` reads contacts the solver already found, so it has no ray to start inside the
player's own collider. The normal-angle range keeps walls and ceilings out.

```csharp
[SerializeField] private LayerMask groundMask;
private Rigidbody2D _rb;
private ContactFilter2D _groundFilter;

private void Start()
{
    _rb = GetComponent<Rigidbody2D>();
    _groundFilter = new ContactFilter2D { useTriggers = false };
    _groundFilter.SetLayerMask(groundMask);
    _groundFilter.SetNormalAngle(45f, 135f);   // surface normals pointing roughly up
}

private bool IsGrounded() => _rb.IsTouching(_groundFilter);
```

A cast that reuses one buffer. Prefer this overload to the 2D `*NonAlloc` methods, which Unity 6 deprecates:

```csharp
private readonly RaycastHit2D[] _hits = new RaycastHit2D[4];

private bool GroundBelow(ContactFilter2D groundFilter, float distance) =>
    Physics2D.Raycast(transform.position, Vector2.down, groundFilter, _hits, distance) > 0;
```

## 3. Kinematic character that slides along surfaces

Cast the body along the step, stop just before the hit, and spend the rest of the step along the surface.
This works in every Unity version:

```csharp
using UnityEngine;

[RequireComponent(typeof(Rigidbody2D))]                     // plus any Collider2D
public class KinematicMover2D : MonoBehaviour
{
    [SerializeField] private LayerMask solid = 1;
    [SerializeField] private float gravity = 30f, maxFall = 20f, maxSlope = 50f;
    private const float Skin = 0.015f;                     // gap that keeps casts from starting inside
    private readonly RaycastHit2D[] _hits = new RaycastHit2D[8];
    private Rigidbody2D _rb;
    private ContactFilter2D _filter;
    private float _fall;

    public bool Grounded { get; private set; }

    private void Awake()
    {
        _rb = GetComponent<Rigidbody2D>();
        _rb.bodyType = RigidbodyType2D.Kinematic;
        _filter = new ContactFilter2D { useTriggers = false };
        _filter.SetLayerMask(solid);
    }

    // Call once per FixedUpdate.
    public void Move(float velocityX)
    {
        float dt = Time.fixedDeltaTime;
        _fall = Mathf.Min(_fall + gravity * dt, maxFall);
        Grounded = false;
        Vector2 from = _rb.position;
        Slide(new Vector2(velocityX * dt, 0f));            // separate passes: gravity never slows a walk
        Slide(new Vector2(0f, -_fall * dt));
        Vector2 to = _rb.position;
        _rb.position = from;
        _rb.MovePosition(to);                              // keeps interpolation working
        if (Grounded) _fall = 0f;
    }

    private void Slide(Vector2 step)
    {
        for (int i = 0; i < 3 && step.sqrMagnitude > 1e-8f; i++)
        {
            float length = step.magnitude;
            Vector2 direction = step / length;
            int count = _rb.Cast(direction, _filter, _hits, length + Skin);
            float travel = length;
            Vector2 normal = Vector2.zero;
            for (int h = 0; h < count; h++)
            {
                if (Vector2.Dot(_hits[h].normal, direction) >= -0.001f) continue;      // moving away from it
                float free = Mathf.Max(0f, _hits[h].distance - Skin);
                if (free < travel) (travel, normal) = (free, _hits[h].normal);
            }
            _rb.position += direction * travel;
            if (normal == Vector2.zero) return;
            bool floor = Vector2.Angle(normal, Vector2.up) <= maxSlope;
            Grounded |= floor;
            if (floor && direction.y < -0.999f) return;    // standing on a slope: do not creep down
            step = direction * (length - travel);
            step -= Vector2.Dot(step, normal) * normal;
        }
    }
}
```

A PlayMode test for it:

```csharp
using System.Collections;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.TestTools;

public class KinematicMover2DTests
{
    private readonly System.Collections.Generic.List<GameObject> _made = new();

    private GameObject Box(Vector2 at, Vector2 size, float angle = 0f)
    {
        var go = new GameObject("Box");
        go.transform.SetPositionAndRotation(at, Quaternion.Euler(0f, 0f, angle));
        go.AddComponent<BoxCollider2D>().size = size;
        _made.Add(go);
        return go;
    }

    [TearDown]
    public void TearDown() { foreach (GameObject go in _made) Object.Destroy(go); _made.Clear(); }

    [UnityTest]
    public IEnumerator LandsStopsAtWallsAndHoldsOnSlopes()
    {
        Box(new Vector2(0f, -0.5f), new Vector2(40f, 1f));             // floor, top at y 0
        Box(new Vector2(5f, 2f), new Vector2(1f, 4f));                 // wall, left side at x 4.5
        Box(new Vector2(-8f, 0f), new Vector2(8f, 2f), -30f);          // slope that falls to the right
        GameObject walker = Box(new Vector2(0f, 2f), Vector2.one);
        GameObject idler = Box(new Vector2(-8f, 4f), Vector2.one);
        var walk = walker.AddComponent<KinematicMover2D>();
        var idle = idler.AddComponent<KinematicMover2D>();
        foreach (GameObject go in new[] { walker, idler }) go.layer = LayerMask.NameToLayer("Ignore Raycast");

        for (int i = 0; i < 100; i++) { walk.Move(6f); idle.Move(0f); yield return new WaitForFixedUpdate(); }
        Vector2 held = idler.transform.position;
        for (int i = 0; i < 50; i++) { walk.Move(6f); idle.Move(0f); yield return new WaitForFixedUpdate(); }

        Assert.IsTrue(walk.Grounded);
        Assert.AreEqual(0.5f, walker.transform.position.y, 0.05f, "rests on the floor");
        Assert.AreEqual(4f, walker.transform.position.x, 0.05f, "stops at the wall");
        Assert.IsTrue(idle.Grounded);
        Assert.Less(Vector2.Distance(held, idler.transform.position), 0.01f, "does not creep down the slope");
    }
}
```

Unity 6 also has `Rigidbody2D.Slide`, which does the same in one call with `SlideMovement` settings (its
own `gravity` and `surfaceSlideAngle`). Use it when the project does not support Unity 2022.

## 4. One-way platform

Add a `PlatformEffector2D` to the platform, set `useOneWay = true` and `surfaceArc` (180 is the
top half), and tick **Used By Effector** on its collider (`collider.usedByEffector = true` in
code). Without that tick the effector does nothing. To drop through, briefly ignore the pair:
`Physics2D.IgnoreCollision(playerCollider, platformCollider, true)`, then set it back.

## 5. Layers and simulation settings in code

```csharp
int player = LayerMask.NameToLayer("Player"), enemy = LayerMask.NameToLayer("Enemy");
Physics2D.IgnoreLayerCollision(player, enemy, true);           // separate from the 3D matrix
bool ignored = Physics2D.GetIgnoreLayerCollision(player, enemy);
```

`Physics2D.simulationMode` is `FixedUpdate` by default. `Update` steps once per frame;
`Script` never steps until you call `Physics2D.Simulate(deltaTime)`. A project that "has no
gravity" often has `m_SimulationMode` changed in `ProjectSettings/Physics2DSettings.asset`.

## Read-back checks

With the Unity CLI and a ready Editor, in Play mode:

```bash
unity command script eval --code 'var rb = Object.FindAnyObjectByType<Rigidbody2D>(); return rb.name + " " + rb.bodyType + " pos=" + rb.position + " sim=" + rb.simulated;'
```

Without it, put the same values in a PlayMode test assertion or a one-off `Debug.Log` and read
the Editor log.
