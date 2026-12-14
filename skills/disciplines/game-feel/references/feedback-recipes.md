# Feedback recipes

Contents:
1. Trauma tuning ranges
2. Easing cheat sheet
3. The rest of the feedback menu
4. Damage numbers
5. Accessibility toggles

## 1. Trauma tuning ranges

Events add to one `trauma` value in `[0, 1]`; it decays linearly; the shake is `trauma^2` (or
`^3`). Small frequent events barely nudge the screen, big ones punch hard, and shake always ends.

Starting points: offset 2-4 % of the view height (0.2-0.4 units at orthographic size 5), roll
3-7 degrees in 2D and 1-2 in 3D, decay 1.0-1.5 per second, trauma per hit 0.15 (light) to 0.8
(heavy). In first person, rotate only; moving the camera makes players sick and clips weapons.

## 2. Easing cheat sheet

| Goal | Ease | PrimeTween / DOTween name | Notes |
|------|------|---------------------------|-------|
| UI or element "pop" in | overshoot | `Ease.OutBack` | shoots past the target, settles back |
| Bouncy, lively land | elastic, bounce | `Ease.OutElastic`, `Ease.OutBounce` | sparingly; reads as cartoonish |
| Settle, decelerate | ease-out | `Ease.OutCubic`, `Ease.OutQuad` | the default for "comes to rest" |
| Anticipation, wind-up | ease-in | `Ease.InCubic` | slow start before a fast action |
| Smooth both ends | ease-in-out | `Ease.InOutSine` | camera moves, menu slides |

Without a package: `Mathf.SmoothStep` for ease-in-out, the `EaseOutBack` function in `SKILL.md`
for pops, `Vector3.SmoothDamp` for spring-like follow, or a serialized `AnimationCurve` when a
designer should own the shape.

## 3. The rest of the feedback menu

- **Knockback:** set or add velocity away from the hit, clamped and short; take control from the
  movement script for 0.1-0.2 s, or it overwrites the velocity on the next `FixedUpdate`.
- **Particles:** a short burst at the contact point, aligned to the hit normal. Pool it
  (`unity-vfx`).
- **Freeze frame:** scale the duration to importance (0.04 s light, 0.15 s heavy). To freeze only
  attacker and target, set their `Animator.speed` to 0 instead of using `Time.timeScale`.
- **Anticipation and follow-through:** a small wind-up before a big action and a settle after it
  read as weight. That is animation work, not code.
- **Post-processing punch:** raise the `weight` of a dedicated URP `Volume` with chromatic
  aberration or vignette and ease it back. Skip it on low-end phones.

## 4. Damage numbers

```csharp
using System.Collections;
using TMPro;
using UnityEngine;
using UnityEngine.Pool;

public class DamageNumbers : MonoBehaviour
{
    [SerializeField] private TextMeshPro prefab;            // world-space text, not a Canvas each
    [SerializeField] private float life = 0.7f;
    private ObjectPool<TextMeshPro> _pool;

    private void Awake() => _pool = new ObjectPool<TextMeshPro>(
        () => Instantiate(prefab, transform),
        t => t.gameObject.SetActive(true),
        t => t.gameObject.SetActive(false),
        t => { if (t) Destroy(t.gameObject); });

    public void Show(int amount, Vector3 position)
    {
        TextMeshPro text = _pool.Get();
        text.SetText("{0}", amount);                        // no string allocation
        StartCoroutine(Rise(text, position, Random.Range(-0.5f, 0.5f)));
    }

    private IEnumerator Rise(TextMeshPro text, Vector3 from, float drift)
    {
        for (float t = 0f; t < life; t += Time.deltaTime)
        {
            float k = t / life;
            float rise = 1f - (1f - k) * (1f - k);          // ease-out
            text.transform.position = from + new Vector3(drift * k, rise, 0f);
            text.alpha = k < 0.6f ? 1f : 1f - (k - 0.6f) / 0.4f;
            yield return null;
        }
        _pool.Release(text);
    }
}
```

The random drift fans out stacked hits. Merge hits within about 0.1 s into one number when a
weapon fires many times per second.

## 5. Accessibility toggles

- **Screen shake** 0-100 % slider that scales the output, not the trauma.
- **Reduce flashing**: replace white flashes with a static tint. Keep any large-area flash at or
  under three in one second ([WCAG 2.3.1](https://www.w3.org/WAI/WCAG22/Understanding/three-flashes-or-below-threshold.html),
  [Xbox Accessibility Guideline 118](https://learn.microsoft.com/en-us/xbox/accessibility/xbox-accessibility-guidelines/118)).
- **Reduce camera motion**: cut roll, zoom punches and head bob.
- **Vibration** on/off.

Put them on the settings screen (`game-ui-ux`) and save them as settings, not as progress.
