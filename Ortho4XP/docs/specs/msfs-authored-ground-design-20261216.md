# MSFS authored ground: prototype first, then one switch, one sampler and the law as referee (2026-12-16)

Lane `lmsfsdesign`. This round is design and prototype only: no product
source changed.

- **Base.** `claude/project-thread-bail0q` 3b378c1b8, which is 38ea201a8 plus
  three docs-only commits. Every file:line below was read at that sha.
- **Law.** `docs/RULINGS.md`: 2026-08-30l (consumer census), 2026-11-17r (no
  closing build), 2026-12-07d (bar template), 2026-12-16d (reuse first).

## The owner's words

- **19:07Z.** "when one is present, it takes priority and we completely skip
  even looking at the packs objects in XPTerrainBuilder because if we apply
  the MSFS height map correctly, in theory the objects should all be correct
  without any changes from us, the challenge is how that integrates with our
  airside and groundside grading."
- **19:09Z.** "If the pack provides bridges and the necessary elevation map,
  we should not need to do anything regarding bridges and our bridge code
  doesn't run along with the object reading and seating code, that all comes
  from the pack so it should be much simpler..."
- **19:20Z.** The same schema should also carry an X-Plane pack's own custom
  mesh or patch "just for around buildings" (§7).
- **19:23Z.** "often times authors take shortcuts, like at OMDB or HECA and
  simply flatten large areas losing the real terrain. We have to verify
  whether the MSFS heightmap will work at all, so we may want to try and run
  some prototypes before spending too much effort on it."

**Definition.** An **authored airport** is one whose pack ships
`msfs_terrain.geojson` (schema `xptb.authored_ground/1`, written by msfs2xp).
For an authored airport:

- **The pack's authored ground is the terrain.** It is made of flatten plates,
  ribbons and heightmaps.
- **These are OFF:**
  - **The pack's objects:** reading them, partitioning, groups, pads, cuts,
    seating, and object-stage writes.
  - **All of our bridge code.**
- **These stay ON:** our airside law and our groundside grading.

## 0. Prototype: does the MSFS ground hold the pack's objects at all?

### 0.1 The experiment (run in this round, read-only, about 50 s CPU)

**The smallest test.** Take the pack's own PRISTINE placements and check
whether they stand on the authored ground. If they do not stand on it here,
no amount of pipeline integration will make them stand on it.

The inputs are all existing files. No capture, replay or build was used.

- **Placements.** The pristine DSF dumps of "KPHX fork test" in the mod
  cache, from before any rebake (07:56): `+33-113.dsf.137d77a2.text`,
  `+33-112.dsf.34c61426.text`.
  - There are 18,702 placements: 13,573 `OBJECT` (ground-draped at the
    anchor), 3,665 `OBJECT_MSL` and 1,464 `OBJECT_AGL`.
  - For each non-draped OBJ, the **base ring** is the vertices within 0.3 m of
    its lowest `VT`, rotated by the heading. It is placed the way X-Plane does:
    MSL rows at their absolute height, the others on the ground model at the
    anchor plus their AGL offset.
  - A placement is **seated** when every base-ring vertex lies within 0.3 m of
    the ground model. This is the `drawn_authored` bar.
- **Ground models, read at the ring vertices:**
  - **L, real terrain.** The USGS 3DEP 1 m lidar inset XPTB already fetched
    (`Elevation_data/+30-120/N33W11{2,3}_airport_insets/KPHX_usgs3dep.tif`).
    Our datum note treats lidar as truth.
  - **A, authored.** The production `geom/authored_ground.compose(features,
    …, base=L)` over the pack's file: 49 flatten plates and 56 ribbons.
    Heightmaps are skipped, as in production.
  - **P, today's pipeline.** The surface we build now: lspan9's `KPHX_C0`
    replay patch of the same pack (`tools/patch_faces.PatchAtlas`), with L
    where the patch has no face.
- **The population that matters** is ground-contact `OBJECT_MSL` rows whose
  anchor lies in an authored core. msfs2xp writes MSL exactly where it
  trusts the authored ground.
  - Rows whose base sits more than 2 m above A are **elevated by design**:
    walkways, signs on structures, skytrain, things on roofs. There are 755
    of them. They are counted separately, because no ground can seat them.
  - AGL rows follow whatever mesh we build. All three models seat them
    equally, so they say nothing here.

### 0.2 What "works", "partly" and "dead end" mean (fixed before the run)

- **Works.** At least 90 % of ground-contact in-core MSL objects seat on A
  (≤ 0.3 m). A beats both L and P at the taxiway bridges and T4.
