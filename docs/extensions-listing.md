# extensions.blender.org listing text

**Name:** Save Back
**Tagline:** Re-export 3D files with their original export settings
**Category / tag:** Import-Export
**License:** GPL-3.0-or-later
**Website:** https://github.com/brsk420/blender-save-back

## Description (Markdown)

Open an FBX, OBJ, glTF/GLB, USD, STL or PLY file, fix a few vertices, and press **Save Back**. The file is overwritten with **the same export settings it came with**, so there's no more guessing the scale, the up axis, smoothing or units.

**How it works**
- When you open a file through *File → Open 3D File (Save Back)*, the add-on reads its metadata: FBX axes and UnitScaleFactor, glTF attributes and extensions, USD upAxis and metersPerUnit, OBJ group names and number format, and more.
- It then picks import and export settings that cancel out exactly. Coordinates, transforms, pivots and headers come back unchanged.
- **Save Back** (sidebar tab or Ctrl+Alt+Shift+S) writes the file in place. The first time, the original is kept as `name.orig.ext~`.
- **Export with Detected Settings…** opens Blender's regular exporter, pre-filled.

**Detected per format**
- FBX: up/forward axes, units (cm / m / inch), smoothing type, triangulation, tangents, vertex colors, custom properties, animation take name, leaf bones, embedded textures
- glTF/GLB: GLB / separate / embedded, UV / normal / tangent / color attributes, Draco, animations, skins, morphs, lights, cameras, extras
- USD: upAxis, metersPerUnit, defaultPrim, xformOp style
- OBJ: `o`/`g` names and order, materials, smoothing, header comments, original number formatting (Unity-friendly)
- STL / PLY: ASCII vs binary, vertex properties

**Limitations:** ASCII FBX can't be opened (Blender limitation). Maya/Max pivots are baked into transforms. USD composition is flattened.

UI in English and Russian.

## Images to prepare
- Icon: 256×256 PNG
- Featured image: 1920×1080 PNG/JPG
- At least one screenshot: the "Save Back" sidebar panel with "Read from File" expanded
