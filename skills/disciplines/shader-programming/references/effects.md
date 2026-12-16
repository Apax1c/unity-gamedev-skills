# Effects and mapping tables

Contents:
1. 2D sprite outline
2. Full-screen effect in URP
3. Shader Graph recipes
4. Built-in to URP mapping
5. GLSL and Shadertoy to HLSL
6. Mobile checklist

## 1. 2D sprite outline

Replace the fragment function of the sprite shader in `SKILL.md`; add `_MainTex_TexelSize` (float4) and
`_OutlineColor` (half4) to the CBUFFER.

```hlsl
half4 FragOutline(Varyings i) : SV_Target
{
    half4 c = SAMPLE_TEXTURE2D(_MainTex, sampler_MainTex, i.uv.xy) * i.color;
    float2 px = _MainTex_TexelSize.xy;           // (1/width, 1/height)
    half a = 0;
    a = max(a, SAMPLE_TEXTURE2D(_MainTex, sampler_MainTex, i.uv.xy + float2( px.x, 0)).a);
    a = max(a, SAMPLE_TEXTURE2D(_MainTex, sampler_MainTex, i.uv.xy + float2(-px.x, 0)).a);
    a = max(a, SAMPLE_TEXTURE2D(_MainTex, sampler_MainTex, i.uv.xy + float2(0,  px.y)).a);
    a = max(a, SAMPLE_TEXTURE2D(_MainTex, sampler_MainTex, i.uv.xy + float2(0, -px.y)).a);
    half outline = saturate(a - c.a);            // empty here, solid next door
    return lerp(c, _OutlineColor, outline);
}
```

Use 8 neighbours or a wider step for thick lines. The sprite needs Mesh Type Full Rect, transparent
padding and atlas padding at least as wide as the outline. In 3D, draw the mesh again with front faces
culled and vertices pushed along normals (one extra pass), or use a full-screen pass on depth and normals.

## 2. Full-screen effect in URP

Add a **Full Screen Pass Renderer Feature** to the Renderer asset and give it a material with this shader.
It needs no C#.

```hlsl
Shader "Game/Fullscreen Vignette"
{
    Properties
    {
        _Strength ("Strength", Range(0,1)) = 0.6
        _Radius ("Radius", Range(0.1,1)) = 0.75
    }
    SubShader
    {
        Tags { "RenderPipeline"="UniversalPipeline" }
        ZTest Always
        ZWrite Off
        Cull Off

        Pass
        {
            HLSLPROGRAM
            #pragma vertex Vert
            #pragma fragment Frag
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            #include "Packages/com.unity.render-pipelines.core/Runtime/Utilities/Blit.hlsl"

            CBUFFER_START(UnityPerMaterial)
                half _Strength;
                half _Radius;
            CBUFFER_END

            half4 Frag(Varyings i) : SV_Target
            {
                UNITY_SETUP_STEREO_EYE_INDEX_POST_VERTEX(i);
                half4 c = SAMPLE_TEXTURE2D_X(_BlitTexture, sampler_LinearClamp, i.texcoord);
                half d = distance(i.texcoord, float2(0.5, 0.5));
                half v = 1.0h - smoothstep(_Radius * 0.5h, _Radius, d);
                c.rgb *= lerp(1.0h - _Strength, 1.0h, v);
                return c;
            }
            ENDHLSL
        }
    }
}
```

`Blit.hlsl` supplies `Vert`, `Varyings` and `_BlitTexture`. For vignette, bloom, colour grading and other
standard effects use URP's Volume overrides instead; write your own only for what they lack. The built-in
**Full Screen Pass Renderer Feature** runs the shader without C# in Unity 2022 and Unity 6. A custom
`ScriptableRendererFeature` differs: Unity 6 uses the Render Graph API (`RecordRenderGraph`), Unity 2022 uses
`Execute` with a `CommandBuffer`. In the Built-in pipeline use `OnRenderImage`.

## 3. Shader Graph recipes

| Effect | Nodes |
|--------|-------|
| Hit flash | Lerp(Sample Texture RGB, Flash Color, Flash Amount) |
| Dissolve | Noise > Step against Dissolve > Alpha, with Alpha Clip; a second Step offset by edge width, subtracted, times an HDR colour > Emission |
| Rim light | Fresnel Effect (Power) x colour > Emission |
| Scrolling texture | Time x Vector2 > Tiling And Offset, Offset > UV |
| Vertex sway | Position (Object) + Sine(Time + Position (World).x) x UV.y > Vertex Position |
| Intersection foam or shield | Scene Depth (Eye) - Screen Position.w > One Minus > Saturate; transparent surface, Depth Texture on |

Expose a property with a Reference name such as `_Dissolve`; that name is what C# uses, not the display
name. Multiply sprite graphs by the Vertex Color node or `SpriteRenderer.color` does nothing.

## 4. Built-in to URP mapping

| Built-in | URP |
|----------|-----|
| `CGPROGRAM` / `ENDCG` | `HLSLPROGRAM` / `ENDHLSL` |
| `UnityCG.cginc` | `ShaderLibrary/Core.hlsl` |
| `Lighting.cginc`, `AutoLight.cginc` | `ShaderLibrary/Lighting.hlsl` |
| `sampler2D _MainTex; tex2D(_MainTex, uv)` | `TEXTURE2D(_BaseMap); SAMPLER(sampler_BaseMap); SAMPLE_TEXTURE2D(...)` |
| `UnityObjectToClipPos(v)` | `TransformObjectToHClip(v.xyz)` |
| `UnityObjectToWorldNormal(n)` | `TransformObjectToWorldNormal(n)` |
| `_WorldSpaceLightPos0`, `_LightColor0` | `GetMainLight()` |
| `fixed4` | `half4` |
| `"LightMode"="ForwardBase"` | `"LightMode"="UniversalForward"` |
| `GrabPass` | Opaque Texture, `SampleSceneColor(uv)` |
| `_MainTex`, `_Color`, `_Glossiness` on Standard | `_BaseMap`, `_BaseColor`, `_Smoothness` on Lit |

C# that sets `material.color` works in both only when the property is tagged `[MainColor]`.

## 5. GLSL and Shadertoy to HLSL

| GLSL | HLSL | Note |
|------|------|------|
| `vec2/3/4`, `mat3` | `float2/3/4`, `float3x3` | `mat3(a,b,c)` fills columns; `float3x3(a,b,c)` fills rows |
| `mix`, `fract`, `atan(y, x)` | `lerp`, `frac`, `atan2(y, x)` | |
| `mod(a, b)` | `a - b * floor(a / b)` | `fmod` differs for negative numbers |
| `M * v` | `mul(M, v)` | keep the order, then check the matrix layout above |
| `dFdx`, `dFdy` | `ddx`, `ddy` | |
| `iTime` | `_Time.y` | |
| `iResolution.xy` | `_ScreenParams.xy` | or the quad's size |
| `fragCoord / iResolution.xy` | the interpolated UV | |
| `texture(iChannel0, uv)` | `SAMPLE_TEXTURE2D(tex, sampler, uv)` | |

Shadertoy code is under its author's licence (by default non-commercial, share-alike). Check it before
shipping a port.

## 6. Mobile checklist

- One or two texture samples for effects that cover much of the screen; pack masks into RGBA channels.
- `half` for colours and directions, `float` for positions, UVs, depth and time.
- Move work to the vertex stage where the result varies slowly.
- Avoid Opaque Texture and Depth Texture, `clip`, and more than one full-screen pass on low-end devices.
- Check the variant count in the shader's Inspector and the shader size in the build report.
- Test on one Mali and one Adreno device: precision and compiler behaviour differ.
