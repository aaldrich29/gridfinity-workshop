"""Trace tools from a photo taken on a tool-tracing mat.

    python3 trace_tool.py photo.jpg --out traced/ [--names "Pliers,Screwdriver"] [--min-area 200]

What it does
  1. Finds the mat's ArUco markers, works out the paper size from their ids, and maps the photo to
     true millimetres (perspective-corrected, 10 px/mm).
  2. Checks the print scale against the paper edges (works when the sheet sits on a darker surface).
  3. Separates every tool inside the dashed box from the white paper (colour distance + darkness).
  4. For each tool: aligns it (long axis vertical; mirror-symmetry axis when the tool is symmetric),
     guesses the working end (check it!),
     centres it, and writes   <name>_outline.svg / .dxf / .csv / .json / .png (grid picture in outline mm)
     plus <name>_outline_symmetric.* (outline unioned with its mirror) for symmetric tools.
  5. Writes trace_check.jpg (outlines over the corrected photo), trace_grid.jpg (same, whole page, with a
     labelled 10 mm grid in mat coordinates), <name>_check.jpg close-ups with a 5 mm grid, rectified.jpg,
     and trace_report.json.

The script measures; YOU judge. Look at the images, then rerun with corrections:
  --sym NAME=yes|no        your call on symmetry (scissors: no; pliers: yes) - overrides the measurement
  --flip NAME              turn 180 deg so the working end points up
  --include "x,y x,y ..."  add a region the threshold missed (chrome, black-on-dark), mat mm from trace_grid.jpg
  --exclude "x,y x,y ..."  remove a shadow, sticker, crumb or a lanyard that shouldn't be pocketed
  --zone x0,y0,x1,y1       trace beyond the dashed box when a tool sticks out (avoid markers and text)
  --dark / --chroma        threshold sensitivity

Outlines are the TRUE tool silhouette: no clearance, no finger scoops. Units mm, y up, working end at +y.
Tools are named left-to-right (as seen on the mat) from --names, else tool_1, tool_2, ...
Needs: opencv-python, numpy, shapely, ezdxf.
"""
import argparse, json, os, sys
import cv2, numpy as np
from shapely.geometry import Polygon, Point, box
from shapely import affinity
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mat_layouts import PAPERS, layout, paper_for_id

S = 10  # px per mm in the rectified image
FLATTEN, FLAT_DARK, TEXTURE = True, 30.0, 9.0  # background flattening + metal texture (see segment)


def rectify(img):
    det = cv2.aruco.ArucoDetector(cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50))
    corners, ids, _ = det.detectMarkers(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY))
    if ids is None:
        sys.exit("No mat markers found. Retake the photo with all 4 corner squares visible and in focus.")
    ids = ids.ravel().tolist()
    papers = [paper_for_id(i) for i in ids]
    known = set(p for p in papers if p)
    if not known:
        sys.exit(f"Markers {ids} are not from a gridfinity-workshop tracing mat. Print one from assets/mats/.")
    paper = max(known, key=papers.count)
    L = layout(paper); M = L['marker']
    I, O, used = [], [], []
    for cn, i in zip(corners, ids):
        if i in L['markers']:
            x, y = L['markers'][i]; used.append(i)
            O += [[x, y], [x + M, y], [x + M, y + M], [x, y + M]]; I += cn[0].tolist()
    if len(used) < 3:
        sys.exit(f"Only {len(used)} of 4 markers found ({paper} mat). Retake with all 4 corners visible.")
    Hm, _ = cv2.findHomography(np.float32(I), np.float32(O))
    err = np.linalg.norm(cv2.perspectiveTransform(np.float32(I).reshape(-1, 1, 2), Hm).reshape(-1, 2) - np.float32(O), axis=1)
    return paper, L, Hm, sorted(used), float(err.mean())


