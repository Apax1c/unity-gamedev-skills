# Effect recipes and budgets (depth)

Numbers are starting points for a character about 2 units tall. Scale sizes and speeds with your world.

Contents:
1. How an effect reads
2. Layer recipes
3. Looping and ambient effects
4. Trails and beams
5. Textures and flipbooks
6. Fill-rate and count budgets
7. Accessibility
8. Tests

## 1. How an effect reads

- **Anticipation, impact, dissipation.** The impact takes 1-3 frames and is the brightest and largest
  moment. Dissipation takes 5-20 times longer and gets out of the way: shrink or fade, never both late.
- **Shape before detail.** Squint: direction and size must still be clear.
- **Contrast against the level.** Check it over the brightest and the darkest background. Additive
  disappears on white; add a dark smoke layer or an alpha-blended core.
- **Player and enemy effects need different colours.** Keep danger colours for danger.

## 2. Layer recipes

`B` = burst count, `L` = lifetime in seconds, `V` = start speed, `S` = start size.

| Effect | Layer | B | L | V | S | Notes |
|---|---|---|---|---|---|---|
| **Bullet impact** | flash | 1 | 0.05 | 0 | 0.5 | additive, random rotation |
| | sparks | 8-14 | 0.15-0.35 | 4-9 | 0.03-0.06 | stretched, gravity 1-2, cone along the normal |
| | dust | 3-5 | 0.4-0.7 | 0.5-1 | 0.2-0.5 | alpha blended, grows, surface colour |
| **Muzzle flash** | flash | 1 | 0.03-0.05 | 0 | 0.4 | Local space, random roll, one of 4 frames |
| | smoke | 2 | 0.5-0.8 | 0.5 | 0.1-0.3 | World space |
| **Explosion** | flash | 1 | 0.08 | 0 | 5 | size from 1.3 to 0 over life |
| | fireball | 10-15 | 0.3-0.5 | 2-5 | 1-2 | orange to dark red, drag via Limit Velocity |
| | debris | 12-20 | 0.6-1.2 | 6-12 | 0.1-0.2 | mesh or stretched, gravity 2, collision only on the hero explosion |
| | smoke | 6-10 | 1-2 | 0.5-1.5 | 1.5-3 | starts 0.05 s late, rises, alpha blended |
| | shockwave | 1 | 0.25 | 0 | 0.5 to 6 | horizontal billboard ring |
| **Pickup** | ring | 1 | 0.25 | 0 | 0.3 to 1.2 | |
| | sparkles | 8-12 | 0.3-0.6 | 1-2 | 0.05-0.1 | negative gravity |
| **Melee slash** | arc | 1 | 0.1-0.15 | 0 | to weapon reach | mesh arc with scrolling UV, spawned at swing start |
| **Heal, buff** | motes | 12-20 | 0.6-1 | 0.5-1 | 0.05-0.1 | Local space, orbital velocity, upward |

An explosion light is a real `Light` on the root, animated from 1 to 0 in about 0.15 s. Prefer it to the
Lights module, and skip it on mobile.

## 3. Looping and ambient effects

- Fire: rate 15-25, L 0.5-0.9, size over life 0.6 to 1 to 0, colour over life yellow to orange to
  transparent, noise strength 0.3, plus a smoke layer at a third of the rate.
- Rain and snow: a box shape that follows the camera, World space. Start with `prewarm` on (only for
  looping systems), or the first seconds are empty.
- Stop loops with `Stop(true, ParticleSystemStopBehavior.StopEmitting)`, so living particles finish.
- Detach a trail or smoke loop from a projectile before the projectile returns to its pool, and release the
  effect when it has stopped.

## 4. Trails and beams

- `TrailRenderer` for one moving object; the Trails module when each particle needs one. Call
  `TrailRenderer.Clear()` after teleporting a pooled object, or a line crosses the screen.
- Beams: `LineRenderer` with two points, width over 0.1 s, and impact and muzzle effects at the ends.
  Scroll the texture in the shader, not by changing `material` per frame.

## 5. Textures and flipbooks

- Put all particle textures of a game in one or two atlases and pick tiles with Texture Sheet Animation.
  Systems that share a material batch together.
