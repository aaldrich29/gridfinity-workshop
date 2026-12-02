"""Quick shaded preview of an STL (no GPU, no display needed).

    python3 render_stl.py part.stl preview.png [--elev -55 --azim -25] [--top-z 21]

Upward faces below --top-z (pocket floors) are tinted grey so cut-outs read clearly.
Painter's algorithm: fine for bins; a few overlap artifacts are possible on complex parts.
"""
import argparse
import numpy as np, trimesh
from PIL import Image, ImageDraw


def render(path, out, elev=-55, azim=-25, W=1400, H=900, top_z=None):
    m = trimesh.load(path); V = m.vertices - m.bounds.mean(0); F = m.faces; N = m.face_normals
    a, e = np.radians(azim), np.radians(elev)
    Rz = np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]])
    Rx = np.array([[1, 0, 0], [0, np.cos(e), -np.sin(e)], [0, np.sin(e), np.cos(e)]])
    R = Rx @ Rz; P = V @ R.T; Nn = N @ R.T
    s = 0.85 * min(W / np.ptp(P[:, 0]), H / np.ptp(P[:, 1]))
    xy = np.c_[P[:, 0] * s + W / 2, H / 2 - P[:, 1] * s]
    order = np.argsort(P[F, 2].mean(1))
    light = np.array([0.3, 0.5, 0.8]); light /= np.linalg.norm(light)
    zc = m.vertices[F, 2].mean(1); top = m.bounds[1, 2] if top_z is None else top_z
    img = Image.new('RGB', (W, H), (245, 245, 242)); d = ImageDraw.Draw(img)
    for i in order:
        if Nn[i, 2] <= 0:
            continue
        sh = 0.35 + 0.65 * max(0, Nn[i] @ light)
        floor = N[i, 2] > 0.9 and zc[i] < top - 0.5 and zc[i] > 3
        base = np.array([170, 170, 178]) if floor else np.array([226, 110, 40])
        c = tuple((base * sh).astype(int)); d.polygon([tuple(xy[j]) for j in F[i]], fill=c, outline=c)
    img.save(out)
    return out


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('stl'); ap.add_argument('png')
    ap.add_argument('--elev', type=float, default=-55); ap.add_argument('--azim', type=float, default=-25)
    ap.add_argument('--top-z', type=float)
    a = ap.parse_args(); print(render(a.stl, a.png, a.elev, a.azim, top_z=a.top_z))
