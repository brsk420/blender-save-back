# SPDX-License-Identifier: GPL-3.0-or-later
"""UI translations (shown when Blender's interface language is Russian)."""

RU = {
    # operators / panels / menu
    "Open 3D File (Save Back)": "Открыть 3D-файл (Save Back)",
    "Open a 3D file and remember the export settings needed to save it back":
        "Открыть 3D-файл и запомнить параметры, с которыми его сохранять обратно",
    "Save Back": "Сохранить обратно",
    "Overwrite the source file with the same export settings (the original is copied to *.orig.*~ once)":
        "Перезаписать исходный файл с теми же параметрами экспорта (оригинал один раз копируется в *.orig.*~)",
    "Export with Detected Settings...": "Экспорт с подставленными параметрами…",
    "Open the regular export dialog pre-filled with the settings of the source file":
        "Открыть стандартное окно экспорта, заполненное параметрами исходного файла",
    "Show Folder": "Показать папку",
    "Open the folder that contains the source file": "Открыть папку с исходным файлом",
    "Save Back to Source File": "Сохранить обратно в исходный файл",
    "Scene was not opened with Save Back": "Сцена открыта не через Save Back",
    "Format: %s": "Формат: %s",
    "Read from File": "Что прочитано из файла",
    "Export Settings": "Параметры экспорта",
    "Limitations": "Ограничения",
    # reports
    "Import failed: %s": "Импорт не удался: %s",
    "Export failed: %s": "Экспорт не удался: %s",
    "This scene was not opened with Save Back: no source file.":
        "Сцена открыта не через Save Back: нет исходного файла.",
    "Could not open: %s": "Не удалось открыть: %s",
    "Opened %s (%s). Export settings are ready.": "Открыт %s (%s). Параметры экспорта подставлены.",
    "Saved: %s  (%s)": "Сохранено: %s  (%s)",
    "Format %s is not supported": "Формат %s не поддерживается",
    "This is an ASCII FBX. Blender's importer reads binary FBX only, so this file cannot be opened.":
        "Это ASCII FBX. Импортёр Blender читает только бинарный FBX, поэтому такой файл открыть нельзя.",
    # info keys / values
    "yes": "да",
    "no": "нет",
    "FBX version": "Версия FBX",
    "Created with": "Создано в",
    "Up / Forward": "Up / Forward",
    "UnitScaleFactor (cm per unit)": "UnitScaleFactor (см в единице)",
    "Meshes": "Мешей",
    "Object types": "Типы объектов",
    "Smoothing": "Сглаживание",
    "Triangles only": "Только треугольники",
    "Tangents": "Тангенты",
    "Vertex colors": "Цвета вершин",
    "Animation curves": "Кривых анимации",
    "Takes": "Take",
    "Skinning": "Скиннинг",
    "Leaf bones (_end)": "Leaf bones (_end)",
    "Embedded textures": "Встроенные текстуры",
    "Header": "Шапка",
    "Vertices / faces": "Вершин / граней",
    "Normals (vn)": "Нормали (vn)",
    "UV (vt)": "UV (vt)",
    "Materials": "Материалы",
    "usemtl only": "только usemtl",
    "Smoothing groups": "Группы сглаживания",
    "Objects (o)": "Объекты (o)",
    "Groups (g)": "Группы (g)",
    "Decimals v / vt / vn": "Знаков после запятой v / vt / vn",
    "Generator": "Генератор",
    "Format": "Формат",
    "Axes / units": "Оси / единицы",
    "Y-up, meters (glTF standard)": "Y-up, метры (стандарт glTF)",
    "Vertex attributes": "Атрибуты вершин",
    "Extensions": "Расширения",
    "Animations": "Анимации",
    "Skins": "Скины",
    "Morph targets": "Морфы",
    "Images": "Изображения",
    "File": "Файл",
    "Animation": "Анимация",
    "Normals": "Нормали",
    "Encoding": "Кодировка",
    "Vertex properties": "Свойства вершин",
    # notes
    "Blender writes FBX 7.4 (7400) only, the source is version %d. Most engines read both.":
        "Blender пишет только FBX 7.4 (7400), исходник версии %d. Большинство движков читают оба.",
    "File axes (up=%s, front=%s, coord=%s) are left-handed or unusual. Blender's importer falls back to Z-up, the export does the same so coordinates still match.":
        "Оси файла (up=%s, front=%s, coord=%s) левосторонние или нестандартные. Импортёр Blender берёт Z-up, экспорт делает так же, поэтому координаты совпадут.",
    "OriginalUnitScaleFactor=%g differs from UnitScaleFactor=%g, Blender writes both as %g.":
        "OriginalUnitScaleFactor=%g отличается от UnitScaleFactor=%g, Blender запишет оба равными %g.",
    "With triangulation Blender adds a .001/.002 suffix to Geometry node names (object names stay the same).":
        "С триангуляцией Blender добавляет к именам Geometry-узлов суффикс .001/.002 (имена объектов не меняются).",
    "Several takes: Blender names them 'Object|Action', take names may change.":
        "Несколько take: Blender назовёт их «Объект|Действие», имена take могут поменяться.",
    "The file has a skeleton. Blender adds an armature object, so an extra root node may appear in the hierarchy (Blender limitation).":
        "В файле есть скелет. Blender добавляет объект-арматуру, поэтому в иерархии может появиться лишний корневой узел (ограничение Blender).",
    "Maya/Max pivots (RotationPivot/ScalingPivot, pre/post rotation) are baked into plain transforms: world-space vertex positions stay the same, but the pivot fields in the file become zero.":
        "Пивоты Maya/Max (RotationPivot/ScalingPivot, pre/post rotation) запекаются в обычные трансформы: вершины в мире на тех же местах, но поля пивотов в файле станут нулевыми.",
    "OBJ has no axes or units. Import and export use the same axes (-Z forward, Y up) and scale 1, so coordinates come back unchanged.":
        "В OBJ нет осей и единиц. Импорт и экспорт идут с одинаковыми осями (-Z forward, Y up) и масштабом 1, поэтому координаты возвращаются те же.",
    "After export the file is rewritten to match the original: header comments, o/g, s and mtllib lines, object order, number formatting.":
        "После экспорта файл приводится к виду исходника: комментарии в шапке, строки o/g, s и mtllib, порядок объектов, формат чисел.",
    "vt/vn numbering may change: Blender merges identical UVs and normals.":
        "Нумерация vt/vn может поменяться: Blender объединяет одинаковые UV и нормали.",
    "The .mtl is rewritten together with the .obj (original copied to .orig.mtl~).":
        ".mtl перезаписывается вместе с .obj (оригинал копируется в .orig.mtl~).",
    "Quantization/meshopt from the source is not reproduced: the file will be float32.":
        "Квантизация/meshopt из исходника не воспроизводится: файл будет float32.",
    "glTF is always Y-up in meters, so axes and scale match. Blender may change vertex order and primitive splitting.":
        "glTF всегда Y-up и в метрах, так что оси и масштаб совпадут. Порядок вершин и разбиение на примитивы Blender может изменить.",
    "The source is text (usda) with a .usd extension, Blender will write binary usdc.":
        "Исходник текстовый (usda) с расширением .usd, Blender запишет бинарный usdc.",
    "USD composition (references, payloads, variants, layers) is flattened into a single layer by Blender.":
        "Структура USD (references, payloads, variants, layers) после Blender сливается в один слой.",
    "STL has no axes or units: import and export use the same axes, coordinates are kept.":
        "В STL нет осей и единиц: оси импорта и экспорта одинаковые, координаты сохранятся.",
    "Alembic: Blender always writes Y-up meters. Minimal settings detection.":
        "Alembic: Blender всегда пишет Y-up в метрах. Параметры определяются минимально.",
}

_CONTEXTS = ("*", "Operator")

translations_dict = {
    "ru_RU": {(ctx, en): ru for en, ru in RU.items() for ctx in _CONTEXTS},
}
