"""Build the uploadable skill zip for claude.ai / Claude desktop.

    python tools/package_skill.py            # -> dist/gridfinity-workshop.zip

The zip holds one top-level folder, gridfinity-workshop/, with SKILL.md at its root plus scripts/,
references/ and assets/ (evals, docs and repo files are left out). Attach it to a GitHub release.
"""
import os, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NAME = "gridfinity-workshop"
SRC = os.path.join(ROOT, "skills", NAME)
SKIP_DIRS = {"__pycache__", ".git"}
SKIP_EXT = {".pyc"}


def main():
    dist = os.path.join(ROOT, "dist"); os.makedirs(dist, exist_ok=True)
    out = os.path.join(dist, f"{NAME}.zip")
    n = 0
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for d, dirs, files in os.walk(SRC):
            dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS)
            for f in sorted(files):
                if os.path.splitext(f)[1] in SKIP_EXT or f == ".DS_Store":
                    continue
                p = os.path.join(d, f)
                z.write(p, os.path.join(NAME, os.path.relpath(p, SRC)).replace(os.sep, "/")); n += 1
    print(f"{out}  ({n} files, {os.path.getsize(out) / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
