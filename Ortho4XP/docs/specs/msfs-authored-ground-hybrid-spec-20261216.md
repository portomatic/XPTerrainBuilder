# MSFS authored ground, round B: the hybrid (take-out by core, three core classes, per-crossing bridges) (2026-12-16)

Scout `lmsfsB-spec` (Fable, read-only; TWO-ROUND-CAP-REVIEW of lane `lmsfsA`,
`claude/lmsfsA` 562f53f93). Docs only. Base for every file:line below:
562f53f93. This spec REPLACES §1 (the all-off switch), §4.1 and §5 of
`msfs-authored-ground-design-20261216.md`; its §0, §2, §3, §7 and addendum §10
stand.

- **Law read.** RULINGS 2026-10-20aq (terrain-feature path), 12-07d (bar
  template), 12-12a (one groundside solve), 12-11a (reuse = one callable
  utility), 11-19s (airside solved as if no bridge), 12-16e (a cut's rows are
  counted apart from airside), 08-30l (consumer census).
- **Inputs read.** `HANDOFF-msfs2xp.md` (v10..v12), `proto_v11.py`,
  `proto_v12_rep.py`, `lmsfsA/seat12.py`, `seat12_L12.json`, `seat12_C12.json`,
  frames `lmsfsA/rep/{L12,C12}` (patch, census, rows, log), pack
  `KPHX fork v12` (geojson, DSFs, OBJs).

## 0. The owner's words (in force)

- **19:07Z.** "when one is present, it takes priority and we completely skip
  even looking at the packs objects ... the challenge is how that integrates
  with our airside and groundside grading."
- **21:57Z (LGAV).** "Does the pack not provide its own taxiway bridges? If so,
  we shouldn't be building any."
- **22:16Z (supersedes the all-off switch).** "Based on your findings, it seems
  like we can only use what is available, then the remaining objects would
  fall through to our object grouping and seating. So a geojson becomes an
  additional optional step that runs right before we process all the objects
  and somehow takes the ones it defines out of the list?"

## 1. What failed in lmsfsA (confirmed, and corrected)

Measured in this round, read-only, on the L12 and C12 replay patches
(`lmsfsB_attr.py`, `lmsfsB_join.py`, `lmsfsB_rows.py`, `lmsfsB_inv.py` in the
master scratchpad; about 3 min CPU in all; no capture, replay or build).

**Confirmed.**
- `seat12_L12.json`: 567 in-core misses = 174 the pack's own (the authored
  model misses too) + 393 ours; ours = 290 float + 103 buried (the lane said
  289 / 102; a tie rule).
- L12 log line 246: PIN YIELD released 1,428 pins, 1,343 of them
  `authored_ground kept`, excess up to 3.73 m. Log line 74: 3,802 core
  vertices, 3,616 kept before the yield.
- R2 never fired: L12's log has no "authored ground under pack structures"
  line (`pipeline/build.py:876-884` prints it only when a vertex is released).
- The capture pickles are gone (`frames/lmsfsA/cap/` holds logs and overlay
  JSON only). Every arm of round B needs a new capture first.

**Corrected: the misses are on TAXIWAY faces, not on aprons or strips.** The
role of the L12 patch face under each missed object (population: ground-contact
`OBJECT_MSL`, anchor in a square-cap core, n 1,893; the bar's own population
rule gives 1,775, see §6.3):

| role under the anchor | n | model | L12 | C12 | ours-misses |
|---|---:|---:|---:|---:|---:|
| stub | 183 | 90.2 | 6.6 | 3.3 | 155 |
| primary_parallel | 179 | 66.5 | 7.3 | 2.8 | 110 |
| groundside_pavement | 317 | 96.2 | 82.6 | 47.9 | 43 |
| cross_connector | 86 | 82.6 | 34.9 | 43.0 | 41 |
| apron | 331 | 90.0 | 78.2 | 58.0 | 40 |
| junction | 148 | 89.9 | 75.0 | 54.1 | 23 |
| graded_strip | 56 | 94.6 | 62.5 | 62.5 | 18 |
| service_road | 95 | 90.5 | 76.8 | 71.6 | 13 |
| off the patch | 498 | 88.6 | 87.6 | 80.1 | 6 |
| all | 1,893 | 88.3 | 65.0 | 51.5 | 449 |

- 329 of the 449 (73 %) stand on taxiway-family faces. An "apron and
  groundside only" rule cannot reach the bar (§4, option B).
- **South ramps** (33.4215-33.4275, -112.0185 to -112.0135): 191 rows, 162
  ours-misses, on `stub` (139) and `primary_parallel` (23) faces of plates 26
  and 56. The pack codes these ramps as taxiway pavement.
- **Taxiway bridges:** 76 ours-misses, all on ribbon 61 (a 210 x 221 m square
  at 337.58 m, layer 2001); faces `primary_parallel` 57, `junction` 10,
  `graded_strip` 5. The lane's "graded_strip faces take no row" names 5 of 76.
