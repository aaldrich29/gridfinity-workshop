# gridfinity_extended_openscad — useful parameters

Library: https://github.com/ostat/gridfinity_extended_openscad (docs: https://docs.ostat.com/docs/openscad/gridfinity-extended).
Pass any of these with `make_bin.py ... --set name=value` (OpenSCAD syntax: `3`, `true`, `"text"`, `[2,0]`).
Sizes like `width=[2,0]` mean `[grid units, extra mm]`; `[0,85]` means 85 mm. Height `[3,0]` = 3 × 7 mm.

## Contents
1. Basic cup (bins) — gridfinity_basic_cup.scad
2. Baseplate — gridfinity_baseplate.scad
3. Other generators in the library
4. Units and standard dimensions

## 1. Basic cup — `gridfinity_basic_cup.scad`
| Parameter | Values | Notes |
|---|---|---|
| `width`, `depth` | `[units, mm]` | 0.5-unit steps work; footprint = units × 42 − 0.5 mm |
| `height` | `[units, mm]` | 7 mm per unit, measured to the top of the cup body; the stacking lip adds ~3.7 mm |
| `filled_in` | `"disabled"`, `"enabled"`, `"enabledfilllip"` | solid block (used for tool pockets) |
| `lip_style` | `"normal"`, `"reduced"`, `"reduced_double"`, `"minimum"`, `"none"` | `none` = not stackable, lowest profile |
| `sub_pitch` | `1` full, `2` half, `3` third, `4` quarter | feet subdivided — half-pitch feet let bins sit on 21 mm offsets |
| `enable_magnets`, `enable_screws` | bool | `magnet_size=[6.5,2.4]` (diameter, height) |
| `magnet_easy_release` | `"off"`, `"auto"`, `"inner"`, `"outer"` | |
| `efficient_floor` | `"off"`, `"on"`, `"rounded"`, `"smooth"` | saves filament on tall empty bins |
| `vertical_chambers`, `horizontal_chambers` | int | equal compartments (make_bin `--dividers 3x2`) |
| `vertical_irregular_subdivisions` + `vertical_separator_config` | bool, `"10.5|21|42"` | divider positions in mm from the left |
| `chamber_wall_thickness` | `[1.2,1.2]` | |
| `label_style` | `"disabled"`, `"normal"`, `"gflabel"`, `"pred"`, `"cullenect"` | label shelf (make_bin `--label`) |
| `label_position` | `"left"`, `"right"`, `"center"`, `"leftchamber"`… | |
| `fingerslide` | `"none"`, `"rounded"`, `"chamfered"` | scoop on the front wall for small parts (make_bin `--scoop`) |
| `wall_thickness` | mm, 0 = auto | |
| `wallpattern_enabled` / `wallpattern_style` | `"hexgrid"`, `"grid"`, `"voronoi"`, `"brick"`, … | decorative/vented walls |
| `floorpattern_enabled` / `floorpattern_style` | as above | |
| `sliding_lid_enabled` | bool | `sliding_lid_thickness` etc. |
| `text_1` / `text_size` | bottom text | |
| `pitch` | `[42,42,7]` | change only for non-standard grids |

## 2. Baseplate — `gridfinity_baseplate.scad`
| Parameter | Values | Notes |
|---|---|---|
| `Width`, `Depth` | `[units, mm]` | |
| `outer_Width`, `outer_Depth` | `[units, mm]` | fill a drawer exactly: grid + padding; `oversize_method="fill"` |
| `position_fill_grid_x/_y` | `"near"`, `"center"`, `"far"` | where the padding goes |
| `Base_Plate_Options` | `"default"`, `"cnclaser"` | |
| `Enable_Magnets`, `Magnet_Size` | bool, `[6.5,2.4]` | |
| `Corner_Screw_Enabled`, `Center_Screw_Enabled`, `Enable_Weight` | bool | |
| `Remove_Bottom_Taper` | bool | |
| `build_plate_enabled` | `"disabled"`, `"enabled"`, `"unique"` | split into bed-sized pieces; `build_plate_size=[x,y]` (make_bin `--split`) |
| `Connector_Only` / clip options | | joins split pieces |

For a drawer: measure inside width/depth in mm, then
`make_bin.py baseplate --set outer_Width=[0,W] --set outer_Depth=[0,D] --split`.

## 3. Other generators (use `make_bin.py script <file> --set ...`)
- `gridfinity_item_holder.scad` — grids of round/square holes: batteries (`itemholder_known_batteries="aa"`), coin cells, hex bits (`itemholder_known_tools="1/4hexshank"`), SD/USB cards (`itemholder_known_cards`), game cartridges, router bits, custom `itemholder_hole_diameter`.
- `gridfinity_lid.scad`, `gridfinity_sliding_lid.scad` — lids.
- `gridfinity_drawers.scad` — drawer units.
- `gridfinity_tray.scad` — trays with custom compartments.
- `gridfinity_silverware.scad` — cutlery.
- `gridfinity_socket_holder.scad` — sockets.
- `gridfinity_vertical_divider.scad`, `gridfinity_bin_removable_walls.scad`, `gridfinity_sieve.scad`, `gridfinity_glue_stick.scad`, `gridfinity_marble.scad`, `gridfinity_chess.scad`.
Open the .scad file and read its `/* [Section] */` customizer variables before using one — names differ per generator.

## 4. Standard dimensions
- Grid pitch 42 mm; bin footprint = n × 42 − 0.5 mm. Height unit 7 mm.
- Bin base (feet) ≈ 5 mm tall. Stacking lip ≈ 3.7 mm above the height (measured: 3U + lip = 24.7 mm).
- A drawer with clearance H mm fits floor(H / 7) units without a lip; subtract one unit when bins have a lip.
