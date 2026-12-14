# Raster, sprite, tile, background, and UI pipeline

Use this reference for production 2D art and raster textures. Generated output is source material;
dimensions, grids, alpha, anchors, and import settings remain deterministic engineering concerns.

## Sprites and animation

1. Approve one idle/neutral seed at the final view and approximate game scale.
2. Lock canvas size, baseline/ground point, facing, palette, outline, proportions, and costume.
3. For a short animation, request the whole action as one strip or sheet referenced to the seed.
   Independent frame requests drift more. Treat the returned grid as a candidate, not exact data.
4. Slice and normalize frames with one shared scale and one shared anchor—usually bottom-center.
5. If frame 1 must equal a shipped idle pose, restore the exact seed after slicing.
6. Preview as a contact sheet and in motion. Check volume, foot sliding, silhouette, and cadence.

For true pixel art, enforce a real pixel grid after generation. Remove blended pseudo-pixels,
single-pixel noise, excess colors, banding, and inconsistent clusters. Resize only with
nearest-neighbor unless a deliberate preprocessing pass says otherwise.

## Tiles and repeatable textures

- Define tile dimensions and neighbor rules before creating art.
- Produce a base, transitions, corners, isolated pieces, and decoration as one visual family.
- Keep gameplay edges and collision meaning legible; decorative shadows must not imply false walls.
- Test seamless materials in a 3×3 repeat at full size and at minified camera scale.
- Inspect terrain combinations on a real Tilemap with a Rule Tile, not only in a sheet.
- Keep padding/extrusion compatible with the Sprite Atlas to prevent texture bleeding.

## Backgrounds and parallax

- Split sky, far, mid, near, and foreground layers according to intended parallax speed.
- Avoid unique landmarks near horizontal seams when layers must scroll/repeat.
- Preserve a low-contrast playfield behind characters and projectiles.
- Keep focal detail away from HUD safe areas and critical navigation silhouettes.
- Export layers independently with overlap so camera movement cannot expose gaps.

## UI art and icons

- Keep labels, numbers, dynamic copy, focus state, and accessibility text code-native.
- Generate or draw ornament, frames, portraits, and texture—not rasterized functional text.
- Prefer one established icon family. Simple geometric symbols should usually be SVG/vector.
- Provide normal, hover/focus, pressed, disabled, selected, and warning states when art changes.
- Design scalable panels as 9-slice/nine-patch assets; verify corners and borders at several sizes.

## Unity import settings

| Setting | Pixel art | Painted or HD sprites | UI | Normal and mask maps |
|---|---|---|---|---|
| Texture Type | Sprite (2D and UI) | Sprite (2D and UI) | Sprite (2D and UI) | Normal map / Default |
| Filter Mode | Point | Bilinear | Bilinear | Bilinear or Trilinear |
| Mipmaps | off | only if sprites shrink a lot | off | on for 3D |
| Compression | None, or lossless atlas | ASTC 6x6 mobile, BC7 desktop | ASTC 4x4-6x6, BC7 | ASTC 5x5, BC5 for normals |
| sRGB | on | on | on | off for masks |
| Pixels Per Unit | one value for the project | one value for the project | any | - |

Also: Mesh Type **Full Rect** for tiled or sliced sprites, **Tight** for large transparent ones; Read/Write
off unless code reads the pixels, because it doubles the memory; Max Size from on-screen size, not from
the source file.

Apply settings by folder so every new file is right the first time:

```csharp
using UnityEditor;
using UnityEngine;

// Put this in an Editor folder.
public class PixelArtImporter : AssetPostprocessor
{
    private const string Folder = "Assets/Art/Pixel/";

    private void OnPreprocessTexture()
    {
        if (!assetPath.StartsWith(Folder) || !assetImporter.importSettingsMissing) return;   // first import only
        var importer = (TextureImporter)assetImporter;
        importer.textureType = TextureImporterType.Sprite;
        importer.spritePixelsPerUnit = 16;
        importer.filterMode = FilterMode.Point;
        importer.mipmapEnabled = false;
        importer.textureCompression = TextureImporterCompression.Uncompressed;
        importer.alphaIsTransparency = true;
    }
}
```

`importSettingsMissing` is true only while the asset has no `.meta` file, so later manual changes
survive a reimport. Remove that check to enforce the rule on every import.

## Primary documentation

- [Unity 6.3 sprite import settings](https://docs.unity3d.com/6000.3/Documentation/Manual/texture-type-sprite.html)
- [Unity 6.3 recommended texture formats by platform](https://docs.unity3d.com/6000.3/Documentation/Manual/texture-choose-format-by-platform.html)