def scale_check(img, Hm, L):
    """Compare the paper's height (top/bottom edges) in mat-mm with the nominal paper height.

    Each column's edge is the outer end of the outermost run of paper-bright pixels at least RUN mm long, so a
    shiny tool, a cable or a glint lying just beyond the sheet does not count as paper. Columns whose edge falls
    on the border of the photo itself are skipped (the sheet runs out of the frame there)."""
    W, H = L['page']; pad = 100; RUN = int(3 * S)
    M = np.array([[S, 0, pad], [0, S, pad], [0, 0, 1]]) @ Hm
    size = (int(W * S) + 2 * pad, int(H * S) + 2 * pad)
    big = cv2.warpPerspective(img, M, size)
    seen = cv2.warpPerspective(np.full(img.shape[:2], 255, np.uint8), M, size) > 0     # where the photo has pixels
    g = cv2.cvtColor(big, cv2.COLOR_BGR2GRAY).astype(float)
    paper_v = np.median(g[pad + int(L['zone'][1] * S):pad + int(L['zone'][3] * S), pad + int(W * S * 0.45):pad + int(W * S * 0.55)])
    hs = []
    for fx in (0.15, 0.25, 0.35, 0.45, 0.55, 0.65, 0.75, 0.85):
        x = pad + int(W * fx * S)
        on = np.concatenate(([0], (g[:, x] > paper_v * 0.8).astype(np.int8), [0]))
        starts, ends = np.where(np.diff(on) == 1)[0], np.where(np.diff(on) == -1)[0] - 1
        keep = (ends - starts + 1) >= RUN
        if not keep.any():
            continue
        top, bot = starts[keep][0], ends[keep][-1]
        inside = top > 5 and bot < len(on) - 7                                  # both edges against a darker surface
        framed = top > S and bot < size[1] - 1 - S and seen[top - S, x] and seen[bot + S, x]   # ...and inside the photo
        if inside and framed:
            hs.append((bot - top) / S)
    if len(hs) < 3:
        return None
    return float(np.median(hs) / H)


def segment(top, L, dark_thresh, chroma_thresh, min_area, include=(), exclude=()):
    zx0, zy0, zx1, zy1 = L['zone']; m = 1.5
    zone = np.zeros(top.shape[:2], np.uint8)
    zone[int((zy0 + m) * S):int((zy1 - m) * S), int((zx0 + m) * S):int((zx1 - m) * S)] = 1
    lab = cv2.cvtColor(top, cv2.COLOR_BGR2LAB).astype(float)
    ref = np.median(lab[zone > 0], axis=0)
    dL = ref[0] - lab[..., 0]
    dab = np.hypot(lab[..., 1] - ref[1], lab[..., 2] - ref[2])
    # two-level threshold: clear tool pixels seed the shape; borderline pixels (shadow-dark or faintly
    # coloured) are accepted only within ~0.6 mm of a seed, so soft shadows don't inflate the outline.
    strong = ((dL > dark_thresh) | (dab > chroma_thresh)) & (zone > 0)
    weak = ((dL > dark_thresh * 0.55) | (dab > chroma_thresh * 0.6)) & (zone > 0)
    k = lambda r: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    mask = cv2.morphologyEx(strong.astype(np.uint8), cv2.MORPH_OPEN, k(3))
    w8 = weak.astype(np.uint8)
    for _ in range(6):
        mask = cv2.dilate(mask, k(1)) & w8 | mask
    if FLATTEN:
        # Even out the paper (uneven light makes chrome/silver look like paper), then also count
        # ground-metal texture: paper is smooth, machined steel is grainy.
        Lc = lab[..., 0].astype(np.float32)
        sm = cv2.resize(Lc, None, fx=0.1, fy=0.1)
        bg = cv2.morphologyEx(sm, cv2.MORPH_CLOSE, k(12))
        bg = cv2.resize(cv2.GaussianBlur(bg, (0, 0), 6), (Lc.shape[1], Lc.shape[0]))
        flat = np.clip(Lc / np.maximum(bg, 1) * 235, 0, 255)
        mu = cv2.blur(flat, (9, 9)); sd = np.sqrt(np.maximum(cv2.blur(flat * flat, (9, 9)) - mu * mu, 0))
        paper = np.median(flat[zone > 0])
        metal = (((paper - flat) > FLAT_DARK) | (sd > TEXTURE)) & (zone > 0)
        metal = cv2.morphologyEx(metal.astype(np.uint8), cv2.MORPH_OPEN, k(2))
        metal = cv2.morphologyEx(metal, cv2.MORPH_CLOSE, k(6))
        # only keep metal regions that touch the main tool mask (no stray paper texture)
        n, lbl = cv2.connectedComponents(metal | mask)
        keep = np.unique(lbl[mask > 0]); keep = keep[keep > 0]
        mask = np.isin(lbl, keep).astype(np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, k(15))
    # manual corrections (polygons in mat mm, decided by looking at the grid check image)
    for poly in include:
        cv2.fillPoly(mask, [np.int32(np.array(poly) * S)], 1)
    for poly in exclude:
        cv2.fillPoly(mask, [np.int32(np.array(poly) * S)], 0)
    cs0, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    mask = np.zeros_like(mask); cv2.drawContours(mask, cs0, -1, 1, -1)       # fill holes
    cs, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    cs = [c for c in cs if cv2.contourArea(c) / S / S >= min_area]
    touching = [c for c in cs if (lambda b: b[0] <= (zx0 + m) * S + 2 or b[1] <= (zy0 + m) * S + 2 or
                                  b[0] + b[2] >= (zx1 - m) * S - 2 or b[1] + b[3] >= (zy1 - m) * S - 2)(cv2.boundingRect(c))]
    cs.sort(key=lambda c: cv2.boundingRect(c)[0])
    return cs, touching


