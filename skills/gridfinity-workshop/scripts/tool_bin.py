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
from gf_common import load_defaults, find_library, run_scad, base_params


def kv(items):
    out = {}
    for s in items or []:
        k, v = s.split('=', 1); out[k.strip()] = v.strip()
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('outlines', nargs='+'); ap.add_argument('--name', required=True); ap.add_argument('--out', default='.')
    ap.add_argument('--defaults'); ap.add_argument('--height-units', type=float); ap.add_argument('--depth', type=float)
    ap.add_argument('--thickness', action='append'); ap.add_argument('--clearance', type=float)
    ap.add_argument('--foot', choices=['full', 'half']); ap.add_argument('--lip', dest='lip', action='store_true', default=None)
    ap.add_argument('--no-lip', dest='lip', action='store_false'); ap.add_argument('--scoops')
    ap.add_argument('--scoops-for', action='append'); ap.add_argument('--scoop-at', action='append'); ap.add_argument('--depth-for', action='append'); ap.add_argument('--wall', type=float)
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
    sc_for = kv(a.scoops_for); sc_all = a.scoops or ('auto' if T['finger_scoops'] else 'none')

    # 1. each tool -> cut shape in its own frame (long axis along X, working end toward -X)
    items = []
    for f in a.outlines:
        j = json.load(open(f)); name = j.get('name') or os.path.basename(f).replace('_outline.json', '')
        P = Polygon(j['points']).buffer(0)
        if j.get('symmetric') and not a.no_mirror:
            P = P.union(affinity.scale(P, -1, 1, origin=(0, 0)))
        P = affinity.rotate(P, 90, origin=(0, 0))
        pocket = P.buffer(clear + 2.5, join_style=1).buffer(-2.5, join_style=1).simplify(0.1)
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
            cut = cut.union(Point(-y0, x0).buffer(r_sc, quad_segs=24))     # same 90 deg turn as the outline
            fr.append(None)
        dep = depth0
        if name in dep_for:
            dep = dep_for[name]
        elif name in thick:
            dep = max(3.0, min(depth0, 0.7 * thick[name]))
        items.append(dict(name=name, cut=cut, depth=dep, length=Lx, width=b[3] - b[1], scoops=fr))

    # 2. stack along Y, centre the group
    y = 0; placed = []
    for it in items:
        cb = it['cut'].bounds
        g = affinity.translate(it['cut'], -(cb[0] + cb[2]) / 2, y - cb[1])
        placed.append(dict(it, cut=g)); y = g.bounds[3] + gap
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
    bed = D['printer_bed_mm']
    if not ((bw <= bed[0] and bd <= bed[1]) or (bw <= bed[1] and bd <= bed[0])):
        warn.append(f"Bin {bw:.0f} x {bd:.0f} mm is larger than the {bed[0]} x {bed[1]} mm bed - split the tools across bins.")
    if D.get('max_height_units') and units + (0.53 if lip else 0) > D['max_height_units']:
        warn.append(f"Bin height {units}U{' + lip' if lip else ''} exceeds the saved limit of {D['max_height_units']}U.")
    if any(p['depth'] >= top - 3 for p in placed):
        warn.append("Pocket is deeper than the bin allows - raise --height-units.")

    # 4. OpenSCAD: solid base bin, then cut pockets
    lib = find_library(); slug = a.name.replace(' ', '_')
    base = f"base_{W:g}x{Dp:g}_{units:g}U_{foot}{'_lip' if lip else '_nolip'}.stl"
    params = dict(base_params(D, foot, lip), width=[W, 0], depth=[Dp, 0], height=[units, 0], filled_in="enabled")
    run_scad(os.path.join(lib, 'gridfinity_basic_cup.scad'), os.path.join(out, base), params, cwd=lib)
    ch = T['top_chamfer_mm']; n = 4
    body = []
    for i, p in enumerate(placed):
        polys = '\n'.join('  polygon(%s);' % json.dumps([[round(x, 3), round(y, 3)] for x, y in list(g.exterior.coords)[:-1]])
                          for g in getattr(p['cut'], 'geoms', [p['cut']]))
        body.append(f"// {p['name']}: {p['length']:.1f} x {p['width']:.1f} mm, pocket {p['depth']:.1f} mm deep\nmodule cut{i}() {{\n{polys}\n}}")
    cuts = '\n'.join(
        f"  translate([0,0,{top - p['depth']:.3f}]) linear_extrude({p['depth'] + 2:.3f}) cut{i}();\n"
        f"  for(k=[0:{n - 1}]) translate([0,0,{top - ch:.3f}+k*{ch / n:.4f}]) linear_extrude({ch / n:.4f}+0.01) offset(r=(k+1)*{ch / n:.4f}) cut{i}();"
        for i, p in enumerate(placed))
    scad = os.path.join(out, f"{slug}_bin.scad")
    open(scad, 'w').write(
        f"// {a.name} tool bin: {W:g} x {Dp:g} Gridfinity, {units:g}U, {foot} feet, {'stacking lip' if lip else 'no lip'}\n"
        f"// clearance {clear} mm, flat pocket floors, {ch} mm top chamfer. Generated by gridfinity-workshop/tool_bin.py\n"
        + '\n'.join(body) + f"\ndifference() {{\n  import(\"{base}\");\n{cuts}\n}}\n")
    stl = os.path.join(out, f"{a.name} bin {W:g}x{Dp:g} {units:g}U.stl")
    run_scad(scad, stl, {}, cwd=out)

    fit = None
    if a.fit_test:
        fscad = os.path.join(out, f"{slug}_fit_test.scad")
        open(fscad, 'w').write(f'translate([0,0,-{top - 3}]) intersection() {{ import("{os.path.basename(stl)}"); '
                               f'translate([-500,-500,{top - 3}]) cube([1000,1000,3]); }}\n')
        fit = run_scad(fscad, os.path.join(out, f"{a.name} fit test.stl"), {}, cwd=out)
    import trimesh
    m = trimesh.load(stl)
    if not m.is_watertight:
        warn.append("STL is not watertight - check it in the slicer.")
    png = None
    if not a.no_render:
        from render_stl import render
        png = os.path.join(out, f"{slug}_bin_render.png"); render(stl, png, top_z=top)
    rep = dict(stl=stl, fit_test=fit, scad=scad, base=os.path.join(out, base), render=png, bin_units=[W, Dp, units],
               bin_mm=[round(bw, 1), round(bd, 1), round(float(m.extents[2]), 1)], foot=foot, lip=lip,
               clearance_mm=clear, tools=[dict(name=p['name'], pocket_depth_mm=p['depth'],
                                               scoops_at=[round(t, 2) if t is not None else 'explicit' for t in p['scoops']]) for p in placed],
               watertight=bool(m.is_watertight), warnings=warn)
    print(json.dumps(rep, indent=1))


if __name__ == '__main__':
    main()
