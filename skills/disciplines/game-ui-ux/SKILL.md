---
name: game-ui-ux
description: >
  Design and layout rules for Unity HUDs and menus in uGUI and UI Toolkit: anchors, CanvasScaler,
  safe areas, gamepad focus, screen stack, event-driven HUDs, canvas rebuild cost and
  accessibility minimums. Use for menus, health bars or inventory screens, or UI that breaks on
  ultrawide, tablets or notched phones. Not for button juice (`game-feel`) or rebinding
  (`input-systems`).
---

# Game UI/UX

Make every HUD and menu work on a phone, an ultrawide monitor and a TV, with touch, a mouse or
only a gamepad. This skill decides layout, scaling, focus, screen flow and how UI listens to game
state in Unity.

## When to use

- Building a HUD, a menu, an inventory or shop screen, or any overlay.
- Fixing UI that breaks at other resolutions, ignores the notch, strands a gamepad user, or polls
  game state every frame.
- Structuring screen flow (title, game, pause, settings, confirm) as a stack.

**Not this skill:** visual juice (`game-feel`), conversation logic (`dialogue-systems`), rebinding
logic (`input-systems`, `unity-input-system`), UI art and icons (`create-game-assets`). If Unity's
official plugin is installed, its `ui-ugui` and `ui-uitk` skills own component and USS details;
use them with the rules here.

## Workflow

1. **Inspect the project's UI first**: uGUI or UI Toolkit, the CanvasScaler or PanelSettings
   values, fonts, the screen-switching code, Active Input Handling and target devices. Follow the
   system already in use; for a new project use uGUI for world-space and heavily animated UI, and
   UI Toolkit for dense menus and Editor tools.
2. **Lay out with anchors and layout groups.** Anchor to edges, corners or centre. A hard-coded
   position is correct at one resolution only.
3. **Set one scaling policy**: Scale With Screen Size, a reference resolution (1920x1080
   landscape, 1080x1920 portrait), and Match set by the axis that must never clip.
4. **Inset critical UI to the safe area** (health, timers, buttons); backgrounds bleed to the edge.
5. **Make every screen gamepad-navigable** if a gamepad is a target: one control selected on open,
   explicit navigation where the automatic guess is wrong, focus trapped inside modals.
6. **Model screens as a stack.** Push for overlays, pop for back (also the Android back button);
   only the top screen takes input, and the one below gets its selection back.
7. **Drive the HUD from events.** Subscribe in `OnEnable`, unsubscribe in `OnDisable`, and set the
   initial value once, because events do not replay.
8. **Split canvases by update rate** and turn off Raycast Target on everything that is not
   clickable.
9. **Verify, then look.** Run a PlayMode test that opens each screen and fails if
   `EventSystem.current.currentSelectedGameObject` is null. Check the Device Simulator or Game view
   at 16:9, 21:9, 4:3 and a notched 20:9 phone, in both orientations if supported. Ask the user to
   play through the menus with only a gamepad, or with one thumb, and report dead ends.

## Patterns

### 1. Scaling settings

```text
CanvasScaler   Scale With Screen Size, Reference Resolution 1920x1080, Match Width Or Height
               Match 0 = width drives (portrait phones), 1 = height drives (landscape), 0.5 = blend
PanelSettings  UI Toolkit: the same three settings live on the PanelSettings asset
```

Anchor the `RectTransform` to its corner and set the pivot to the same corner, or the element grows
in every direction when its size changes.

### 2. Safe-area inset

```csharp
using UnityEngine;

// On a full-screen RectTransform under the Canvas; put critical HUD inside it.
[RequireComponent(typeof(RectTransform))]
public class SafeAreaPanel : MonoBehaviour
{
    private Rect _applied;
    private Vector2Int _screen;

    private void OnEnable() => Apply();

    private void Update()           // rotation, foldables and split view change it at runtime
    {
        if (_applied != Screen.safeArea || _screen.x != Screen.width || _screen.y != Screen.height)
            Apply();
    }

    private void Apply()
    {
        if (Screen.width <= 0 || Screen.height <= 0) return;
        _applied = Screen.safeArea;
        _screen = new Vector2Int(Screen.width, Screen.height);

        var rect = (RectTransform)transform;
        rect.anchorMin = new Vector2(_applied.xMin / _screen.x, _applied.yMin / _screen.y);
        rect.anchorMax = new Vector2(_applied.xMax / _screen.x, _applied.yMax / _screen.y);
        rect.offsetMin = rect.offsetMax = Vector2.zero;
    }
}
```

### 3. Screen stack with focus restore

```csharp
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.EventSystems;

[RequireComponent(typeof(CanvasGroup))]
public class UIScreen : MonoBehaviour                     // UIScreen.cs
{
    [SerializeField] private GameObject defaultSelected;
    private CanvasGroup _group;
    private GameObject _lastSelected;

    private void Awake() => _group = GetComponent<CanvasGroup>();

    public void SetInteractive(bool on)
    {
        EventSystem events = EventSystem.current;
        if (!on) _lastSelected = events.currentSelectedGameObject;
        _group.interactable = on;                         // also removes it from navigation
        _group.blocksRaycasts = on;
        if (on) events.SetSelectedGameObject(_lastSelected ? _lastSelected : defaultSelected);
    }
}

public class ScreenStack : MonoBehaviour                  // ScreenStack.cs
{
    private readonly Stack<UIScreen> _stack = new();

    public void Push(UIScreen screen)
    {
        if (_stack.TryPeek(out UIScreen below)) below.SetInteractive(false);
        _stack.Push(screen);
        screen.gameObject.SetActive(true);
        screen.transform.SetAsLastSibling();
        screen.SetInteractive(true);
    }

    public bool Back()                                    // wire to Cancel / Escape / Android back
    {
        if (_stack.Count <= 1) return false;              // the caller decides: pause, quit dialog
        UIScreen top = _stack.Pop();
        top.SetInteractive(false);
        top.gameObject.SetActive(false);
        _stack.Peek().SetInteractive(true);
        return true;
    }
}
```