def mirror_iou(G, th, c):
    R = affinity.rotate(G, th, origin=(0, 0)); Mr = affinity.scale(R, -1, 1, origin=(c, 0))
    return R.intersection(Mr).area / R.union(Mr).area


def normalise(contour, sym_threshold, sym_mode='auto', flip=False):
    p = contour.reshape(-1, 2) / S
    P = Polygon(np.c_[p[:, 0], -p[:, 1]]).buffer(0)
    if P.geom_type != 'Polygon':
        P = max(P.geoms, key=lambda g: g.area)
    P = affinity.translate(P, -P.centroid.x, -P.centroid.y)
    # long axis vertical (PCA of interior samples)
    b = P.bounds; xs, ys = np.meshgrid(np.arange(b[0], b[2], 0.7), np.arange(b[1], b[3], 0.7))
    q = np.c_[xs.ravel(), ys.ravel()]; q = q[[P.contains(Point(t)) for t in q]]
    v = np.linalg.eigh(np.cov(q.T))[1][:, 1]
    P = affinity.rotate(P, 90 - np.degrees(np.arctan2(v[1], v[0])), origin=(0, 0))
    # symmetry search
    _, th0, c0 = max((mirror_iou(P, th, c), th, c) for th in np.arange(-6, 6.01, 0.25) for c in np.arange(-3, 3.01, 0.5))
    iou, th, c = max((mirror_iou(P, th, c), th, c) for th in np.arange(th0 - .3, th0 + .31, 0.05) for c in np.arange(c0 - .5, c0 + .51, 0.1))
    symmetric = iou >= sym_threshold if sym_mode == 'auto' else sym_mode == 'yes'
    if symmetric:
        P = affinity.translate(affinity.rotate(P, th, origin=(0, 0)), -c, 0)
    # working end up: the less hollow end (e.g. a pliers head) goes to +y
    b = P.bounds; Ln = b[3] - b[1]
    hollow = lambda e: (lambda g: g.convex_hull.area - g.area)(P.intersection(e))
    if hollow(box(b[0], b[3] - Ln / 3, b[2], b[3])) > hollow(box(b[0], b[1], b[2], b[1] + Ln / 3)):
        P = affinity.rotate(P, 180, origin=(0, 0))
    if flip:
        P = affinity.rotate(P, 180, origin=(0, 0))
    b = P.bounds; P = affinity.translate(P, -(b[0] + b[2]) / 2, -(b[1] + b[3]) / 2)
    Mi = affinity.scale(P, -1, 1, origin=(0, 0))
    return P, dict(symmetric=bool(symmetric), symmetry_decided_by=sym_mode if sym_mode != 'auto' else 'auto', mirror_iou=round(float(iou), 4),
                   max_left_right_difference_mm=round(float(P.hausdorff_distance(Mi)), 2))


