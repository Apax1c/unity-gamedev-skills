---
name: shader-programming
description: >
  Writes and fixes Unity shaders in HLSL for URP and the Built-in pipeline, with the maths behind
  dissolve, outline, hit flash, fresnel rim and full-screen effects, and Shader Graph mappings.
  Use for .shader or .hlsl files, pink materials, effects that differ on mobile, or porting GLSL
  or Shadertoy code. Not for particles (`unity-vfx`) or finding the GPU bottleneck
  (`performance-optimization`).
---

# Shader programming in Unity

Shaders run per vertex and per pixel on the GPU. This skill owns the maths of common effects and how
to write them in ShaderLab and HLSL so they batch, build and work on phones.

## When to use

- Writing or debugging an effect: tint, flash, scroll, dissolve, outline, rim, vignette.
- Pink (magenta) materials, effects missing in a build, specks or shimmer on a phone.
- Porting a Built-in shader to URP, or GLSL and Shadertoy code to HLSL.

**Not this skill:** particle systems and VFX Graph (`unity-vfx`), profiling
(`performance-optimization`), sprite import and art (`create-game-assets`). With Unity's official
plugin installed, its `urp-postprocessing`, `migrate-birp-to-urp` and Shader Graph node skills cover
those jobs.

## Core workflow

1. **Find the pipeline first.** `Packages/manifest.json` with `render-pipelines.universal` and a
   pipeline asset in Graphics settings means URP; neither URP nor HDRP means Built-in. A shader for
   one renders pink in another.
2. **Follow the project's way of authoring.** If artists use Shader Graph, give them the node
   recipe (table in the reference) or a Custom Function node, not a hand-written replacement.
3. **Name the stage.** Vertex moves vertices to clip space; fragment outputs a colour. Most game
   effects are fragment work.
4. **Pick one space** for lighting maths (world) and convert every vector into it.
5. **Keep every material property in one `UnityPerMaterial` CBUFFER**, identical in all passes, or
   the SRP Batcher skips the shader.
6. **Keep texture samples few** and precision deliberate: `half` for colours, `float` for positions,
   UVs and time.
7. **Compile and read errors** before looking (see "Check it"), then ask for a look on the device.

## Patterns

### 1. URP sprite or unlit effect: flash and dissolve with a glowing edge

```hlsl
Shader "Game/Sprite Flash Dissolve"
{
    Properties
    {
        [MainTexture] _MainTex ("Sprite", 2D) = "white" {}
        _NoiseTex ("Noise (grayscale)", 2D) = "gray" {}
        _FlashColor ("Flash Color", Color) = (1,1,1,1)
        _FlashAmount ("Flash Amount", Range(0,1)) = 0
        _Dissolve ("Dissolve", Range(0,1)) = 0
        _EdgeWidth ("Edge Width", Range(0.001,0.3)) = 0.05
        [HDR] _EdgeColor ("Edge Color", Color) = (2,1,0.2,1)
    }
    SubShader
    {
        Tags { "RenderPipeline"="UniversalPipeline" "Queue"="Transparent" "RenderType"="Transparent" }
        Blend SrcAlpha OneMinusSrcAlpha
        ZWrite Off
        Cull Off

        Pass
        {
            HLSLPROGRAM
            #pragma vertex Vert
            #pragma fragment Frag
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"

            TEXTURE2D(_MainTex);  SAMPLER(sampler_MainTex);
            TEXTURE2D(_NoiseTex); SAMPLER(sampler_NoiseTex);

            CBUFFER_START(UnityPerMaterial)      // every property, or the SRP Batcher is off
                float4 _MainTex_ST;
                float4 _NoiseTex_ST;
                half4 _FlashColor;
                half4 _EdgeColor;
                half _FlashAmount;
                half _Dissolve;
                half _EdgeWidth;
            CBUFFER_END

            struct Attributes { float4 positionOS : POSITION; float2 uv : TEXCOORD0; half4 color : COLOR; };
            struct Varyings { float4 positionCS : SV_POSITION; float4 uv : TEXCOORD0; half4 color : COLOR; };

            Varyings Vert(Attributes v)
            {
                Varyings o;
                o.positionCS = TransformObjectToHClip(v.positionOS.xyz);
                o.uv.xy = TRANSFORM_TEX(v.uv, _MainTex);
                o.uv.zw = TRANSFORM_TEX(v.uv, _NoiseTex);
                o.color = v.color;               // SpriteRenderer.color arrives here
                return o;
            }

            half4 Frag(Varyings i) : SV_Target
            {
                half4 c = SAMPLE_TEXTURE2D(_MainTex, sampler_MainTex, i.uv.xy) * i.color;
                half n = SAMPLE_TEXTURE2D(_NoiseTex, sampler_NoiseTex, i.uv.zw).r;

                // The edge band starts below 0, so nothing glows at 0 and nothing is left at 1.
                // WRONG: clip(n - _Dissolve) with the band above it: specks glow at 0.
                half cut = _Dissolve * (1.0h + _EdgeWidth) - _EdgeWidth;
                clip(n - cut - 0.0001h);
                half inside = smoothstep(cut, cut + _EdgeWidth, n);
                c.rgb = lerp(_EdgeColor.rgb, c.rgb, inside);

                c.rgb = lerp(c.rgb, _FlashColor.rgb, _FlashAmount);
                return c;
            }
            ENDHLSL
        }
    }
}
```

