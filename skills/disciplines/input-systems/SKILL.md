---
name: input-systems
description: >
  Input architecture for Unity games: named actions instead of raw keys, stick deadzones and
  response curves, buffered presses, device switching with button prompts, touch controls and
  accessible controls. Use for a drifting stick, a dropped or double press, wrong button icons or
  planning controller support. Not for coyote time (`platformer`) or `.inputactions` assets,
  PlayerInput and the rebind API (`unity-input-system`).
---

# Input systems

Gameplay reads named **actions** (`Jump`, `Attack`, `Move`); bindings from keys, buttons and touch
to those actions are data. Rebinding, multi-device support and most input accessibility fall out of
that one indirection. This skill is the architecture; `unity-input-system` is the package API.

## When to use

- Designing an input layer: actions, per-device bindings, device detection and prompts.
- Stick handling: deadzones, response curves, sensitivity.
- Buffering discrete presses (attack during recovery, dodge, combo links, menu confirm).
- Touch controls, or accessible controls: full remap, toggle vs hold, no required chords.

**Not this skill:** coyote time, jump buffering and variable jump height belong to `platformer`.
Action assets, `PlayerInput`, interactions and the rebinding calls are `unity-input-system`. Saving
bindings is a settings write (`save-systems`). Menu focus is `game-ui-ux`.

## Core workflow

1. **Inventory before editing.** Read Active Input Handling in Player Settings, list the actions in
   the `.inputactions` asset, and grep for raw reads: `Input.GetKey`, `Input.GetAxis`,
   `Keyboard.current`, `Gamepad.current`. Raw reads in gameplay code are the first thing to
   replace.
2. **Name actions by intent**, not by key, and give each one a keyboard and a gamepad binding.
   Touch routes through the same actions (On-Screen Button and Stick components).
3. **Match the read to the action.** Edge (pressed this frame) for discrete actions, value for
   continuous ones.
4. **Filter analog input** with a radial deadzone and a separate response curve.
5. **Buffer discrete presses** that arrive a little before they are legal, in game time, consumed
   when they fire.
6. **Sample in `Update`, use in `FixedUpdate`.** Store the axis value and buffer the press; the
   physics step consumes them.
7. **Check it yourself, then ask for the device test** (see "Check it" below).

## Patterns

### 1. One input reader, consumed by the physics step

```csharp
using UnityEngine;
using UnityEngine.InputSystem;

public class PlayerControls : MonoBehaviour
{
    [SerializeField] private InputActionReference move, attack;    // from the .inputactions asset
    public Vector2 Move { get; private set; }
    public ActionBuffer Buffer { get; } = new();

    private void OnEnable() { move.action.Enable(); attack.action.Enable(); }
    private void OnDisable() { move.action.Disable(); attack.action.Disable(); Buffer.Clear(); }

    private void Update()
    {
        Move = Vector2.ClampMagnitude(move.action.ReadValue<Vector2>(), 1f);   // no fast diagonals
        if (attack.action.WasPressedThisFrame()) Buffer.Press("Attack", Time.time);
    }
}
// WRONG: if (Input.GetKey(KeyCode.Space)) Jump();   // cannot be rebound, keyboard only, and a held
// check, so it fires every frame. GetKeyDown inside FixedUpdate misses presses.
```

If `PlayerInput` or a generated C# wrapper already owns the actions, read them through it instead of
enabling the same asset twice.

### 2. Buffer for discrete presses

```csharp
using System.Collections.Generic;

public class ActionBuffer
{
    public float Window = 0.15f;                         // seconds; 0.1-0.2 suits attacks and dodges
    private readonly Dictionary<string, float> _pressedAt = new();

    public void Press(string action, float now) => _pressedAt[action] = now;

    public bool Consume(string action, float now)
    {
        if (!_pressedAt.TryGetValue(action, out float at)) return false;
        _pressedAt.Remove(action);                       // one press fires one action
        return now - at <= Window;
    }

    public void Clear() => _pressedAt.Clear();           // on death, pause, cutscene, scene change
}
```

Call `Consume` only where the action is legal, such as the first frame after attack recovery. Use
`Time.time`, which freezes during pause and slows in hit-stop, not `unscaledTime`. When two buffered
actions become legal together, choose by a fixed priority.

### 3. Radial deadzone and response curve

The Input System already applies a radial `StickDeadzone` processor to gamepad sticks (defaults 0.125
to 0.925 in Project Settings). Change it there. Use code only for a player-facing setting or a
custom virtual stick:

