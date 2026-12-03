"""Combine several traced positions of ONE tool into a single outline, so the pocket fits it either way.

    python3 combine_outlines.py traced/pliers_closed_outline.json traced/pliers_open_outline.json \\
            --name "Locking pliers" --out traced/ [--align top|bottom|center] \\
            [--shift 2=dx,dy] [--rotate 2=deg]

For tools that can be stored in more than one position (locking pliers open or closed, a tape measure
with or without its clip turned, scissors open a little or shut). Trace each position as its own photo
(or as separate tools on one mat), then combine. The inputs are trace_tool.py outlines (working end +y,
centred). They are lined up by --align (default top: the working ends line up, which suits pliers whose
jaws stay put while the handles swing), then nudged per input with --shift / --rotate, where the input is
given by its 1-based position on the command line or its name. Look at <name>_positions.png and adjust
until the shared part (the head, the pivot) overlaps exactly.

Writes <name>_outline.svg / .dxf / .csv / .json / .png (the union, same format as trace_tool.py, so
tool_bin.py and fit_sheet.py take it unchanged) and <name>_positions.png (each position in its own colour).
The union is symmetric only if every input is. Needs: shapely, opencv-python, numpy, ezdxf.
"""
import argparse, json, os, sys
import cv2, numpy as np
from shapely.geometry import Polygon
from shapely.ops import unary_union
from shapely import affinity
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from trace_tool import export

COLORS = [(40, 40, 220), (220, 90, 30), (40, 160, 40), (170, 50, 170), (0, 150, 200)]   # BGR


def per_input(items, names):
    out = {}
    for it in items or []:
        k, v = it.split('=', 1)
        idx = int(k) - 1 if k.strip().isdigit() else names.index(k.strip())
        out[idx] = [float(t) for t in v.split(',')]
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('outlines', nargs='+'); ap.add_argument('--name', required=True); ap.add_argument('--out', default='.')
    ap.add_argument('--align', choices=['top', 'bottom', 'center'], default='top')
    ap.add_argument('--shift', action='append', help='INPUT=dx,dy in mm (INPUT = 1-based index or name)')
    ap.add_argument('--rotate', action='append', help='INPUT=deg, counter-clockwise about the outline centre')
    a = ap.parse_args()
    if len(a.outlines) < 2:
        sys.exit("Give at least two outlines (one per position) to combine.")
    js = [json.load(open(f)) for f in a.outlines]
    names = [j.get('name') or os.path.basename(f).replace('_outline.json', '') for j, f in zip(js, a.outlines)]
    shift, rot = per_input(a.shift, names), per_input(a.rotate, names)

    polys = []
    for i, j in enumerate(js):
        P = Polygon(j['points']).buffer(0)
        if i in rot:
            P = affinity.rotate(P, rot[i][0], origin=(0, 0))
        b = P.bounds
        dy = {'top': -b[3], 'bottom': -b[1], 'center': -(b[1] + b[3]) / 2}[a.align]
        P = affinity.translate(P, -(b[0] + b[2]) / 2, dy)
        if i in shift:
            P = affinity.translate(P, *shift[i][:2])
        polys.append(P)
    U = unary_union(polys)
    warnings = []
    if U.geom_type != 'Polygon':
        warnings.append("Positions don't overlap - check the alignment; kept the largest piece only.")
        U = max(U.geoms, key=lambda g: g.area)
    b = U.bounds; c = (-(b[0] + b[2]) / 2, -(b[1] + b[3]) / 2)
    U = affinity.translate(U, *c); polys = [affinity.translate(p, *c) for p in polys]
    U = Polygon(U.exterior)                                  # pockets are cut from the outer edge only

    sym = all(bool(j.get('symmetric')) for j in js)
    os.makedirs(a.out, exist_ok=True)
    safe = ''.join(ch if ch.isalnum() else '_' for ch in a.name)
    stem = os.path.join(a.out, safe + '_outline')
    export(U, stem, dict(name=a.name, symmetric=sym, combined_from=[os.path.basename(f) for f in a.outlines]))

    # overlay picture, same frame and scale as <stem>.png
    im = cv2.imread(stem + '.png'); bb = U.simplify(0.05).bounds; sc, pad = 5, 12
    to_px = lambda x, y: (int((x - bb[0] + pad) * sc), int((bb[3] + pad - y) * sc))
    for k, (P, n) in enumerate(zip(polys, names)):
        col = COLORS[k % len(COLORS)]
        cv2.polylines(im, [np.int32([to_px(x, y) for x, y in P.exterior.coords])], True, col, 2)
    for k, n in enumerate(names):                            # legend on a white box, over the grid labels
        cv2.rectangle(im, (2, 20 + 16 * k), (14 + 8 * len(n) + 24, 36 + 16 * k), (255, 255, 255), -1)
        cv2.putText(im, f"{k + 1}: {n}", (6, 32 + 16 * k), cv2.FONT_HERSHEY_SIMPLEX, 0.45, COLORS[k % len(COLORS)], 1)
    cv2.imwrite(os.path.join(a.out, safe + '_positions.png'), im)

    overlap = [round(P.intersection(polys[0]).area / min(P.area, polys[0].area), 3) for P in polys[1:]]
    report = dict(outline=stem + '.json', positions_image=os.path.join(a.out, safe + '_positions.png'),
                  inputs=names, symmetric=sym, width_mm=round(bb[2] - bb[0], 1), length_mm=round(bb[3] - bb[1], 1),
                  overlap_with_first=overlap, warnings=warnings)
    print(json.dumps(report, indent=1))


if __name__ == '__main__':
    main()
