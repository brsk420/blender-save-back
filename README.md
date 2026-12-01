# Save Back

Open an FBX / OBJ / glTF / USD / STL / PLY file in Blender, fix a few vertices, and press **Save Back**. The file is written over the original **with the same export settings it came with**: axes, units and scale, pivots, smoothing, triangulation, tangents, animation take name, number format and more. You don't have to guess the scale or which way is up.

*(Русское описание ниже.)*

## Install
1. Download `save_back-<version>.zip` from [Releases](../../releases).
2. Blender 5.0+: **Edit → Preferences → Get Extensions → ⌄ → Install from Disk…**, pick the zip.

Optional on macOS: make double-clicking a 3D file in Finder open it straight in Blender with Save Back:
```
cd launcher/macos && ./install.sh          # or ./install.sh --no-default
```

## Use
- **File → Open 3D File (Save Back)**, or double-click the file if you installed the macOS launcher.
- Edit the model (edit mode is fine).
- **3D View → Sidebar (N) → Save Back tab**, or press **Ctrl+Alt+Shift+S**. On the first save the original is copied to `name.orig.ext~`. The trailing `~` stops Unity from importing the backup.
- **Export with Detected Settings…** opens Blender's normal exporter pre-filled, in case you want to change something or save under another name.
- The panel also lists what was read from the file, the exact exporter settings, and the known limitations for this file.

## What is detected
| Format | Read from the file |
|---|---|
| FBX (binary) | up/forward axes, UnitScaleFactor (cm / m / inch…), smoothing (face / edge / smoothing groups), triangles, tangents, vertex colors, custom properties, object types, animation + take name, leaf bones, embedded textures |
| glTF / GLB | GLB vs glTF+bin vs embedded, UV / normals / tangents / colors / custom attributes, Draco, animations, skins, morphs, cameras, lights, extras, copyright, WebP |
| USD / USDA / USDC / USDZ | upAxis, metersPerUnit, defaultPrim, xformOp style, UVs / normals / materials, animation, triangles |
| OBJ | normals, UVs, vertex colors, mtllib / usemtl, `o` and `g` names and order, per-object `s`, header comments, number format (untouched vertices are written back character-for-character), triangles |
| STL / PLY | binary vs ASCII, vertex properties (normals, UVs, colors, extra attributes) |

## How it works
For each format the add-on picks import and export settings that cancel out exactly. For example, for FBX it sets the scene unit scale to `UnitScaleFactor / 100` before importing, then exports with *FBX All* scaling and the file's own axes, so the header and every coordinate come back unchanged. OBJ output is post-processed to match the original layout, because Blender's OBJ writer drops `g` lines, comments and number formatting, and Unity names meshes after `g`.

## Limitations
- ASCII FBX can't be opened because Blender's importer reads binary FBX only. Blender always writes FBX 7.4.
- Maya/Max pivots (RotationPivot, pre/post rotation) are baked into regular transforms. World positions stay the same, but the pivot fields become zero.
- Skeletons: Blender adds an armature object, which can show up as an extra root node.
- USD composition (references, payloads, variants) is flattened. A text `.usd` is written back as binary.
- OBJ `vt`/`vn` numbering may change, because Blender merges identical UVs and normals.
- Tested on Blender 5.0.

## Tests
```
B=/Applications/Blender.app/Contents/MacOS/Blender
$B -b --factory-startup --python tests/make_originals.py -- /tmp/rt_in
$B -b --factory-startup --python tests/roundtrip_test.py -- "$PWD" /tmp/rt_in /tmp/rt_out
```
`make_originals.py` writes the same scene with different settings: cm Y-up like Maya, m Y-up like Unity, inch Z-up like Max, triangulated and animated FBX, GLB, glTF, USDA, USDC, OBJ, STL and PLY. `roundtrip_test.py` opens each file, saves it back and compares headers, per-object transforms and vertex positions. For OBJ it also compares the text line by line. It also deletes vertices in Edit Mode, saves back and checks the result. You can drop your own files into the input folder.

## License
GPL-3.0-or-later.

---

## По-русски
Открываешь FBX/OBJ/glTF/USD/STL/PLY, правишь пару вершин, жмёшь **Сохранить обратно** (N → вкладка Save Back, или Ctrl+Alt+Shift+S). Файл перезаписывается с теми же осями, единицами, пивотами, сглаживанием и прочими параметрами, с которыми был экспортирован. При первом сохранении оригинал копируется в `имя.orig.ext~`. Интерфейс переводится на русский, если Blender на русском. На macOS можно поставить лаунчер (`launcher/macos/install.sh`), тогда файл открывается в Blender по двойному клику.
