"""Shared helpers: defaults, locating OpenSCAD and the gridfinity_extended_openscad library, running it."""
import json, os, shutil, subprocess

# Built-in defaults. A user's saved defaults (see SKILL.md "Saved defaults") override these, and
# command-line options override both.
BUILTIN = {
    "grid_pitch_mm": 42,           # standard Gridfinity grid
    "height_unit_mm": 7,           # standard Gridfinity height unit
    "foot_style": "full",          # "full" (one foot per 42 mm cell) or "half" (21 mm half-pitch feet)
    "stacking_lip": True,          # standard stacking lip on top of bins
    "magnets": False,              # magnet holes in the feet
    "screws": False,               # screw holes in the feet
    "magnet_size_mm": [6.5, 2.4],
    "printer_bed_mm": [220, 220],
    "paper": "letter",             # tracing mat paper: letter | a4 | legal | a3 | tabloid
    "max_height_units": None,      # e.g. drawer clearance; warn above this
    "output_folder": None,
    "tool_bins": {                 # bins with traced tool pockets ("shadow boards")
        "foot_style": None,        # None = use the global foot_style
        "stacking_lip": None,      # None = use the global stacking_lip
        "height_units": 3,
        "pocket_depth_mm": 10,
        "clearance_mm": 1.5,         # a little loose is fine; too tight ruins the bin
        "wall_mm": 8,              # minimum solid material between pocket and bin edge
        "gap_mm": 6,               # between pockets when several tools share a bin
        "finger_scoops": True,
        "scoop_diameter_mm": 22,
        "top_chamfer_mm": 0.8
    }
}


def load_defaults(path=None):
    d = json.loads(json.dumps(BUILTIN))
    if path and os.path.exists(path):
        user = json.load(open(path))
        for k, v in user.items():
            if isinstance(v, dict) and isinstance(d.get(k), dict):
                d[k].update(v)
            else:
                d[k] = v
    return d


def find_openscad():
    for exe in (os.environ.get("OPENSCAD"), "oscad", "openscad-nightly", "openscad"):
        if exe and shutil.which(exe):
            return shutil.which(exe)
    raise SystemExit("OpenSCAD not found. Run scripts/setup_env.sh (needs the OpenSCAD *development snapshot*).")


def find_library():
    for p in (os.environ.get("GRIDFINITY_LIB"), os.path.expanduser("~/gridfinity_extended_openscad"),
              "/opt/gridfinity_extended_openscad"):
        if p and os.path.exists(os.path.join(p, "gridfinity_basic_cup.scad")):
            return p
    raise SystemExit("gridfinity_extended_openscad not found. Run scripts/setup_env.sh or set GRIDFINITY_LIB.")


def scad_value(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, str):
        return json.dumps(v)
    return json.dumps(v)


def run_scad(script, out, params, cwd=None):
    """Render a .scad file to STL with -D overrides. Returns the output path."""
    cmd = [find_openscad(), "--backend=manifold", "-o", os.path.abspath(out)]
    for k, v in params.items():
        cmd += ["-D", f"{k}={scad_value(v)}"]
    cmd.append(os.path.abspath(script))
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=cwd)
    if r.returncode != 0 or not os.path.exists(out):
        raise SystemExit("OpenSCAD failed:\n" + r.stderr[-3000:])
    return out


def base_params(d, foot_style=None, stacking_lip=None):
    fs = foot_style or d["foot_style"]
    lip = d["stacking_lip"] if stacking_lip is None else stacking_lip
    return {"sub_pitch": 2 if fs == "half" else 1,
            "lip_style": "normal" if lip else "none",
            "enable_magnets": bool(d["magnets"]), "enable_screws": bool(d["screws"]),
            "magnet_size": d["magnet_size_mm"]}


def pocket_shape(points, clearance_mm, symmetric=False, mirror=True):
    """The pocket cut for one traced outline (tool frame, mm): optional mirror union for symmetric tools,
    then the clearance offset with gaps under 5 mm closed. tool_bin.py and fit_sheet.py both use this, so the
    paper fit check matches the printed pocket exactly."""
    from shapely.geometry import Polygon
    from shapely import affinity
    P = Polygon(points).buffer(0)
    if symmetric and mirror:
        P = P.union(affinity.scale(P, -1, 1, origin=(0, 0)))
    return P, P.buffer(clearance_mm + 2.5, join_style=1).buffer(-2.5, join_style=1).simplify(0.1)
