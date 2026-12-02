"""Print-on-paper fit check: the pocket outline at 1:1, before printing a bin.

    python3 fit_sheet.py traced/Lineman_pliers_outline.json [more_outline.json ...] --out traced/ \\
                         [--clearances 0.5,0.75,1.25] [--paper letter] [--defaults gridfinity_defaults.json]

One page per tool (a single PDF). Each page shows, at true size:
  - the traced tool silhouette (light grey fill, no clearance) to line the tool up with,
  - one pocket line per clearance (default: snug 0.5 / the saved clearance / loose 1.25 mm), each labelled,
  - a 100 mm check bar.
Lay the tool on the grey shape: the pocket line that leaves an even, small gap all round is the fit to use.
Pocket lines use the same shape as tool_bin.py (mirror union for symmetric tools, gaps under 5 mm closed).
Needs: reportlab, shapely. Print at 100% / Actual size.
"""
import argparse, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gf_common import load_defaults, pocket_shape
from mat_layouts import PAPERS

COLORS = [(0.85, 0.15, 0.10), (0.10, 0.35, 0.85), (0.05, 0.60, 0.25), (0.55, 0.20, 0.70)]
MARGIN = 12.0           # mm, kept clear for printer margins
HEADER = 22.0           # mm at the top for title and legend
FOOTER = 20.0           # mm at the bottom for the check bar


def rings(geom):
    for g in getattr(geom, 'geoms', [geom]):
        yield list(g.exterior.coords)
        for i in g.interiors:
            yield list(i.coords)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('outlines', nargs='+'); ap.add_argument('--out', default='.')
    ap.add_argument('--clearances', help='comma list in mm (default: 0.5, saved clearance, 1.25)')
    ap.add_argument('--paper', choices=list(PAPERS)); ap.add_argument('--defaults')
    ap.add_argument('--no-mirror', action='store_true', help='as tool_bin.py --no-mirror')
    ap.add_argument('--name', help='PDF file name (without .pdf)')
    a = ap.parse_args()
    from reportlab.pdfgen import canvas
    from reportlab.lib.units import mm
    from reportlab.lib.colors import Color, black
    from shapely import affinity

    D = load_defaults(a.defaults); saved = D['tool_bins']['clearance_mm']
    cl = ([float(c) for c in a.clearances.split(',')] if a.clearances
          else sorted({0.5, float(saved), 1.25}))
    paper = a.paper or D['paper']; W, H, _ = PAPERS[paper]
    os.makedirs(a.out, exist_ok=True)
    tools = [json.load(open(f)) for f in a.outlines]
    names = [t.get('name') or os.path.basename(f).replace('_outline.json', '') for t, f in zip(tools, a.outlines)]
    base = a.name or ('fit_check_' + '_'.join(''.join(ch if ch.isalnum() else '_' for ch in n) for n in names))[:80]
    path = os.path.join(a.out, base + '.pdf')
    c = canvas.Canvas(path, pagesize=(W * mm, H * mm)); c.setTitle("Tool fit check - print at 100%")
    P2 = lambda x, y: (x * mm, (H - y) * mm)          # page mm (top-left origin) -> PDF points
    box_w, box_h = W - 2 * MARGIN, H - 2 * MARGIN - HEADER - FOOTER
    report = dict(pdf=path, paper=paper, clearances_mm=cl, pages=[], warnings=[])

    for t, name in zip(tools, names):
        sym = bool(t.get('symmetric'))
        shapes = [pocket_shape(t['points'], x, sym, not a.no_mirror) for x in cl]
        tool = shapes[0][0]; pockets = [s[1] for s in shapes]
        b = pockets[-1].bounds; bw, bh = b[2] - b[0], b[3] - b[1]
        rot = 0
        if bw > box_w or bh > box_h:                    # try sideways
            if bh <= box_w and bw <= box_h:
                rot = 90
            else:
                report['warnings'].append(f"{name}: {bw:.0f} x {bh:.0f} mm pocket does not fit {paper} "
                                          f"({box_w:.0f} x {box_h:.0f} mm usable) - use --paper legal/a3/tabloid.")
                continue
        if rot:
            tool = affinity.rotate(tool, rot, origin=(0, 0)); pockets = [affinity.rotate(p, rot, origin=(0, 0)) for p in pockets]
            b = pockets[-1].bounds
        cx, cy = MARGIN + box_w / 2, MARGIN + HEADER + box_h / 2
        ox, oy = cx - (b[0] + b[2]) / 2, cy + (b[1] + b[3]) / 2     # outline y is up, page y is down
        to_page = lambda x, y: P2(ox + x, oy - y)

        def draw(geom, stroke=None, fill=None, width=0.6, dash=None):
            p = c.beginPath()
            for r in rings(geom):
                p.moveTo(*to_page(*r[0]))
                for q in r[1:]:
                    p.lineTo(*to_page(*q))
                p.close()
            if fill: c.setFillColor(fill)
            if stroke: c.setStrokeColor(stroke)
            c.setLineWidth(width); c.setDash(*(dash or ()))
            c.drawPath(p, stroke=1 if stroke else 0, fill=1 if fill else 0, fillMode=0); c.setDash()

        draw(tool, fill=Color(0.86, 0.86, 0.86))
        for x, p, col in zip(cl, pockets, COLORS * 3):
            draw(p, stroke=Color(*col), width=0.5)

        # header: title + legend
        c.setFillColor(black); c.setFont("Helvetica-Bold", 11)
        c.drawString(*P2(MARGIN, MARGIN + 5), f"Fit check: {name}")
        c.setFont("Helvetica", 7.5)
        tb = tool.bounds
        c.drawString(*P2(MARGIN, MARGIN + 10), f"Tool {tb[2] - tb[0]:.1f} x {tb[3] - tb[1]:.1f} mm"
                     + (" (symmetric pocket)" if sym and not a.no_mirror else "")
                     + ". Lay the tool on the grey shape. The line that leaves a small, even gap all round is your fit.")
        lx = MARGIN
        for x, col in zip(cl, COLORS * 3):
            c.setStrokeColor(Color(*col)); c.setLineWidth(1.2)
            c.line(*P2(lx, MARGIN + 15), *P2(lx + 8, MARGIN + 15))
            c.setFillColor(black)
            label = f"{x:g} mm" + (" (saved)" if abs(x - saved) < 1e-6 else "")
            c.drawString(*P2(lx + 10, MARGIN + 16), label); lx += 12 + c.stringWidth(label, "Helvetica", 7.5) / mm + 6

        # footer: 100 mm check bar
        bx, by = (W - 100) / 2, H - MARGIN - 8
        c.setFillColor(black); c.rect(*P2(bx, by + 1.2), 100 * mm, 1.2 * mm, fill=1, stroke=0)
        for i in range(11):
            tk = 4 if i % 5 == 0 else 2.5
            c.rect(*P2(bx + i * 10 - 0.15, by), 0.3 * mm, tk * mm, fill=1, stroke=0)
        c.setFont("Helvetica", 7)
        c.drawCentredString(*P2(W / 2, by + 5.5), "CHECK: this bar must measure exactly 100 mm. Print at 100% / Actual size.")
        c.showPage()
        report['pages'].append(dict(name=name, rotated=bool(rot), pocket_mm=[round(bw, 1), round(bh, 1)]))

    if report['pages']:
        c.save()
    else:
        report['pdf'] = None
    print(json.dumps(report, indent=1))


if __name__ == '__main__':
    main()