- **Partly.** A beats L and P by a wide margin everywhere but stays under
  90 %. The residual falls in named classes of object.
- **Dead end.** A seats no better than L or P, or the authored datum is off
  real terrain by more than 0.3 m on plates that hold objects.

### 0.3 Results

Share of ground-contact MSL objects seated (≤ 0.3 m), by ground model:

| population | n | A authored | L lidar | P today's pipeline |
|---|---:|---:|---:|---:|
| every in-core anchor | 1,775 | **80.9 %** | 6.4 % | 27.9 % |
| taxiway bridges (2 × 120 m at 33.4344,-112.0060 and 33.4347,-112.0031) | 85 | **41.2 %** | 4.7 % | 0.0 % |
| T4 box (33.4325-33.4375, -112.0090 to -111.9985) | 246 | **42.7 %** | 18.7 % | 2.0 % |

- **Datum.** In-core MSL objects sit on A with a median gap of −0.00 m. Plates
  that hold objects agree with the lidar to within ±0.3 m (the 13,199 m²
  plates at 33.4434,-112.0242: −0.24 to −0.33 m). The one large exception is
  the shortcut plate in §0.5.
- **The heightmaps** (3 × 38-51 m squares near 33.435,-111.993 to
  -112.003) do not work as exported. Against the 1 m lidar, the exported
  orientation (north-up, row 0 north) correlates NEGATIVELY: r = −0.60, −0.29
  and −0.29.
  - The best of the eight rotations and flips is a different one for each
    heightmap (r = +0.72 / +0.55 / +0.65).
  - Even then the grids are 1.0-3.6 m below the lidar, with an RMS of 1.2-2.3 m
    after the offset.
  - No placement depends on them: msfs2xp writes rows over a heightmap as AGL.
- **Outside every core**, 608 MSL rows (anchors not in a core) sit a median
  4.0 m off any ground model. These are MSFS's absolute-altitude
  placements on MSFS's own base terrain, which the export does not carry. At
  T4 they are 36 Sidewall and 13 T4Corridor rows.

**Verdict.**
- **Flatten plates and ribbons: PARTLY, and strongly so.** They seat 3× more
  in-core objects than today's pipeline and 13× more than real terrain. They
  are the only model that gets anything right at the taxiway bridges.
- **The residual, attributed.** At the bridges and T4 it is walls and
  foundations at a grade change: SidewallThin/Mini, ParkingConcrete,
  FireStation, T3_E. Their lowest ring straddles the cut edge, which this
  metric scores as unseated.
- **Heightmaps: DEAD END as exported**, until msfs2xp exports the
  terraform line (§3). They hold no objects, so this blocks nothing.
- **Go.** The ruling's premise holds for plates and ribbons. Build Phase A
  (§§1-6) on them and leave heightmaps out.

### 0.4 Next prototype steps (cheap, before or in the implementing lane)

- **P2, wall-aware metric.** Score a placement by the ground under its
  FOOTPRINT interior, not its lowest ring, for objects whose ring spans more
  than 1 m of A relief. This tells walls lining a cut apart from objects that
  are truly buried. If the bridges and T4 then reach at least 90 %, the
  verdict upgrades to "works".
- **P3, HECA and KDFW with the same script.** HECA has no USGS lidar, so L
  becomes the production raster. HECA is the owner's named shortcut case,
  with 85 m of real relief (RULINGS: HECA is not flat). Run the §0.5 rule
  there and report the area it hands back. OMDB too, if a converted pack
  exists.
- **P4, outside cores.** Ask msfs2xp to export, for each MSL placement outside
  a core, MSFS's ground at its anchor (the value it subtracted), or to write
  those rows AGL. Re-measure the 608 rows.
- **Reproduction.** The scripts are the lane scratch
  `proto_ag.py` / `proto_patch.py` / `proto_flat.py`: about 150 lines of
  numpy over `compose`, `PatchAtlas` and GDAL. They are NOT committed
  (first use). Promote them on second use into `tools/harness/drawn_authored.py`
  as a `--pristine` mode, which already owns the 0.3 m authored bar.

### 0.5 Improving where authors took shortcuts (owner 19:23Z)

**The KPHX case** (measured in this round). The largest plate is
508,647 m², z 343.2 m, layer 10, with no falloff. Its bbox is
-112.0371..-112.0312, 33.4275..33.4374 (west of the field).

- It stands **+7.45 m above the lidar** (p95 +8.5 m). The real ground under
  it has only 2.17 m of relief (p5-p95).
