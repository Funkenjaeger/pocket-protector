# A two-part enclosure for a 10" touchscreen with a Raspberry Pi

The reference build for this skill: a back tray for a 236 × 144 mm LCD panel and a box over the
Pi 5 + HAT stack, with VESA 100 inserts, speaker grills, vents, ribs and heat-set inserts. All
positions are in the frame of a 3D scan of the panel (glass at Z = 0), measured before modeling.

Result: 39 timeline items in 11 groups, a 9-dimension skeleton, every sketch fully constrained,
and a flex test passing on six nudges (panel width, stack height, VESA 75, wall thickness, box
width, screw inset).

## Running it

Fusion must be open with its MCP server reachable at `127.0.0.1:27182` (see SKILL.md, "Reaching
Fusion"). Set `MESH` in `g1_reference.py` and `OUT` in `finalize.py` to paths on the machine
running Fusion, then run in order from this folder:

```
fx() { python3 ../../tools/fx.py build "$@"; }
fx g0_skeleton.py                            # new design, parameters, the layout sketch
fx g1_reference.py                           # measured envelope bodies + the scan mesh, one base feature
fx tray.py --pre common.py --group body      # then: deck, intake, finish
fx box.py --pre common.py --group shell      # then: vesa, window, vents, finish
fx flex.py                                   # nudge, rebuild, check, restore; never saves
fx finalize.py                               # mm units check, save, export 3MFs
```

Each run is one Fusion undo step: it passes its gate, or raises and leaves nothing behind. `fx drop_group.py --group "<group name>"` removes the last timeline group (to redo it);
`tidy_view.py` hides sketches and fits the view for screenshots.

## Files

| File | What it builds |
|---|---|
| `g0_skeleton.py` | parameters, and the one root sketch of shared inputs: the measured panel outline centered on its measured center, the box placement, the screw points as one inset |
| `g1_reference.py` | "Reference (not printed)": envelope boxes and cylinders of the measured parts and the scan mesh, for interference checks |
| `common.py` | lookups shared by the part scripts (skeleton rectangles and points, profile filters) |
| `tray.py` | Tray: body (outline sketch), deck (one sketch, five features), intake vents, edge finish |
| `box.py` | PiBox: shell with columns and inserts, VESA, plug window (one +X wall sketch), vents, edge finish |
| `flex.py` | the flex test and a timeline summary |
| `finalize.py` | unit cleanup, save, 3MF export |