On Android the back button arrives as Escape (`Keyboard.current.escapeKey` or the UI Cancel
action). UI Toolkit: `panel.SetEnabled(false)` on the lower screen's root, `button.Focus()` on the
new one.

### 4. Event-driven HUD

```csharp
using System;
using TMPro;
using UnityEngine;
using UnityEngine.UI;

public class Health : MonoBehaviour                       // Health.cs
{
    [field: SerializeField] public int Max { get; private set; } = 100;
    public int Current { get; private set; }
    public event Action<int, int> Changed;                // (current, max)

    private void Awake() => Current = Max;

    public void Damage(int amount)
    {
        int next = Mathf.Clamp(Current - amount, 0, Max);
        if (next == Current) return;
        Current = next;
        Changed?.Invoke(Current, Max);
    }
}

public class HealthBar : MonoBehaviour                    // HealthBar.cs
{
    [SerializeField] private Health health;
    [SerializeField] private Image fill;                  // Image Type = Filled, needs a sprite
    [SerializeField] private TMP_Text label;

    private void OnEnable() => health.Changed += Show;
    private void Start() => Show(health.Current, health.Max);      // events do not replay
    private void OnDisable() => health.Changed -= Show;

    private void Show(int current, int max)
    {
        fill.fillAmount = max > 0 ? (float)current / max : 0f;
        label.SetText("{0}/{1}", (float)current, max);    // no string; the cast keeps the call unambiguous
    }
}
// WRONG: Update() { label.text = health.Current + "/" + health.Max; }  // garbage every frame
```

## Gotchas

- **One changing label rebuilds the whole Canvas.** Any change to a graphic re-batches its Canvas.
  Put timers, health bars and damage numbers on their own nested Canvas, static art on another.
- **Nested Layout Groups and Content Size Fitters** rebuild several times per change and can end
  one frame late. Use them to place, then disable them on lists that never change; call
  `LayoutRebuilder.ForceRebuildLayoutImmediate` only when you must read a size now.
- **Long lists**: hundreds of rows under a Scroll Rect stall on open. Pool visible rows, or use UI
  Toolkit's `ListView`, which virtualizes.
- **Hiding UI with alpha 0** still renders and blocks clicks. Disable the `Canvas` component (cheap
  to re-enable) or the GameObject.
- **Clicks blocked by an invisible graphic**: a full-screen `Image` or `TMP_Text` with Raycast
  Target on. Clicks reaching the world behind UI: check
  `EventSystem.current.IsPointerOverGameObject()`.
- **No EventSystem in the scene**, or two after additive loading: nothing is clickable, or a
  warning every frame. Keep exactly one.
- **UI ignores input after switching to the Input System**: the scene still has a
  `StandaloneInputModule`. Replace it with `InputSystemUIInputModule`.
- **Nothing selected after a mouse click on empty space** strands the gamepad. Reselect the default
  when a navigation input arrives and the selection is null.
- **Pause menu frozen at `timeScale = 0`**: set its Animators to Unscaled Time and tweens to
  unscaled time.
- **World-space Canvas without an Event Camera** searches for the main camera. Assign it.
- **TMP squares instead of letters**: the font asset lacks those glyphs. Cyrillic, Turkish and CJK
  need a fallback font asset.
- **Text too small.** At least 26 px at 1080p on console and TV and 18 px on PC; on phones about
  2.5 mm tall, with touch targets of at least 9 mm.
- **Colour as the only signal** fails for colour-blind players. Add an icon, shape or label. Text
  that carries gameplay information needs at least 4.5:1 contrast.
- **English sized to fit** overflows in German or Ukrainian (often 30 % longer). Use Unity
  Localization and containers that size to content.

## References

- `references/layout-and-flow.md`: read for choosing Match on phones and tablets, focus
  navigation rules, world-space and off-screen markers, UI Toolkit equivalents, and the
  accessibility and localization checklists.

## Related skills

- `game-feel`: button pops, transitions and HUD juice on top of this layout.
- `dialogue-systems`: conversation and choice logic inside this UI shell.
- `unity-input-system`: the UI action map, device switching and rebinding screens.
- `performance-optimization`: when the profiler shows `Canvas.BuildBatch` or layout cost.

## Version notes

- TextMeshPro is the separate `com.unity.textmeshpro` package in Unity 2022 and part of uGUI in Unity 6.
  The API is the same.
- Text size and contrast: Xbox Accessibility Guidelines
  [101](https://learn.microsoft.com/en-us/xbox/accessibility/xbox-accessibility-guidelines/101)
  and [102](https://learn.microsoft.com/en-us/xbox/accessibility/xbox-accessibility-guidelines/102).
