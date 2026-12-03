"""Shaded preview of an STL with a real per-pixel depth buffer (no GPU, no display needed).

    python3 render_stl.py part.stl preview.png [--elev -55 --azim -25] [--top-z 21]

Upward faces below --top-z (pocket floors) are tinted grey so cut-outs read clearly.
"""
import argparse
import numpy as np, trimesh
from PIL import Image


def render(path, out, elev=-55, azim=-25, W=1400, H=900, top_z=None, ss=2):
    m = trimesh.load(path); V = m.vertices - m.bounds.mean(0); F = m.faces; N = m.face_normals
    a, e = np.radians(azim), np.radians(elev)
    Rz = np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]])
    Rx = np.array([[1, 0, 0], [0, np.cos(e), -np.sin(e)], [0, np.sin(e), np.cos(e)]])
    R = Rx @ Rz; P = V @ R.T; Nn = N @ R.T
    w, h = W * ss, H * ss
    s = 0.85 * min(w / np.ptp(P[:, 0]), h / np.ptp(P[:, 1]))
    X = P[:, 0] * s + w / 2; Y = h / 2 - P[:, 1] * s; Z = P[:, 2]          # larger Z = closer to viewer
    light = np.array([0.3, 0.5, 0.8]); light /= np.linalg.norm(light)
    zc = m.vertices[F, 2].mean(1); top = m.bounds[1, 2] if top_z is None else top_z
    floor = (N[:, 2] > 0.9) & (zc < top - 0.5) & (zc > 3)
    base = np.where(floor[:, None], [170, 170, 178], [226, 110, 40]).astype(float)
    shade = 0.35 + 0.65 * np.clip(Nn @ light, 0, None)
    col = base * shade[:, None]
    zbuf = np.full((h, w), -np.inf); img = np.zeros((h, w, 3)); img[:] = (245, 245, 242)
    for i in np.nonzero(Nn[:, 2] > 0)[0]:
        f = F[i]; x0, x1, x2 = X[f]; y0, y1, y2 = Y[f]
        xmin, xmax = int(max(0, np.floor(min(x0, x1, x2)))), int(min(w - 1, np.ceil(max(x0, x1, x2))))
        ymin, ymax = int(max(0, np.floor(min(y0, y1, y2)))), int(min(h - 1, np.ceil(max(y0, y1, y2))))
        if xmax < xmin or ymax < ymin: continue
        d = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
        if abs(d) < 1e-12: continue
        xs, ys = np.meshgrid(np.arange(xmin, xmax + 1) + 0.5, np.arange(ymin, ymax + 1) + 0.5)
        l0 = ((y1 - y2) * (xs - x2) + (x2 - x1) * (ys - y2)) / d
        l1 = ((y2 - y0) * (xs - x2) + (x0 - x2) * (ys - y2)) / d
        l2 = 1 - l0 - l1
        ins = (l0 >= -1e-6) & (l1 >= -1e-6) & (l2 >= -1e-6)
        if not ins.any(): continue
        z = l0 * Z[f[0]] + l1 * Z[f[1]] + l2 * Z[f[2]]
        zb = zbuf[ymin:ymax + 1, xmin:xmax + 1]; win = ins & (z > zb)
        zb[win] = z[win]; img[ymin:ymax + 1, xmin:xmax + 1][win] = col[i]
    Image.fromarray(img.astype(np.uint8)).resize((W, H), Image.LANCZOS).save(out)
    return out


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('stl'); ap.add_argument('png')
    ap.add_argument('--elev', type=float, default=-55); ap.add_argument('--azim', type=float, default=-25)
    ap.add_argument('--top-z', type=float)
    a = ap.parse_args(); print(render(a.stl, a.png, a.elev, a.azim, top_z=a.top_z))
