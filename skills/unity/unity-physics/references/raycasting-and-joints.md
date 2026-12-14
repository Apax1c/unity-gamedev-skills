# Raycasting variants & joints (Unity 6.3 LTS PhysX)

Depth for `unity-physics`. All types are in `UnityEngine`. Verified against
`ScriptReference/Physics` and the joint component pages.

## LayerMask bit math

A `LayerMask` is a 32-bit set of layers. Common constructions:

```csharp
int mask = LayerMask.GetMask("Ground", "Enemy");   // by name (recommended)
int onlyGround = 1 << LayerMask.NameToLayer("Ground");  // single layer by index
int everythingButPlayer = ~(1 << LayerMask.NameToLayer("Player"));  // invert
```

`Physics.Raycast(..., layerMask)` tests only layers whose bit is set. To *ignore* triggers
in a cast, pass `QueryTriggerInteraction.Ignore` as the last argument.

## Cast variants

```csharp
private readonly RaycastHit[] _hits = new RaycastHit[8];
private readonly Collider[] _near = new Collider[16];

public void Casts(Vector3 origin, Vector3 dir, float maxDistance, float radius, LayerMask mask)
{
    // Single nearest hit along a ray: hit.point, hit.normal, hit.collider.
    if (Physics.Raycast(origin, dir, out RaycastHit hit, maxDistance, mask)) Debug.DrawLine(origin, hit.point);

    // Thick ray: can a character-sized body pass?
    bool blocked = Physics.SphereCast(origin, radius, dir, out _, maxDistance, mask);

    // All hits along the ray, unordered, into a buffer you own (no garbage): shoot-through targets.
    int count = Physics.RaycastNonAlloc(origin, dir, _hits, maxDistance, mask);

    // No direction: what is inside this volume right now?
    int inside = Physics.OverlapSphereNonAlloc(origin, radius, _near, mask);
}
```

Tips:
- `RaycastHit.normal` is the surface normal at the hit — use it to align decals or compute
  slope angle (`Vector3.Angle(hit.normal, Vector3.up)`).
- Prefer the `NonAlloc` / buffer overloads in per-frame code to avoid garbage.
- A ray starting *inside* a collider never reports that collider; start the ray outside it.
  (`Physics.queriesHitBackfaces` is a different setting: it only lets queries hit back-face
  triangles of mesh colliders.)

## Joints

Joints connect two Rigidbodies (or a body to the world if `Connected Body` is empty).

| Joint | Constrains | Typical use |
|-------|-----------|-------------|
| `FixedJoint` | all 6 DOF (rigidly attaches) | weld parts that can break apart |
| `HingeJoint` | rotation about one axis, with motor/limits/spring | doors, wheels, pendulums |
| `SpringJoint` | distance via a spring | bungee, soft tethers |
| `ConfigurableJoint` | any combination of the 6 DOF | custom ragdoll/vehicle constraints |

```csharp
// A motorised hinge (e.g. a powered door).
var hinge = gameObject.AddComponent<HingeJoint>();
hinge.axis = Vector3.up;
hinge.useMotor = true;
hinge.motor = new JointMotor { force = 100f, targetVelocity = 90f /* deg/s */ };
```

### Breakable joints

```csharp
public static void MakeBreakable(Joint joint)
{
    joint.breakForce = 500f;                 // newtons before the joint snaps
    joint.breakTorque = 500f;
}

// When it breaks, Unity calls this on the joint's GameObject and destroys the joint.
private void OnJointBreak(float breakForce) => Debug.Log($"Joint broke at {breakForce}");
```

## Gotchas

- Joints simulate in `FixedUpdate`; setting joint properties is fine from `Update` but effects
  apply on the next physics step.
- A `ConfigurableJoint`'s locked/limited axes are relative to the joint's initial orientation —
  set up the bodies in their rest pose before adding the joint.
- Very stiff joints + high mass ratios are unstable; increase `Default Solver Iterations`
  (Project Settings → Physics) before fighting it with bigger forces.