```csharp
using UnityEngine;

public static class StickFilter
{
    // deadZone in [0, 1), curve > 0. Curve above 1 gives finer aim near the centre.
    public static Vector2 Apply(Vector2 stick, float deadZone = 0.2f, float curve = 1f)
    {
        float magnitude = stick.magnitude;
        if (magnitude <= deadZone) return Vector2.zero;
        // Rescale so motion starts from 0 at the edge of the deadzone.
        float scaled = Mathf.Min((magnitude - deadZone) / (1f - deadZone), 1f);
        return stick / magnitude * Mathf.Pow(scaled, curve);
    }
}
// WRONG: zeroing x and y separately: it snaps diagonal movement to the axes.
```

Keep the curve separate from sensitivity (a gain, usually a camera turn rate) and expose both.

### 4. Last-used device and button prompts

```csharp
using System;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.InputSystem.DualShock;
using UnityEngine.InputSystem.Switch;

public enum PromptSet { KeyboardMouse, Xbox, PlayStation, Nintendo, Touch }

public class PromptSwitcher : MonoBehaviour
{
    public static PromptSet Current { get; private set; }
    public static event Action<PromptSet> Changed;

    private void OnEnable() => InputSystem.onActionChange += OnActionChange;
    private void OnDisable() => InputSystem.onActionChange -= OnActionChange;

    private static void OnActionChange(object source, InputActionChange change)
    {
        if (change != InputActionChange.ActionPerformed || source is not InputAction action) return;
        PromptSet next = Classify(action.activeControl?.device);
        if (next == Current) return;
        Current = next;
        Changed?.Invoke(next);                 // prompt icons re-read their sprite
    }

    private static PromptSet Classify(InputDevice device) => device switch
    {
        DualShockGamepad => PromptSet.PlayStation,
        SwitchProControllerHID => PromptSet.Nintendo,
        Gamepad => PromptSet.Xbox,
        Touchscreen => PromptSet.Touch,
        null => Current,
        _ => PromptSet.KeyboardMouse,
    };
}
```

`SwitchProControllerHID` exists on desktop platforms; wrap that line in
`#if UNITY_EDITOR || UNITY_STANDALONE` when the game also targets consoles or phones.

## Check it

1. Audit bindings: every gameplay action has a keyboard and a gamepad binding, and no two actions in
   the same map share a control. Read the `.inputactions` JSON for this.
2. EditMode tests for the pure parts: deadzone output at 0, at the edge and on a diagonal; a buffered
   press fires once and expires after the window.
3. Grep gameplay code for raw reads again; none outside debug tools.
4. Ask the user to plug in a gamepad, rebind one action, restart, and report whether the binding
   survived and the prompts switch when they touch the keyboard. Do not report device behaviour you
   have not had confirmed.

## Gotchas

- **Presses lost in `FixedUpdate`.** "Pressed this frame" is true for one rendered frame, which may
  have no physics step, or two. Buffer in `Update`.
- **`InvalidOperationException` on `Input.GetKey`**: Active Input Handling is set to the Input System
  only. Move the code to actions, or set Both while migrating.
- **A buffered press fires after respawn** because nothing calls `Clear()`.
- **WASD in the wrong place on AZERTY**: `<Keyboard>/w` in the Input System is already the physical
  position. Show the label with `GetBindingDisplayString()`, not the path.
- **Action fires in menus**: the gameplay map is still enabled. Switch maps; don't test a
  `isPaused` flag in every script.
- **The same press confirms a dialog and attacks**: the map was switched inside the callback. Wait
  one frame before enabling gameplay.
- **Steam Input reports every pad as Xbox** when it is on for that controller, so glyphs are wrong.
  Ask Steam for the real type (see the reference).
- **Mouse delta multiplied by `deltaTime`** ties sensitivity to frame rate. Only sticks are rates.
- **Touch and mouse both fire**: `Pointer` covers both. Bind `<Pointer>/press` once.
- **Hold-only actions, required chords and fixed sensitivity** block some players. Offer toggle vs
  hold, single-input alternatives and sensitivity settings.

## References

- `references/buffering-and-accessibility.md`: read when tuning buffer windows, choosing glyphs with
  Steam Input, building touch controls, or reviewing the accessibility checklist for controls.

## Related skills

- `unity-input-system`: action assets, `PlayerInput`, interactions, rebinding and its persistence.
- `platformer`: coyote time, jump buffering and jump feel.
- `game-ui-ux`: menu focus and navigation; `camera-systems`: look sensitivity and invert.

## Version notes

- The code uses the Input System package (1.7 and newer). The legacy Input Manager still works in Unity 6
  but is not recommended for new projects.
