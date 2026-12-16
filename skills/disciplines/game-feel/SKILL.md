---
name: game-feel
description: >
  Adds juice to a working Unity mechanic: trauma-based screen shake, hit-stop, eased tweens,
  squash and stretch, flash and knockback. Use when the game feels flat, weightless or not
  punchy, or hits and jumps should feel satisfying. Not for coyote time (`platformer`), input
  buffering (`input-systems`), camera follow (`camera-systems`), particle setup (`unity-vfx`) or
  HUD layout (`game-ui-ux`).
---

# Game feel (juice)

Feedback sells an action: several small, brief, exaggerated responses fired together on one
event. This skill adds that layer on top of a working mechanic. It never changes the simulation:
shake moves the camera, squash scales a visual child, and neither touches the Rigidbody.

## When to use

- A hit, jump, landing, dash, pickup, death or button press works but feels weak.
- Adding or tuning shake, hit-stop, easing, squash and stretch, flash, knockback, number pops.
- Deciding how much juice is enough, and adding reduce-shake and reduce-flash options.

**Not this skill:** jump controller math (`platformer`), input buffering and rebinding
(`input-systems`), camera follow (`camera-systems`, which exposes the offset this skill writes),
mixing and ducking (`audio-design`), shader dissolves (`shader-programming`), building the
particle systems (`unity-vfx`), Animator setup (`unity-animation`).

## Workflow

1. **Find the event hooks.** Juice attaches to discrete events (`Hit`, `Landed`, `PickedUp`,
   `Died`). If the mechanic raises none, add C# events or an event channel first; never poll.
2. **Check for a tween package** already in the project (PrimeTween, DOTween, LitMotion) and use
   it. Do not add one without asking; the coroutine patterns below need nothing.
3. **Assign each event a tier** (table below), then fire that tier's bundle from one
   `Feedback.Play(tier, position)` call so the whole game stays proportional.
4. **Start with 2-3 channels per event** (sound, particles, shake), play, and add channels until
   the event reads. Hit-stop and shake are the strongest and most abused; keep them for impacts.
5. **Ease everything that moves.** Overshoot (`OutBack`) for pops, ease-out for settling, ease-in
   only for anticipation.
6. **Decide what runs during hit-stop.** `Time.timeScale` slows `deltaTime`, `WaitForSeconds`,
   Animators and particles. Shake decay and UI tweens should use unscaled time.
7. **Ship accessibility toggles**: shake strength 0-100 %, reduce flashing, reduce camera motion.
8. **Verify in a PlayMode test, then by eye.** Fire the event twice 30 ms apart and assert time
   scale is back to 1 after the longer stop, trauma reaches 0 within `1 / decay` seconds, and
   every scale ends at exactly its rest value. Then ask the user to play it and report whether the
   hit reads and whether input still registers during the freeze.

## Tiers

| Tier | Trauma | Hit-stop | Particles | Extra | Example events |
|------|:------:|:--------:|:---------:|-------|----------------|
| small | 0.10-0.20 | none | 0-4 | tick SFX | footstep, coin, UI hover |
| medium | 0.30-0.50 | 0.04-0.06 s | 6-12 | flash | normal hit, landing, pickup |
| large | 0.70-1.00 | 0.10-0.15 s | 20-40 | flash, zoom, number | crit, boss hit, death, explosion |

## Patterns

### 1. Screen shake from decaying trauma

