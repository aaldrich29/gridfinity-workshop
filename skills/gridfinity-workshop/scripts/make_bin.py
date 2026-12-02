"""Generate standard Gridfinity parts with gridfinity_extended_openscad, applying saved defaults.

  Bin (cup):
    python3 make_bin.py cup --width 2 --depth 1 --height 3 [--dividers 3x1] [--label] [--scoop]
                        [--foot half] [--no-lip] [--set key=value ...] --out bins/ [--name "Screws"]
  Baseplate:
    python3 make_bin.py baseplate --width 5 --depth 4 [--magnets] [--split] [--set key=value ...] --out plates/
  Any other library generator (item holder, lid, drawers, silverware, ...):
    python3 make_bin.py script gridfinity_item_holder.scad --set itemholder_known_batteries=\\"aa\\" --set width=[2,0] --out x/

--width/--depth are grid units (0.5 steps allowed); --height in 7 mm units. --set passes any
customizer variable straight through (values in OpenSCAD syntax: 3, true, "text", [2,0]).
See references/openscad-params.md for the useful variables.
"""
import argparse, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gf_common import load_defaults, find_library, run_scad, base_params


def parse_set(items):
    out = {}
    for s in items or []:
        k, v = s.split('=', 1)
        try:
            out[k.strip()] = json.loads(v)
        except json.JSONDecodeError:
            out[k.strip()] = v           # bare word -> string
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('kind', choices=['cup', 'baseplate', 'script']); ap.add_argument('scad', nargs='?')
    ap.add_argument('--width', type=float); ap.add_argument('--depth', type=float); ap.add_argument('--height', type=float, default=3)
    ap.add_argument('--dividers', help='NxM chambers, e.g. 3x1 (3 along width, 1 along depth)')
    ap.add_argument('--label', action='store_true'); ap.add_argument('--scoop', action='store_true', help='finger slide on the front wall')
    ap.add_argument('--foot', choices=['full', 'half']); ap.add_argument('--lip', dest='lip', action='store_true', default=None)
    ap.add_argument('--no-lip', dest='lip', action='store_false')
    ap.add_argument('--magnets', dest='magnets', action='store_true', default=None); ap.add_argument('--no-magnets', dest='magnets', action='store_false')
    ap.add_argument('--split', action='store_true', help='baseplate: split into bed-sized pieces')
    ap.add_argument('--set', action='append'); ap.add_argument('--defaults'); ap.add_argument('--out', default='.'); ap.add_argument('--name')
    ap.add_argument('--no-render', action='store_true')
    a = ap.parse_args()
    D = load_defaults(a.defaults)
    if a.magnets is not None: D['magnets'] = a.magnets
    lib = find_library(); out = os.path.abspath(a.out); os.makedirs(out, exist_ok=True)
    warn = []
    if a.kind == 'cup':
        w, d = a.width or 1, a.depth or 1
        p = dict(base_params(D, a.foot, a.lip), width=[w, 0], depth=[d, 0], height=[a.height, 0])
        if a.dividers:
            nx, ny = [int(x) for x in a.dividers.lower().split('x')]
            p.update(vertical_chambers=nx, horizontal_chambers=ny)
        if a.label: p['label_style'] = 'normal'
        if a.scoop: p['fingerslide'] = 'rounded'
        script = 'gridfinity_basic_cup.scad'
        name = a.name or f"bin {w:g}x{d:g}x{a.height:g}U"
        mm = (w * D['grid_pitch_mm'] - 0.5, d * D['grid_pitch_mm'] - 0.5)
        lip = D['stacking_lip'] if a.lip is None else a.lip
        if D.get('max_height_units') and a.height + (0.53 if lip else 0) > D['max_height_units']:
            warn.append(f"{a.height}U{' + lip' if lip else ''} is taller than the saved limit of {D['max_height_units']}U.")
    elif a.kind == 'baseplate':
        w, d = a.width or 1, a.depth or 1
        p = dict(Width=[w, 0], Depth=[d, 0], Enable_Magnets=bool(D['magnets']), Magnet_Size=D['magnet_size_mm'])
        if a.split:
            p.update(build_plate_enabled='enabled', build_plate_size=D['printer_bed_mm'])
        script = 'gridfinity_baseplate.scad'; name = a.name or f"baseplate {w:g}x{d:g}"
        mm = (w * D['grid_pitch_mm'], d * D['grid_pitch_mm'])
    else:
        if not a.scad: sys.exit("give the library .scad file name, e.g. gridfinity_item_holder.scad")
        script = a.scad; p = {}; name = a.name or os.path.splitext(a.scad)[0]; mm = None
    p.update(parse_set(a.set))
    bed = D['printer_bed_mm']
    if mm and not a.split and not ((mm[0] <= bed[0] and mm[1] <= bed[1]) or (mm[0] <= bed[1] and mm[1] <= bed[0])):
        warn.append(f"{mm[0]:.0f} x {mm[1]:.0f} mm does not fit the {bed[0]} x {bed[1]} mm bed"
                    + (" - use --split." if a.kind == 'baseplate' else " - make it smaller or split it."))
    stl = os.path.join(out, f"{name}.stl")
    run_scad(os.path.join(lib, script), stl, p, cwd=lib)
    import trimesh
    m = trimesh.load(stl); png = None
    if not a.no_render:
        from render_stl import render
        png = os.path.join(out, f"{name}_render.png"); render(stl, png, top_z=m.bounds[1, 2] + 1)
    print(json.dumps(dict(stl=stl, render=png, params=p, size_mm=[round(float(x), 1) for x in m.extents],
                          watertight=bool(m.is_watertight), warnings=warn), indent=1))


if __name__ == '__main__':
    main()