- **T4:** 110 ours-misses: ribbon 61 (85), ribbon 58 (20), ribbon 98 (4).

**The pack's taxiway bridges carry aircraft.** 20 of the 27
`TaxiwayBridge*` OBJ parts of v12 carry `ATTR_hard concrete`; none in the pack
carries `ATTR_hard_deck`, which is why our hard-deck reader never saw them
(C12 log: "aeroway bridge -206 ... the generated deck carries the taxiway
across", `hard deck` lines 130-141).

**How each authored core behaved in L12.** For every feature, the share of
its own taxi/apron-role sample points the L12 patch held within 0.3 m of the
authored height ("held"), and the **edge step**: authored height minus the
real ground (1 m lidar) 10 m outside its falloff, median along the part of
its edge that carries taxi/apron pavement.

| feature | kind | ha | falloff | airside pts | held | edge step | step / falloff | ours-misses |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 51 | plate | 0.43 | 20 | 429 | 100 % | +0.02 | 0.1 % | 0 |
| 53 | plate | 1.25 | 30 | 157 | 100 % | -0.20 | 0.7 % | 3 |
| 57 | plate | 21.49 | 0 | 167 | 91 % | +0.44 | (0 falloff) | 2 |
| 47 | plate | 5.29 | 30 | 611 | 82 % | +0.28 | 0.9 % | 24 |
| 52 | plate | 3.31 | 30 | 487 | 74 % | +1.21 | 4.0 % | 5 |
| 54 | plate | 0.41 | 30 | 322 | 61 % | +0.60 | 2.0 % | 11 |
| 58 | ribbon | 0.50 | 500 | 528 | 0 % | +1.82 | 0.4 % | 22 |
| 48 | plate | 3.72 | 30 | 592 | 0 % | +2.01 | 6.7 % | 2 |
| 56 | plate | 13.31 | 50 | 269 | 21 % | +4.04 | 8.1 % | 54 |
| 26 | plate | 3.97 | 30 | 618 | 5 % | +4.49 | 15.0 % | 108 |
| 62 | ribbon | 2.51 | 1 | 504 | 15 % | +1.81 | 181 % | 5 |
| 61 | ribbon | 4.67 | 1 | 450 | 5 % | -4.90 | wall | 85 |
| 60 | ribbon | 0.77 | 1 | 340 | 4 % | -5.98 | wall | 0 |
| 86 | ribbon | 0.86 | 2 | 288 | 0 % | -5.61 | wall | 24 |
| 101 | ribbon | 2.84 | 2 | 275 | 20 % | -6.10 | wall | 22 |
| 84 | ribbon | 0.30 | 2 | 192 | 0 % | -6.18 | wall | 2 |
| 59 | ribbon | 0.25 | 1 | 190 | 0 % | -2.74 | wall | 1 |
| 95 | ribbon | 8.02 | 100 | 161 | 97 % | -5.91 | 5.9 % (cut) | 1 |
| 6 (west plate, groundside) | plate | 50.86 | 0 | 85 | 80 % | +0.12 | n/a | 64 |

Three kinds of core appear, and the table sorts by them:
1. **Level cores that can join our airside** (51, 53, 57, 47, 52, 54, 58):
   the step fits `0.5 m + 5 % x falloff`. L12 held them, except ribbon 58
   (yield cascade from its neighbours; its own join needs 0.4 %).
2. **Cuts** (61, 60, 86, 101, 84, 59; also 83, 35, 74, 102, and the wide
   ribbon 95): the authored ground is 2.7-6.2 m BELOW the ground beside it,
   behind a 1-2 m falloff for all but 95 (100 m). This is the road corridor
   under the taxiway bridges and under T4. L12 held 0-20 %, and 97 % of 95.
3. **Level cores that cannot join** (26, 56, 48, 62): the author raised
   taxiway-coded ramps 1.8-4.5 m above the real ground next to them with a
   falloff too short for the pavement ceiling. The author's MSFS airport is
   flattened near 343.2 m (the east-end level); the real field falls about 9 m
   to the west, and our runways are CIFP. L12 held 0-21 %.

## 2. The partition (owner 22:16Z): take-out by core, at load

### 2.1 Unit and rule (RECOMMENDED)

**A dump row is authored-defined when its anchor lies in a KEPT core
(§3).** The unit is therefore the ORIGIN SET (rows sharing lat, lon, heading):
all its rows share the anchor.

- This is the producer's own rule: msfs2xp writes a placement MSL exactly when
  its anchor is in a core, and `need` holds those placements' rectangles.
- It needs no object read, so it runs "right before we process all the
  objects", and both ends can evaluate it: the load from `airport.dsf_objects`,
  the object stage from the dump row's own lat/lon.
- Plain `OBJECT` and `OBJECT_AGL` rows anchored in a kept core are taken out
  too: X-Plane stands them on the authored ground at the anchor.
- Measured (v12, 3,304 MSL rows with a base ring, 1,997 origin sets): no
  origin set has rows on both sides. Ground-contact rows taken: 1,893, model
  seat 88.3 %.

**Why not the outline group** (the master's 22:20Z "majority of a building
group"). `outline_groups` labels exist only after the partition, which runs
after the terrain-feature skip (`pack_partition.py:724`). A group rule would
read and partition every object first (lspan9: 292 s, 10,386 bodies), then
have to carry group membership to the writer. Measured alternative, the
origin set's pooled base-ring share in core >= 0.5: 1,846 rows taken, model
89.2 %; it differs from the anchor rule on 81 rows (64 + 17) and needs every
OBJ read. Not worth it.

### 2.2 The path (reuse: the terrain-feature path, RULINGS 10-20aq)

One predicate, `airport/authored_ground.core_rows(ground, lon, lat) -> mask`
(anchor in a kept core; `Surface.at(..., which=True)` already returns the
holding feature's `order`, `geom/authored_ground.py:179`).

| step | site | change |
|---|---|---|
| load | `airport/load.py:532-553, 668` | lmsfsA's G1 (`objects_off`) is REMOVED: the DSF is read as at any airport |
| ids | `airport/basin_witness.py:80-90` | the ids of `airport.dsf_objects` rows the predicate takes, passed to `obj8.read_placed_objects` |
| read | `airport/obj8.py:1477-1478` | `terrain_feature.feature_ids(placements, geometry, authored=ids)`: the ids join `features` before any geometry is asked for, so the existing branch at :1540 emits them `terrain_feature=True` with no witness, deck or feet |
| partition | `airport/pack_partition.py:724` | the existing skip; its note says "authored core" for these |
| write | `airport/terrain_feature.py:90-106` (`feature_rows`), read at `placement_write.py:397,499` | the same predicate over the dump rows, so the row is "settled": never converted (`conversions_for_dump`), never re-seated |
| plan | `pipeline/emit_stage.py` rebake plan | the plan names the KEPT feature orders (`authored_kept`), so the object stage evaluates the predicate on the build's own verdict (§3.4) |

Everything not taken falls through to the pipeline unchanged: partition,
groups, pads, seating, object stage.

### 2.3 The straddle rule

- **Rule S (RECOMMENDED).** A fall-through origin set whose base ring has a
  vertex inside a kept core is kept as authored too: it is a wall or
  foundation at a core edge, built to the authored ground. It is read (it is
  in the list), so the test costs nothing new at the read; the writer
  evaluates it from the OBJ file, as `feature_rows` already does for the
  terrain-feature rule (`terrain_feature.py:100-106`). Measured: 62 rows; model 51.6 %,
  L12 27.4 %, C12 14.5 %.
- **The rest of the fall-through** (264 ground-contact MSL rows wholly off
  every core): they stand on MSFS base terrain the pack does not carry (model
  39.0 %, on the lidar within 0.3 m: 3.4 %). Our grouping and seating own
  them. Judged by 12-07d, never by the authored seat.
- **A structure with parts on both sides** (the T4 corridor, the fire station)
  is then split at the core edge. The first replay lists every fall-through
  group standing within the group gap (0.1 m; 1.0 m walls, 12-02a) of a kept
  row's ring, with the step between them. That list is evidence for a later
  rule; no rule is written from one airport (12-07d (19)).

### 2.4 Bridges: one decision per crossing

Owner 21:57Z. **A crossing whose span footprint lies in a kept core is the
pack's:** no generated deck, no road bridge, no bridge ground, no bore or
underpass there. A crossing outside every kept core runs our code as at any
airport, against the fall-through objects.

- One predicate, `authored_ground.in_kept_core(ground, geom_ll, share=0.5)`:
  at least half of the footprint's area in kept cores.
- Call sites (each replaces a global `off` of lmsfsA):
  - `planar/deck_generated.generated_decks` (:467), reached from
    `deck_takeover.decide_crossings` (:1052-1082): a candidate deck whose span
    is in a kept core is dropped with a note;
  - `planar/road_bridge_gen._bridges` (:122), behind `attach_road_bridges`
    (:284-296);
  - `airport/bridge_ground.bridge_runs` (:182-196): a run's stations in a kept
    core are not read as deck-in-DEM (the DEM there is the author's cut);
  - `planar/build.py:343, 422, 465, 505, 583, 783`: the switch and its five
    lmsfsA `off` branches go back to the base code. `build_structures`
    gains the same per-structure test for OSM-derived tunnels and underpasses
    (C12 log lines 132-133: "covered road -2933 ... a tunnel").
- **KPHX expectation.** Aeroway bridges -206 and -111 (C12 lines 130-131) lie
  in ribbons 61 and 60: no generated deck. `TaxiwayBridgeA`'s anchor
  (33.43578, -112.00499) is in ribbon 61: kept. `TaxiwayBridgeC`'s anchor
  (33.43565, -111.99261) is off every core: it falls through, and our deck
  code decides its crossing as it does today. Report both.
- **Not verified:** that every pack bridge in a kept core is hard. The rule
  trusts the owner's premise. The lane prints, per skipped crossing, whether
  any kept row anchored within 250 m carries `ATTR_hard` (a file grep, no
  geometry), so a crossing left with no usable deck is visible in the log.

### 2.5 Pads

`classify/evidence.py:386-398`: lmsfsA's global `pads_off` becomes a per-pad
test in `_pads`' result: a pad (OSM, `dsf:fac`, `dsf:agp`) whose footprint is
in a kept core (same predicate) is not minted. Pads of fall-through groups
are unchanged. `O4_Airport_Elevation_Insets.py:3549-3570` (G4) reverts to the
base code: the pack's DSF feeds the inset mask again.

## 3. THE CORE QUESTION: which wins inside a core, the authored ground or our law?

### 3.1 The three core classes (one test, made once, in DEM prep)

For each feature, on the part of its edge that carries apt.dat taxiway or
apron pavement, `step` = authored height minus the real ground just outside
its falloff. DEM prep holds the real ground (the raster before
`apply_to_dem`); the precedent for "decided once in DEM prep on the raw
raster, read by the build" is the flat-site decision
(`airport/flat_site_prep.py:1-16`, apt.dat pavements at :107-123).

| class | test (existing law numbers only) | what the core is |
|---|---|---|
| **1 JOIN** | no airside pavement on the core, or `abs(step) <= 0.5 m + pavement ceiling x falloff` | the author's level, and our airside can meet it legally |
| **2 CUT** | `step <= -[road_gen] pack_top_min_m` (2.5 m) | ground under or beside a pack structure: a road corridor under bridges and terminals |
| **3 NO-JOIN** | everything else | the author's level disagrees with our CIFP airside by more than the law can ramp |

- The numbers: 0.5 m is the pavement move bar (12-05c, 12-07d);
  the ceiling is `rulesets.common.pavement_max_grade` (0.05,
  `law/rulesets.toml:51`); 2.5 m is `[road_gen] pack_top_min_m`
  (`law/structures.toml:1900`), which the first spec's R2 already used.
  No new threshold.
- **Runways.** No class puts an authored row on a runway-family face or on a
  runway's own strip and clearance zones. Taxiway strips (zone faces whose
  parent is a taxiway, e.g. `adjacent_ground:taxi:...`) are ground and follow
  their core's class. The lane reads the zone's parent; `RUNWAY_ROLES`
  (`constraints/authored_ground.py:57-58`) is too wide, because `graded_strip`
  is also the taxiway strip's role.
- At KPHX the test reproduces the solver's own L12 verdict on 10 of the 11
  level features with at least 150 airside sample points (§1 table); the
  exception is ribbon 58, joinable at 0.4 % and lost to a neighbour's yield.
- Marginal at KPHX: plate 48 (2.01 m against a capacity of 2.00 m). The build
  log prints step, capacity and class for every feature.

### 3.2 The options

All seat numbers are the skirt-aware seat at 0.3 m on the §1 population
(1,893); "ceiling" is the authored model on the same rows. Estimates are
marked "est."; nothing below was built.

| option | what wins in a core | in-core seat | bridges / T4 | airside law |
|---|---|---|---|---|
| lmsfsA as built | authored where legal, pins yield | 65.0 (measured; bar population 68.1) | 10.8 / 33.2 (bar population 16.9 / 44.4) | 4,186 airside rows, 1,268 of them in a core or falloff, none reported apart |
| **A** authored HARD on every non-runway face of every core | objects | about 88 (est., the ceiling 88.3) | about 67 / 76 (est., the ceilings) | every class-3 seam becomes a ramp or cliff ON airside pavement: 26 at 15 %, 56 at 8 %, 48 at 6.7 %, 62 a 1.8 m step over 1 m. Est. 2,200-3,300 rows stamped `authored:` |
| **B** hard for groundside and apron, taxiways as lmsfsA | objects off taxiways only | about 70-71 (est.: +96-114 rows of 449) | little change: their misses are on taxi faces | as lmsfsA plus the apron seams |
| **D (RECOMMENDED)** by class: 1 and 2 HARD, 3 OURS and its objects fall through | objects in classes 1-2; our law in class 3 | about 88 on the kept-core population (n 1,685; ceiling 87.8; L12 71.8) | about 67 / 76 (est., the ceilings; all their cores are class 1 or 2) | class-3 seams do not exist. Est. 1,800-2,500 rows stamped `authored:`, almost all cut walls and flat-plate drainage rows |

- **Class 1 under A and D.** Every non-runway vertex in the core is a hard pin
  at the authored height (not in `yielding_pin_rulings`). Our free airside
  outside ramps to it within the law; the test in §3.1 is what makes that
  feasible. No row is written in the falloff band (as lmsfsA).
- **Class 2 under A and D.** The same hard pins, taxiway faces included: this
  is the first spec's R2 (OWNER CALL 2, owner yes 20:15Z), decided by geometry
  instead of by a stage-1 level that sagged into the cut. apt.dat pavement over
  a cut drapes on the cut floor under the pack's bridge. Its rows are stamped
  `authored: under pack structure` and reported apart (12-16e precedent;
  OWNER CALL 3, owner yes 20:15Z).
- **Class 3 under D.** The feature is WITHDRAWN: DEM prep does not bake it, the
  build drops it from `Ground.features`, its objects are not taken out (§2),
  so our grouping, pads and seating own them, on the real ground under our
  law. At KPHX: features 26, 56, 48, 62; 23.5 ha; 208 ground-contact MSL rows
  (model 91.8 %, L12 10.6 %, C12 8.2 %).
- **Why D over A.** "Airside is king": under A an aircraft meets a 15 % ramp
  between taxiway and the south ramps, and a 1.8 m step on apron 62. A report
  line does not make that plausible. D is the 22:16Z sentence applied to the
  ground itself: use what is available, the rest falls through. It is also
  the 19:23Z shortcut rule ("authors ... simply flatten large areas losing the
  real terrain") applied where the shortcut meets our airside.
- **Why D over the lane's per-vertex yield.** A yield decides after the
  objects are already out of the list, so they float (L12: 162 of 191 on the
  south ramps). The class is decided before the objects are processed, per
  whole feature, so no plate is half kept.
- **What D costs.** The in-core bar's population changes: rows on class-3
  cores leave it (bar-population change, an OWNER CALL). Their quality is
  whatever our seating gives (C12 control seats 8.2 % of them AS AUTHORED,
  which is the wrong measure once they are ours; 12-07d judges them).

### 3.3 Honesty of the airside count (Rule H, every option)

- `tools/check_grade.py` gains `stamp_authored(rows)` beside
  `stamp_deck_ground_tears` (:8126, called at :13720): a law row is stamped
  `authored:` when every vertex it names is an authored hard pin, or it joins
  a hard pin to a vertex in the same feature's falloff band.
- Stamped rows leave `airside` / `airside_for_acceptance` and are printed in
  their own table: feature order, class, site, family, count, worst excess.
  That table is the "pack grade notes". A stamped row is never dropped.
- A row that names a runway-family vertex is never stamped.
- Registered in `LAW_FAMILIES` (`tests/test_harness.py`).

### 3.4 One verdict, three readers (consumer census, 08-30l)

| reader | reads the class from | does |
|---|---|---|
| DEM prep (`O4_Authored_Ground_DEM.overlay_authored_ground`) | computes it: `authored_ground.classify(ground, real_z, airside_pavement)` | bakes classes 1-2; stamps `{order: class, step, capacity}` in `authored_ground_provenance` |
| build (`airport/load.py`, sampler, constraints, take-out, crossings, pads) | the DEM's provenance stamp (carried like `flat_site_provenance`, `dem_production.py:289-311`) | `Ground.features` = classes 1-2; a missing stamp is a cold frame, never a silent recompute |
| object stage (`terrain_feature.feature_rows`) | the rebake plan's `authored_kept` | keeps the taken rows as written |

## 4. The three lmsfsA questions

- **Q1. A pack plate steeper than our law keeps its height?** RECOMMEND: on
  taxiway and apron pavement NO (class 3: withdrawn, objects fall through); on
  groundside YES (class 1 by definition: no airside pavement on it), reported
  in the pack grade notes. OWNER CALL 1.
- **Q2. Taxiway-bridge strips take authored rows?** RECOMMEND: YES inside a
  class-2 cut only, and there for every non-runway face (taxiway faces are 67
  of the 76 bridge misses, strips 5). Not as a blanket strip rule: that arm
  moved airside law-true 11,710 -> 19,239 on v11 (commit 7b7d7b08f). Covered
  by the 20:15Z yes to OWNER CALLs 2 and 3; restated as OWNER CALL 2.
- **Q3. Plate 0 (9.9 ha, empty need) kept whole?** Measured: z 334.08, no
  falloff, off the patch, about 0.6 km west of the west plate (feature 6); the base `.hgt` under it
  has median 333.19 m and 2.4 m of relief (p5-p95), so it stands +0.89 m with
  a vertical edge. No placement needs it. RECOMMEND: an empty-need plate takes
  the SAME union-cover test as the others (`need_cover_min`, the buffered
  union of every plate's need); under the bar it is handed back unless it
  agrees with the real ground within 0.5 m (median), which DEM prep can now
  test. At KPHX that hands back plate 0. The lane prints the cover of the
  other 21 empty-need plates (4.1 ha in all; 22 plates and 14.0 ha with plate 0)
  before anything is clipped.
  This amends the 20:17Z "empty need kept". OWNER CALL 3.

## 5. OWNER CALLs

1. **Class 3 (Q1).** A core whose taxiway/apron pavement cannot meet our
   airside within `0.5 m + 5 % x falloff` is withdrawn and its objects fall
   through to our seating (D, recommended), or it is kept hard and the seam is
   a pack grade note (A). KPHX: 4 features, 23.5 ha, 208 rows.
2. **Class 2 (Q2).** In a cut (authored ground at least 2.5 m below the ground
   beside it) every non-runway face takes the authored ground, taxiways
   included, and its rows are reported apart. Recommended yes.
3. **Empty-need plates (Q3).** Same cover test as the others, kept when within
   0.5 m of real ground. Recommended yes.
4. **Bar population.** The in-core bar counts rows on KEPT cores; rows on
   withdrawn cores and off-core rows are judged by 12-07d. Needed only if
   call 1 is D.
5. **The unit.** Origin set by anchor plus Rule S, not the outline group.
   Recommended; a master's call unless the owner wants the group rule.

## 6. Measurement plan (stop at replay, 11-17r)

### 6.1 Order (cheapest decisive first)

| # | arm | needs | decides |
|---|---|---|---|
| 0 | DEM prep dry run: print step, capacity, class per feature; cover per empty-need plate | no capture (one DEM compose, about 1 min) | that the class table matches §1; STOP if a class-1 feature of §1 comes out 3 or the reverse |
| 1 | twins (§6.4) | none | the mechanisms |
| 2 | ONE hybrid capture on KPHX fork v12, class 3 withdrawn (D) | capture; all-off took 109 s (`cap/KPHX12.log`), the full read 741 s (lspan9); expect between | everything below replays from it |
| 3 | replay D: classes 1-2 hard, take-out, crossings, pads, stamp | replay `--from classify --emit --rebake-plan --verify`, about 5 min with the census (L12: stage 1 57 s, solve 74 s) | the bar |
| 4 | replay D-yield: as 3 but authored pins left in `yielding_pin_rulings` | replay only | whether hard pins are needed at all once class 3 is gone; keep the simpler one that meets the bar |
| 5 | replay D-nocut: class 2 treated as class 1 off taxi faces | replay only | Q2's price: bridges and T4 with and without the cut rule |
| 6 | KATL replay, no authored file | replay | byte-identical patch (sha a2b05816bfcbbfb5 at 3b378c1b8; re-take the control if the base moved) |
| 7 | option A | a SECOND capture (class 3 kept changes the take-out, which is in the captured pack stage) | only if the owner picks A or asks for the comparison |

Never two captures at once; admit by `O4_Machine_Slots`. The control is the
existing `rep/C12` patch, census and rows (no control capture), re-taken only
if the lane's base differs from 3b378c1b8 in patch output.

### 6.2 The bar

1. **Kept-core seat** (skirt-aware, 0.3 m, ground-contact `OBJECT_MSL`,
   v12): in-core >= 89.8 %, taxiway bridges >= 70.1 %, T4 >= 81.1 % on the
   bar's population rule, restricted to kept cores if OWNER CALL 4 is yes.
   Each remaining miss named: the pack's own (model misses too), or ours by
   feature and role.
2. **Fall-through objects** (off-core, Rule S aside, and class-3 rows):
   12-07d template items 1, 3, 4 against C12; the straddle list of §2.3.
3. **Airside.** Runway rows: no new violation against C12. Unstamped airside
   rows: no new violation (excess > 0.05 m at a site where C12 has none);
   movers <= 0.5 m outside every core and falloff. Counts reported against
   C12 (6,559 / 3,551), never gated. Stamped rows: the pack grade notes table.
4. **Groundside** in its own table, reported.
5. **KATL** byte-identical.

### 6.3 The instrument

`lmsfsA/seat12.py` is on its second use: promote its population rule
(round-compose anchor and contact filter, the 1,775 rows) and the kept /
withdrawn / off-core split into `tools/harness/drawn_authored.py`
(`seat_layer` already has `core_only`), with its `tools/INDEX.md` row. The
drawn gate then prints the three populations per `--site`.

### 6.4 Twins (`tests/auto_patch_v2/test_authored_ground.py`)

- T-take: a row anchored in a kept core is `terrain_feature`, skipped by the
  partition and kept by the writer; a row off it is partitioned; the same
  airport without the file partitions both.
- T-straddle: an off-core row with one ring vertex in a kept core is kept.
- T-class: a 0.4 m step with no falloff is class 1; 4 m over 30 m is class 3;
  -5 m behind 1 m is class 2; a plate with no airside pavement is class 1.
- T-hard: a class-1 core's taxi vertex holds the authored height to 0.01 m
  and the pavement outside meets it within the ceiling; a runway vertex in
  the same core takes no row.
- T-cut: a taxiway face over a class-2 ribbon takes the cut floor; its rows
  are stamped; a runway strip face does not.
- T-withdrawn: a class-3 feature shapes no DEM post, gives no row, takes no
  object out.
- T-cross: a candidate deck, a road bridge and a bridge-ground run in a kept
  core are dropped with a note; the same crossing outside is built.
- T-pad: a pad in a kept core is not minted; one outside is.
- T-stamp: `stamp_authored` moves exactly the rows of Rule H.
- Removed: `test_the_switch_reads_the_contract`'s all-off half,
  `test_an_authored_pack_feeds_no_inset_footprint`,
  `test_a_legal_core_is_kept_and_an_illegal_one_stays_soft`.

### 6.5 `--site`s for the integration build's drawn gate

`TWYBR1=33.4344,-112.0060,40` `TWYBR2=33.4347,-112.0031,40`
`FIRE=33.4341,-112.0057,30` `WPLATE=33.4326,-112.0338,60`
`SRAMP=33.4247,-112.0158,80` `T4E=33.4349,-111.9959,60`
`R58=33.4371,-112.0088,50` `P48=33.4431,-112.0166,60`
`R62=33.4358,-112.0251,60`; KATL as in `frames/lmsfsA/run.sh`.

## 7. File plan (reuse first; no new module)

| file | change | lines (est.) |
|---|---|---:|
| `airport/authored_ground.py` | `classify`, `core_rows`, `in_kept_core`; `Ground.classes`; empty-need cover test; drop `STRUCTURES_OFF` | +110 / -8 |
| `geom/authored_ground.py` | edge sample points outside a feature's falloff | +30 |
| `O4_Authored_Ground_DEM.py`, `O4_Airport_Utils.py:1066,1218` | classify per tile airport (pavements as `flat_site_prep.site_inputs`), bake classes 1-2, stamp | +40 |
| `airport/dem_production.py` | carry `authored_ground_provenance` like `flat_site_provenance` (:292, :309, :1417) | +12 |
| `airport/load.py` | G1 out; `Ground` filtered by the stamp | +10 / -14 |
| `auto_patch/engine_v2.py:266-276` | G1 out | -7 |
| `O4_Airport_Elevation_Insets.py:3549-3570` | G4 out | -10 |
| `airport/terrain_feature.py` | `feature_ids(authored=)`, `feature_rows` with the predicate | +25 |
| `airport/basin_witness.py`, `airport/obj8.py:1477` | the ids, passed through; Rule S | +22 |
| `airport/pack_partition.py:724` | the note | +3 |
| `pipeline/emit_stage.py` (plan), `airport/placement_write.py` | `authored_kept` in the plan, read by the writer | +15 |
| `classify/evidence.py:386-398` | per-pad test | +10 / -6 |
| `planar/build.py`, `planar/deck_generated.py`, `planar/road_bridge_gen.py`, `airport/bridge_ground.py`, `build_structures` | per-crossing test; five `off` branches out | +40 / -24 |
| `constraints/authored_ground.py` | hard pins by class; cut rows; runway zones by parent; `released_under_structures` and the legality scan out | +50 / -75 |
| `constraints/__init__.py:284`, `pipeline/build.py:876-884` | the two hooks out | -11 |
| `law/emit.toml:1082,1098` | the ruling's register (hard, not yielding) | +2 / -2 |
| `tools/check_grade.py`, `tools/harness/census.py` | `stamp_authored`, the notes table | +50 |
| `tools/harness/drawn_authored.py`, `tools/INDEX.md` | §6.3 | +45 |
| `tests/auto_patch_v2/test_authored_ground.py`, `tests/test_drawn_authored.py` | §6.4 | +230 / -45 |

About +330 / -155 source, +95 tools, +230 / -45 tests. New public symbols:
`authored_ground.classify`, `core_rows`, `in_kept_core`;
`check_grade.stamp_authored`. No new law key.

**Keep from lmsfsA:** square caps and `Surface` (`geom/`), the reader, need
clip and `embanked`, `AuthoredDem` and `dem_shared`, the read at load,
`row_violation_m` in `model/constraints`, `[authored_ground]` law, the
skirt-aware seat and `core_only`, the drawn-gate lines, addendum §10.
**Drop:** G1, G2's global `off`, G3's global `pads_off`, G4, `keep_legal`'s
yield, `released_under_structures`, the three twins named in §6.4.

**Estimate.** One Opus lane at high effort: about 3-4 h wall, of which
captures and replays about 45 min (one capture, four KPHX replays, one KATL
replay, the seat runs). A second capture for option A adds about 20 min.

## 8. Not verified

- Nothing here was built, captured or replayed. Every "est." in §3.2 is an
  estimate from L12 and C12 rows; arms 3-5 measure them.
- The row counts for the stamped table are estimates from L12's rows in cores
  and falloffs (387 + 881) plus cut-wall perimeters.
- The class test was checked against the 1 m lidar, not against the raster
  DEM prep holds, and with the L12 patch's taxi/apron face roles standing in
  for the apt.dat pavement; arm 0 repeats it with both.
- Where the rebake plan's fields are declared (`pipeline/emit_stage.py`) and
  how `build_structures` enumerates OSM tunnels were not read; the plan row
  and the per-structure test in §2.4 name the intent, the lane finds the line.
- That DEM prep can reach the tile airport's apt.dat pavement at
  `overlay_authored_ground` was read from `flat_site_prep.py` and the two call
  sites in `O4_Airport_Utils.py`, not run.
- The role under each object is the L12 patch face under its ANCHOR.
- Hardness of the pack's bridges was read by `grep ATTR_hard` over the OBJ
  files, not in the sim.
- The lmsfsA L2 arm (strips on authored rows, 19,239) left no frame; its rows
  could not be attributed.
- HECA and KDFW exports were not measured: the class test has one airport
  behind it (12-07d (19): provisional).
- `Ortho4XP/STATUS.md`, the seating plan of record and `tools/INDEX.md` were
  not read.

## 9. Addendum (lane lmsfsB, 2026-12-16): Arm 0 and the master's decisions

Arm 0 (DEM-prep dry run, KPHX fork v12, raw tile raster, no capture) did not
reproduce §1/§3.1 under the spec's literal test: class 3 came out 52 features
(115.0 ha) against §1's 4 (23.5 ha). The lane stopped and reported; the
master decided Q1-Q4 as mechanism choices (measured, not owner intent).
Frames: `XPTerrainBuilderData/.harness/frames/lmsfsB/arm0`.

**Attribution.** The airside the test read was every apt.dat row-110
pavement polygon, which at KPHX includes roads, car parks and the garage
decks; with lidar instead of the raster the split hardly moved (lidar + all
apt.dat pavement: 33 / 21 / 51). The airside definition is the cause.

**Q1 (airside at DEM prep) = (b):** the apt.dat pavement polygons the taxi
network (row 1202 edges) crosses, runways excluded as before
(`airport/authored_ground.airside_ll`). Class 3: 52 -> 16 (Q1 alone, lidar
reading 7, 8, 26, 39, 40, 41, 42, 48, 55, 56, 57, 63, 65, 72, 106, 107).

**Q2 (capacity):** `[cockpit] visual_m` (0.5) + `common.pavement_max_grade`
(0.05) x falloff PLUS the ramp room our own pavement law gives on the
airside side of the seam: grade x the median distance from the edge points
to the nearest runway (the next fixed holder), capped by visual_m. No new
law key. With Q1 + Q2 the classes are:

| class | features | area | members (KPHX v12) |
|---|---:|---:|---|
| 1 JOIN | 74 | 92.60 ha | incl. 6 and 62 (no net-crossed airside at the edge), 47 (+0.36 / 2.50), 48 (+2.04 / 2.50, marginal), 51, 52 (+1.21 / 2.50), 53, 54, 58 (+1.86 / 26.0), 98, 104, 35 (-0.15) |
| 2 CUT | 18 | 20.53 ha | 30, 33, 59, 60, 61 (-5.06), 66, 74, 77, 78, 81, 82, 83, 84, 86, 94, 95, 101, 102 |
| 3 NO-JOIN | 13 | 50.97 ha | 0, 7, 8, 55 (empty need, handed back); 26 (+4.64 / 2.50), 39, 40, 41, 42, 56 (+4.65 / 3.50), 57 (+1.05 / 1.00, marginal), 106, 107 |

- **57** stays class 3 by 0.05 m (the master: keep it and report it; L12's
  solver held it at 91 %). It is marginal.
- **48** is class 1 under Q2's capacity (2.04 <= 2.50). The master's Q4
  ("2.04 > 2.0 means class 3") read the capacity before Q2's ramp room; the
  class test is applied as written (<= capacity), no tuning. Marginal.
- **6** is class 1 (Q3: follows Q1, no net-crossed airside at its edge).
- **62** is class 1 for the same reason (§3.2 had it class 3).
- Empty-need covers: 0 0 %, 1 61 %, 2 85 %, 7 0 %, 8 30 %, 12 53 %, 55 0 %,
  the rest 100 %; plates 0, 7, 8, 55 are handed back (off real ground by
  +2.79, +0.56, +6.05, +1.72 m).

**§1 table, corrected.** The scout's steps for falloff-0 features read the
author's height AT the core boundary, which a zero falloff makes the base
ground (the step came out near 0). The classifier now reads the author's
height 0.5 m INSIDE the core (`geom/authored_ground.edge_samples`,
`in_m`). True steps: ribbon 57 +1.03 m (not ~0), plate 6 +6.76 m (not ~0).

**Population of the bar (§6.2/6.3).** The class-3 cores above (50.97 ha,
not 23.5) leave the kept-core population; their rows fall through to our
seating (12-07d). The bar numbers 89.8 / 70.1 / 81.1 are the authored
model's (square caps) ceiling on the round-anchor population; the lane
reports the kept-core ceiling next to the drawn share.