```csharp
using UnityEngine;

// Put this on the Camera, with the follow script on its parent. It moves only local space.
// Shake = trauma squared: light hits barely move, heavy hits punch, and it always ends.
public class CameraShake : MonoBehaviour
{
    [SerializeField] private float decay = 1.2f;                    // trauma lost per real second
    [SerializeField] private Vector2 maxOffset = new(0.35f, 0.25f); // world units
    [SerializeField] private float maxRoll = 4f;                    // degrees
    [Range(0f, 1f)] public float strength = 1f;                     // player setting

    private float _trauma, _t;
    private Vector3 _restPosition;
    private Quaternion _restRotation;

    private void Awake()
    {
        _restPosition = transform.localPosition;
        _restRotation = transform.localRotation;
    }

    public void AddTrauma(float amount) => _trauma = Mathf.Clamp01(_trauma + amount);  // hits add up

    private void LateUpdate()
    {
        if (_trauma <= 0f) return;
        // Unscaled: the shake keeps decaying during hit-stop instead of freezing off-centre.
        _trauma = Mathf.Max(_trauma - decay * Time.unscaledDeltaTime, 0f);
        _t += Time.unscaledDeltaTime * 25f;
        float shake = _trauma * _trauma * strength;
        // Smooth noise. WRONG: Random.insideUnitCircle every frame, which buzzes like static.
        var offset = new Vector3(maxOffset.x * Noise(0f), maxOffset.y * Noise(10f), 0f) * shake;
        transform.localPosition = _restPosition + offset;
        transform.localRotation = _restRotation * Quaternion.Euler(0f, 0f, maxRoll * shake * Noise(20f));
        // At trauma 0 shake is 0, so the last frame lands exactly on the rest pose.
    }

    private float Noise(float row) => Mathf.PerlinNoise(_t, row) * 2f - 1f;
}
```

With Cinemachine 3, drive `CinemachineBasicMultiChannelPerlin.AmplitudeGain` with
`trauma * trauma`, or use `CinemachineImpulseSource.GenerateImpulse()` for one-off hits with a
`CinemachineImpulseListener` on the camera. Tick Ignore Time Scale on the Brain if the shake must
run through hit-stop.

### 2. Hit-stop that survives overlapping hits

```csharp
using System.Collections;
using UnityEngine;

public class HitStop : MonoBehaviour
{
    private float _until;
    private Coroutine _running;

    public void Stop(float duration = 0.08f, float scale = 0.05f)
    {
        if (Time.timeScale == 0f) return;                           // paused: do not unpause the game
        _until = Mathf.Max(_until, Time.unscaledTime + duration);   // overlaps extend, never cut short
        Time.timeScale = scale;
        _running ??= StartCoroutine(Run());
    }

    private IEnumerator Run()
    {
        // Real time. WaitForSeconds would crawl here, and never finish at scale 0.
        while (Time.unscaledTime < _until) yield return null;
        if (Time.timeScale != 0f) Time.timeScale = 1f;              // the pause menu opened meanwhile
        _running = null;
    }

    private void OnDisable()
    {
        if (_running == null) return;
        _running = null;                                            // disabling the object kills it
        if (Time.timeScale != 0f) Time.timeScale = 1f;
    }
}
```

If the pause menu can open during a stop, let one owner set `Time.timeScale` from both requests
(paused, hit-stop, slow motion) instead of each writing it.

### 3. Squash, stretch and overshoot

```csharp
using System.Collections;
using UnityEngine;

public class SquashPop : MonoBehaviour
{
    [SerializeField] private Transform visual;      // a child with the sprite, never the collider
    [SerializeField] private float duration = 0.18f;
    private Vector3 _rest;
    private Coroutine _pop;

    private void Awake() => _rest = visual.localScale;

    public void Pop()
    {
        if (_pop != null) StopCoroutine(_pop);      // two pops fighting end at the wrong scale
        _pop = StartCoroutine(Run());
    }

    private IEnumerator Run()
    {
        // Keep the area roughly constant: stretch one axis, squash the other, spring back.
        Vector3 from = Vector3.Scale(_rest, new Vector3(1.3f, 0.7f, 1f));
        for (float t = 0f; t < duration; t += Time.deltaTime)
        {
            visual.localScale = Vector3.LerpUnclamped(from, _rest, EaseOutBack(t / duration));
            yield return null;
        }
        visual.localScale = _rest;                  // always finish on the exact rest value
        _pop = null;
    }

    private static float EaseOutBack(float k)       // 0 to 1, peaks about 10 % past 1
    {
        const float c1 = 1.70158f, c3 = c1 + 1f;
        float m = k - 1f;
        return 1f + c3 * m * m * m + c1 * m * m;
    }
}
```

