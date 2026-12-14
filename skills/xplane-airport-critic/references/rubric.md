# Reviewer rubric — X-Plane airport critic

You grade an X-Plane airport build from rendered images and measured findings. Goal: a **plausible,
navigable, regulation-shaped** airport — not a centimetre replica. Report what a pilot taxiing, a
controller, or a driver on a service road would notice, and what departs from the FAA/ICAO numbers in
`regulations.md`. Grade the **US airport against FAA**, everything else against **ICAO Annex 14**.

## How the images are drawn

**`plan_photo`** — the orthophoto alone, north up, the site square. This is the **real-world witness**:
real pavement edges, real painted markings, real buildings and stands. Its own shadows and lean are not
defects; its georeferencing can be off by a few metres (judge relative offsets, not 1 m).

**`plan_overlay`** — the same square, photo dimmed, with what the scenery DEFINES drawn on top:

| Colour | Meaning |
|---|---|
| cyan outline + light fill | apt.dat pavement (row 110) |
| teal dashed outline | DSF `.pol` draped polygons (pavement drapes, decals) |
| white rectangle + dashed axis, white dots + labels | runway (row 100) and landing thresholds |
| yellow | taxiway centreline (line 1) / broken yellow dashed (2, 8, 9) |
| orange | taxiway edge (line 3); other hold (5) |
| thick red | runway hold line (line 4) |
| thick magenta | ILS hold line (line 6) |
| white | road lines (20-22) |
| dotted green / blue / amber / red | taxiway light strings: centreline / edge / hold / boundary |
| pale yellow thin | DSF `.lin` painted lines; dotted = DSF `.str` light strings |
| grey / orange / magenta / green outlines | object footprints: structure / vehicle-person-equipment / jetway / light-sign-navaid |
| dark-green outline | forest polygon (trees) |
| blue dashed circle + tick + name | parking position (1300): wingspan circle and heading |
| yellow-ringed dot: red / yellow / black core | sign (row 20): mandatory / direction / location |
| red dot in white ring | row-21 light object (PAPI / VASI / wig-wag) |
| numbered coloured circles | measured findings (red critical, orange major, yellow minor) |

**`plan_lines`** — the taxi-line view: the photo lightly dimmed and only the painted lines and light strings,
drawn thin in the colours above (no pavement fill, objects or findings), so the paint under each line shows.
A site of radius r is 2r wide in every plan view.

**3-D views** (`ne`, `sw`, `lo_ne`, `top`, ...) — the DRAWN base-mesh terrain draped with the photo, the
placed objects untextured (light grey structures, orange small objects, magenta jetways, green
lights/signs). Sun from the south-east, 45 deg, with cast shadows: a shadow detached from its object
means the object floats. The camera stands at the named compass point; `lo_` = 12 deg elevation, others
35 deg. **`bare_*`** hide every object: judge the terrain under roofs and decks there. Terrain ends at
a ragged edge and objects are kept near the site only — not defects.

## What to judge (categories and types for `answers.json`)

1. **terrain** — `terrain_step_across_route`, `cliff_or_pit`, `implausible_pavement_slope` (aprons,
   taxiways and runways must look flat; a visible ramp or bend is a defect), `spike_or_hole`.
2. **objects** — `floating_object`, `buried_object`, `intersecting_objects`, `object_on_pavement_or_route`
   (a building, fence or tree on a taxiway/runway or inside a stand's wingspan),
   `unsupported_vehicle_or_person` (people on roofs, vehicles in mid-air), `jetway_or_stand_misaligned`
   (jetway not reaching the stand's aircraft door, stand heading away from the terminal), `road_into_wall`,
   `blocked_tunnel_or_portal`.
3. **pavement** — `pavement_misaligned_with_photo` (cyan/teal outlines off the photographed edges),
   `missing_pavement` (photo shows pavement the scenery lacks), `extra_pavement`, `runway_misaligned`.
4. **markings** — compare yellow/red/magenta lines with the photo's paint AND with the rules:
   `marking_missing`, `marking_misplaced`, `wrong_marking_type` (e.g. a runway hold drawn as a centreline,
   Pattern A solid side facing the runway), `centreline_discontinuous`, `hold_line_misplaced` (closer to
   the runway than Table 3-2 / App G allow), `sign_misplaced_or_missing` (hold sign not abeam its hold
   line, signs on pavement), `lights_missing_or_misplaced` (edge lights absent on an instrument runway,
   PAPI on the wrong side).
5. **real_world** — `building_missing`, `building_misplaced`, `layout_differs_from_photo`, `other`:
   what the photo shows that the scenery gets wrong or lacks. `photo_outdated` is a NOTE, not a defect:
   the scenery follows a source newer than the photo (see the source dates in `review.md`); name it.

Taxi-line types (`--focus taxi_lines`, category `markings`): `line_off_paint`, `painted_line_missing`,
`line_without_paint`, `wrong_curve`, `kink_or_jag`, `bad_junction`, `hold_wrong`, `off_pavement`,
`edge_wrong` — defined in `taxi_lines.md`.

Severity: **minor** = visible on a close look; **major** = obvious to a pilot or driver, or a clear
regulation miss; **critical** = blocks a route, puts an obstacle on a runway/taxiway, or breaks the scene.

## Measured findings

`review.md` lists findings the scripts MEASURED (ids `M###`) with numbers and citations. For each, look at
the site images and set `verdicts[id]` to `confirmed`, `rejected` (a measurement artefact: say why in the
site summary) or `unsure`. Inferred design parameters (RDC from width, code number from length) can make a
regulation finding wrong — reject it when the photo shows the real layout agrees with the scenery.

## Answer shape (`answers.json`, start from `answers.template.json`)

```json
{"airport_summary": "two or three sentences",
 "sites": {"s1_rwy08L": {"plausible": false, "summary": "one sentence",
   "findings": [{"category": "markings", "type": "hold_line_misplaced", "view": "s1_plan_overlay",
                 "box": [410, 300, 520, 380], "severity": "major", "confidence": 0.8,
                 "note": "one sentence", "regulation": "AC 150/5300-13B App G"}]}},
 "verdicts": {"M001": "confirmed", "M002": "rejected"}}
```

`category` is one of the five names above (a citation goes in `regulation`); a finding may add `"why"`.
`box` = `[x0, y0, x1, y1]` in 0..1000 of the image width/height, top-left origin, in the view named by
`view`; ingest maps it back to lat/lon. Report each defect once, in the view where it is clearest. Do not
report rendering limits (untextured objects, no vegetation in 3-D, photo shadows, the clip edge).
