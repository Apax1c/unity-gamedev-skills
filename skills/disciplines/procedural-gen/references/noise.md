# Noise for terrain, biomes and scatter

Contents: which noise to use; frequency and wavelength; octaves (fBm); redistribution; biome lookup;
island shaping; object scatter; Unity Terrain heights; wraparound maps; determinism checklist.

Gradient noise maps a continuous coordinate to a smooth value. Sampling it over a grid gives a
coherent heightfield.

## Which noise to use

| Source | Range | Notes |
|---|---|---|
| `Mathf.PerlinNoise(x, y)` | about 0..1, can slightly overshoot | No seed; constant at integer coordinates; repeats every 256 units, so keep offsets small |
| `Unity.Mathematics.noise.snoise(float2)` | about -1..1 | Works in Burst jobs; 2D, 3D and 4D variants; no seed, offset the input |
| FastNoiseLite (one MIT-licensed C# file) | about -1..1 | Real integer seed, many noise types, same output in other languages |

Clamp or rescale to a known range before combining fields.

## Frequency and wavelength

Higher frequency gives more, smaller features: `wavelength = mapSize / frequency`. Normalize the
coordinate first (`nx = (float)x / width`), so one frequency looks the same on every map size.

## Octaves (fractal Brownian motion)

Terrain mixes large landforms with small detail. Each octave multiplies the frequency by
**lacunarity** (about 2) and the amplitude by **gain** (about 0.5). One offset per octave gives each
its own pattern and carries the seed.

```csharp
using UnityEngine;

public sealed class FractalNoise
{
    private readonly Vector2[] _offsets;
    private readonly float _lacunarity, _gain;

    public FractalNoise(Rng rng, int octaves = 5, float lacunarity = 2f, float gain = 0.5f)
    {
        _lacunarity = lacunarity;
        _gain = gain;
        _offsets = new Vector2[octaves];
        for (int i = 0; i < octaves; i++)                   // small: PerlinNoise repeats every 256
            _offsets[i] = new Vector2((float)rng.Value() * 256f, (float)rng.Value() * 256f);
    }

    public float Sample(float x, float y)                   // returns 0..1
    {
        float total = 0f, amplitude = 1f, frequency = 1f, sum = 0f;
        foreach (Vector2 o in _offsets)
        {
            total += amplitude * Mathf.PerlinNoise(x * frequency + o.x, y * frequency + o.y);
            sum += amplitude;
            amplitude *= _gain;
            frequency *= _lacunarity;
        }
        return Mathf.Clamp01(total / sum);
    }
}
```

`var elevation = new FractalNoise(rng.Fork()); var moisture = new FractalNoise(rng.Fork());` gives two
independent fields from one world seed.

## Redistribution: shaping the elevation curve

Raw fBm is all hills. Reshape it:

- **Valleys and plateaus:** `Mathf.Pow(e, exponent)`; above 1 pushes middle heights down into flats.
- **Ridges:** `1 - Mathf.Abs(2 * n - 1)` on each octave before summing.
- **Terraces:** `Mathf.Round(e * levels) / levels`.
- **By eye:** an `AnimationCurve` field, evaluated per cell. Evaluate it on the main thread, or bake it
  to a float array for jobs.

## Biome lookup from two fields

```csharp
public enum Biome { Ocean, Beach, Desert, Grassland, Forest, Shrubland, Taiga, Tundra, Snow }

public static class Biomes
{
    public static Biome Pick(float elevation, float moisture) => elevation switch   // starting points
    {
        < 0.10f => Biome.Ocean,
        < 0.12f => Biome.Beach,
        > 0.80f => moisture > 0.5f ? Biome.Snow : Biome.Tundra,
        > 0.60f => moisture > 0.66f ? Biome.Taiga : Biome.Shrubland,
        _ => moisture < 0.16f ? Biome.Desert : moisture < 0.50f ? Biome.Grassland : Biome.Forest,
    };
}
```

fBm clusters around 0.5, so fixed thresholds rarely hit the extremes. Print a histogram of the field
first, or rescale by its measured minimum and maximum.

## Island shaping

To force water at the borders, with `nx, ny` in -1..1 from the centre:

```csharp
float Island(float elevation, float nx, float ny, float mix)
{
    float d = 1f - (1f - nx * nx) * (1f - ny * ny);         // 0 at the centre, 1 at the edges
    return Mathf.Lerp(elevation, 1f - d, mix);              // mix 0 = original, about 0.5 = island
}
```

For round islands use `d = Mathf.Min(1f, (nx * nx + ny * ny) / Mathf.Sqrt(2f))`.

## Object scatter (trees, rocks)

Do not threshold high-frequency noise: it clumps. Use a jittered grid or Poisson-disc sampling.

```csharp
public static List<Vector2> JitteredGrid(Rect area, float cell, Rng rng)
{
    var points = new List<Vector2>();
    for (float x = area.xMin; x < area.xMax; x += cell)
        for (float y = area.yMin; y < area.yMax; y += cell)
            points.Add(new Vector2(x + (float)rng.Value() * cell * 0.7f, y + (float)rng.Value() * cell * 0.7f));
    return points;                                          // spacing is at least 0.3 * cell
}
```

Skip points by biome density, raycast down for the height, and draw thousands of them with GPU
instancing (Terrain trees and details, `Graphics.RenderMeshInstanced`) rather than GameObjects.

## Unity Terrain heights

`TerrainData.SetHeights(xBase, yBase, float[,] heights)` takes values in 0..1 of the terrain height and
is indexed `[y, x]`. The resolution is a power of two plus one (513, 1025).

```csharp
void ApplyHeights(TerrainData data, FractalNoise noise, float frequency)
{
    int n = data.heightmapResolution;
    var heights = new float[n, n];
    for (int y = 0; y < n; y++)
        for (int x = 0; x < n; x++)
            heights[y, x] = noise.Sample(x * frequency / (n - 1), y * frequency / (n - 1));
    data.SetHeights(0, 0, heights);
}
```

Assigning to a `TerrainData` asset at edit time changes the asset. For runtime terrain, work on an
`Instantiate`d copy. For neighbouring chunks, sample by world position so the shared edge matches.

## Wraparound maps

To tile east to west, sample noise on a cylinder: turn `x` into an angle and feed its cosine and sine
to a 3D noise (`noise.snoise(float3)`). Both axes need 4D noise on a torus. Rescale by the range you
measure.

## Determinism checklist

- One seeded generator per field, forked from the world seed in a fixed order.
- No time, frame or hash-code input.
- Store the seed and a generator version in the save. Changing the noise source or frequency changes
  every world.
- `float` noise can differ in the last bits between devices. Round to an integer tile before sharing.
