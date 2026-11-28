---
name: pocket-protector
description: Steers the agent toward published parametric-modeling practice when it builds solids in Fusion 360 through Fusion's MCP server: the skeleton-first rules, the modeling plan the user approves, the gates every build script passes, and the API gotchas. Load before writing a modeling plan, any Fusion build or edit script, or any change to a Fusion design.
---

# pocket-protector

The model carries the design intent; a script is only how it gets typed in. A
design is right when the user can change one driving value in Fusion's timeline
and everything that should follow it does, with no script rerun. Code
patterns for the usual sketches and for the group, flex and finish scripts are
in `references/recipes.md`. The rules come from one enclosure project checked
against published guidance (sources in `README.md`); API behavior marked
"observed" was seen in Fusion 2706.1.17 and is not documented by Autodesk.

## Reaching Fusion

Fusion's built-in MCP server listens on `http://127.0.0.1:27182/mcp` while Fusion
runs (Streamable HTTP; tools `fusion_mcp_execute`, which runs a Python script
defining `run(_context)` and returns what it prints, `fusion_mcp_read` for
screenshots, and `fusion_mcp_update` for undo/redo). `tools/fx.py` is a client:
`fx.py run SCRIPT.py`, `fx.py shot iso-top-right out.png`. On the machine running
Fusion, connect directly. From another machine, forward the port over ssh to
127.0.0.1 only, and close the forward when done: while it is open, anyone on the
forwarding machine can run Python as the Fusion user. Scripts run inside the
user's live Fusion, on their screen.

## Steps

1. **Plan.** For a new design or a large revision, write the modeling plan
   (template below) and get the user's approval before the first build script.
   A small edit (a value, one feature) goes straight to step 3. Done when the
   user has approved the plan, or the change is small.
2. **Skeleton.** Build the parameters and the skeleton sketches first, as their
   own timeline group. Done when every skeleton sketch is fully constrained and
   changing a driving parameter moves it as intended.
3. **One group per script.** Each `fusion_mcp_execute` builds or edits exactly
   one planned timeline group, names everything it makes, puts it in its
   timeline group, and passes `gate()`: `build_group()` does all three. Run it
   with `tools/fx.py build SCRIPT.py`, which prepends `lib/fusion_helpers.py`;
   `--pre FILE` adds shared lookups and `--group NAME` sets `GROUP`.
   Done when the gate passes and the script printed its report.
4. **Flex test** after new work and major revisions (not every save): nudge the
   driving parameters up, down and all together, recompute, check, restore
   (`flex_test()`). A nudge must change the parts; one that changes nothing
   drives nothing and fails. "Changed" is a Boolean difference against a copy
   of each part taken first, so a nudge that only moves a hole counts. Done
   when every nudge rebuilt healthy, one solid per part, and every part is
   Boolean-equal to its as-built copy again.
5. **Save and show.** Save with a version comment naming the group; a
   screenshot goes with any change to the outside shape.

## Rules

1. **The skeleton holds shared inputs only.** As few sketches as the planes
   need, on origin planes in the root component, holding what more than one
   part depends on and nothing derivable: measured outlines, placement
   decisions, standards, and geometry two parts must share (the screw points
   the box columns and the tray holes both use). An offset, clearance, wall or
   inset is derived: it is made where it is used, as an Offset or a feature
   value. Geometry only one part uses lives in that part's sketch.
2. **Sketches follow purpose.** Features of one part on one plane may share a
   sketch when they share geometry, or take one sketch each when that keeps
   the profiles simple. Split a sketch when new geometry would cut a profile
   an earlier feature uses (a pocket outline crossed by deck slots). Timeline
   groups organize features; they never set the sketch count.
3. **Fully constrained by relationships, then dimensions.** Every sketch ends
   with every curve and point fully constrained. Relationships carry the intent
   and replace dimensions wherever the intent is a relationship: center with a
   midpoint or symmetry constraint, end a rib on a wall line with a coincident,
   derive an inner outline with an Offset, repeat a size with Equal. Dimensions
   are left for the real inputs and are written as parameter expressions. A
   dimension Fusion refuses is over-constraint: remove the conflicting
   relationship, never skip the dimension.
4. **Features over sketch geometry.** Shell for walls (`shell()`), Rectangular
   or Circular Pattern for repeats (`pattern()`: one seed, count and pitch as
   parameters), Mirror for symmetric pairs (`mirror()`), Hole for fastener
   holes and inserts (`hole()`), Split Body or Combine to make separate printed
   parts.