This one unlit pass works with the Universal renderer and the 2D renderer, without 2D lights. Noise UVs
come from the sprite's UVs: on an atlas they are a small part of 0..1, so raise the noise Tiling or use
world position.

### 2. Fresnel rim, as a function

```hlsl
// normalWS and viewDirWS in world space: GetWorldSpaceNormalizeViewDir(positionWS).
// Normalize again in the fragment stage: interpolation shortens vectors.
half3 RimLight(float3 normalWS, float3 viewDirWS, half power, half3 color)
{
    half f = pow(1.0h - saturate(dot(normalize(normalWS), normalize(viewDirWS))), power);
    return color * f;                            // add to lighting; peaks at the silhouette
}
```

### 3. Drive it from C#

```csharp
using System.Collections;
using UnityEngine;

public class Dissolver : MonoBehaviour
{
    private static readonly int Dissolve = Shader.PropertyToID("_Dissolve");   // cache the id
    [SerializeField] private Renderer target;
    private Material _instance;

    // .material makes a copy for this renderer. It keeps SRP batching, but you own it.
    private void Awake() => _instance = target.material;
    private void OnDestroy() { if (_instance) Destroy(_instance); }

    public IEnumerator Play(float seconds)
    {
        for (float t = 0f; t < seconds; t += Time.deltaTime)
        {
            _instance.SetFloat(Dissolve, t / seconds);
            yield return null;
        }
        _instance.SetFloat(Dissolve, 1f);
    }
}
```

`sharedMaterial` in the Editor edits the asset on disk. `MaterialPropertyBlock` needs no copy but takes
the renderer out of the SRP Batcher: right for Built-in, wrong for many objects in URP.

## Check it

1. **Compile errors**: after import, read the Console or `Editor.log` for `Shader error in`. In code,
   `ShaderUtil.GetShaderMessages(shader)` lists them and `ShaderUtil.ShaderHasError` gives a yes or
   no; run that in an EditMode test for every project shader.
2. **SRP Batcher**: the shader's Inspector must say "SRP Batcher: compatible".
3. **Endpoints**: dissolve at 0 shows no edge colour and at 1 shows nothing; flash at 0 leaves the
   image unchanged.
4. **Ask the user to look on the target phone**: specks at 0, edges cut off, shimmer, banding, upside
   down image.

## Gotchas

- **Pink material**: wrong pipeline, a compile error, or the shader is missing from the build.
- **Works in the Editor, missing in the build**: `Shader.Find` does not include a shader. Reference it
  from a material or a serialized field, or add it to Always Included Shaders. Keywords enabled only
  from code are stripped with `shader_feature`; use `multi_compile` for those.
- **`CGPROGRAM`, `UnityCG.cginc`, `tex2D` and surface shaders** are Built-in only. Surface shaders have
  no URP version: rewrite or use Shader Graph.
- **Property outside the CBUFFER, or CBUFFERs that differ between passes**: "SRP Batcher: not
  compatible". Textures and samplers stay outside.
- **No shadow or no depth**: a custom opaque shader needs its own ShadowCaster and DepthOnly passes, or
  `UsePass` from a URP shader with the same CBUFFER.
- **`_CameraOpaqueTexture` or `_CameraDepthTexture` is grey**: turn on Opaque Texture or Depth Texture
  in the URP asset. Both cost bandwidth on phones.
- **`half` for UVs or time** shimmers on mobile and looks fine on PC, where `half` is 32-bit.
- **`discard` / `clip` on mobile** disables early depth rejection. Use it when the effect needs it, not
  on every material.
- **Reversed `smoothstep` edges** are undefined. Write `1 - smoothstep(a, b, x)`.
- **Outline cut off at the sprite edge**: the sprite mesh is tight and the texture has no margin. Set
  Mesh Type to Full Rect and leave transparent padding.
- **Neighbour sprites bleed in** when sampling around a pixel on an atlas: add atlas padding and clamp.
- **`_Time` grows** and loses precision after hours. Wrap it with `frac` or pass your own time.
- **`multi_compile` explosion**: each keyword doubles variants, build time and memory. Prefer
  `shader_feature_local`.

## References

- `references/effects.md`: read when you need the 2D outline, a URP full-screen effect, the Shader Graph
  node recipes, the Built-in to URP and GLSL to HLSL mapping tables, or the mobile checklist.

## Related skills

- `unity-vfx`: particles and VFX Graph that use these shaders.
- `game-feel`: when to fire a flash or dissolve.
- `performance-optimization`: measuring what an effect costs.
- `procedural-gen`: the noise behind dissolve and procedural textures.

## Version notes

- The shaders use URP's `Core.hlsl` and `Blit.hlsl`, which both Unity 2022 (URP 14) and Unity 6 (URP 17) have.
