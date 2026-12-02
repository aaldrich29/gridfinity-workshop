"""Generate printable tool-tracing mats (PDF).

    python3 make_mat.py --paper letter            # letter | a4 | legal | a3 | tabloid | all
    python3 make_mat.py --paper all --out mats/

Needs: reportlab, opencv-python (cv2.aruco). Print at 100% / Actual size.
"""
import argparse, os
import cv2
from reportlab.pdfgen import canvas
from reportlab.lib.units import mm
from reportlab.lib.colors import black, white, Color
from mat_layouts import PAPERS, layout


def make(paper, out_dir):
    L = layout(paper); W, H = L['page']; M = L['marker']
    path = os.path.join(out_dir, f"tool_tracing_mat_{paper}.pdf")
    c = canvas.Canvas(path, pagesize=(W * mm, H * mm))
    c.setTitle(f"Tool tracing mat ({paper}) - print at 100%")
    P = lambda x, y: (x * mm, (H - y) * mm)
    grey = Color(0.72, 0.72, 0.72)

    def rect(x, y, w, h):
        px, py = P(x, y + h); c.rect(px, py, w * mm, h * mm, fill=1, stroke=0)

    d = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
    for mid, (x, y) in L['markers'].items():
        img = cv2.aruco.generateImageMarker(d, mid, 6); cell = M / 6
        for r in range(6):
            for k in range(6):
                c.setFillColor(black if img[r, k] < 128 else white)
                rect(x + k * cell, y + r * cell, cell + 0.01, cell + 0.01)
        c.setFillColor(grey); c.setFont("Helvetica", 6)
        c.drawString(*P(x, y + M + 3.2), f"ID {mid}")

    zx0, zy0, zx1, zy1 = L['zone']
    c.setStrokeColor(grey); c.setLineWidth(0.4); c.setDash(3, 3)
    px, py = P(zx0, zy1); c.rect(px, py, (zx1 - zx0) * mm, (zy1 - zy0) * mm, fill=0, stroke=1); c.setDash()
    c.setFillColor(grey); c.setFont("Helvetica", 7)
    c.drawCentredString(*P(W / 2, 9 + M / 2 + 1), f"TOOL TRACING MAT ({paper.upper()})  -  place tools inside the dashed box")
    c.drawCentredString(*P(W / 2, 9 + M / 2 + 5), f"tool area {zx1 - zx0:.0f} x {zy1 - zy0:.0f} mm")

    bx, by, bl = L['bar']
    c.setFillColor(black); rect(bx, by, bl, 1.2)
    for i in range(11):
        t = 4 if i % 5 == 0 else 2.5
        rect(bx + i * 10 - 0.15, by - t, 0.3, t)
    c.setFont("Helvetica", 7)
    c.drawCentredString(*P(W / 2, by + 5), "CHECK: this bar must measure exactly 100 mm. Print at 100% / Actual size (not 'Fit to page').")
    c.setFont("Helvetica", 6.5); c.setFillColor(Color(0.35, 0.35, 0.35))
    for i, s in enumerate(["Photo: phone straight overhead, all 4 markers in frame, soft even light, dark table under the sheet if possible.",
                           "Shoot from higher up with 2x zoom to reduce distortion. Keep markers flat and uncovered; tools must not touch each other."]):
        c.drawCentredString(*P(W / 2, by + 10 + i * 3.4), s)
    c.showPage(); c.save()
    return path


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--paper", default="letter", choices=list(PAPERS) + ["all"])
    ap.add_argument("--out", default=".")
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
    for p in (PAPERS if a.paper == "all" else [a.paper]):
        print(make(p, a.out))
