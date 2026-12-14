# Taxi-line review (`--focus taxi_lines`)

Read after `rubric.md`. This profile judges the painted taxi lines of a layout (often a generated one,
reviewed straight from its WED file with `--wed`) for **plausibility**: would a pilot taxiing here see
markings that look like a real, well-kept airport and match the paint in the photo? The goal is a
plausible layout close to what is painted, not a centimetre replica. The rule the layout follows: **draw
what is PAINTED** (lines on their paint; unpainted spurs and lead-ons left out).

## The two views of each site

- **`plan_photo`**: the photo alone. Painted taxi markings are yellow (centrelines, curves, holds: 2 solid +
  2 dashed bars); in a faded or hazy photo they can look pale or almost white. Runway paint is bright white;
  road and parking paint white or yellow. Shadows, tyre marks, cracks and slab joints are not paint.
- **`plan_lines`**: the same square, photo slightly dimmed, with only the lines the layout draws, thin, in the
  overlay colours of `rubric.md` (yellow centreline, red runway hold, magenta ILS hold, orange edge / other
  hold, dashes for broken lines, dots for light strings). No pavement fill, so the paint under each line shows.

Compare them: find each drawn line's paint in `plan_photo`, and each painted line's drawing in `plan_lines`.

## Defect types (category `markings`)

- `line_off_paint`: a drawn line runs visibly beside its painted line (about 1 m or more), or crosses it at
  an angle.
- `painted_line_missing`: yellow taxi paint (centreline, curve, lead-on, hold) with no drawn line.
- `line_without_paint`: a drawn centreline, curve or lead-on where the photo shows pavement with no such paint
  (a spur, an extra curve).
- `wrong_curve`: a curve whose radius or start/end differs visibly from its paint, a curve painted both ways
  drawn one way only, or a curve that does not meet its lines tangentially.
- `kink_or_jag`: a kink, zig-zag, wobble or doubled segment in a line that is painted smooth.
- `bad_junction`: lines that should meet but stop short, overshoot, cross without meeting, or a stem drawn
  through a painted split.
- `hold_wrong`: a hold off its painted bar, at an angle to its paint, short of the pavement edges, or missing
  where one is painted.
- `off_pavement`: a line on grass, dirt or a building.
- `edge_wrong`: a taxiway edge line off its edge paint, or missing where the edge is painted.

Severity: **minor** visible on a close look; **major** obvious to a pilot; **critical** misleads a pilot
about where to taxi or stop. Report each defect once, boxed in `plan_lines`.

## Newer sources

When `review.md` dates a site and a source newer than the photo covers it (OSM edited after the photo, a
Gateway scenery accepted later, a chart change), a line that follows that source but not the photo is
`real_world/photo_outdated` (a note naming the source), not `line_without_paint`.

## Not defects

Lines outside the drawn area, paint too worn to see, photo shadows, the dimmed photo in `plan_lines`, a
hold-distance number that disagrees with a hold sitting on its painted bar (the design group is inferred
unless `--rdc` was given).
