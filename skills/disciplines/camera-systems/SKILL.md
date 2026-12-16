---
name: camera-systems
description: >
  Builds and tunes Unity game cameras with Cinemachine 3 or plain C#: 2D follow with dead zone
  and look-ahead, third-person orbit, first-person look and split-screen. Use when the camera
  lags, jitters while following, shows past the level edge, clips through walls or changes with
  frame rate. Not for shake (`game-feel`) or physics timestep jitter (`physics-tuning`).
---

# Camera systems

A good camera follows smoothly at any frame rate, leads the action, never shows outside the
level and never clips through walls. This skill owns those techniques in Unity. Prefer a
Cinemachine rig before hand-rolling one.

## When to use

- A 2D camera should follow smoothly, ignore small movements, lead motion and stay in bounds.
- A 3D third-person orbit or first-person look controller, or framing several targets.
- Fixing jitter, snapping, motion sickness or a camera that peeks past the level.

**Not this skill:** shake magnitude and triggers (`game-feel`; this skill only exposes the
offset), jitter of the body itself (`physics-tuning`), player movement (`unity-physics`,
`platformer`), look-sensitivity input curves (`input-systems`).

## Core workflow

1. **Check what the project has.** Look for `com.unity.cinemachine` in `Packages/manifest.json`
   and its major version: 2.x and 3.x have different component names and namespaces (see
   Gotchas). Do not add or upgrade the package without asking.
2. **Decide what the camera serves.** Platformer (lead the jump, see hazards), top-down (centre
   with dead zone), third-person (orbit plus collision), first-person (look only).
3. **Use the installed Cinemachine first** (`Packages/manifest.json`; 3.x names here, 2.x names in the
   reference table): `CinemachineCamera` plus Position Composer, Orbital
   Follow, Deoccluder or Confiner. Hand-roll only what the rig cannot do, or when the project
   has no Cinemachine.
4. **When hand-rolling, smooth with `1 - exp(-rate * dt)`** or `SmoothDamp`, never a fixed
   `Lerp(a, b, 0.1f)` per frame.
5. **Add a dead zone, then look-ahead** eased toward its goal so direction flips don't whip.
6. **Clamp the view, not the centre**, to the level rectangle, accounting for
   `orthographicSize` and `aspect`.
7. **For 3D, separate look from collision**: yaw and pitch on a pivot, a sphere cast pulls the
   camera in, pitch clamped.
8. **Update in `LateUpdate`**, after the target moved, and turn on Rigidbody interpolation on a
   physics-driven target.
9. **Verify with a runnable check, then by eye.** Step the follow code in an EditMode test with
   a target moving at 10 units/s for 2 s at `dt = 1/30` and at `dt = 1/144`, and compare how far
   the camera trails. With `rate = 8` the lag is about 1.09 and 1.22 units; a fixed
   `Lerp(..., 0.1f)` gives about 3.0 and 0.6, a sign the follow depends on frame rate. Then ask
   the user to run into corners, walls and level edges and report jitter, peeking or snapping.

## Patterns

### 1. Cinemachine 3: 2D follow with dead zone, look-ahead and bounds

```csharp
using Unity.Cinemachine;                         // 3.x namespace; 2.x used "Cinemachine"
using UnityEngine;

// Builds the rig in code; normally you add the same components in the Inspector.
public static class FollowRig2D
{
    public static CinemachineCamera Create(Transform target, Collider2D levelBounds)
    {
        var go = new GameObject("CM Player");
        var cam = go.AddComponent<CinemachineCamera>();
        cam.Follow = target;
        cam.Lens.OrthographicSize = 6f;

        var composer = go.AddComponent<CinemachinePositionComposer>();
        composer.Damping = new Vector3(0.5f, 0.5f, 0f);      // seconds to catch up; lower = snappier
        composer.Composition.DeadZone.Enabled = true;
        composer.Composition.DeadZone.Size = new Vector2(0.1f, 0.15f);   // fraction of the screen
        composer.Lookahead.Enabled = true;
        composer.Lookahead.Time = 0.3f;
        composer.Lookahead.Smoothing = 10f;                  // low values make the view whip

        var confiner = go.AddComponent<CinemachineConfiner2D>();
        confiner.BoundingShape2D = levelBounds;              // Polygon or Composite Collider 2D
        confiner.InvalidateBoundingShapeCache();             // call again if the shape changes
        return cam;
    }
}
```

