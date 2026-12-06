# gridfinity-workshop — a Claude skill

Make 3D-printable [Gridfinity](https://gridfinity.xyz) storage by talking to Claude:

- **Bins** of any size, with dividers, label shelves, finger slides, stacking lip or not, full or half-grid feet, magnets.
- **Baseplates**, including ones that fill a drawer exactly and split into pieces that fit your printer bed.
- **Holders** from the library's generators: batteries, hex bits, SD cards, sockets, cutlery, lids, drawers…
- **Custom tool bins from a photo.** Print the tracing mat, lay your tools on it, take a picture, and send it.
  Claude identifies each tool, traces it to the millimetre, checks and corrects the trace itself,
  decides how each tool should sit, places finger scoops where your hand actually grabs, and builds the bin.
  You also get each tool's outline as SVG/DXF to reuse anywhere, and a printable 1:1 paper fit check.

## Describe any bin in plain English

No parameter files or customizer sliders: say what you want to store and how you want to grab it, and Claude
works out the grid size, dividers, cut-outs and height, renders it, checks it, and hands you the STL.
It can reach everything in the [gridfinity_extended_openscad](https://github.com/ostat/gridfinity_extended_openscad)
library: dividers at any spacing, label shelves, finger slides and notches, lids, patterned walls, item holders
and more.

A prompt like this:

> Make me a Gridfinity bin, 5 by 4 grid units, divided into five 1-unit-wide slots running the long way, for
> storing knives and utility knives standing up. Give it a little more than 42 mm of room inside plus a
> stacking lip so something can stack on top. Cut a finger notch across the middle that goes through all the
> dividers and out both end walls so I can grab a knife from the side. Send me a picture or two.

…gives you this:

![Knife bin: 5 x 4 with five long slots and a finger notch through every divider](docs/images/example_knife_bin.png)

## Remembers your setup

The first time you use it, Claude asks a few quick questions: foot style (full or half grid), stacking lip,
magnets or screws, printer bed size, and later, for tool tracing, paper size, how snug a fit you like and any
drawer height limit. It saves the answers to **Claude's memory**, so in every later chat your bins already
match your baseplates, fit your printer and stay under your drawer height, without you explaining it all again.

Standing rules go there too: "never add magnets", "make all my tool bins the same height". Say
"change my Gridfinity defaults" any time to update them. Where memory isn't available, Claude keeps the same
settings in a `gridfinity_defaults.json` file in your working folder instead.

## Example: photo to printed bin

**1. The photo** — lineman pliers on the Letter tracing mat, taken with a phone:

![Pliers on the tracing mat](docs/images/example_photo.jpg)

**2. The trace** — perspective corrected, measured at 162 × 57 mm, recognised as symmetric and aligned on
its own centre line. The outline hugs the head, the pivot gap and the handle tips:

<img src="docs/images/example_trace.jpg" alt="Traced outline over the corrected photo" width="500">

**3. The bin** — 4.5 × 2 Gridfinity, 3 units tall, half-grid feet, no stacking lip, flat pocket floor,
finger scoops on both sides of the head:

![Rendered tool bin](docs/images/example_bin_render.png)

**4. The print** — straight off the bed, pliers dropped in:

![Printed tool bin with the pliers in it](docs/images/example_printed.jpg)

Not sure about the fit? Before printing, Claude can make a **paper fit check**: a 1:1 PDF of the pocket at
snug, normal and loose clearances. Print it, lay the tool on it, and pick the line that fits.
Pockets default to 1.5 mm of clearance all round: a little loose is fine, too tight ruins the bin.

**Tools with more than one position** (locking pliers open or shut, groove-joint pliers, adjustable
wrenches, clamps, scissors): Claude asks whether you want the pocket to take the tool either way, has you
photograph each extreme you use, and merges the traces into one pocket that fits them all, plus the
settings in between.

**Checking the trace.** Before building anything, Claude shows you every tool's outline drawn over your
photo, so you can catch a missed tip or jaw:

![Trace overview: outlines over the photo for two groove-joint pliers](docs/images/example_trace_overview.jpg)

Bright chrome and ground-steel jaws are about as light as the paper, so the tracer evens out the paper's
lighting and picks up the grain of machined metal. Before (top) and after (bottom):

![Silver jaws missed by the old tracer](docs/images/trace_chrome_before.jpg)
![Silver jaws traced cleanly](docs/images/trace_chrome_after.jpg)

## How it works
- Geometry: [gridfinity_extended_openscad](https://github.com/ostat/gridfinity_extended_openscad) by ostat,
  rendered with the OpenSCAD development snapshot (manifold backend). Both are downloaded by
  `scripts/setup_env.sh`; they are **not** bundled here.
- Tracing: the mat's ArUco markers give a perspective-corrected, millimetre-accurate view; the script
  separates tools from paper and exports outlines. Claude does the judging: recognising tools,
  symmetry, orientation, correcting the trace from close-up grid images, scoop placement and pocket depth.
- Mats: `assets/mats/` has Letter, A4, Legal, A3 and Tabloid. Each paper size uses its own marker ids, so
  the photo tells Claude which mat you printed. Print at 100%. Regenerate with `scripts/make_mat.py`.
- Wide mats: `letter_wide` and `a4_wide` are for long tools on ordinary printer paper. The tool box runs the
  page's full height between the corner markers (150 x 249 mm on Letter, 144 x 267 mm on A4, against
  198 x 185 mm on the standard Letter mat), so 150 mm calipers fit without Legal or A3 paper. They carry
  millimetre rulers down both sides and along the bottom for reading sizes and checking the print scale.

## Install

### Claude Code (plugin)
```
/plugin install gridfinity-workshop --marketplace aaldrich29/gridfinity-workshop
```
On Claude Code older than 2.1.275, or from a shell:
```
claude plugin marketplace add aaldrich29/gridfinity-workshop
claude plugin install gridfinity-workshop@gridfinity-workshop
```
Update later with `claude plugin update gridfinity-workshop@gridfinity-workshop`.

### claude.ai / Claude desktop (add the marketplace)
1. In Claude, open **Plugins → Add marketplace → Add from repository**.
2. Paste `https://github.com/aaldrich29/gridfinity-workshop` and click **Sync**.
3. Install **gridfinity-workshop** from that marketplace, and make sure code execution is turned on.

Updates arrive when you sync the marketplace again.

### claude.ai / Claude desktop (skill upload, alternative)
1. Download `gridfinity-workshop.zip` from the [latest release](https://github.com/aaldrich29/gridfinity-workshop/releases/latest).
2. In Claude, open **Customize → Skills → + → Upload a skill** and pick the zip.
3. Make sure code execution is turned on.

### Requirements
Python 3 and one-time internet access to openscad.org and github.com, so `scripts/setup_env.sh` can install
the OpenSCAD development snapshot and the library. Setup is automatic on Linux x86_64, which includes claude.ai's
code sandbox. On Windows or macOS, install the
[OpenSCAD development snapshot](https://openscad.org/downloads.html#snapshots) yourself and set `OPENSCAD`;
the release version 2021.01 is too old for the library.

## Use
- "Make me a 2×1 Gridfinity bin, 6 units tall, 3 compartments."
- "I need a baseplate that fills my 15 × 11 inch drawer; I print on an A1 mini."
- "Send me the tracing mat (A4)." … then send the photo: "These are my pliers and side cutters — make a bin."

## Repository layout
```
.claude-plugin/plugin.json        plugin manifest (Claude Code)
.claude-plugin/marketplace.json   makes this repo installable as a marketplace
skills/gridfinity-workshop/       the skill itself (this folder is what the release zip contains)
  SKILL.md                        instructions Claude follows
  scripts/setup_env.sh            installs OpenSCAD dev snapshot, the library, Python packages
  scripts/make_bin.py             bins, baseplates, any library generator (with saved defaults)
  scripts/make_mat.py             tracing mats (PDF)
  scripts/trace_tool.py           photo → outlines + check images
  scripts/range_outline.py        several positions of one tool → one outline
  scripts/fit_sheet.py            outlines → 1:1 paper fit-check PDF
  scripts/tool_bin.py             outlines → tool bin STL / .scad / render / fit-test slice
  scripts/render_stl.py           PNG preview of any STL
  references/openscad-params.md   the library's useful parameters
  assets/mats/*.pdf               ready-to-print mats
evals/                            test cases for `claude plugin eval`
docs/images/                      README example images
tools/package_skill.py            builds dist/gridfinity-workshop.zip for the release
```

## Development
- Validate: `claude plugin validate --strict .`
- Run the evals (uses model credits; they run Bash/Write): `claude plugin eval . --allow-tools Bash Write Edit`
- Release: bump `version` in `.claude-plugin/plugin.json`, run `python tools/package_skill.py`, tag, and
  attach `dist/gridfinity-workshop.zip` to the GitHub release.

## License
The skill's own files are MIT licensed (see LICENSE). gridfinity_extended_openscad is GPL-3.0 and
OpenSCAD is GPL-2.0; they are downloaded at setup, not redistributed. Gridfinity was created by Zack Freedman.