- 813 MSL objects stand on it (street lamps, walls, curbs, cars). They seat on
  A 560 times, on L 0 times, and on P 170 times.
- If the shortcut is removed blindly, those objects float 7 m.
- Two more plates are raised +4.25 m and +4.72 m (133,095 m² and 39,691 m²
  at 33.4247,-112.0158). Each holds about 400 objects.

**The rule.** A flatten core is **lazy** when both of these hold:
1. **Most of its area is not needed by objects.** The object-need area covers
   less than half the core. Object need is the union of the footprints of the
   placements the producer writes MSL on that core, buffered by a margin.
2. **It distorts real ground.** Real-terrain relief under the core (p5-p95)
   or |median(authored − real)| exceeds the 0.5 m ground visibility bar
   (12y).

**What a lazy core becomes.**
- **Inside the need area**, the core keeps the authored z, plus its falloff.
- **Elsewhere, real terrain wins**: the DEM, then our grading.
- The seam between them is a falloff band no steeper than the groundside
  bank law (`terrace.groundside_ramp_max`). A 7 m raise therefore becomes an
  embankment around what the objects need. It is not a plate, and it is not
  a cliff.

**No airport-specific code.** The rule reads the feature's own geometry,
real terrain and the objects' footprints. It names no ICAO. The only
thresholds are the existing 0.5 m ground bar and one need fraction (0.5)
plus a margin. Those go in `law/*.toml`, never per airport.

**At KPHX**, with every MSL placement's plan extent as its footprint:

| margin | lazy cores | area handed back to real terrain | MSL rows left on handed-back ground |
|---|---:|---:|---:|
| 10 m | 13 | 69.9 ha | 0 |
| 25 m | 8 | 17.6 ha | 0 |

"0 rows left" holds by construction: every MSL row lies in the need area. So
no object loses its ground. What changes is the open ground between them.

**Options. All of them are OWNER CALL 7.**

- **S1, terrain-only test (XPTB, no objects).** Drop any flatten that fails
  test 2. This is REJECTED: at KPHX it would strand the 813 objects on the
  +7.45 m plate, because without footprints a needed plate cannot be told
  from a lazy one.
- **S2, the producer declares need (RECOMMENDED).** msfs2xp knows every MSFS
  object and its extents.
  - It writes `properties.need` on each flatten: a MultiPolygon, the union of
    the footprints of the placements it writes MSL on that feature, buffered
    by the margin.
  - It writes every placement outside `need` as AGL.
  - XPTB applies tests 1 and 2 and clips. **XPTB still reads no pack
    object.** The clip is about +40 lines in `geom/authored_ground` (core =
    core ∩ need ∪ falloff when lazy) and is applied in BOTH consumers (DEM
    prep and the sampler) through the one `compose`.
- **S3, XPTB reads the footprints itself.** This is a fallback for exports
  that have no `need` (KPHX, HECA and KDFW today).
  - XPTB reads the placement positions and plan extents: the pristine DSF
    dump's `OBJECT_MSL` rows plus each OBJ's `VT` bbox, as the prototype did.
    `msfs2xp_placements.csv` has positions and heights but no extents.
  - **Stated plainly:** this IS reading the pack's objects. It is the ONE
    exception to "skip even looking at the packs objects", and it is limited
    to positions and extents, to clip a flatten. Nothing is seated, partitioned
    or written.
  - Cost: about +60 lines. It reuses `airport/dsf.content_keyed_dump` and the
    OBJ bbox the partition already parses.
  - The recommendation is to use S3 only until msfs2xp ships S2, then delete
    it.

**Interaction with the ruling.** Without S2 or S3, "skip the pack's objects"
and "improve shortcuts" conflict. Any shortcut repair needs to know where the
objects are. S2 resolves this by moving the knowledge to the producer.

## 1. The switch and the consumer census (RULINGS 2026-08-30l)

### 1.1 How the code stands today (checked)

Commit cf574f9f7 had no spec.

- **DEM overlay** (`O4_Authored_Ground_DEM.py:97-124`) works.
- **Solve rows** (`constraints/authored_ground.py:41-57`) are soft
  `Linear` equalities. They cover groundside roles and `apron` only, and their
  ruling is in no `[design]` register, so they are outweighed.
- **The object gate is DEAD.** The early return at `airport/obj8.py:1466-1470`
  tests `pack_has_ground(pack_root)`. Its only production caller,
  `basin_witness.py:90`, passes `pack_root=None`. So lspan9 partitioned the
  whole pack (292 s, 10,386 bodies), built decks at aeroway bridges −206 and
  −111, refused five more against pack objects, and ran `bridge ground
  (#1935)` over 43 runs.

