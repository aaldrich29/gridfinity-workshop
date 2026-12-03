"""Build a Gridfinity bin with pockets cut to traced tool outlines.

    python3 tool_bin.py traced/Pliers_outline.json [traced/Screwdriver_outline.json ...] \
        --name "Pliers" --out bins/ [--defaults gridfinity_defaults.json] [options]

Each outline JSON comes from trace_tool.py (true silhouette, mm, long axis vertical, centred).
Several outlines share one bin, stacked side by side. The bin is the smallest grid footprint that
leaves --wall mm of material around every pocket and finger scoop.

Options override the saved defaults (tool_bins section, see gf_common.BUILTIN):
  --height-units N     bin height in 7 mm units (top of the solid block)
  --depth MM           pocket depth (default from defaults)
  --thickness NAME=MM  tool thickness; that pocket becomes min(depth, 70% of thickness), at least 3 mm
  --clearance MM       added around each outline
  --foot full|half     --lip / --no-lip
  --scoops SPEC        auto | none | 0.3[,0.7]  (positions along the tool, 0 = working end)
  --scoops-for NAME=SPEC   per-tool override, repeatable
  --scoop-at NAME=x,y[;x,y...]  exact scoop centres in the tool's outline coordinates (mm, as in its
                       _outline.json / _check.jpg frame after alignment: centred, working end +y). Use this
                       when you've looked at the tool and know where fingers should go.
  --depth-for NAME=MM  pocket depth for one tool (e.g. half the diameter of a round handle)
  --place NAME=ROT,X,Y  manual layout: rotate the tool's outline (working end +y) by ROT degrees CCW and put
                       its origin at X,Y (mm). Use it to nest tools head-to-tail or turn one; tools without
                       --place are stacked as usual. Pockets closer than 3 mm trigger a warning.
  --no-split           by default a bin too long for the bed is split into side-by-side bins along X at the
                       grid line where the pocket is narrowest (the pocket runs across the joint); this turns it off
  --fill-gaps NAME=R   fill concave gaps up to ~2R mm wide in that tool's pocket (jaw mouth, space between
                       handles) so adjustable/spring tools still fit when opened or closed differently
  --min-island MM2     drop islands of bin material inside a pocket smaller than this (default 150 mm^2)
  --no-mirror          don't union symmetric tools with their mirror image
  --fit-test           also write '<name> fit test.stl': the top 3 mm of the bin, a quick print to check the fit
Outputs: <name> bin <W>x<D> <H>U.stl, <name>_bin.scad (+ base STL it imports), <name>_bin_render.png
"""
import argparse, json, os, sys, shutil
import numpy as np
from shapely.geometry import Polygon, Point, box
from shapely.ops import unary_union
from shapely import affinity
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gf_common import load_defaults, find_library, run_scad, base_params, pocket_shape


def kv(items):
    out = {}
    for s in items or []:
        k, v = s.split('=', 1); out[k.strip()] = v.strip()
    return out



def drop_small_islands(g, min_area):
    """Remove islands (holes in the pocket) smaller than min_area mm^2: tiny posts inside jaw openings
    or between nearly-closed handles are fragile and make the tool fussy to drop in."""
    from shapely.geometry import MultiPolygon
    keep = lambda q: Polygon(q.exterior, [r for r in q.interiors if Polygon(r).area >= min_area])
    if g.geom_type == 'MultiPolygon':
        return MultiPolygon([keep(q) for q in g.geoms])
    return keep(g)