5. **Stable references.** Sketch on origin planes first, then on offset
   planes driven by a parameter, then on planar faces found by role. An extrude
   reaches its start and end with start offsets and Extent To Object rather
   than a plane made only to host it. Faces later features need get a role
   when made (`tag(face, "deckTop")`) and are found by it (`face_by_role`).
   Faces beat edges, edges beat vertices. Locate a feature from the geometry
   it serves (a relief from its wall's line); dimension to the origin or a
   reference plane when that is the intent.
6. **Few parameters.** User parameters are for values the user is likely to tune:
   fit clearances, the measured size of the held thing, fastener sizes,
   print-tuning values, counts and pitches of patterns, and any value used in
   two places. Everything else is a
   dimension in a sketch or a feature, editable in the timeline. No geometry
   constant lives only in Python.
7. **Components, top-down.** Each printed part is a component; reference
   geometry (an envelope, the scan mesh) sits in its own component. Parts refer
   to the skeleton, never to another part's features.
8. **Finish late.** Cosmetic fillets and chamfers come after the cuts, larger
   radii first, grouped by size into few features. Rounds that walls must
   follow (a shelled box's outside corners) go before the Shell, and draft
   before fillets. Edges are chosen from faces found by role or direction.
9. **One design, edited in place.** Build one design and change it by changing
   values. Never a fresh document per rebuild. Deleting and rebuilding a
   feature, or appending a feature that patches an earlier one, needs a reason
   in the change report. `build_group()` replaces a group only when rerun
   straight after building it; a later change sets values or edits sketches in
   place (append them to `EDITED_SKETCHES` so the gate checks them).
10. **Parts must go in, not just sit.** A seated clash check passes a rib that
    cannot get past a post. Every part that moves relative to the reference
    gets its plan's Assembly line as a path check (`build_group(paths=...)`,
    `path_check()`); a screw that must be driven gets a driver envelope
    checked the same way.

## Modeling plan template

```
Design: <file name>, project <Fusion project>
Parts: <component> — prints <orientation>; located from <skeleton items>
Assembly: <part> enters along <dir> from <where>
Parameters: <name> = <value> — <why it is likely to be tuned>
Skeleton: <sketch> on <plane>: <what it holds, how it is constrained>
Timeline groups (budget):
  <group> — <features, in order> (<n> items)
Checks: <interference pairs>, <flex parameters and nudges>
```

## What `gate()` checks

- The active document's name matches the design (the user may have other designs open).
- Every sketch the script made (`new_sketch`) or registered in
  `EDITED_SKETCHES` is fully constrained (`Sketch.isFullyConstrained`), with
  no curve left behind its points (`stale_curves`).
- Every timeline item is healthy after `computeAll()` (skip `isGroup` items:
  a group reports no health of its own).
- No timeline item the script made keeps a default name ("Extrude12").
- Each printed component holds exactly one solid body.
- No interference between printed parts and the reference bodies
  (`areCoincidentFacesIncluded = False`), seated and, for each part in
  `paths`, at every step of its way in.
- The item count against the plan's budget is logged; going over is a
  question for the change report, not a failure.

The report each script prints: group name, items added against the plan, each
sketch and its constraint state, sketches by plane, parameters that differ
from the plan, gate results, and the flex test result when one ran.

## API gotchas

- `ValueInput.createByReal` (cm) or `createByString` (expression); there is no
  `createByValue`. The API works in cm.
- Points from `modelToSketchSpace` on an offset plane carry a nonzero sketch z:
  flatten to z = 0, or the profile lands on the base plane.
- A planar face's `geometry.normal` is not its outward normal: use
  `face.evaluator.getNormalAtPoint(face.pointOnFace)`.
- `addTwoPointRectangle` adds no horizontal or vertical constraints; `rect()`
  adds them.
- Observed: a circle created with a projected point as its own center follows the point
  on screen but never rebuilds its geometry or profiles, so its features stop
  following the skeleton. Give it its own center and a Coincident constraint
  (`circles_on` does); `gate()` flags the stale case (`stale_curves`).
- A sketch on a face projects the face's edges into itself: take the new
  profile with `profiles_smallest`, never `profiles_all`.
- Pick profiles in a busy XY sketch by the smallest bounding box holding a point
  (`profile_at`): ranking by area picks a wall ring over the pocket inside it.
- `Sketch.offset` is retired (September 2024): `offset()` uses
  `geometricConstraints.createOffsetInput` and `addOffset2`, whose
  OffsetConstraint carries its dimension. A positive value offsets to the right
  of the curves' direction, so `offset()` checks the side and flips if needed.
- Observed: a face sketch's `referencePlane` throws unless the timeline is
  rolled back (the docs say only that it is valid when `isParametric`); read
  its frame (`xDirection`, `yDirection`, `origin`) instead.
- Volume, area, center of mass and the bounding box can all miss a feature that
  only moves (a hole and its boss sliding across a flat floor, a symmetric
  pair moving apart). To ask whether a body changed, copy it first
  (`TemporaryBRepManager.get().copy(body)`) and take the Boolean difference
  both ways against the copy (`_body_diff`). Observed: volume readings jitter
  across recomputes (about 0.02 mm3 on a patterned part), so never compare
  volumes for equality either.
- Observed: `createInterferenceInput` refuses fewer than two bodies;
  `interference()` returns no hits then.
- A new design may default to inches, which turns every numeric dimension into
  "5.039 in": set `fusionUnitsManager.distanceDisplayUnits` to mm right after
  `documents.add`.
- Measured reference geometry (envelope boxes, a scan) goes in one base feature:
  `TemporaryBRepManager` bodies plus `meshBodies.add(stl, mm, baseFeature)`,
  one timeline item.
- Fusion adds alignment constraints between plain circles that share an X or Y
  position; locate repeats from projected points instead.
- Observed: a collapsed timeline group counts as one item in `timeline.count`; group each
  script's items from its starting count to the end before the next script.
- Each feature's timeline name differs from its feature name (Fusion appends
  " (1)" and the like): find features by `features.itemByName`, timeline items
  by scanning `timeline` names.
- `TimelineObject.canReorder(index)` and `reorder(index)` take an index.
  `timeline.timelineGroups.add(first, last)` takes indices too.
- Observed: each `fusion_mcp_execute` is one undo step and all-or-nothing. One Ctrl+Z in
  the user's window removes a whole script's edit while the saved cloud version
  keeps it: when "I don't see X" comes up, compare the open timeline with
  `dataFile.versions` before rebuilding anything.
- No `__file__`, and `ui.messageBox` blocks: print, and let exceptions
  propagate.