- Flipbook frames: 4x4 for smoke, 8x8 only for a hero explosion. Enable flip-book blending to hide low
  frame counts.
- Edges must reach zero alpha before the tile border, or a square outline appears.
- Use premultiplied blending when one texture needs both bright fire and dark smoke.

## 6. Fill-rate and count budgets

Cost is roughly pixels covered x layers, not particle count. Ten smoke quads over the full screen cost more
than 2,000 sparks.

| | Mobile | PC, console |
|---|---|---|
| Alive particles, whole scene | 300-500 | 2,000-5,000 (CPU) |
| Systems per one-shot effect | 2-3 | 4-6 |
| Full-screen transparent layers at the peak | 1-2 | 4-6 |
| Particle collision | none or planes | world, low quality, hero effects only |

Reduce in this order: fewer and smaller soft layers, shorter lifetimes, unlit instead of lit, tighter
textures (less empty quad area), then counts. Set `maxParticles` as a safety cap. For many copies at a
distance, skip the effect beyond a range instead of scaling it down.

## 7. Accessibility

Keep full-screen flashes under three per second and offer a "reduce flashes" setting that lowers the flash
layer's alpha. Never put gameplay information only in particle colour.

## 8. Tests

```csharp
using System.Collections;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.TestTools;

public class VfxTests
{
    private static ParticleSystem MakePrefab(int burst, float lifetime)
    {
        var go = new GameObject("fx");
        go.SetActive(false);
        var ps = go.AddComponent<ParticleSystem>();
        ParticleSystem.MainModule main = ps.main;
        (main.loop, main.duration, main.startLifetime) = (false, 0.1f, lifetime);
        ParticleSystem.EmissionModule emission = ps.emission;
        emission.rateOverTime = 0f;
        emission.SetBursts(new[] { new ParticleSystem.Burst(0f, (short)burst) });
        return ps;
    }

    [UnityTest]
    public IEnumerator AFinishedEffectIsReusedInsteadOfCreated()
    {
        var pool = new GameObject("pool").AddComponent<VfxPool>();
        ParticleSystem prefab = MakePrefab(5, 0.1f);
        ParticleSystem first = pool.Play(prefab, Vector3.one, Vector3.up);
        yield return new WaitForSeconds(0.05f);
        Assert.AreEqual(5, first.particleCount);
        ParticleSystem second = pool.Play(prefab, Vector3.zero, Vector3.up);
        Assert.AreNotSame(first, second, "the first one is still playing");
        yield return new WaitForSeconds(0.6f);
        Assert.IsFalse(first.gameObject.activeSelf);
        pool.Play(prefab, Vector3.zero, Vector3.up);
        pool.Play(prefab, Vector3.zero, Vector3.up);
        Assert.AreEqual(2, pool.transform.childCount);
        Object.Destroy(pool.gameObject);
    }

    [Test]
    public void ImpactsLandAtThePointTheyWereEmittedAt()
    {
        ParticleSystem ps = MakePrefab(0, 5f);
        ps.transform.SetPositionAndRotation(new Vector3(3f, 2f, 1f), Quaternion.Euler(0f, 90f, 0f));
        ParticleSystem.MainModule main = ps.main;
        (main.simulationSpace, main.startSpeed) = (ParticleSystemSimulationSpace.World, 0f);
        ParticleSystem.ShapeModule shape = ps.shape;
        (shape.shapeType, shape.radius, shape.angle) = (ParticleSystemShapeType.Cone, 0.001f, 0f);
        ps.gameObject.SetActive(true);
        var emitter = ps.gameObject.AddComponent<ImpactEmitter>();
        typeof(ImpactEmitter).GetField("system", System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Instance)
            .SetValue(emitter, ps);
        var point = new Vector3(-4f, 0f, 7f);
        emitter.Emit(point, Vector3.up, 10);
        var particles = new ParticleSystem.Particle[10];
        Assert.AreEqual(10, ps.GetParticles(particles));
        Assert.Less(Vector3.Distance(point, particles[0].position), 0.05f);
        Object.Destroy(ps.gameObject);
    }
}
```
