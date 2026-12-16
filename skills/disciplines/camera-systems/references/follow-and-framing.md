# Follow and framing

Contents:
1. Why `1 - exp(-rate*dt)`
2. Clamping the view to the level
3. First-person look
4. Multi-target framing and split-screen
5. Cinematic blends
6. Cinemachine component table, 3.x and 2.x

## 1. Why `1 - exp(-rate*dt)`

A naive `pos = Lerp(pos, target, k)` applies `k` per frame, so at 144 FPS it smooths far more
per second than at 30 FPS. Exponential smoothing fixes the rate per second:

```text
t = 1 - exp(-rate * dt)      // rate: 5 (floaty) .. 12 (snappy)
pos = Lerp(pos, target, t)   // converges the same way at any frame rate
```

A critically damped spring (`Vector3.SmoothDamp`) gives the same independence plus continuous
velocity and no overshoot.

Order each frame, after the target moved: dead zone, eased look-ahead, smoothing, clamp, shake.
Starting points in world units for an orthographic size of 5-6: dead zone half-extents 0.5-1,
look-ahead 1-2.5 eased over 0.2-0.4 s, smoothing rate 6-10.

## 2. Clamping the view to the level

```csharp
using UnityEngine;

public static class CameraBounds
{
    // Keeps the visible rectangle of an orthographic camera inside `level`.
    public static Vector2 Clamp(Vector2 centre, Camera cam, Rect level)
    {
        float halfH = cam.orthographicSize;
        float halfW = halfH * cam.aspect;
        return new Vector2(
            ClampAxis(centre.x, level.xMin, level.xMax, halfW),
            ClampAxis(centre.y, level.yMin, level.yMax, halfH));
    }

    private static float ClampAxis(float value, float min, float max, float half)
    {
        if (max - min <= half * 2f) return (min + max) * 0.5f;   // level smaller than the view
        return Mathf.Clamp(value, min + half, max - half);
    }
}
```

On phones the aspect ratio varies widely, so test the clamp at 4:3 and 20:9.

## 3. First-person look

- Yaw rotates the body, so movement follows the view; pitch rotates only the camera. Never let
  roll accumulate: rebuild the rotation from two floats instead of multiplying quaternions.
- Clamp pitch to about ±80-89 degrees.
- `Cursor.lockState = CursorLockMode.Locked` hides and centres the mouse. Read it from the Input
  System as a `Value` / `Vector2` action bound to `<Mouse>/delta`.
- With a Rigidbody player, rotate yaw with `Rigidbody.MoveRotation` in `FixedUpdate` but apply
  the camera's own yaw and pitch every frame, or look feels like it runs at 50 Hz.
- Stick: radial dead zone plus response curve (`input-systems`), then multiply by a turn rate in
  degrees per second and `Time.deltaTime`.

## 4. Multi-target framing and split-screen

- Put the camera at the centre of the targets' bounding box.
- 2D: set `orthographicSize` to `max(height / 2, width / 2 / aspect) + padding`, clamped.
- 3D: dolly back or change the field of view. In Cinemachine, point the Tracking Target at a
  `CinemachineTargetGroup` and add `CinemachineGroupFraming`.
- Split-screen: one `Camera` per player with its own `rect`. Cinemachine 3 pairs each Brain with
  its cameras through Output Channels. Each camera is a full culling and render pass: budget it
  with `performance-optimization`.
- In URP, a weapon or UI camera is an Overlay camera in the base camera's stack, not a second
  Base camera.

## 5. Cinematic blends

- Cinemachine blends when the highest-priority active camera changes. Set the default blend on
  the Brain, or per-pair blends with a Custom Blends asset.
- Timeline drives cameras with a Cinemachine Track bound to the Brain.
- Use a Cut blend for teleports and scene starts.

## 6. Cinemachine component table, 3.x and 2.x

| Need | Cinemachine 3.x | Cinemachine 2.x |
|------|-----------------|------------------------------|
| Camera | `CinemachineCamera` | `CinemachineVirtualCamera` |
| 2D or screen-space follow | `CinemachinePositionComposer` | `CinemachineFramingTransposer` |
| Fixed offset follow | `CinemachineFollow` | `CinemachineTransposer` |
| Orbit | `CinemachineOrbitalFollow` | `CinemachineFreeLook`, `CinemachineOrbitalTransposer` |
| Over the shoulder | `CinemachineThirdPersonFollow` | `Cinemachine3rdPersonFollow` |
| Aim at target | `CinemachineRotationComposer` | `CinemachineComposer` |
| First-person look | `CinemachinePanTilt` | `CinemachinePOV` |
| Look input | `CinemachineInputAxisController` | `CinemachineInputProvider` |
| Keep line of sight | `CinemachineDeoccluder` | `CinemachineCollider` |
| Push out of geometry | `CinemachineDecollider` | none |
| Bounds | `CinemachineConfiner2D`, `CinemachineConfiner3D` | `CinemachineConfiner` |
| Noise shake | `CinemachineBasicMultiChannelPerlin` (`AmplitudeGain`) | same class, `m_AmplitudeGain` |
| Group framing | `CinemachineTargetGroup` + `CinemachineGroupFraming` | `CinemachineTargetGroup` |

In 2.x the namespace is `Cinemachine`, fields have an `m_` prefix (`m_Lens`, `m_Priority`), and body, aim and
noise components are added in code with `vcam.AddCinemachineComponent<T>()`, not `AddComponent`.

Upgrading a project from 2.x to 3.x changes scenes, prefabs and scripts. The package has an
upgrader (Window menu or the Upgrade button on old components); do it as its own change after a
commit, not as part of a camera fix.