def scad_polygon(g):
    """OpenSCAD polygon() for a shapely Polygon INCLUDING its holes (islands of bin material left
    inside a pocket, e.g. between pliers handles once a scoop bridges their ends)."""
    rings = [list(g.exterior.coords)[:-1]] + [list(r.coords)[:-1] for r in g.interiors]
    pts, paths = [], []
    for r in rings:
        paths.append(list(range(len(pts), len(pts) + len(r)))); pts += [[round(x, 3), round(y, 3)] for x, y in r]
    return '  polygon(points=%s, paths=%s);' % (json.dumps(pts), json.dumps(paths))

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('outlines', nargs='+'); ap.add_argument('--name', required=True); ap.add_argument('--out', default='.')
    ap.add_argument('--defaults'); ap.add_argument('--height-units', type=float); ap.add_argument('--depth', type=float)
    ap.add_argument('--thickness', action='append'); ap.add_argument('--clearance', type=float)
    ap.add_argument('--foot', choices=['full', 'half']); ap.add_argument('--lip', dest='lip', action='store_true', default=None)
    ap.add_argument('--no-lip', dest='lip', action='store_false'); ap.add_argument('--scoops')
    ap.add_argument('--scoops-for', action='append'); ap.add_argument('--scoop-at', action='append'); ap.add_argument('--depth-for', action='append'); ap.add_argument('--wall', type=float); ap.add_argument('--min-island', type=float, default=150); ap.add_argument('--place', action='append'); ap.add_argument('--split', action='store_true', default=True); ap.add_argument('--fill-gaps', action='append'); ap.add_argument('--no-split', dest='split', action='store_false')
    ap.add_argument('--no-mirror', action='store_true'); ap.add_argument('--fit-test', action='store_true'); ap.add_argument('--no-render', action='store_true')
    a = ap.parse_args()
    out = os.path.abspath(a.out); os.makedirs(out, exist_ok=True)
    D = load_defaults(a.defaults); T = D['tool_bins']
    foot = a.foot or T['foot_style'] or D['foot_style']
    lip = a.lip if a.lip is not None else (T['stacking_lip'] if T['stacking_lip'] is not None else D['stacking_lip'])
    units = a.height_units or T['height_units']; top = units * D['height_unit_mm']
    depth0 = a.depth or T['pocket_depth_mm']; clear = T['clearance_mm'] if a.clearance is None else a.clearance
    wall = a.wall if a.wall is not None else T['wall_mm']; gap = T['gap_mm']; r_sc = T['scoop_diameter_mm'] / 2
    thick = {k: float(v) for k, v in kv(a.thickness).items()}
    sc_at = kv(a.scoop_at); dep_for = {k: float(v) for k, v in kv(a.depth_for).items()}
    place = {k: [float(v) for v in val.split(',')] for k, val in kv(a.place).items()}
    fill_gaps = {k: float(v) for k, v in kv(a.fill_gaps).items()}
    sc_for = kv(a.scoops_for); sc_all = a.scoops or ('auto' if T['finger_scoops'] else 'none')

    # 1. each tool -> cut shape in its own frame (long axis along X, working end toward -X)
    items = []
    for f in a.outlines:
        j = json.load(open(f)); name = j.get('name') or os.path.basename(f).replace('_outline.json', '')
        pts = j['points']
        if name in fill_gaps:   # open the jaw mouth / space between handles so adjustable or spring tools fit at other settings
            r_ = fill_gaps[name]; G = Polygon(pts).buffer(0)
            G = G.union(G.buffer(r_, join_style=1).buffer(-r_, join_style=1))
            G = max(getattr(G, 'geoms', [G]), key=lambda g: g.area)
            pts = [list(c) for c in G.exterior.coords[:-1]]
        P, pocket = pocket_shape(pts, clear, j.get('symmetric'), not a.no_mirror)
        rot = place[name][0] if name in place else 90.0
        P = affinity.rotate(P, rot, origin=(0, 0)); pocket = affinity.rotate(pocket, rot, origin=(0, 0))
        b = P.bounds; Lx = b[2] - b[0]
        spec = sc_for.get(name, sc_all)
        if spec == 'auto':
            fr = [(P.centroid.x - b[0]) / Lx]            # balance point
        elif spec == 'none':
            fr = []
        else:
            fr = [float(s) for s in spec.split(',') if s]
        cut = pocket
        for t in fr:
            x = b[0] + t * Lx; sl = P.intersection(box(x - 1, -1e4, x + 1, 1e4)).bounds
            for y in (sl[3] + 1, sl[1] - 1):
                cut = cut.union(Point(x, y).buffer(r_sc, quad_segs=24))
        for pt in [q for q in sc_at.get(name, '').split(';') if q]:
            x0, y0 = [float(v) for v in pt.split(',')]
            q = affinity.rotate(Point(x0, y0), rot, origin=(0, 0))         # same turn as the outline
            cut = cut.union(q.buffer(r_sc, quad_segs=24))
            fr.append(None)
        dep = depth0
        if name in dep_for:
            dep = dep_for[name]
        elif name in thick:
            dep = max(3.0, min(depth0, 0.7 * thick[name]))
        cut = drop_small_islands(cut, a.min_island)
        items.append(dict(name=name, cut=cut, depth=dep, length=Lx, width=b[3] - b[1], scoops=fr))

    # 2. place: your manual layout (--place) if given, otherwise stack along Y; then centre the group
    y = 0; placed = []
    for it in items:
        if it['name'] in place:
            _, px, py = place[it['name']]
            placed.append(dict(it, cut=affinity.translate(it['cut'], px, py))); continue
        cb = it['cut'].bounds
        g = affinity.translate(it['cut'], -(cb[0] + cb[2]) / 2, y - cb[1])
        placed.append(dict(it, cut=g)); y = g.bounds[3] + gap
    for i in range(len(placed)):
        for k in range(i + 1, len(placed)):
            d = placed[i]['cut'].distance(placed[k]['cut'])
            if d < 3:
                print(f"WARNING: pockets {placed[i]['name']} and {placed[k]['name']} are only {d:.1f} mm apart", file=sys.stderr)
    allc = unary_union([p['cut'] for p in placed]); ab = allc.bounds
    dx, dy = -(ab[0] + ab[2]) / 2, -(ab[1] + ab[3]) / 2
    for p in placed: p['cut'] = affinity.translate(p['cut'], dx, dy)
    allc = affinity.translate(allc, dx, dy); ab = allc.bounds

    # 3. bin footprint
    pitch = D['grid_pitch_mm']; step = 0.5 if foot == 'half' else 1.0
    need = lambda span: np.ceil((span + 2 * wall + 0.5) / (pitch * step)) * step
    W, Dp = float(need(ab[2] - ab[0])), float(need(ab[3] - ab[1]))
    bw, bd = W * pitch - 0.5, Dp * pitch - 0.5
    warn = []
    bed = D['printer_bed_mm']; bedmax, bedmin = max(bed), min(bed)
    fits = lambda w, d: (w <= bed[0] and d <= bed[1]) or (w <= bed[1] and d <= bed[0])
    # pieces: [(units, centre_x)]. Too long for the bed -> split into side-by-side bins along X at the
    # grid line where the pocket is narrowest, so one continuous pocket runs across the joint.
    xL = -W * pitch / 2
    pieces = [(W, 0.0)]
    if not fits(bw, bd) and a.split and bd <= bedmax:
        from itertools import combinations
        from shapely.geometry import LineString
        cands = [k * step for k in range(1, int(round(W / step)))]
        cross = lambda u: allc.intersection(LineString([(xL + u * pitch, -1e4), (xL + u * pitch, 1e4)])).length
        best = None
        for k in (2, 3, 4):
            for cuts_ in combinations(cands, k - 1):
                edges = [0.0, *cuts_, W]; widths = [edges[i + 1] - edges[i] for i in range(k)]
                if all(fits(w_ * pitch - 0.5, bd) for w_ in widths):
                    score = (sum(cross(u) for u in cuts_), max(widths) - min(widths))
                    if best is None or score < best[0]:
                        best = (score, edges, widths)
            if best: break
        if best:
            _, edges, widths = best
            pieces = [(w_, xL + (edges[i] + w_ / 2) * pitch) for i, w_ in enumerate(widths)]
            warn.append(f"Split into {len(pieces)} bins ({' + '.join(f'{w_:g}' for w_ in widths)} units) to fit the bed; "
                        f"they sit side by side and the pocket runs across the joint.")
    if len(pieces) == 1 and not fits(bw, bd):
        warn.append(f"Bin {bw:.0f} x {bd:.0f} mm is larger than the {bed[0]} x {bed[1]} mm bed - split the tools across bins "
                    f"(or rerun with --split).")
    if D.get('max_height_units') and units + (0.53 if lip else 0) > D['max_height_units']:
        warn.append(f"Bin height {units}U{' + lip' if lip else ''} exceeds the saved limit of {D['max_height_units']}U.")
    if any(p['depth'] >= top - 3 for p in placed):
        warn.append("Pocket is deeper than the bin allows - raise --height-units.")

    # 4. OpenSCAD: solid base bin(s), then cut pockets
    lib = find_library(); slug = a.name.replace(' ', '_')
    ch = T['top_chamfer_mm']; n = 4
    body = []
    for i, p in enumerate(placed):
        polys = '\n'.join(scad_polygon(g) for g in getattr(p['cut'], 'geoms', [p['cut']]))
        body.append(f"// {p['name']}: {p['length']:.1f} x {p['width']:.1f} mm, pocket {p['depth']:.1f} mm deep\nmodule cut{i}() {{\n{polys}\n}}")
    cuts = '\n'.join(
        f"  translate([0,0,{top - p['depth']:.3f}]) linear_extrude({p['depth'] + 2:.3f}) cut{i}();\n"
        f"  for(k=[0:{n - 1}]) translate([0,0,{top - ch:.3f}+k*{ch / n:.4f}]) linear_extrude({ch / n:.4f}+0.01) offset(r=(k+1)*{ch / n:.4f}) cut{i}();"
        for i, p in enumerate(placed))
    stls, scads, bases, fits_ = [], [], [], []
    for pi, (wu, cx) in enumerate(pieces):
        base = f"base_{wu:g}x{Dp:g}_{units:g}U_{foot}{'_lip' if lip else '_nolip'}.stl"
        if not os.path.exists(os.path.join(out, base)):
            params = dict(base_params(D, foot, lip), width=[wu, 0], depth=[Dp, 0], height=[units, 0], filled_in="enabled")
            run_scad(os.path.join(lib, 'gridfinity_basic_cup.scad'), os.path.join(out, base), params, cwd=lib)
        tag = '' if len(pieces) == 1 else f" part {pi + 1} of {len(pieces)}"
        scad = os.path.join(out, f"{slug}_bin{tag.replace(' ', '_')}.scad")
        open(scad, 'w').write(
            f"// {a.name} tool bin{tag}: {wu:g} x {Dp:g} Gridfinity, {units:g}U, {foot} feet, {'stacking lip' if lip else 'no lip'}\n"
            f"// clearance {clear} mm, flat pocket floors, {ch} mm top chamfer. Generated by gridfinity-workshop/tool_bin.py\n"
            + '\n'.join(body) + f"\ntranslate([{-cx:.3f},0,0]) difference() {{\n  translate([{cx:.3f},0,0]) import(\"{base}\");\n{cuts}\n}}\n")
        stl = os.path.join(out, f"{a.name} bin{tag} {wu:g}x{Dp:g} {units:g}U.stl")
        run_scad(scad, stl, {}, cwd=out)
        stls.append(stl); scads.append(scad); bases.append(os.path.join(out, base))
        if a.fit_test:
            fscad = os.path.join(out, f"{slug}_fit_test{tag.replace(' ', '_')}.scad")
            open(fscad, 'w').write(f'translate([0,0,-{top - 3}]) intersection() {{ import("{os.path.basename(stl)}"); '
                                   f'translate([-500,-500,{top - 3}]) cube([1000,1000,3]); }}\n')
            fits_.append(run_scad(fscad, os.path.join(out, f"{a.name} fit test{tag}.stl"), {}, cwd=out))
    import trimesh
    ms = [trimesh.load(x) for x in stls]
    if not all(m.is_watertight for m in ms):
        warn.append("STL is not watertight - check it in the slicer.")
    png = None
    if not a.no_render:
        from render_stl import render
        view = os.path.join(out, f"{slug}_assembly.stl")
        trimesh.util.concatenate([m.copy().apply_translation([cx, 0, 0]) for m, (_, cx) in zip(ms, pieces)]).export(view) \
            if len(pieces) > 1 else None
        png = os.path.join(out, f"{slug}_bin_render.png"); render(view if len(pieces) > 1 else stls[0], png, top_z=top)
        if len(pieces) > 1: os.remove(view)
    rep = dict(stl=stls[0] if len(stls) == 1 else stls, fit_test=(fits_[0] if len(fits_) == 1 else fits_) or None,
               scad=scads[0] if len(scads) == 1 else scads, base=bases[0] if len(bases) == 1 else bases, render=png,
               bin_units=[W, Dp, units] if len(pieces) == 1 else [[wu, Dp, units] for wu, _ in pieces],
               bin_mm=[round(bw, 1), round(bd, 1), round(float(ms[0].extents[2]), 1)] if len(pieces) == 1 else
                      [[round(float(m.extents[0]), 1), round(float(m.extents[1]), 1), round(float(m.extents[2]), 1)] for m in ms],
               foot=foot, lip=lip, clearance_mm=clear,
               tools=[dict(name=p['name'], pocket_depth_mm=p['depth'],
                           scoops_at=[round(t, 2) if t is not None else 'explicit' for t in p['scoops']]) for p in placed],
               watertight=all(bool(m.is_watertight) for m in ms), warnings=warn)
    print(json.dumps(rep, indent=1))


if __name__ == '__main__':
    main()
