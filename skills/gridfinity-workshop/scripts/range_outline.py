#!/usr/bin/env python3
"""Combine several traces of ONE adjustable tool into a pocket outline that fits every setting.

    python3 range_outline.py closed_outline.json open_outline.json --name "Groove pliers (closed to open)" --out traced/

Use it for anything whose shape changes: groove-joint/slip-joint pliers, adjustable wrenches, locking pliers,
spring-loaded cutters, folding tools. Have the user photograph the extremes they actually use (e.g. fully closed
and opened as far as they open it), trace each photo with trace_tool.py, then run this.

How it works: the first outline is the reference. Each other outline is placed on it by a rigid move
(rotation + translation, NEVER a mirror - the tool lies the same side up in every photo) that makes the union
as small as possible, i.e. overlaps the parts that don't move. Rotations are searched within about 30 degrees of
upright, since trace_tool already puts the working end up (fix a pose that came out upside down with
trace_tool --flip, or pass --flip-search to also try 180 degrees). Smallest union is a heuristic: it can line up
the wrong parts (e.g. one handle over the other). If <stem>_poses.png shows that, place the pose yourself with
--fixed INPUT=dx,dy,deg (INPUT = 1-based position on the command line or file name; mm and degrees CCW). The union of all poses is written as a normal
outline (JSON/SVG/DXF/CSV/PNG) plus <stem>_poses.png showing every pose over the union - look at it.

Settings between the extremes: pass the union to tool_bin.py with --fill-gaps NAME=14 (fills the jaw mouth and the
space between the handles), which covers the in-between positions in practice.
"""
import argparse, json, os, sys
import numpy as np
from shapely.geometry import Polygon
from shapely import affinity
from scipy.optimize import minimize

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import trace_tool  # noqa: E402  (for export())


def load(p):
    j = json.load(open(p))
    return j, Polygon(j['points']).buffer(0)


def place(P, v):
    return affinity.translate(affinity.rotate(P, v[2], origin=(0, 0)), v[0], v[1])


def fit(ref, P, flip_search=False):
    best = None
    for a0 in list(range(-24, 25, 6)) + (list(range(156, 205, 6)) if flip_search else []):
        for dy in (-15, 0, 15):
            f = lambda v: ref.union(place(P, v)).area
            r = minimize(f, [0, dy, a0], method='Nelder-Mead', options={'xatol': 0.05, 'fatol': 0.5, 'maxiter': 800})
            if best is None or r.fun < best.fun:
                best = r
    return place(P, best.x), best.x


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('outlines', nargs='+', help='two or more *_outline.json of the same tool in different settings')
    ap.add_argument('--name', required=True, help='name for the combined outline (used by tool_bin --fill-gaps etc.)')
    ap.add_argument('--out', default='.')
    ap.add_argument('--flip-search', action='store_true', help='also try placing poses upside down (180 deg)')
    ap.add_argument('--fixed', action='append', help='INPUT=dx,dy,deg: place this pose yourself, no optimising')
    a = ap.parse_args()
    fixed = {}
    for it in a.fixed or []:
        k, v = it.split('=', 1); k = k.strip()
        idx = int(k) - 1 if k.isdigit() else next(i for i, f in enumerate(a.outlines) if os.path.basename(f) == k or f == k)
        fixed[idx] = [float(t) for t in v.split(',')]
    if len(a.outlines) < 2:
        sys.exit('Give at least two outlines (e.g. closed and open).')
    os.makedirs(a.out, exist_ok=True)
    meta0, ref = load(a.outlines[0])
    poses = [ref]; info = []
    for i, p in enumerate(a.outlines[1:], start=1):
        _, P = load(p)
        if i in fixed:
            v = fixed[i]; Q = place(P, v)
        else:
            Q, v = fit(ref, P, a.flip_search)
        poses.append(Q)
        info.append(dict(outline=os.path.basename(p), dx=round(v[0], 2), dy=round(v[1], 2), rot_deg=round(v[2] % 360, 2), placed_by='you' if i in fixed else 'fit',
                         overlap_iou=round(ref.intersection(Q).area / ref.union(Q).area, 3)))
    U = poses[0]
    for Q in poses[1:]:
        U = U.union(Q)
    U = U.buffer(0.01).buffer(-0.01)
    if U.geom_type != 'Polygon':
        U = max(U.geoms, key=lambda g: g.area)
    b = U.bounds; cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
    U = affinity.translate(U, -cx, -cy); poses = [affinity.translate(Q, -cx, -cy) for Q in poses]
    safe = ''.join(ch if ch.isalnum() or ch in '-_' else '_' for ch in a.name)
    stem = os.path.join(a.out, f'{safe}_outline')
    meta = dict(name=a.name, source_photo=' + '.join(json.load(open(p)).get('source_photo', p) for p in a.outlines),
                paper=meta0.get('paper'), symmetric=False, symmetry_decided_by='no', range_of=info)
    trace_tool.export(U, stem, meta)
    # pose overlay picture: each pose tinted over the union, same frame and scale as <stem>.png
    import cv2
    im = cv2.imread(stem + '.png'); bb = U.simplify(0.05).bounds; sc, pad = 5, 12
    to_px = lambda x, y: (int((x - bb[0] + pad) * sc), int((bb[3] + pad - y) * sc))
    cols = [(200, 120, 30), (30, 140, 240), (60, 170, 60), (40, 40, 210), (170, 60, 170)]   # BGR
    labels = [os.path.basename(p).replace('_outline.json', '') for p in a.outlines]
    for Q, c in zip(poses, cols * 3):
        tint = im.copy(); cv2.fillPoly(tint, [np.int32([to_px(x, y) for x, y in Q.exterior.coords])], c)
        im = cv2.addWeighted(tint, 0.35, im, 0.65, 0)
        cv2.polylines(im, [np.int32([to_px(x, y) for x, y in Q.exterior.coords])], True, c, 2)
    for k, (l, c) in enumerate(zip(labels, cols * 3)):          # legend on a white box, over the grid labels
        cv2.rectangle(im, (2, 20 + 16 * k), (14 + 8 * len(l) + 24, 36 + 16 * k), (255, 255, 255), -1)
        cv2.putText(im, f"{k + 1}: {l}", (6, 32 + 16 * k), cv2.FONT_HERSHEY_SIMPLEX, 0.45, c, 1)
    cv2.imwrite(stem.replace('_outline', '_poses') + '.png', im)
    w, h = b[2] - b[0], b[3] - b[1]
    print(json.dumps(dict(name=a.name, outline=os.path.basename(stem) + '.json', width_mm=round(w, 1), length_mm=round(h, 1),
                          poses=info, poses_image=os.path.basename(stem.replace('_outline', '_poses')) + '.png'), indent=1))


if __name__ == '__main__':
    main()
