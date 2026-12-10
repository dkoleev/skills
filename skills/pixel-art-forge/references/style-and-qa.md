# Style Prompting & Production QA Reference

## Prompt Templates

Use these templates when calling `image-generator` or another image-generation backend. Always attach 1-3 reference PNGs when the backend supports image inputs, and list the top hex colors from `style.json`.

### Static Sprite / Prop

> Create a flat 2D orthographic front-view pixel-art sprite of `<SUBJECT>`, matching the exact pixel-art style, dark outlines, shading, and color palette of the attached reference sprites (`<HEX_LIST>`).
> Crisp 1x pixel grid, hard pixel edges, zero anti-aliasing, zero blur, zero drop shadow, zero gradients.
> Isolated on a solid flat `#FF00FF` magenta background with generous padding around the silhouette.

### Modular UI / Machine Frame

> Create a flat 2D orthographic front-view pixel-art `<UI_OR_MACHINE_SUBJECT>` designed for a `<W>x<H>` canvas, matching the attached reference tiles and statues (`<HEX_LIST>`).
> Keep `<CUTOUT_REGIONS>` filled with solid flat `#FF00FF` magenta so game layers can render inside them.
> Crisp pixel-art bevels, 1px dark outline (`<OUTLINE_HEX>`), consistent top-left light source, zero perspective distortion, zero anti-aliasing, solid `#FF00FF` outer background.

### Animated Frame / State Variant

> Based on the attached `<BASE_ASSET>` sprite, generate the `<STATE_OR_FRAME>` frame (`<ACTION_DESCRIPTION>`).
> Keep exact same proportions, camera angle, silhouette anchor, palette (`<HEX_LIST>`), and 1px dark outline.
> Only move `<MOVING_PARTS>`. Solid flat `#FF00FF` background, zero anti-aliasing, zero blur.

## Production-Ready Pixel Art QA Checklist

Inspect `qa.png` at 4x (and `1x` preview if applicable) before accepting any asset:

1. **Grid Integrity (Zero Mixels)**: All pixels are uniform 1x1 texels; no half-pixel offsets, soft brushes, or bilinear blur.
2. **Alpha Cleanliness**: Alpha channel is strictly binary (`0` or `255`) with zero semi-transparent halo pixels or leftover `#FF00FF` fringe.
3. **Palette Lock**: Colors belong to or harmonize closely with `style.json`; shadows and highlights follow the reference pack's hue-shifting (cool/dark shadows, warm highlights).
4. **Outline Consistency**: Outer silhouette and internal major seams use consistent 1px dark outlines matching the reference pack.
5. **Cutout & Layer Alignment**: Transparent windows (e.g. reel bays, button wells) match exact target coordinates with clean 1px inner borders.
6. **1x Readability**: Key shapes (eyes, blades, runes, labels) remain distinct at native 1x size without noise or isolated 1px speckles.
7. **Animation Stability**: Across frames (`idle`/`pressed`, `loop`), non-moving parts stay pixel-locked to the anchor so playback never jitters.
