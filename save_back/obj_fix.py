# SPDX-License-Identifier: GPL-3.0-or-later
"""Make an OBJ written by Blender look like the original it came from.

- original header comments instead of "# Blender x.y"
- objects in the original order, o/g lines as in the original
- no "s 0" if the original had no s lines, no mtllib if it had none
- every v/vt/vn whose value did not change is written with the original
  text token-for-token ("-0.00000", "0", 5 decimals...)
"""
import os

_BLENDER_HEADER = ("# Blender", "# www.blender.org")
_KEY_DIGITS = 4


def _key(parts):
    try:
        return tuple(round(float(t), _KEY_DIGITS) + 0.0 for t in parts)
    except ValueError:
        return None


def _original_tokens(orig_lines):
    """{ 'v': {rounded-values: original line}, 'vt': ..., 'vn': ... }"""
    table = {"v": {}, "vt": {}, "vn": {}}
    for line in orig_lines:
        head = line[:3]
        if head.startswith("v ") or head.startswith("vt ") or head.startswith("vn "):
            parts = line.split()
            k = _key(parts[1:])
            if k is not None:
                table[parts[0]].setdefault(k, line.rstrip("\r\n"))
    return table


def _fmt(tok, digits):
    try:
        val = float(tok)
    except ValueError:
        return tok
    return "%.*f" % (digits, val)


def _reorder(body, order):
    """Reorder object blocks (starting at 'o ' lines) to `order`, renumbering
    face/line indices. Returns new body lines."""
    pre, blocks, cur = [], [], None
    for line in body:
        if line.startswith("o "):
            cur = {"name": line[2:].strip(), "lines": [line]}
            blocks.append(cur)
        elif cur is None:
            pre.append(line)
        else:
            cur["lines"].append(line)
    if len(blocks) < 2:
        return body
    rank = {n: i for i, n in enumerate(order)}
    idx = list(range(len(blocks)))
    new_idx = sorted(idx, key=lambda i: (rank.get(blocks[i]["name"], len(rank)), i))
    if new_idx == idx:
        return body

    kinds = ("v", "vt", "vn")
    counts = []
    for b in blocks:
        c = {k: 0 for k in kinds}
        for line in b["lines"]:
            k = line.split(" ", 1)[0]
            if k in c:
                c[k] += 1
        counts.append(c)
    old_start, acc = [], {k: 1 for k in kinds}
    for c in counts:
        old_start.append(dict(acc))
        for k in kinds:
            acc[k] += c[k]
    remap = {k: {} for k in kinds}
    acc = {k: 1 for k in kinds}
    for i in new_idx:
        for k in kinds:
            for j in range(counts[i][k]):
                remap[k][old_start[i][k] + j] = acc[k] + j
            acc[k] += counts[i][k]

    def fix_ref(ref):
        parts = ref.split("/")
        for pos, k in enumerate(kinds):
            if pos < len(parts) and parts[pos]:
                n = int(parts[pos])
                if n > 0:
                    parts[pos] = str(remap[k].get(n, n))
        return "/".join(parts)

    out = list(pre)
    for i in new_idx:
        for line in blocks[i]["lines"]:
            if line.startswith("f ") or line.startswith("l "):
                p = line.split()
                line = " ".join([p[0]] + [fix_ref(r) for r in p[1:]])
            out.append(line)
    return out


def fix_obj(path, spec, mtl_existed_before, orig_lines=None):
    if not os.path.exists(path):  # nothing to export (empty scene)
        return
    with open(path, "r", encoding="utf-8") as f:
        lines = f.read().splitlines()

    i = 0
    while i < len(lines) and lines[i].startswith(_BLENDER_HEADER):
        i += 1
    body = lines[i:]

    order = spec.get("order") or []
    if order:
        body = _reorder(body, order)

    table = _original_tokens(orig_lines) if orig_lines else None
    prec = spec.get("precision") or {}
    o_to_g = spec.get("o_to_g") or {}
    out = list(spec.get("header") or [])
    removed_mtllib = []
    obj_s = spec.get("obj_s") or {}
    cur = None
    for line in body:
        key = line.split(" ", 1)[0]
        if key == "o":
            cur = line[2:].strip()
        if key in ("v", "vt", "vn"):
            parts = line.split()
            orig = table[key].get(_key(parts[1:])) if table else None
            if orig is not None:
                line = orig
            elif prec.get(key) is not None:
                line = " ".join([key] + [_fmt(t, prec[key]) for t in parts[1:]])
        elif key == "o":
            name = line[2:].strip()
            if spec.get("g_only"):
                line = "g " + name
            elif name in o_to_g:
                out.append(line)
                line = "g " + o_to_g[name]
        elif key == "s" and not spec.get("keep_s"):
            continue
        elif key == "s" and cur in obj_s:
            line = "s " + obj_s[cur]
        elif key == "mtllib" and spec.get("strip_mtllib"):
            removed_mtllib.append(line.split(None, 1)[1].strip())
            continue
        out.append(line)

    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(out) + "\n")

    if not mtl_existed_before:
        for m in removed_mtllib:
            mp = os.path.join(os.path.dirname(path), m)
            if os.path.exists(mp):
                os.remove(mp)