### 1.2 The one predicate

`Airport.authored_ground is not None` already exists (`model/airport.py`,
from cf574f9f7). It is set at LOAD: the read moves from
`pipeline/build.py:397-403` into `airport/load.py`, before the DSF block at
:524. The file test stays `authored_ground.pack_has_ground`, refined by
`objects_authored` (§7.2). There is no new flag, environment variable or law
key.

### 1.3 Census: every pass that reads pack objects or builds bridges, pads or cuts

| # | pass | driver, file:line | gate |
|---|---|---|---|
| 1 | DSF objects, facades, pages, gap sheets, object pavements | `airport/load.py:524-650` | **G1**: skip the dump and read (`dsf_objects=()`); also `engine_v2.fresh_pack_dump` |
| 2 | partition, groups, clusters, links, underside maps | `pipeline/build.py:146-570` (`basins.read_objects` :219 → `basin_witness.py:90`) | G1 (empty input) |
| 3 | walled plate … group records (about 30 object passes) | `pipeline/build.py:387-560` | G1 (empty) |
| 4 | companion terrain-mesh witness | `pipeline/build.py:428` | unchanged (another pack) |
| 5 | road bridge generation (`road_gen`) | `pipeline/build.py:686` | **G2** |
| 6 | edge bridges, decks, generated decks + takeover, deck fill, carried-off, `deck_pack_cover` | `planar/build.py:425-481` | G2 |
| 7 | deck cuts, `build_structures` (tunnels, `structure_underpass`, channels), frame/walled/ring/wing cuts, deck ground, `deck_carve` | `planar/build.py:416-546` | G2 |
| 8 | free bridges, overpasses, basins, storey pads, stacks, pinned spans | `planar/build.py:560-640` | G2 |
| 9 | bridge ground (#1935), clearance ribbons | `planar/build.py:791-800` | G2 |
| 10 | building pads (OSM, `dsf:fac`, `dsf:agp`) + jetway pad expansion | `classify/evidence.py:387-395` (`_pads` :799) | **G3** |
| 11 | pad/cut/deck constraint generators | `constraints/__init__.py:74-195` | none needed (no input); twin asserts 0 rows |
| 12 | stage-2 rewrites (`floor_follow`, `group_seat`, `walled_apron_rise`) | `pipeline/build.py:844-870` | none needed; twin asserts no-op |
| 13 | rebake plan | `pipeline/emit_stage.py:642` (`if not objects_out`) | G1 → `None` |
| 14 | object stage | `auto_patch/object_stage.py:1638` (`if not plans`) | G1 → nothing written |
| 15 | DEM-prep pack footprints for the inset mask | `O4_Airport_Elevation_Insets.py:3647-3670` | **G4** (OWNER CALL 4) |
| 16 | `obj8._kept_on_authored_ground` + early return; the `terrain_feature` authored branch | `airport/obj8.py:1466-1470, 1603-1625`; `airport/terrain_feature.py:100-103` | **DELETE** (dead) |

**Each gate is ONE early-out at ONE point.**
- G2 is a single branch around the contiguous structures block
  (`planar/build.py:396-640`), plus one branch at :791 and one at
  `pipeline/build.py:684`. The `PlanarMap` dataclass defaults (:130-157)
  already carry the empty collections.
- What stays ON:
  - apt.dat, CIFP, OSM ways and the grade-separation topology;
  - the exclusion of mapped bridge and tunnel ways from the ground;
  - the airside and groundside law generators.

## 2. The sharp sampler: the one mechanism under every seam

- **The problem.** The production raster is 1/3″ (about 9 × 10 m). It carries
  the authored overlay, but it blurs 2.6-8 m ribbons and plate edges.
- **The change.** `airport/dem.py DemSampler` (`z` / `z_many` / `z_many_ll`,
  :163 onward) gains an optional overlay, set at load:
  `compose(features, lon, lat, base=raster)`. It is the same function DEM prep
  applies to the raster, so the two agree at the posts and the sampler is
  exact between them.
- **Who benefits.** Every ground reader at once: `w_dem`, the surface trend,
  the road profile, the flat site, and the authored rows' own base.
- **Cost.** One bounds test outside the features.

## 3. Heightmaps

- **Format.** `kind heightmap`, 64×64 `z_m` metres MSL, `row0 north`,
  `col0 west`, footprint = a north-up square of side `LineWidth`, and
  `footprint_confirmed: false`.
  - msfs2xp decodes `u16 w, u16 h, f32 lo, f32 hi, int16[w·h]` as ellipsoid
    heights (`~/msfs2xp/msfs_terraform.py:53-57`).
  - It shifts them by an estimated geoid N (KPHX −30.2 m).
- **Status.** §0.3 measured them as a dead end in the exported orientation.
- **Fix.** msfs2xp exports the terraform line (`properties.line`,
  `line_width_m`), and the §0.4 lidar correlation picks the footprint at KPHX.
- **Then on our side.** One `_heightmap` shape in `geom/authored_ground._SHAPES`
  (:117): bilinear in the footprint frame, with the same `_weight`. One branch
  in `airport/authored_ground._feature` (:159-161) reads it. That is about +50
  lines.
- **Resolution.** The grid posts are about 0.6-0.8 m. The raster carries
  about 5 posts across, and the sampler is exact inside the patch. The
  heightmap gates no seating, because its rows are AGL.

## 4. Integration with our grading (the seams)

### 4.1 (a) Runways and taxiways

**Options.**
- **A1, soft dominant target.** A dedicated weight, and the preference rows in
  the core are withdrawn.
- **A3, law only.** This is cf574f9f7 as written.
- **A2, hard-if-legal per core (RECOMMENDED).**
  - After the constraint set is assembled (`run_prefix`), evaluate every LAW
    row whose vertices all lie in a core group, at the authored heights. The
    law rows are the `[design] hard_rulings` / `apron_hard_rulings` /
    `fronting_hard_rulings` heads plus the role-cap, transverse, no-step and
    strip families. Trend and preference rows are not law.
  - **Kept.** If every law row holds to 0.05 m, the core is kept. Its vertices
    take a HARD row under a new head, `authored_ground kept (legal core)`,
    listed in `hard_rulings` and in the yielding register (09-27a (10)). A seam
    conflict then yields the authored pin, never a threshold.
  - **Soft.** Otherwise the core gets A1's soft rows and is reported by family
    and site.
  - **Runway faces never take an authored row.** CIFP and the runway law are
    the datum.
  - **The answer to "if the MSFS taxiway heights already satisfy the law":**
    they are kept EXACTLY. This is tested in the build on the build's own
    constraint set, and by twins T3 and T4.
  - **The seam.** The falloff band gets no row. It reads the sampler, which
    is MSFS's own blend. Our side joins the kept core within the law caps.

**The release under the pack's structures (needed once G2 is off).**
- **The problem.** A taxiway or strip face covering a road under the pack's
  bridge would be graded up to deck level and would bury the authored road.
- **The rule (R2, RECOMMENDED).** A core vertex whose sampler height is at
  least `[road_gen] pack_top_min_m` (2.5 m, existing) below the stage-1
  no-bridge airside (11-19s) has its airside rows released. It then takes the
  kept authored row.
  - It is ONE function in `constraints/authored_ground`, run from
    `_stage2_rewrite` (`pipeline/build.py:844`).
  - No objects are read.
- **Alternatives.** R1 uses OSM `bridge=yes` aeroways as the footprint; R3 is
  the union of R1 and R2. All three are OWNER CALL 2.
- **Reporting.** apt.dat pavement over a released area is a pack defect,
  reported for msfs2xp to fix.

### 4.2 (b) Roads, rails and the one connected network (12-12)

**Options.**
- **B1, drape.** Authored ground is hard and the road caps are waived. This
  breaks 12-12 with steps at the core edges.
- **B2, graded only.** Our profile on the blurred DEM. MSFS ramps are
  flattened, and cars at MSL float or sink.
- **B3, graded on authored ground (RECOMMENDED).**
  - The road profile and the groundside generators read the sampler.
  - A core whose road law (ramp design 5 % / cap 10 %, rail 1.25 %, no-step
    welds) holds at the authored heights is kept hard. Otherwise it is soft.
  - The network stays one solve, with welds at the core edges.
- **Status.** B3 is the recommendation. It is not an OWNER CALL.

### 4.3 (c) Aprons

- **The rule.** A2, with the apron families (`plane_gradient`, role caps) as
  referee.
- **What it changes.** This replaces cf574f9f7's soft `AUTHORED_ROLES =
  {"apron"}` and amends its recorded split "MSFS on aprons, ours on
  rwy/twy". That amendment is OWNER CALL 1.

### 4.4 (d) Outside every feature

**The rule.** The pipeline is unchanged. AGL rows follow our mesh. The
falloff reads the sampler.

**In-core rows off the patch faces** (402 of 1,815 at KPHX) draw on the raster.
- **D1: measure them** in the bar (recommended first).
- **D2: add the core outlines to the planar map** as `CutLine`s, reusing the
  route-centreline mechanism at `classify/roles.py:1156`. Do this only if D1
  misses.

### 4.5 Bar populations changed (OWNER CALL 3)

- **Authored banks.** Groundside bank and no-step rows with both ends inside
  one feature's core plus falloff are stamped `authored:` and reported apart.
  This follows the `stamp_deck_ground_tears` precedent of 12-16e.
- **Released rows.** Airside rows released by the R2 rule are reported apart
  as `released under pack structure`.

## 5. Measurement plan (implementing lane; no closing tile build, 11-17r)

1. **Twins** in `tests/auto_patch_v2/test_authored_ground.py`, which exists
   at 168 lines. Extend it.
   - **T1, census.** With the file: no `dsf_objects`, partition, decks,
     tunnels, basins, bridge-ground runs, pads, rows from the row-11
     generators, rebake plan, or object-stage write. The same airport without
     the file must produce each of them, so the twin cannot pass vacuously.
   - **T2.** The sampler equals `compose` inside a sub-post ribbon, and equals
     the DEM-prep raster at the posts.
   - **T3 / T4.** A legal plate is kept exactly (0.01 m). A plate with a 3 %
     transverse over a taxiway goes soft and the law holds (0.05 m).
   - **T5.** A runway core gets no row.
   - **T6.** A ribbon 6 m below stage 1 is released; one 1 m below is not.
   - **T7.** A 4 % ramp is kept. An 18 % ramp is soft and capped. Neither
     makes a step at the core edge.
   - **T8.** The §0.5 clip: a lazy plate is clipped to `need`; a needed plate
     is kept whole.
2. **One KPHX capture** on the implementing branch, then replays.
   - **The pack.** "KPHX fork test". The old KPHX pack is gone on purpose.
   - **Admission.** Admitted by `O4_Machine_Slots`, never in parallel with
     another capture.
   - **Time.** It is expected to be well under lspan9's 741 s, because the
     292 s partition is gone.
   - **Replays.** `--from classify --emit --verify`.
   - **The control.** lspan9 `rep/KPHX_C0`: census airside 16,037 /
     groundside 4,155. Forcing the predicate False is allowed as a replay arm.
3. **The bar** (12-07d template; never "0 movers", never "count ≤ control"):
   - **Seat agreement.** This is the §0 prototype metric, on the replay's
     predicted surface. `drawn_gate.predict` (:710) gains the authored layer
     with `PatchAtlas` as `mesh_z`. Report ground-contact in-core MSL seated
     ≤ 0.3 m: the control is 27.9 % (P above), the authored ceiling is 80.9 %
     (A above). The expected result is near the ceiling, with every miss
     named: a kept-soft core, a release seam, or a wall at a cut.
   - **Airside.** Movers outside the cores are ≤ 0.5 m, with no new airside
     violation (excess > 0.05 m). Movers inside the cores are reported per
     core (kept or soft).
   - **Groundside plausible.** Its own table, with `authored:` rows apart. No
     road step over 0.05 m at a core edge.
   - **Counts.** Census counts are reported, never gated.
4. **`--site`s for the integration build's drawn gate:**
   - `TWYBR1=33.4344,-112.0060,40`
   - `TWYBR2=33.4347,-112.0031,40`
   - `JCT1=33.4355,-112.0050,30`
   - `WPLATE=33.4326,-112.0338,60`: the +7.45 m plate. Add it only if OWNER
     CALL 7 is yes.
   - plus the five worst seat-agreement sites.

## 6. Estimate (Phase A, in freeze: it fixes the 12-16 feature)

**Source: about +360 / −75 lines**, in existing modules only.

| file | change | lines |
|---|---|---:|
| `airport/load.py` | read at load, G1, set the sampler overlay | +30 |
| `airport/dem.py` | sampler overlay | +35 |
| `airport/authored_ground.py` | `objects_authored`, `source`; docstring | +20 / −15 |
| `pipeline/build.py` | drop the pack-stage read; G2; release in `_stage2_rewrite` | +15 / −7 |
| `planar/build.py` | G2 | +25 |
| `classify/evidence.py` | G3 | +5 |
| `engine_v2.py` | no dump of an authored pack | +4 |
| `constraints/authored_ground.py` | every non-runway role; core groups; legality on `cs`; kept/soft heads; release function | +140 / −20 |
| `law/emit.toml`, `law/design_schema.py` | the kept head in `hard_rulings` and the yielding register | +6 |
| `O4_Airport_Elevation_Insets.py` | G4 (if OWNER CALL 4) | +5 |
| `tools/harness/drawn_gate.py` | authored layer in `predict` | +15 |
| `tools/check_grade.py` | `authored:` stamp (if OWNER CALL 3) | +30 |
| `airport/obj8.py` | DELETE the dead gate | −30 |
| `airport/terrain_feature.py` | DELETE the branch | −6 |

**Other line counts.**
- **Tests:** about +300.
- **§0.5 clip:** S2 is about +40 source and +40 tests; the S3 fallback adds
  about +60.
- **Heightmap, after confirmation:** about +50 source and +40 tests.

**New public symbols.** `authored_ground.objects_authored`, and the release
function in `constraints/authored_ground`. There is no new module.

**Kept, not deleted.** Every module behind G1/G2 still serves airports without
authored ground.

## 7. One source-neutral contract, two producers (owner 19:20Z)

### 7.1 The contract

`xptb.authored_ground/1` is a set of authored-ground features in metres MSL:
flatten, ribbon, and heightmap (with a confirmed footprint), each with a
falloff, composed by layer. Its consumers (DEM prep, the sampler, the solve,
the drawn gate) never learn which producer wrote it.

There are two producers:
- **msfs2xp**, which exists and writes into the pack;
- **an X-Plane reader**, a Post-1.0 feature, which writes into the mod cache
  and never into the X-Plane install.

### 7.2 Schema change that can land now (about +15 lines + a twin, in Phase A)

The new top-level fields are optional:
- **`source`:** `msfs` | `xplane_mesh` | `xplane_patch`. If absent, it is
  `msfs` (the KPHX, HECA and KDFW exports).
- **`objects`:** `authored` | `graded`. If absent, it is `authored` for
  `msfs` and `graded` otherwise.
- **The gate.** §1 keys on `objects_authored(ground)`, not on the file being
  present.

Per-feature additions:
- `need` on flatten features (§0.5 S2);
- `line` / `line_width_m` on heightmap features (§3).

### 7.3 The X-Plane producer (milestone "Post 1.0", feature freeze)

**Sources.** Each is found by coverage, never by name (05e):
1. **A custom mesh DSF** in the pack or a companion pack: a non-overlay DSF
   whose PATCH vertices carry explicit elevations (≠ `RASTER_Z`).
   - **Reader:** `airport/terrain_mesh_witness.py`, which already has
     `_read_cuts` :96, the barycentric `_Surface` :172, `dump_candidates`
     :213, `_screened` :202 (overlays) and `_own` :198 (our own output).
2. **A shipped Ortho4XP custom patch** (`alt_abs` / `cst_alt_abs` ways).
   - **Reader:** the `O4_Vector_Map` / `O4_Vector_Utils` patch parse.
     `O4_Custom_Patch_Use` tells a custom patch apart from ours.

**What it emits.**
- **From a mesh:** heightmaps sampled at about 1 m over the selected regions,
  with `footprint_confirmed: true` (the footprint is ours, so it is exact).
- **From a patch:** flatten for a constant `cst_alt_abs`, ribbon for per-node
  `alt_abs` lines with a width, and otherwise heightmaps.
- **No geoid step.** Both sources are already in MSL.

**"Just around buildings."** The region is the union of the pack's building
footprints buffered by a margin. That is the §0.5 `need` computed by our side,
because a graded pack's objects are read anyway. It is clipped to the
explicit-elevation triangles, and airside pavement faces are excluded.

**How it differs from MSFS:**
- the X-Plane datum is native;
- the footprints are exact;
- coverage is often partial;
- objects are often AGL on the author's mesh.

**OWNER CALL 5. Does a GRADED X-Plane pack still have its objects read and
seated, and does our bridge code still run?**
- **Recommendation: YES, keep both ON** (`objects: graded`). Partial meshes
  leave objects on our mesh, and our bridge code already defers to the pack's
  bridges. Inside the authored region, seating converges to a no-op, and pads
  are suppressed only where they overlap a core.
- **Alternative:** the MSFS off switch, used when the mesh covers at least
  95 % of the object footprints.

**Estimate.** About +220 source, +40 for the consumer's mod-cache search, and
+180 tests.
- **The code** goes in a new family file, `airport/authored_ground_xplane.py`.
  This is a new module, which is the master's call.
- **The argument for it:** one responsibility, producing the contract from
  X-Plane sources. The mesh reading itself stays in `terrain_mesh_witness`.

## 8. OWNER CALLs

1. **Taxiways and aprons in an MSFS core** keep the MSFS heights exactly where
   the core passes our law, and are soft otherwise. Runways never take them.
   This amends cf574f9f7's "MSFS on aprons, ours on rwy/twy".
2. **Under the pack's structures** (MSFS ground at least 2.5 m below our
   no-bridge airside), the airside rows are released (R2; R1/R3 are the
   alternatives). apt.dat pavement there is reported as a pack defect.
3. **Authored banks and released rows** are reported apart from groundside
   and airside defects. This is a bar-population change.
4. **An MSFS pack's DSF** no longer feeds building footprints to the lidar
   inset mask; only OSM does.
5. **A graded X-Plane pack with its own mesh or patch** keeps object reading,
   seating and bridges ON (recommended).
6. **Datum.** We never shift MSFS ground (its objects are MSL on it). CIFP
   wins at runways, and the seams are reported. KPHX measures −0.13 m on the
   replay patch and −0.00 m for MSFS objects on A.
7. **Shortcut repair (§0.5).** Lazy flatten plates are clipped to the area
   their objects need, and real terrain wins elsewhere.
   - Recommended: S2, with the producer declaring `need`, plus S3 (XPTB reads
     placement positions and extents) as a stop-gap. S3 is the one stated
     exception to "skip even looking at the packs objects".
   - At KPHX this hands back 17.6-69.9 ha (8-13 plates), including the
     +7.45 m west plate.
   - Whether that plate is a shortcut or a real embankment needs one sim or
     imagery read at 33.4326,-112.0338.

## 9. Not done

- No product source changed.
- No capture or replay was run: the prototype used existing files only.
- P2-P4 (§0.4) were not run: the wall-aware metric, HECA/KDFW/OMDB, and the
  outside-core MSL rows.
- The heightmap footprint is unconfirmed, and needs the terraform line from
  msfs2xp.
- The law-row list for the A2 legality test is named by family. The
  implementing lane enumerates it from `law/emit.toml` and asserts it in T3/T4.
- The prototype scripts were not committed (first use).

## 10. Addendum: corrections to §0.3 and §0.4 P4 (lane lmsfsA, 2026-12-16)

- **The "608 MSL rows 4.0 m off" (§0.3, "Outside every core") was the wrong
  population.** It counted rows that are elevated BY DESIGN: roofs, decks,
  corridors and garage levels written MSL above the ground. They are not
  ground contacts, and no ground model should meet them. The bar now
  excludes them: a row counts when its median ground under the authored
  model lies no more than 2 m below its base (`drawn_authored.ELEVATED_M`).
- **The seat metric is skirt-aware** (owner yes 2026-12-16T20:15Z). A row is
  seated when, at every base-ring vertex, the ground lies between the
  object's lowest vertex − 0.3 m and its origin + 0.3 m. This credits
  foundations modelled below the origin. It lives in
  `tools/harness/drawn_authored.seat_layer`, and the drawn gate reports it
  per `--site`.
- **v10 results on that metric** (ground-contact `OBJECT_MSL`; A = plates and
  ribbons over the 1 m lidar, P = the pipeline before Phase A):

  | region | A | P |
  |---|---:|---:|
  | in-core | 89.1 % | 34.3 % |
  | taxiway bridges | 64.1 % | 0.0 % |
  | T4 | 72.1 % | 7.9 % |

  These are the Phase A bar. The lane's harness reproduces the A column
  exactly on v10.
- **P4 is answered by the producer.** v11 (msfs2xp 820ffb5) writes an MSFS-MSL
  row off every core as AGL 0 when |MSFS alt − X-Plane DEM| ≤ 3.0 m (33 rows,
  as plain `OBJECT`). Everything else keeps its MSL height.
- **Ribbon ends are square caps** (coordinator ruling on the v11 prototype:
  square 89.7 / 70.1 / 81.1 %, round 89.1 / 64.9 / 76.1 %, flat 79.4 / 0.0 /
  17.2 %). The core runs W/2 past the first and last points with square
  corners; interior joints stay round.
- **§0.5 test 2 is not applied.** "It distorts real ground" needs the real
  terrain under the plate. Only DEM prep holds that; the build's sampler reads
  a raster that already carries the plate. A plate is lazy on test 1 alone
  (its own `need` is not empty, and the buffered union of every plate's `need`
  covers less than `need_cover_min` of its core). DEM prep and the build then
  clip alike. Only DEM prep widens the cut edge into an embankment, at the
  groundside ramp law.