def export(G, stem, meta=None):
    G = G.simplify(0.05)
    rings = [np.array(g.exterior.coords) for g in getattr(G, 'geoms', [G])]
    bb = G.bounds; m = 2; W, H = bb[2] - bb[0] + 2 * m, bb[3] - bb[1] + 2 * m
    d = ' '.join('M' + ' L'.join(f'{x - bb[0] + m:.3f},{bb[3] - y + m:.3f}' for x, y in r) + ' Z' for r in rings)
    open(f'{stem}.svg', 'w').write(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W:.3f}mm" height="{H:.3f}mm" viewBox="0 0 {W:.3f} {H:.3f}">\n'
        f'<path d="{d}" fill="none" stroke="black" stroke-width="0.2"/>\n</svg>\n')
    try:
        import ezdxf
        doc = ezdxf.new(); doc.units = ezdxf.units.MM
        for r in rings: doc.modelspace().add_lwpolyline([tuple(x) for x in r[:-1]], close=True)
        doc.saveas(f'{stem}.dxf')
    except ImportError:
        print("ezdxf not installed - skipped DXF")
    np.savetxt(f'{stem}.csv', rings[0][:-1], delimiter=',', fmt='%.3f',
               header='x_mm,y_mm  (centred, y up, long axis vertical, working end +y)', comments='')
    # picture of the final outline in ITS OWN coordinates (what tool_bin --scoop-at uses)
    sc = 5; pad = 12
    Wp, Hp = int((bb[2] - bb[0] + 2 * pad) * sc), int((bb[3] - bb[1] + 2 * pad) * sc)
    im = np.full((Hp, Wp, 3), 255, np.uint8)
    to_px = lambda x, y: (int((x - bb[0] + pad) * sc), int((bb[3] + pad - y) * sc))
    for v in range(int(np.floor(bb[0] - pad)), int(bb[2] + pad) + 1):
        if v % 10 == 0:
            X = to_px(v, 0)[0]; cv2.line(im, (X, 0), (X, Hp), (150, 150, 255) if v == 0 else (215, 215, 215), 1)
            cv2.putText(im, str(v), (X + 2, 14), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (60, 60, 200), 1)
    for v in range(int(np.floor(bb[1] - pad)), int(bb[3] + pad) + 1):
        if v % 10 == 0:
            Y = to_px(0, v)[1]; cv2.line(im, (0, Y), (Wp, Y), (150, 150, 255) if v == 0 else (215, 215, 215), 1)
            cv2.putText(im, str(v), (2, Y - 2), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (60, 60, 200), 1)
    for r in rings:
        cv2.fillPoly(im, [np.int32([to_px(x, y) for x, y in r])], (60, 60, 60))
    cv2.putText(im, "mm, outline frame (+y up)", (4, Hp - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 0, 0), 1)
    cv2.imwrite(f'{stem}.png', im)
    j = dict(meta or {}); j.update(units='mm', points=[[round(x, 3), round(y, 3)] for x, y in rings[0][:-1]],
                                    width_mm=round(bb[2] - bb[0], 2), length_mm=round(bb[3] - bb[1], 2))
    json.dump(j, open(f'{stem}.json', 'w'), indent=1)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('photo'); ap.add_argument('--out', default='traced')
    ap.add_argument('--names', default='', help='comma list, assigned left-to-right on the mat')
    ap.add_argument('--min-area', type=float, default=200, help='ignore blobs smaller than this (mm^2)')
    ap.add_argument('--no-flatten', action='store_true', help='turn off paper flattening + metal-texture detection')
    ap.add_argument('--texture', type=float, default=9.0, help='local grain (std of lightness) that counts as metal')
    ap.add_argument('--dark', type=float, default=90, help='lightness drop vs paper that counts as tool (0-255)')
    ap.add_argument('--chroma', type=float, default=18, help='colour difference vs paper that counts as tool')
    ap.add_argument('--sym-threshold', type=float, default=0.93, help='mirror IoU at or above which a tool counts as symmetric (auto mode)')
    ap.add_argument('--sym', action='append', help='NAME=yes|no|auto - your call on symmetry, overrides the measurement')
    ap.add_argument('--flip', action='append', help='NAME - turn the outline 180 deg so the working end is up')
    ap.add_argument('--include', action='append', help='"x,y x,y x,y ..." polygon in mat mm to ADD to the tool mask')
    ap.add_argument('--exclude', action='append', help='"x,y x,y x,y ..." polygon in mat mm to REMOVE (shadow, label, debris)')
    ap.add_argument('--zone', help='"x0,y0,x1,y1" mat mm: trace a bigger area than the dashed box when a tool sticks out of it '
                                   '(keep clear of the corner markers and printed text)')
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
    global FLATTEN, TEXTURE; FLATTEN = not a.no_flatten; TEXTURE = a.texture
    poly = lambda t: [[float(v) for v in pt.split(',')] for pt in t.split()]
    sym = dict(x.split('=', 1) for x in (a.sym or [])); flips = set(a.flip or [])

    img = cv2.imread(a.photo)
    if img is None: sys.exit(f"Can't read {a.photo}")
    paper, L, Hm, used, err = rectify(img)
    if a.zone:
        L = dict(L, zone=tuple(float(v) for v in a.zone.split(',')))
    W, H = L['page']
    top = cv2.warpPerspective(img, np.diag([S, S, 1]) @ Hm, (int(W * S), int(H * S)))
    cv2.imwrite(os.path.join(a.out, 'rectified.jpg'), top, [cv2.IMWRITE_JPEG_QUALITY, 92])
    scale = scale_check(img, Hm, L)
    cs, touching = segment(top, L, a.dark, a.chroma, a.min_area,
                           [poly(t) for t in a.include or []], [poly(t) for t in a.exclude or []])
    names = [n.strip() for n in a.names.split(',') if n.strip()]
    report = dict(photo=os.path.basename(a.photo), paper=paper, markers_used=used, marker_error_mm=round(err, 2),
                  print_scale=None if scale is None else round(scale, 4), tools=[], warnings=[])
    if scale is None:
        report['warnings'].append("Couldn't see the paper edges (sheet on a light surface?) - ask the user to confirm the 100 mm check bar.")
    elif abs(scale - 1) > 0.015:
        report['warnings'].append(f"Print scale looks like {scale*100:.1f}% - the mat was probably printed with 'Fit to page'. Reprint at 100%.")
    if err > 1.0:
        report['warnings'].append(f"Marker fit error {err:.2f} mm - the sheet may not be flat.")
    if touching:
        bx = [cv2.boundingRect(c) for c in touching]
        ext = (max(5, min(b[0] for b in bx) / S - 15), max(5, min(b[1] for b in bx) / S - 15),
               min(W - 5, max((b[0] + b[2]) for b in bx) / S + 15), min(H - 5, max((b[1] + b[3]) for b in bx) / S + 15))
        report['warnings'].append(f"{len(touching)} tool(s) touch the dashed box edge - the outline is probably clipped "
                                  f"(a flat cut across the tool in the check image). Rerun with a bigger area, e.g. "
                                  f"--zone {ext[0]:.0f},{ext[1]:.0f},{ext[2]:.0f},{ext[3]:.0f} (keep it off the corner markers "
                                  f"and printed text), or move the tool inward and retake.")
    if not cs:
        report['warnings'].append("No tools found. Light-coloured tools on white paper are hard to see - try --dark 45 --chroma 12.")
    if names and len(names) != len(cs):
        report['warnings'].append(f"{len(names)} names given but {len(cs)} tools found - check trace_grid.jpg (merged or split tools?).")
    ov = top.copy()
    for i, c in enumerate(cs):
        name = names[i] if i < len(names) else f'tool_{i + 1}'
        P, info = normalise(c, a.sym_threshold, sym.get(name, 'auto'), name in flips)
        safe = ''.join(ch if ch.isalnum() or ch in '-_' else '_' for ch in name)
        stem = os.path.join(a.out, f'{safe}_outline')
        meta = dict(name=name, source_photo=report['photo'], paper=paper, **info)
        export(P, stem, meta)
        if info['symmetric']:
            export(P.union(affinity.scale(P, -1, 1, origin=(0, 0))), stem + '_symmetric', dict(meta, symmetrised=True))
        b = P.bounds; x, y, w, h = cv2.boundingRect(c)
        report['tools'].append(dict(name=name, length_mm=round(b[3] - b[1], 1), width_mm=round(b[2] - b[0], 1),
                                    area_mm2=round(P.area), outline=f'{safe}_outline.json', check_image=f'{safe}_check.jpg',
                                    mat_bbox_mm=[round(x / S, 1), round(y / S, 1), round((x + w) / S, 1), round((y + h) / S, 1)], **info))
        cv2.drawContours(ov, [c], -1, (255, 140, 0), 3)
        cv2.putText(ov, name, (x, max(30, y - 12)), cv2.FONT_HERSHEY_SIMPLEX, 1.6, (255, 140, 0), 4)
    # overview + grid image (mat mm) so corrections can be read off directly
    grid = ov.copy()
    for mmv in range(0, int(max(W, H)) + 1, 10):
        col = (200, 200, 200) if mmv % 50 else (120, 120, 255)
        cv2.line(grid, (mmv * S, 0), (mmv * S, grid.shape[0]), col, 1 if mmv % 50 else 2)
        cv2.line(grid, (0, mmv * S), (grid.shape[1], mmv * S), col, 1 if mmv % 50 else 2)
        if mmv % 50 == 0:
            cv2.putText(grid, str(mmv), (mmv * S + 4, 40), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (60, 60, 230), 3)
            cv2.putText(grid, str(mmv), (6, mmv * S - 6), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (60, 60, 230), 3)
    zx0, zy0, zx1, zy1 = [int(v * S) for v in L['zone']]
    for img_, fn in ((ov, 'trace_check.jpg'), (grid, 'trace_grid.jpg')):
        crop = img_[max(0, zy0 - 50):zy1 + 50, max(0, zx0 - 50):zx1 + 50] if fn == 'trace_check.jpg' else img_
        f = min(1.0, 1600 / max(crop.shape[:2]))
        cv2.imwrite(os.path.join(a.out, fn), cv2.resize(crop, None, fx=f, fy=f), [cv2.IMWRITE_JPEG_QUALITY, 88])
    # per-tool close-ups with a 5 mm grid for edge inspection
    for t in report['tools']:
        x0, y0, x1, y1 = t['mat_bbox_mm']; pad = 8
        X0, Y0 = int(max(0, x0 - pad) * S), int(max(0, y0 - pad) * S)
        crop = ov[Y0:int((y1 + pad) * S), X0:int((x1 + pad) * S)].copy()
        for mmv in range(0, int(max(W, H)), 5):
            px, py = mmv * S - X0, mmv * S - Y0
            c_ = (150, 150, 255) if mmv % 10 == 0 else (215, 215, 215)
            if 0 <= px < crop.shape[1]: cv2.line(crop, (px, 0), (px, crop.shape[0]), c_, 1)
            if 0 <= py < crop.shape[0]: cv2.line(crop, (0, py), (crop.shape[1], py), c_, 1)
            if mmv % 10 == 0 and 0 <= px < crop.shape[1]: cv2.putText(crop, str(mmv), (px + 2, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (60, 60, 230), 2)
            if mmv % 10 == 0 and 0 <= py < crop.shape[0]: cv2.putText(crop, str(mmv), (2, py - 3), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (60, 60, 230), 2)
        f = min(1.0, 1800 / max(crop.shape[:2]))
        cv2.imwrite(os.path.join(a.out, t['check_image']), cv2.resize(crop, None, fx=f, fy=f), [cv2.IMWRITE_JPEG_QUALITY, 90])
    # user-facing overview: every tool's close-up (trace over the photo) side by side, same height.
    # Always show this to the user before building - it is how they confirm the trace.
    tiles = [cv2.imread(os.path.join(a.out, t['check_image'])) for t in report['tools']]
    tiles = [t for t in tiles if t is not None]
    if tiles:
        h = min(1400, max(t.shape[0] for t in tiles))
        tiles = [cv2.resize(t, (max(1, int(t.shape[1] * h / t.shape[0])), h)) for t in tiles]
        gap = np.full((h, 20, 3), 255, np.uint8)
        row = tiles[0]
        for t in tiles[1:]:
            row = np.hstack([row, gap, t])
        f = min(1.0, 2400 / row.shape[1])
        cv2.imwrite(os.path.join(a.out, 'trace_overview.jpg'), cv2.resize(row, None, fx=f, fy=f), [cv2.IMWRITE_JPEG_QUALITY, 90])
        report['overview_image'] = 'trace_overview.jpg'
    json.dump(report, open(os.path.join(a.out, 'trace_report.json'), 'w'), indent=1)
    print(json.dumps(report, indent=1))


if __name__ == '__main__':
    main()
