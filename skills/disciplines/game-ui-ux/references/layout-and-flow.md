# Layout, scaling and flow

Contents:
1. Choosing Match on phones, tablets and ultrawide
2. Focus navigation
3. World-space UI and off-screen markers
4. UI Toolkit equivalents
5. Accessibility checklist
6. Localization-ready layout

## 1. Choosing Match on phones, tablets and ultrawide

`Match` interpolates between width scaling (0) and height scaling (1). With a fixed value one axis
always shrinks on some device:

- **Portrait phone game**, reference 1080x1920: Match 0 keeps widths exact; on a tablet (3:4) there
  is less vertical room, so check the tallest screen there.
- **Landscape game**, reference 1920x1080: Match 1 keeps heights exact; on ultrawide the extra
  width goes between left- and right-anchored groups.
- **Both phone and tablet in one layout**: pick Match at runtime from the aspect ratio.

```csharp
using UnityEngine;
using UnityEngine.UI;

// Never clip: follow whichever axis is tighter than the reference.
[RequireComponent(typeof(CanvasScaler))]
public class AdaptiveMatch : MonoBehaviour
{
    private CanvasScaler _scaler;

    private void Awake() => _scaler = GetComponent<CanvasScaler>();
    private void OnEnable() => Apply();
    private void OnRectTransformDimensionsChange() => Apply();

    private void Apply()
    {
        if (!_scaler || Screen.height == 0) return;
        Vector2 reference = _scaler.referenceResolution;
        bool wider = (float)Screen.width / Screen.height > reference.x / reference.y;
        _scaler.matchWidthOrHeight = wider ? 1f : 0f;
    }
}
```

On ultrawide, cap the HUD width (a centred panel with a maximum aspect) so health and ammo do not
sit in the player's peripheral vision.

## 2. Focus navigation

1. Select something on every screen open and when the screen above closes.
2. Navigation Automatic works for simple grids; use Explicit for tabs, wrap-around and irregular
   layouts. Turn on Visualize in the Button Inspector to see the links.
3. Give Selected a style distinct from Highlighted; on touch devices the two often stick after a
   tap, so set Selected equal to Normal there or clear the selection after a click.
4. Automatic navigation crosses panels and reaches buttons behind a modal. Only a non-interactable
   `CanvasGroup` (or disabled Canvas) removes them.
5. Scroll Rects do not follow the selection. Move the content when the selected row leaves the
   viewport.

## 3. World-space UI and off-screen markers

Health bars over enemies: one screen-space Canvas with pooled bars placed by
`Camera.WorldToScreenPoint` is cheaper than one world-space Canvas per enemy.

```csharp
using UnityEngine;

public static class ScreenMarker
{
    // Screen position for a world target, clamped to the edge when it is off screen.
    public static Vector2 Clamp(Camera cam, Vector3 world, float margin, out bool offScreen)
    {
        Vector3 p = cam.WorldToScreenPoint(world);
        var centre = new Vector2(Screen.width, Screen.height) * 0.5f;
        Vector2 dir = (Vector2)p - centre;
        if (p.z < 0f) dir = -dir;                         // behind the camera the point is mirrored

        Vector2 half = centre - Vector2.one * margin;
        offScreen = p.z < 0f || Mathf.Abs(dir.x) > half.x || Mathf.Abs(dir.y) > half.y;
        if (!offScreen) return p;
        if (dir.sqrMagnitude < 0.01f) dir = Vector2.down;
        float scale = Mathf.Min(half.x / Mathf.Max(Mathf.Abs(dir.x), 0.001f),
                                half.y / Mathf.Max(Mathf.Abs(dir.y), 0.001f));
        return centre + dir * scale;
    }
}
```

On a Screen Space - Overlay Canvas assign the result to `rectTransform.position`. On Screen Space -
Camera convert it with `RectTransformUtility.ScreenPointToLocalPointInRectangle`.

Diegetic UI (ammo on the gun) is more immersive but harder to read; keep a screen-space fallback for
critical values.

## 4. UI Toolkit equivalents

| uGUI | UI Toolkit |
|------|------------|
| Canvas + CanvasScaler | `UIDocument` + `PanelSettings` asset |
| RectTransform anchors | flexbox; `position: absolute` with `left/right/top/bottom` |
| Layout Groups | `flex-direction`, `justify-content`, `align-items`, `flex-wrap` |
| Raycast Target off | `picking-mode="Ignore"` |
| `SetSelectedGameObject` | `element.Focus()`, `focusable`, `tabindex` |
| Canvas per update rate | `usageHints` (Dynamic Transform) on moving elements |
| Scroll Rect with pooled rows | `ListView` with `makeItem` / `bindItem` |
| Selectable transitions | `:hover`, `:focus`, `:active`, `:disabled` in USS |

`rootVisualElement` is rebuilt each time the `UIDocument` is enabled. Query elements and register
callbacks in `OnEnable`, not once in `Awake`. For the safe area set padding on the root, after
converting `Screen.safeArea` with `RuntimePanelUtils.ScreenToPanel`.

## 5. Accessibility checklist

- Text size option up to 200 % without clipped or lost content.
- 4.5:1 contrast for text, 3:1 for large text and key visuals; state never shown by colour alone.
- Touch targets at least 9 mm with spacing; thumb-reachable primary buttons in portrait.
- Reduce motion and reduce flashing toggles (`game-feel`).
- Everything reachable with keyboard or gamepad where those are supported.
- Subtitles on by default or offered at first launch, with a background option.

## 6. Localization-ready layout

- No display text in code or prefabs: string tables with the Unity Localization package, smart
  strings for plurals. Ukrainian and Polish have several plural forms, so never build "1 coin(s)" by
  concatenation.
- Size buttons to content with a minimum width; allow two lines; avoid TMP Auto Size in lists,
  because each row ends up with a different size and it is slow.
- Keep text out of images.
- Format numbers and dates with the selected locale's culture.
- RTL languages need a mirrored layout and shaping that TMP does not do by itself. Plan a plugin
  before promising Arabic or Hebrew.
