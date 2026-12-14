# Fixed timestep, interpolation, CCD and stability

Contents: how Unity steps physics; interpolation; continuous collision detection; solver
iterations; sleeping; manual simulation; stability checklist.

## How Unity steps physics

Unity runs the accumulator loop for you; this is what the settings mean:

```text
accumulated += min(frameTime, maximumDeltaTime) * timeScale
while accumulated >= fixedDeltaTime:
    FixedUpdate(); simulate(fixedDeltaTime); OnTrigger/OnCollision callbacks
    accumulated -= fixedDeltaTime
Update(); LateUpdate(); render
```

- Zero, one or several steps per frame is normal. At 144 FPS and 50 Hz most frames have none, which
  is why "pressed this frame" read in `FixedUpdate` misses input.
- Fixed Timestep default 0.02 (50 Hz). For a 60 FPS action game, 0.01666667 matches the display; for
  a simple mobile game 0.02-0.033 saves CPU.
- Maximum Allowed Timestep bounds steps per frame to `maximumDeltaTime / fixedDeltaTime`. Too high:
  one hitch causes many steps, which cause the next hitch. Too low: the game runs in slow motion
  below that frame rate.
- After changing the Fixed Timestep, re-test every tuned value: damping, joint springs and stacks
  respond to step size.

## Interpolation

- **Interpolate** draws between the previous and current physics state: smooth, up to one step
  late. The default choice for the player and anything the camera follows.
- **Extrapolate** predicts from velocity: no delay, but overshoots into walls.
- It costs a transform write per body per frame, so leave it off for hundreds of background props.
- With interpolation on, `transform.position` in `Update` is the drawn position and `body.position`
  the simulated one. Use `body.position` for gameplay maths in `FixedUpdate`.

## Continuous collision detection

Discrete detection tests positions once per step, so a body that moves more than its own thickness
can pass a thin collider. At 50 Hz, 40 m/s is 0.8 m per step.

- Enable a continuous mode only on bodies that need it.
- Cheaper fixes: thicken invisible wall colliders outward, cap speed, or cast for bullets.
- Raising the physics rate helps everything and costs everywhere.
- Do not count on triggers for fast bodies: make the trigger deeper than one step, or cast.

## Solver iterations

More iterations mean stiffer stacks and joints at CPU cost. Set them per body
(`Rigidbody.solverIterations`) for the one rope or ragdoll that needs it, not globally. For joints
also try Enable Preprocessing off, a smaller mass ratio, and projection on `CharacterJoint` and
`ConfigurableJoint`.

## Sleeping

Bodies at rest stop simulating until touched. Sleep Threshold is mass-normalized kinetic energy.
Moving a static collider away from under a sleeping body may not wake it: call `WakeUp()`.

## Manual simulation

`Physics.simulationMode = SimulationMode.Script` with `Physics.Simulate(step)` lets a test or a
trajectory preview advance physics without waiting. For a preview, use a separate physics scene
(`SceneManager.CreateScene` with `LocalPhysicsMode.Physics3D`), so the real world does not move.
Do not build lockstep multiplayer on PhysX: results are not guaranteed to match across platforms.

## Stability checklist

- Physics in `FixedUpdate`; visible bodies interpolated.
- Maximum Allowed Timestep set on purpose.
- Continuous modes on small fast bodies; maximum speed capped.
- Mass ratios under about 1:10; gravity and damping tuned for feel, not mass.
- Uniform scale on colliders; no negative scale.
- No `transform` writes on dynamic bodies.
- Layer matrix trimmed, in 3D and 2D separately.
- Tested at 30 FPS and uncapped.
