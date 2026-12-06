---
name: freecad-parametric-part
description: Build or modify a parametric, 3D-printable part in FreeCAD with the freecad-toolkit MCP tools. Use when the user asks to design, model, change or export a functional part (bracket, box, tray, holder, case, adapter) or mentions FreeCAD.
---

# Building a parametric part

You drive FreeCAD through the `freecad-toolkit` tools. The result must be a normal
FreeCAD file the user can keep editing by hand: a spreadsheet of parameters and a clean
feature tree.

## Before modelling

1. Get the dimensions. Ask for anything that must fit something real; never guess a
   measurement. State assumptions you make (wall thickness, clearances).
2. Call `session_status`. If the user wants to watch and the mode is `headless`, call
   `gui_launch`.
3. For an existing file: `doc_open`, then `get_tree` and `param_get_all` before touching
   anything.

## Modelling

1. `param_define` every dimension. Derived dimensions are formulas:
   `value="=(Width - 4*Wall - Knife) / 2"`. Give each an `info` text.
2. One `pd_body` per printable part.
3. Per feature: `sketch_create` (origin plane plus `offset`), `sketch_add_*` with
   expressions, then a feature tool.
4. Fillets and chamfers last, with a `where` query. Try the query with `select_edges`
   first if unsure.

| You need | Use |
|---|---|
| block, plate, boss | `sketch_add_rectangle` / `sketch_add_rounded_rectangle` + `pd_pad` |
| hollow box, housing, cup | solid block, then `pd_thickness` with the open face |
| cut-out, window, recess | sketch + `pd_pocket` |
| screw hole, counterbore | circle per position + `pd_hole(thread="M4", head=...)` |
| nut trap | `sketch_add_polygon(sides=6, across_flats=true)` + `pd_pocket` |
| adjustable slot | `sketch_add_slot` + `pd_pocket` |
| knob, wheel, bushing | half profile on plane "XZ" + `pd_revolution` |
| funnel, adapter between two shapes | two sketches at different offsets + `pd_loft` |
| pipe, handle, cable channel | profile + path sketch + `pd_sweep` |
| printable thread, spring | small profile + `pd_helix` |
| row or grid of the same feature | `pd_linear_pattern` |
| bolt circle, spokes | `pd_polar_pattern` |
| symmetric part | model one half, `pd_mirror` |
| label | `pd_text` |
| tapered sides | `pd_draft` |
| feature on a slanted surface | `pd_datum_plane` with tilt, then `sketch_create(plane=...)` |

Change existing features with `pd_edit` and `sketch_set_constraint` instead of deleting
them. `pd_suppress` switches a feature off for a test.

Several parts: one body each, place them with `part_place`, verify the fit with
`measure_clearance` (0.2 to 0.3 mm gap per side for sliding fits).

## Rules that prevent breakage

- No literal dimension where a parameter exists. `expressions_list` shows what is bound.
- Numbers are unitless millimetres. Do not write `"2 mm"` in expressions.
- Attach sketches to origin planes, never to faces of other features.
- A sketch must report `dof: 0`. If it does not, add constraints until it does.
- Parameter names must not be units or constants (`W`, `R`, `A`, `m`, `e`): use `Width`.
- Material that only touches other material does not fuse reliably. Overlap by 0.5 mm.
- When a call returns `RolledBack`, the model is unchanged. Read `caused`, fix the input.
  Do not repeat the same call.

## Verify before you say it is done

1. `check` must return `ok: true` with one solid per body.
2. `param_sweep` the two or three parameters the user is most likely to change. All runs
   must be ok.
3. `measure_wall_thickness`: nothing under 0.8 mm (1.2 mm for parts that carry load).
4. `print_check` for printed parts: fits the bed, no unexpected overhangs. If there are
   overhangs: `print_overhangs` shows where, `print_orient` ranks other orientations.
   Too big for the bed: `print_split`.
5. In GUI mode, one `screenshot_views` to confirm it looks right; `view_section` plus a
   screenshot to look inside.
6. `doc_save`, then `export` (STEP for CAD, 3MF or STL for the slicer).

Report: file paths, the parameter table, the mass from `print_estimate`, and anything
you assumed. For fits that matter, offer `print_fit_test` first.

## Printing know-how

- Walls: multiples of the nozzle line width; 2 mm is a good default for boxes.
- Clearance for parts that slide together: 0.2 to 0.3 mm per side. For anything that must
  fit, propose a small test piece first.
- Bottom edges: chamfer, not fillet (a fillet on the bed needs support).
- Holes printed vertically come out slightly small; add 0.2 mm to the diameter.
- Keep the largest flat face on the bed.