### 4. Hit flash without material leaks

```csharp
using System.Collections;
using UnityEngine;

public class HitFlash : MonoBehaviour
{
    [SerializeField] private Renderer target;
    [SerializeField] private string property = "_FlashAmount";   // a 0..1 float in your shader
    private MaterialPropertyBlock _block;
    private Coroutine _flash;

    private void Awake() => _block = new MaterialPropertyBlock();

    public void Flash(float seconds = 0.08f)
    {
        if (_flash != null) StopCoroutine(_flash);
        _flash = StartCoroutine(Run(seconds));
    }

    private IEnumerator Run(float seconds)
    {
        Set(1f);
        yield return new WaitForSecondsRealtime(seconds);
        Set(0f);
        _flash = null;
    }

    // renderer.material would create a copy that you must destroy yourself.
    private void Set(float amount)
    {
        target.GetPropertyBlock(_block);
        _block.SetFloat(property, amount);
        target.SetPropertyBlock(_block);
    }
}
```

`SpriteRenderer.color` multiplies, so it can tint but never flash a sprite white: that needs a
shader property. A property block takes the renderer out of SRP Batcher batching while set; call
`SetPropertyBlock(null)` afterwards on objects that appear in large numbers.

## Gotchas

- **Shaking or scaling the object with the Rigidbody or collider** desyncs physics and aim. Use a
  visual-only child or the camera offset.
- **Hit-stop never ends**: `WaitForSeconds` does not advance at time scale 0.
- **Time scale stuck after a scene change** because the object running the coroutine was
  destroyed. Restore it in `OnDisable`.
- **Physics looks choppy at low time scale**: `FixedUpdate` runs less often in real time. Turn on
  Rigidbody interpolation for slow motion.
- **UI tweens crawl during hit-stop.** Use `Time.unscaledDeltaTime`, Animator Update Mode
  Unscaled Time, or the tween package's unscaled option.
- **Time scale does not slow audio**, so a long freeze plays the impact over a frozen picture.
- **Tweening an object that gets destroyed** throws `MissingReferenceException` or logs warnings.
  Stop the tween in `OnDisable`, especially on pooled objects, and reset scale and colour there.
- **A scale pop on a UI element inside a Layout Group** is fine, but animating its size or anchors
  rebuilds the layout every frame.
- **Over-juicing routine actions** hides real impacts. Footsteps get the small tier or nothing.
- **Feedback that blocks input.** Keep freezes under about 0.15 s and buffer input through them.
- **Flashing past the photosensitivity limit.** Large bright flashes stay at or under three per
  second (WCAG 2.3.1); a reduce-flashing option replaces them with a tint.
- **Haptics**: `Handheld.Vibrate()` is one long buzz. Use a haptics package for light taps, and
  always offer a toggle.

## References

- `references/feedback-recipes.md`: read when you need trauma tuning ranges, the easing cheat
  sheet, knockback, damage-number and particle recipes, or the accessibility toggles.

## Related skills

- `camera-systems`: owns follow and framing; this skill only writes the shake offset.
- `unity-vfx`: the particle bursts; `unity-animation`: Animator clips and events.
- `audio-design`: the sound layer of each feedback bundle.
- `physics-tuning`: knockback forces and a stable timestep.
- `platformer`: the jump controls that juice sits on top of.

## Version notes

- The C# needs no packages and works on Unity 2022 and newer. Cinemachine 2 names the same field `m_AmplitudeGain`.
- WCAG 2.2 success criterion 2.3.1, three flashes or below threshold
  (https://www.w3.org/WAI/WCAG22/Understanding/three-flashes-or-below-threshold.html).
- Trauma-based shake follows Squirrel Eiserloh's GDC 2016 talk "Math for Game Programmers:
  Juicing Your Cameras With Math".
