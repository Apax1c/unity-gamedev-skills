# Buffer tuning, devices, touch and accessibility

Contents: buffer windows; button prompts and Steam Input; touch controls; local multiplayer;
accessibility checklist.

## Buffer windows

- Typical window: 0.1-0.2 s. Combo links are often tighter and fixed per move; a menu confirm can be
  longer.
- Use seconds of game time, not frames, so they survive frame-rate changes, pause and hit-stop.
- Consume on fire, and clear on death, scene change and cutscenes.
- Too long fires unintended actions; too short feels unresponsive. Keep the window a serialized field
  so it can be tuned from playtests.
- Jump buffering and coyote time are the same idea applied to the jump; `platformer` owns them.

## Button prompts and Steam Input

- Map buttons by **position** (`buttonSouth`, `buttonEast`, `buttonWest`, `buttonNorth`), then pick
  the icon set per controller family. `buttonSouth` is Xbox A, PlayStation Cross and Nintendo B.
- Nintendo players expect confirm on the east button; make it a setting or follow the platform rule.
- `action.GetBindingDisplayString(index, out string layout, out string control)` gives the layout and
  control name to look up in a sprite table. TMP sprite assets let you put icons inside text:
  `<sprite name="buttonSouth">`.
- **Steam Input** may sit between the pad and the game, which then sees an emulated Xbox pad. With
  Steamworks.NET, `SteamInput.GetControllerForGamepadIndex` and `GetInputTypeForHandle` return the
  real type, and `GetGlyphPNGForActionOrigin` Steam's own art.
- Support hot-swapping: re-resolve prompts on device change without a restart, and pause on
  `InputDeviceChange.Disconnected` for the active pad.

## Touch controls

- The On-Screen Stick and On-Screen Button components feed a virtual gamepad, so gameplay code does
  not change.
- Use a floating origin (the stick appears where the thumb lands) and the same radial deadzone.
- For gestures use `EnhancedTouch` (`EnhancedTouchSupport.Enable()`, then `Touch.activeTouches`).
  Track a finger by its index for the whole gesture; do not assume touch 0.
- Ignore a touch that began over UI for its whole life, not only on the first frame.
- Keep the bottom edge free of swipes: it belongs to the system's home gesture.
- Avoid precise multi-touch chords. Ask the user to test on the smallest and largest screens.

## Local multiplayer

`PlayerInputManager` joins players and pairs each with its devices. `Gamepad.current` is whichever
pad moved last, so it is wrong for anything but single-player.

## Accessibility checklist

- Full remapping of every action for every device, with conflict handling and reset to default.
- Toggle vs hold for aim, crouch and sprint.
- No required simultaneous inputs for essential actions.
- Adjustable stick sensitivity and deadzone, plus optional aim assist.
- Adjustable timing windows, and a hold option instead of button mashing.
- Independent X and Y inversion.
- No artificial input delay.