The Main Camera needs one `CinemachineBrain`. Switch cameras by changing `Priority` or enabling
another `CinemachineCamera`; the Brain blends.

### 2. Frame-rate-independent follow without Cinemachine

```csharp
using UnityEngine;

public class SmoothFollow2D : MonoBehaviour
{
    [SerializeField] private Transform target;
    [SerializeField] private float rate = 8f;                       // 5 floaty .. 12 snappy
    [SerializeField] private Vector2 deadZone = new(0.8f, 0.5f);    // half-extents, world units
    [SerializeField] private float lookAhead = 1.5f;
    [SerializeField] private float lookAheadRate = 4f;

    /// <summary>Additive offset written by the shake code (see game-feel).</summary>
    public Vector2 ShakeOffset { get; set; }

    private Vector2 _focus, _lead, _smoothed, _lastTarget;

    private void OnEnable() { if (target) SnapTo(target.position); }

    // Call after a teleport or respawn, or the camera slingshots across the level.
    public void SnapTo(Vector2 position)
    {
        _focus = _smoothed = _lastTarget = position;
        _lead = Vector2.zero;
    }

    private void LateUpdate()
    {
        float dt = Time.deltaTime;
        if (!target || dt <= 0f) return;
        Vector2 p = target.position;

        // Move the focus only by the overflow beyond the dead zone.
        Vector2 to = p - _focus;
        _focus.x += Mathf.Max(Mathf.Abs(to.x) - deadZone.x, 0f) * Mathf.Sign(to.x);
        _focus.y += Mathf.Max(Mathf.Abs(to.y) - deadZone.y, 0f) * Mathf.Sign(to.y);

        // Ease the lead itself, so a direction flip does not whip the view.
        Vector2 velocity = (p - _lastTarget) / dt;
        _lastTarget = p;
        Vector2 leadGoal = Vector2.ClampMagnitude(velocity, 1f) * lookAhead;
        _lead = Vector2.Lerp(_lead, leadGoal, 1f - Mathf.Exp(-lookAheadRate * dt));

        // RIGHT: same feel at any frame rate. WRONG: Lerp(a, b, 0.1f) every frame.
        _smoothed = Vector2.Lerp(_smoothed, _focus + _lead, 1f - Mathf.Exp(-rate * dt));

        Vector2 final = _smoothed + ShakeOffset;        // shake last, never into _smoothed
        transform.position = new Vector3(final.x, final.y, transform.position.z);
    }
}
```

`Vector3.SmoothDamp(current, goal, ref velocity, smoothTime)` is an equally good choice and
also keeps velocity continuous.

### 3. Third-person orbit with collision push-in

With Cinemachine 3: `CinemachineCamera` + `CinemachineOrbitalFollow` +
`CinemachineRotationComposer` + `CinemachineDeoccluder`, and `CinemachineInputAxisController`
to read look input. Without it:

```csharp
using UnityEngine;

public class OrbitCamera : MonoBehaviour
{
    [SerializeField] private Transform pivot;             // at shoulder height on the player
    [SerializeField] private float distance = 4f;
    [SerializeField] private float probeRadius = 0.25f;   // larger than the near-plane half-size
    [SerializeField] private LayerMask obstacles = ~0;    // exclude the player's own layer

    private float _yaw, _pitch, _current;

    private void Awake() => _current = distance;

    // Degrees. Mouse delta is already per frame; multiply stick input by Time.deltaTime.
    public void AddLook(Vector2 degrees)
    {
        _yaw += degrees.x;
        _pitch = Mathf.Clamp(_pitch - degrees.y, -45f, 80f);     // unclamped pitch flips over
    }

    private void LateUpdate()
    {
        Quaternion rotation = Quaternion.Euler(_pitch, _yaw, 0f);
        Vector3 back = rotation * Vector3.back;
        bool blocked = Physics.SphereCast(pivot.position, probeRadius, back, out RaycastHit hit,
                                          distance, obstacles, QueryTriggerInteraction.Ignore);
        float goal = blocked ? hit.distance : distance;
        // Pull in at once so the wall never shows; ease back out.
        _current = goal < _current
            ? goal
            : Mathf.Lerp(_current, goal, 1f - Mathf.Exp(-6f * Time.deltaTime));
        transform.SetPositionAndRotation(pivot.position + back * _current, rotation);
    }
}
```

### 4. Shake hook

`game-feel` owns the trauma model. Give it one place to write: `ShakeOffset` above, or with
Cinemachine a `CinemachineBasicMultiChannelPerlin` (`AmplitudeGain`, `FrequencyGain`) for
continuous shake and `CinemachineImpulseSource` plus `CinemachineImpulseListener` for impacts.

## Gotchas

- **Cinemachine 2 names in a 3.x project.** `CinemachineVirtualCamera`,
  `CinemachineFramingTransposer`, `CinemachineCollider` and `m_`-prefixed fields are 2.x. In 3.x
  use `CinemachineCamera`, `CinemachinePositionComposer`, `CinemachineDeoccluder`, namespace
  `Unity.Cinemachine`. Match the version already in the project.
- **`Lerp(pos, target, const)` per frame** depends on frame rate: floatier at 30 FPS, snappier
  at 144.
- **Jitter while following a Rigidbody**: the body moves at the fixed step, the camera at the
  display rate. Set `Interpolate` on the body and follow in `LateUpdate`. Setting
  `transform.position` on that body elsewhere cancels interpolation.
- **Jitter only with Cinemachine**: the Brain's Update Method does not match how the target
  moves. Use Smart Update or Late Update with an interpolated body.
- **One-frame lag** when following in `Update` before the target has moved.
- **Camera parented to the moving player** inherits every bump and rotation. Keep it at the
  scene root and follow in code or with a rig.
- **Clamping the centre instead of the view** shows empty space past the edge. Clamp to
  `[min + halfView, max - halfView]`, and centre on an axis where the level is smaller than the
  view.
- **`CinemachineConfiner2D` does nothing** or keeps the old shape: the shape must be a Polygon or
  Composite Collider 2D, and changes at runtime need `InvalidateBoundingShapeCache()`.
- **Clipping through walls** in 3D: cast a sphere, not a ray, and exclude the player's layer.
- **Slingshot after teleport or respawn**: call `SnapTo`, or in Cinemachine
  `OnTargetObjectWarped(target, delta)`.
- **Mouse look multiplied by `Time.deltaTime`** makes sensitivity depend on frame rate. Mouse
  delta is already per frame; only stick input is a rate.
- **More than one enabled `AudioListener`** after adding split-screen cameras logs a warning
  every frame. Keep one.

## References

- `references/follow-and-framing.md`: read for the smoothing derivation, view clamping,
  first-person details, group framing, split-screen, cutscene blends and the Cinemachine 3
  component table with its 2.x names.

## Related skills

- `game-feel`: shake trauma and triggers; writes this skill's offset.
- `unity-physics`, `platformer`: the player the camera frames.
- `physics-tuning`: timestep and interpolation for the bodies being followed.
- `input-systems`, `unity-input-system`: look sensitivity, invert and stick response curves.

## Version notes

- Cinemachine 3 needs Unity 2022.3 or newer. Many Unity 2022 projects still use 2.x: keep it and take the
  names from the table in `references/follow-and-framing.md`.
- The C# without Cinemachine works on every version.
