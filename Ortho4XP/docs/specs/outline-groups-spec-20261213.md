# Object groups from above, and their pads: build spec, first pass

Scout `lgroupspec`, 2026-12-13. Base: branch `claude/project-thread-r4l834`, head `5ad69b1af`.
Law: RULINGS 2026-12-13a (groups), 13b (pads), 12-07d (bars), 12-07a (2)/(4)/(7), 12-12k (solve order).
Replaces: the 3D touching test (12-08l, 12-07a (6), 12-08n (1)) and the support test (12-08n (2), already withdrawn by 12-08p (C)).
Reference the owner saw: `/Users/noah/XPTerrainBuilderData/.harness/frames/planoutline/` (`plan_groups.py`, `links.py`, `export.py`, `site/<ICAO>.json`).
Paths below are under `Ortho4XP/` unless they start with `tools/` at the repo root or are absolute. `S/` = `src/auto_patch_v2/`.

## 0. Verdict

Buildable in three lanes (one first, two in parallel after it). The group relation keeps its present
contract (`FootprintView`: part id -> group id), so the 60-odd readers keep reading one thing; only the
derivation, the height frame inside a group, the per-piece seats and the pad outline change.
Four findings decide the design:

1. KATL retaining wall, found. The wall and Terminal F are ALREADY one group (g83759). The wall is written
   6.42 m too high because relative heights across two anchors come from the DRAWN frame
   (`S/airport/group_frame.py`, `P = DEM at the row's own anchor + agl`) mixed with the terminal's
   floor zero (`zero_y = 15.0`): see section 3.4. In the pack's own flat frame the wall top stands 0.43 m
   over the terminal's airside floor. This is the open point of 13a ("how pieces with different anchors
   keep relative height") and is owner question 1.
2. The pieces cut from groups (KATL 180) are G4's `terrain_differs g-1` bodies: components of a row that
   the old relation left in no group. Under 13a a row is cut only between two real groups; section 2.5.
3. Existing captures replay the OLD groups (the view is stamped at the pack stage and captured). The
   first lane must add the re-derivation to the replay or every bar is read on the old relation.
4. The prototype is a 0.25 m raster over the whole airport (KATL 24,436 x 17,580 cells, about 2 GB of
   labels, 77 s). The engine must give the same map without that array: section 2.3.

## 1. Consumer census (RULINGS 2026-08-30l): every pass that reads groups, group seats, pads, or the touch/support tests

One table. "Changes" = what the lane does there. `=` means reads the same contract, no edit expected.

| # | Pass (file:line) | Reads today | Changes |
|---|---|---|---|
| **Derivation** | | | |
| D1 | `S/airport/pack_partition.py:877`, `:897-904 _footprint` | calls `footprint_view.view(units, law, ground, shaped_by(...))`; stores `PackPartition.footprint`; `:878` merges `view.contacts()` | calls the new derivation (2.1); contacts come from the outline groups |
| D2 | `S/airport/footprint_view.py:390-457 view` | L1 `touch_gap_m` (0.1), L2 solids within `open_frame_seat.TOUCH_M`, L3 contents, stacked contact `:441-452`, buried-gap veto `_vertical_gap :361` (`touch_graph.VETO_M`) | L1, L2, the veto and the stacked contact are DELETED; `view` becomes a thin adapter filling the same dataclass from the outline labels. `_contents :281` stays for sheet-only rows (2.4) |
| D3 | `S/airport/full_links.py` (610 lines: `stamp :521`, `_chains :436`, `_resting :479`, `supports :556`, `_near/_within/_pairs :181-216`) | full-geometry 3D links, resting/support test | file DELETED |
| D4 | `S/airport/group_touch.py` (113; `GroupParts.touches :90`) | plan `touch_gap_m` + height `VETO_M` | file DELETED |
| D5 | `S/airport/group_attach.py` (93; `Piece`, `attach :84`) | piece vs seed inside a record | file DELETED |
| D6 | `S/airport/stacked_contact.py` (60; `stacked :28`) | stacked contact | file DELETED |
| D7 | `S/airport/floor_split.py:50 split_floors`; read at `S/airport/placement_family.py:580`, `S/planar/cluster.py:261` | splits a touching chain at a floor (a second source of levels) | disarmed for groups: one cluster per group (13b: levels only from the underside map); delete if no other reader remains |
| D8 | `S/pipeline/build.py:312-315` planar groups, `:327-341` connector verdicts, `:344-353` `full_links.stamp`, `:357-358` `[groups]` line, `:359-388` undersides and clusters | stamps the final view at the pack stage | `:327-353` replaced by the link split (2.2), which needs the DEM and so lives here, not in the partition |
| D9 | `S/planar/cluster.py:150 connector_verdicts`, `:204 clusters`; `S/airport/footprint_connector.py verdicts_of` (readers `group_routing.py:58`, `isolated_seat.py:340`, `footprint_seats.py:85`, `planar/cluster.py:167`) | CUT/solid verdict of long connectors (`connector_span_m` 200) | verdicts are produced by the link split; `verdicts_of` keeps its shape so the four readers are `=` |
| D10 | `S/airport/touch_graph.py` (`VETO_M`, `touch_pairs :183`, `groups_of :210`); readers `touch_seat.py:64`, `touching_steps.py`, `deck_profile.py:403,737`, `line_bend.py:413`, `free_line.py:127`, `group_write.py:77` | object-stage touching groups (older pass) | NOT in this spec's deletion: census each reader in lane L2 and delete only what no longer has a caller (ratchet `unused`) |
| **Group relation readers** | | | |
| R1 | `S/airport/footprint_view.py:474 plan_groups`, `:500 cut_groups`, `:578 group_seats`, `:595 cut_view` | `pid -> gid`, `FREE = -1`, kinds, contents, links, chains | `=` (contract kept) |
| R2 | `S/airport/group_routing.py:45 seat_groups` (`:57`, `:60`), `:128 seat_plan` | patch-side groups, connector groups | `=` |
| R3 | `S/airport/placement_plan.py:530-533` (`plan_groups`, `cut_view`), `:562 group_seats`, `:97` | object-stage groups from the rebake plan | `=` |
| R4 | `S/airport/placement_family.py:133 bodies_of_plan` (body = placement x group), `:172 parted_bodies`, `:561 plan_clusters`, `:686 _deck_pids`, `:154,179,183,618` | bodies, clusters | body rule gains the stray rule (2.5); `plan_clusters` one per group (D7) and its ring = the group outline (4.1) |
| R5 | `S/planar/group.py:433-434`, `S/planar/build.py:655` | groups in the planar stage | `=` |
| R6 | `S/airport/isolated_seat.py:379,414-416`, `object_defs.py:72`, `one_zero.py:130-142,189,237`, `soft_group.py:80`, `placement_body.py:452`, `footprint_unit.py:358`, `connector_track.py:231,288,319`, `open_frame_seat.py:14,339,370`, `walled_apron.py:58,83` | group of a part, group zero | `=`; `soft_group` and `isolated_seat` lose members that are now inside a group (expected, reported in the cheap gate) |
| R7 | `S/airport/rebake_plan.py:290-291,380,388-391`; `S/model/rebake.py:469-478,508,521-526,694,701,714-718`; `S/airport/rebake_screen.py:137-158,213,248-283,415`; `S/pipeline/rebake_inputs.py:629,651,794-812` | plan carries `footprint_groups`, `footprint_chains`, `group_seats`, `groups`, `perimeters`, `contacts` | schema `=`; `footprint_chains` empties (no chains), plan version bump |
| **Group record and frame** | | | |
| G1 | `S/airport/group_record.py:467 build` (`:489 seat_plan`, `:540` view contents), `:596-628` members and offsets, `:717 _attach` (`group_attach`), `:778 _stands` (`full_links.supports :806`), `:933 with_planar`, `:956 attach_group_records`; constants `TOUCH_WALL_M = 1.0`, `GROUND_BAR_M = 0.5` | record per group; piece rules `zero`/`held`/`anchor` | `_attach`, `_stands` and `TOUCH_WALL_M` DELETED; member offsets from the flat frame (3.4) |
| G2 | `S/airport/group_frame.py:72 pid_p`, `:88 reference`, `:106 references`, `:120 self_placed` | `P = anchor ground + agl` per family; reference = family with most part area | gains the flat frame (3.4) behind key `frame`; `self_placed` `=` |
| G3 | `S/model/group_record.py:44-67 Member`, `:198 GroupRecord`, `EXCEPTED`, `:306 records_of` | record schema | `=` (doc line 52 formula restated) |
| G4 | `S/airport/group_write.py` (664): `write_groups :594`, `_route :412`, `_rider :213`, `_held :246`, `_settle_rest :266`, `_Ctx.touches :397-401`, `_soft_bodies :451`; reasons `multi_group`, `terrain_differs`, `seat_directive`, `g4_authored_off_ground` | writes each record; cuts pieces that stand on other ground | inside a group nothing is cut: `_rider`, `_held`, `_settle_rest`, `touches` and the `terrain_differs` route DELETED for members of a group; excepted classes keep their own writers |
| G5 | `S/airport/group_perimeter.py:66 airside_near`, `:108 door_line`, `:147 read`; `S/airport/level_witness.py:60 judge` | door line, airside-facing wall bottoms; level witness | `=` (12-07a (4) stays) |
| G6 | `S/airport/underside_levels.py:102 map_groups`, `:147 group_contacts`, `:267 flat_levels`, `:386 _stacked`, `:682 water_law`, `:750 group_read`; `S/airport/unit_underside.py:432 attach_undersides` (one map per cluster, `SUFFIX ".under5"`, `AIRSIDE_NEAR_M 3.0`); `S/geom/underside_map.py:236 rasterise_layers` (`CELL_M 1.0`); `S/geom/water_line.py:148` | underside map and its levels | `=` code; the map is now one per outline group (bigger maps at KATL: time in 2.3). The ONLY source of extra pad levels (13b) |
| **Seats** | | | |
| S1 | `S/constraints/group_seat.py:444 seat_groups` (`:460` records), `:293 _door_seat`, `:324 _seat_of`, `:349 _conflict`, `:717 pin_pads` (`z0 + y_k`), `:792 group_seat_rewrite`, `:841 published`, `:895 record_seat`, `:429` undersides | one zero per group between the base solve's stages | `=`; fewer, larger groups |
| S2 | `S/constraints/group_publish.py:44 SolvedReader`, `:110 seat_before_pads`, `:134 resolve`; `S/pipeline/seat_carry.py` | seats carried to the last stages | `=` |
| S3 | `src/o4_engine/object_seat.py:201,240` | hand-set seats read group records | `=` |
| S4 | `src/auto_patch/object_stage.py:614,748,847` | object stage: touch seat law, G4 storey | G4 storey argument goes with G4's rider code |
| **Pads** | | | |
| P1 | `S/classify/evidence.py:605 cluster_pad_pieces` (ring = union of member rings closed at `footprint_touch_m`; gates: admission, `pad_airside_clip`, shades, `cluster_pad_min_m2`, `walled_only`), `:1031 late_group_pads` | cluster pads `building<N>` | polygon source = the group outline (4.1); correction (b) "ground floor owns the ground" has nothing left to do (one cluster per group) |
| P2 | `S/classify/group_pad_mint.py:103 group_pad_pieces` (`:113` records, `_root_footprint :67`, `_shade :82`, `HAS_PAD_M2`), `:179 late_group_pads`; `S/classify/group_pad_cut.py` | G3b pad `gpad:<gid>:<k>` = the root's CONTACT footprint (12-08q) | polygon = outline less the two keyed limits (4.2); 12-08q's "only under contacts" is limit 1 ON |
| P3 | `S/pipeline/group_pad_stage.py:62 group_pad_cut`, `:92 _root_y`, `:97 _sits_at`, `:212 group_pad_levels`, `:285 run_group_pads`; `S/pipeline/group_pad_weld.py:199 _ground_points`, `:238 weld_pads` | last-stage pads at the group's seat; weld to touched pad (12-12j) | `=` |
| P4 | `S/constraints/group_pads.py:74 _provenance`, `:177 owned_pads` | the one ownership/level reader | `=`; ownership by outline (a pad inside one group's outline is that group's) |
| P5 | `S/planar/low_slices.py:294 slice_pads` (`:311` undersides); called `S/planar/platform.py:394` | pad sliced at the group's underside levels | `=` (this IS 13b's "further levels") |
| P6 | `S/planar/platform.py`, `S/planar/pad_blocks.py` (unit blocks `<unit>/b<k>`), `S/constraints/platform.py`, `S/model/platform.py:149,180,300` | unit pad blocks cut at necks from DEM and partition | a second source of levels inside one group's pad: lane L3 lists every group whose pad carries a block level not in its underside map and disarms it there (NOT traced line by line, see 8) |
| P7 | `S/constraints/cluster_pad.py:429 plane_groups`, `:113`; `S/constraints/pads.py`; `S/constraints/pad_relief.py`; `S/constraints/pad_sunk_level.py`; `S/constraints/agp_level.py`; `S/constraints/door_pad.py`; `S/pipeline/upper_pad_publication.py` (`planar/group_up`) | pad rows, relief, sunk terrace, AGP datum, door-line pad, upper pads | `=` expected; each reads pads by face/ref, not the touch tests (headers read only) |
| P8 | `S/constraints/free_pads.py`, `S/pipeline/connected_pavement.py`, `S/pipeline/wide_place.py`, `S/constraints/pad_road_reach.py`, `S/airport/pad_exits.py`, `S/airport/road_ramp.py:218,982-985,1007-1013`, `S/constraints/road_ramp.py:637,1327`, `S/classify/pad_road_exit.py:128`, `S/constraints/pad_ramp.py:222`, `S/planar/landing*.py` | groundside one solve: pads of record, exits, landings at pad rims | NO edit (other lanes' files). Pad rims move with 13b, so their counts are replay rows (section 6 row 4) |
| **Ground follow** | | | |
| F1 | `S/airport/unit_perimeter.py` (`perimeters`, `field`, `GAP_M`, `REACH_M`), `S/airport/perimeter_grade.py`, `S/pipeline/underside_publication.py`, `S/emit/osm_adapter.py:144` | ground graded to every seated group's perimeter at its ONE zero | `=`; "a point inside ANOTHER group's plan never moves" now reads outline groups |
| **Stage cache code lists (the new module must be listed; deleted modules removed)** | | | |
| C1 | lines naming `full_links` / `group_touch` / `group_attach` / `stacked_contact` / `footprint_view` / `floor_split`: `S/airport/partition_code.py:99,104,187`; `S/pipeline/stage_code.py:219,224,338,559,566,697,1101,1106,1216,1347,1353,1469,1667,1672,1784,2695,2800,2862,2904,2995,3142,3232,3401,3488,3599,3688,3783,4231`; `src/O4_Object_Stage_Code.py:224,229,243,369`; `src/O4_Step_Code.py:437,444,450,456,626`; `src/auto_patch/provenance_code.py:543,550,556,562,732` | module lists of the stage caches | add `auto_patch_v2.airport.outline_groups` wherever `footprint_view` stands; drop the deleted modules; twin test `test_stage_code_closure` |
| **Tools, census, gates** | | | |
| T1 | `tools/group_census.py:285-353` (`view PLAN.json`; twin `tests/auto_patch_v2/test_footprint_view.py`) | engine footprint view | gains the cheap gate (section 5): compare with the prototype maps |
| T2 | `tools/pack_stage_profile.py` (`site_report :66`, `--site`, `--pickle`, `--read-pickle`) | runs the build's own `pack_stage` | `=`; the no-solve harness entry for every cheap gate |
| T3 | `tools/v2_solve_replay.py:1343`, `:2275-2291 _stamp_full_links`, `:2295-2307 _group_records`, `:2545,2586,2983-2984` | replay re-stamps links and records on a captured partition | `_stamp_full_links` replaced by the outline re-derivation (finding 3) |
| T4 | `tools/harness/drawn_observer.py:141-144,226,303`, `observer_records.py:136`, `record_card.py:215-336,520` | observer scorecard per plan group (`footprint_groups`, `groups`) | `=` |
| T5 | `tools/harness/drawn_gate.py` (through `drawn_observer`), `tools/seat_feet_census.py:901,975` (`--rigidity`), `tools/seat_bars.py`, `tools/rebake_plan_diff.py`, `tools/v2_rebake_replay.py`, `tools/underside_census.py:266-283,415`, `tools/underside_frame.py:60,103`, `tools/underside_doors.py:67,84`, `tools/underside_pads.py:263`, `tools/underside_connect.py:55-56` | plan groups, seats, undersides | `=` |
| T6 | `tools/check_grade.py:10507 same_unit_levels` (used `:8989`, `:10484`; printed `:13642`, `:13995`) | exempts two LEVELS OF ONE UNIT by pad ref root | `=` code; population changes (more levels share one root): bar-population change, report the count per airport (integration crossing census rule) |
| **Tests on the deleted code** | | | |
| X1 | `tests/auto_patch_v2/test_full_links.py`, `test_group_attach.py`, `test_riders_retired.py:73`, `test_agp_riders2420.py`, `test_stack_seat2376.py`, `test_split_bar2119j.py:72`, `test_touch_seat2110.py:64`, `test_v2canopy.py:65`, `test_soft_group.py`, `test_connector_track.py`, `test_group_seat.py:325`, `test_footprint_view.py` | import the touch/support modules | first two deleted with their modules; the rest re-pointed or their cases restated on the outline rule (each is a law case: keep the SITE, change the mechanism) |

Heightfield emittability: the group outline is plan geometry only and one pad per group is one flat
level plus underside levels, each a single-valued surface: emittable. A group whose outline lies over
another group's pad cannot occur (overlap = one group).

## 2. Derivation site

### 2.1 One module, one stage

New file `S/airport/outline_groups.py` (a new family member is a new file in its package). It is the only
place groups are made. Two functions, two call sites, both at the PACK stage, cached where the view is
cached today:

- `labels(units, objects, cache, law)` -- geometry only. Called from `pack_partition._footprint`
  (`:897`). Returns the raw groups (2.3) as a `FootprintView`.
- `split_links(airport, view, law)` -- needs the DEM. Called from `pipeline/build.py` `pack_stage` in
  place of `:327-353` (connector verdicts + `full_links.stamp`). Returns the final view and the
  connector verdicts.

Reused, no copies:
- component shape and classes: `S/airport/line_object.py` (`component_shape :62`, `is_line_shaped :143`,
  `line_law :202`), exactly what the prototype imported;
- geometry at rest: `obj8.ResourceCache` (the prototype's `tools/drawn_site.py Resources :289-336` wraps
  the same parse); AGP pieces: `S/airport/agp_pieces.py` (`read_agp :77`, `placed_pieces :160`,
  `draped_pieces :168`), not the tool twin `tools/drawn_site_agp.py:38`;
- placement: `geom/place_matrix.place`;
- union-find and ring handling: `footprint_view._link :240`, `_outlines :163`;
- raster: first choice `S/geom/shape_class.py:57 rasterise` [shared 4]; if it cannot meet the cell and
  time bar, PIL polygon fill as the prototype (PIL is already an engine import; top-level import only,
  the frozen engine does not see function-level third-party imports).

### 2.2 The rule (13a), as the prototype implemented it

Nodes are the AT-REST, NON-DRAPED components of every placed object and AGP piece: parts AND the
components the partition does not keep as parts (thin, animated, below grade; `pack_partition._build_member
:444` drops them today and `full_links` was the only pass that saw them). Each component is one of:

- `fence`: line-shaped, and (every component of its row line-shaped, or length > `fence_min_len_m`),
  and `fence_min_h_m` < height < `line_object_max_h`, and base < `fence_base_max_m`. No outline. Links
  nothing. Stays `FREE` as today (12-04d).
- `sheet`: (height <= min(`isolated_sheet_max_aspect` x length, `sheet_aspect_cap_m`) and top <=
  `sheet_top_max_m`) or (height <= `sheet_thin_max_m` and top <= `sheet_top_max_m`). No outline.
- `railing` (the master's proposal for 13a's open point, key `railing_links`, default false): a
  line-shaped component that is not a fence because its base stands at or over `fence_base_max_m` (it
  stands on a deck). No outline; it joins the group whose outline it stands in; links nothing.
  With `railing_links = true` it is a body, as the prototype drew it.
- `body`: everything else. Its plan triangles are filled (a vertical face, plan area under
  `vertical_face_area_m2`, is drawn as a line) on a grid of `outline_cell_m`; cells that touch, corners
  included, are one group.

Long thin link (13a exception 2), on the groups over `link_group_min_m2`, on a `link_grid_m` grid:
the parts of a group narrower than twice `link_half_width_m` are its thin regions; what is left, in
pieces of at least `link_core_min_m2` with an inner radius of at least `link_core_min_radius_m`, are its
buildings. A thin region reaching two buildings (within `link_touch_m`) is a link; its gap is the
shortest distance between the two buildings. Each building's need is the median, over a `link_ring_m`
ring at its edge, of our ground less the pack's own level there (lowest point + authored lift, read on a
`link_level_grid_m` grid from pieces under `link_level_piece_max_m2`). The two buildings stay one group
when gap <= `link_min_gap_m`, or a need is unreadable, or the needs differ by at most one storey (the
existing storey key, `src/auto_patch/object_stage.py:748 _storey_m`); otherwise the group SPLITS AT THE
LINK and the link is a group of its own. Joining is transitive (two buildings joined another way stay
joined: HECA 30.12693,31.40478, gap 35 m, 5.7 m apart, is not split in the prototype).

A split link becomes today's `long_connector` class: `cut_view` already parts such a group out
(`footprint_view.py:595`), `connector_track`, `deck_profile.warp_decks :728` and the record's `ends`
already carry a deck between two seats. No new mechanism; the prototype's link test replaces
`footprint_connector`'s CUT verdict (`connector_span_m` is no longer read for grouping).

### 2.3 Same map without the 2 GB raster, and its cost

The definition is the raster (cell, corner contact). Identity with it is kept by rasterising per
CANDIDATE CLUSTER on one fixed global grid (grid origin snapped to the cell): union the components whose
plan boxes, grown by one cell, overlap (STRtree, as `_link` does); rasterise and label inside each
cluster's box only. Components whose grown boxes do not overlap cannot share a cell corner, so the
result equals the whole-airport raster. Largest box at KATL: group 1, 276,943 m2.
Budget (to be MEASURED by lane L1 with `tools/pack_stage_profile.py`, foreground, `O4_DEV_NICE=0`,
`--runs 3`): the prototype's whole pass is 77 s KATL / 34 s HECA / 22 s LDSP single-threaded including
DSF and OBJ reads the pack stage already pays. Bar: the pack stage's own time grows by at most 20 s at
KATL and 10 s at HECA, and peak extra memory stays under 1 GB. The result is cached with the partition
(labels) and the pack stage (split), so a rebuild with an unchanged pack pays nothing. The underside map
is one per cluster and clusters grow (KATL group 1); `rasterise_layers`' `max_cells` cap decides its
cost, also to be read off the same profile.

### 2.4 What is not a node (the undrawn objects: 62 KATL, 611 HECA, 80 LDSP)

Measured with the real resolver on the three packs:

| Class | KATL | HECA | LDSP | Rule |
|---|---|---|---|---|
| draped-only OBJ (ground polygons, decals, nets, dirt) | 40 | 52 | 45 | ground sheet: no outline, follows the ground, unchanged |
| AGP with only `OBJ_DRAPED` pieces (`marshaller.agp` 68 + 17, stock `dollies_02/03.agp` 16) | 0 | 84 | 17 | X-Plane drapes each piece itself: no outline, unchanged |
| hidden at rest by `ANIM_hide` (SAM marshallers 224, `Stair_Maint_1.obj` 224) | 0 | 448 | 0 | draws nothing at rest: no node, written as authored |
| empty (stock containers resolving to X-Plane's `EmptyObject.obj`; objects with no `TRIS`) | 21 | 1 | 1 | no node |
| light-only (`ATL100LIGHTS.obj`, `t23light`, `ApronLights_solo_spill*`, ...) | 1 | 5 | 17 | no outline, links nothing; when its anchor or lights lie inside ONE group's outline it is a CONTENT of that group and moves with it (key `light_contents`, default true); else as authored |
| unresolved (`pallet_P6P_05.obj` 14, `pallet_PLA_05.obj` 7, pieces of stock `dollies_05.agp`) | 0 | 21 | 0 | a reader gap in the prototype's AGP piece resolver (library-relative piece path); X-Plane draws them. L1 checks `agp_pieces.read_agp` resolves them; if not, fix there and list it |

Why light-only objects need a rule: 13a moves a group by one offset; a light object left on the ground
under a building that moved up 3 m lights the wrong height. KATL's is 7,020 lights of the terminal T
canopy. Sheets of a row whose bodies are all in one group ride that body (same file, never cut). A
sheet-only row keeps today's contents rule (`footprint_view._contents :281`, `contents_min_fraction`).

### 2.5 A row and its pieces (the 180 cut pieces)

Body = placement x group stays (`placement_family.bodies_of_plan :133`): a file whose bodies fall in two
real groups is written as two files, each rigid with its group. New, one rule: a component (or touching
set of components) of a row with plan area under `row_stray_max_m2` that touches no group of at least
that area rides the largest group of ITS OWN ROW (same file, exact relation, never cut). A stray that is a
whole row of its own (a bollard, a cone) is a group of one and stays on the ground as authored.
Today's mechanism for the record (`o4_v2_placement_KATL.json`): `katl22_parking_entrance_011.obj` is
written as five bodies, b0 `terrain_differs g17791 at 303.5057` and b1..b4 `terrain_differs g-1` at
308.03..309.04 (spread 5.53 m); `katl30_terminal_f_033.obj` as two, b1 at 279.7628 against the terminal's
286.226 (the bridge deck, 6.46 m low). `g-1` is "in no group". Under 2.2 these components are in their
row's group or ride it by this rule, and G4's `terrain_differs` route is deleted for group members.

### 2.6 Deleted

`S/airport/full_links.py`, `group_touch.py`, `group_attach.py`, `stacked_contact.py`;
`footprint_view.view`'s L1/L2 body, `_vertical_gap`, the stacked contact block; `group_record._attach`,
`_stands`, `TOUCH_WALL_M`; `group_write._rider`, `_held`, `_settle_rest`, `_Ctx.touches` and the
`terrain_differs` cut inside a group; `floor_split` for clusters; law keys `touch_gap_m` and
`open_frame_seat.TOUCH_M` as grouping inputs. No switch keeps the old tests alive (no
degradation-shield interims). Estimate, not measured: about 1,300 lines deleted (876 of them the four files), about 700 new.

## 3. The seat of a group: what stays, what goes

### 3.1 Stays (one offset per group, 13a)

- ONE zero per group, solved between the base solve's stages: `S/constraints/group_seat.py:444 seat_groups`.
- Airside-facing wall bottoms and the door line seat a group that meets the airside (12-07a (4);
  `_door_seat :293`, `group_perimeter.door_line :108`; LDSP +2.97 m). The apron may move up to 0.5 m to
  meet a second airside contact (12-07a (7)). Airside is solved first and never moved by a group.
- Solve order 12-12k: airside, then airside-connected groups with all their pads fixed, then roads and
  lots; only a free group moves to what its roads can serve (`S/constraints/free_pads.py`), else it
  stands on its own ground (`one_zero.median_ground :237`, record `z0_est`). 12-12j weld stays.
- Self-placed families (12-08c (1), `group_frame.self_placed :120`): aircraft, vehicles, stairs stay on
  the ground as authored, whatever outline they stand in. NOTE: by plan they now fall inside the group
  they are parked against (a jetway group, a stand). They keep `self_placed`; they are members for the
  outline (so 13b limit 2 sees them) but take no group zero. L1 prints their count per airport.
- Excepted classes (`model/group_record.EXCEPTED`; bridge, pit, shell, long connector) keep their own
  seat as WHOLE groups (12-08x: below-grade objects by their deck).
- The underside map and its levels; ground graded to the perimeter (`unit_perimeter`).

### 3.2 Goes

- Every seat of a PIECE inside a group: `group_attach` (`zero` / `held` / `anchor`),
  `full_links.supports`, G4's rider, held and settle rules, the `terrain_differs` cut.
- 12-08x's "a piece drawn below zero stands on its own underside" and 12-10e's loose ground piece, for
  pieces inside a group: such a piece is rigid with its group; where it reaches lower, the underside map
  shows a lower level and the pad follows it (13b). A loose piece that touches nothing is its own group
  and stands on its own ground, as before.
- 12-07a (2)'s storey limit (already replaced for pads by 12-08p (A)).

### 3.3 A group that now holds two classes

Overlap in plan now joins things the 3D test kept apart: a road deck with its terminal (wanted: the KATL
bridge deck), a pit or tunnel piece under a building, a shell over a stand. Rule for the first pass: a
group holding a `building` part is a `building`; the other parts are levels of it (underside map). A group
of excepted parts only keeps its class. L1's cheap gate lists every group whose parts carried different
classes on the base sha, per airport. CYYZ (underground taxiway bridges and tunnel pieces, #2380) is the
airport to read first; NOT verified here.

### 3.4 Relative heights across anchors (13a's open point; owner question 1)

Rows on one anchor point are exact to each other. Rows of two anchors are related only through ground.
Today that ground is our DEM under each anchor (`group_frame.py`, I1: `P = anchor ground + agl`); the
member's offset is `P_u - P_ref - zero_y(u)` (`group_record.py:616-624`).

MEASURED, KATL Terminal F group g83759 (owner's 1.0.625 build:
`/Users/noah/XPTerrainBuilderData/Patches/+30-090/+33-085/o4_v2_rebake_KATL.json`,
`o4_v2_placement_KATL.json`; pack rows from the DSF; mesh heights from the pack's files):

| Family | Rows | Authored | Our ground at anchor | `zero_y` | Offset today | Written origin |
|---|---|---|---|---|---|---|
| `unit:312` Terminal F (reference; mesh y -1.6..25.26, airside floor at y = 15.0) | 60 | on ground | 299.101 | 15.0 (floor zero, spec 2120-F R1) | -15.000 | 286.226 |
| `unit:323` `katl125_wall` (one flat plate at y = 20.000, 3,822 m2) | 3 | `OBJECT_AGL` -4.572 | 290.517 | 0 | -13.156 | 288.070, plate 308.07 |
| `unit:304` `katl126_wall` (one flat plate at y = 20.000, 8,055 m2) | 3 | `OBJECT_AGL` -19.812 | 301.080 | 0 | -17.833 | 283.393, plate 303.39 |

Group zero z0 = 301.226 (airside). The apron at the wall's edge is 300.40: the plate stands +7.66.

THE 7.66 m, COMPLETE: 1.25 m is authored (in the pack's own frame the plate stands 0.43 m over the
terminal's airside floor, and the apron falls 0.83 m from the door line to this edge). 6.42 m is ours:
+15.00 because the terminal's rows carry its floor zero and the wall's offset does not (the offset
formula subtracts only the row's OWN `zero_y`), and -8.58 because the offset contains our ground under
the terminal's anchor less our ground under the wall's anchor (299.101 - 290.517), which the pack never
had. The same 6.42 is the 1.84 already known (288.070 - 286.226, "the terminal seat") plus the 4.57 m
authored lift below the terminal's origin that was not kept. It is not a grouping fault: the wall is in
the terminal's group today. A drawn frame applied consistently would bury the plate 7.3 m.

The two walls say what the author's ground was: their lifts differ by 15.24 m (50 ft exactly) and both
plates are at y = 20, so the author's ground under `katl126_wall` is 15.24 m over the ground under
`katl125_wall`, and the two plates are one level, 0.19 to 0.43 m over the terminal's airside floor. The
pack was drawn on two terraces 50 ft apart; our DEM has 10.56 m between the same two points.

RULE FOR THE FIRST PASS (key `frame = "flat"`; `"drawn"` keeps today's I1):
1. Inside a group, heights are the PACK'S: a family's origin stands at its own authored lift over the
   reference family's authored ground: `offset_u = (agl_u - zero_y_conv(u)) - (agl_ref + zero_y_ref) + step_u`.
   (`zero_y_conv` is the converted-MSL zero of today, unchanged; `zero_y_ref` the reference's zero.)
   No DEM difference between anchors enters. With 13b's one flat pad this is also what X-Plane draws.
2. `step_u` is 0, except in a group whose reference stands on two levels (a floor zero): then the
   author's ground under another family's anchor is either the reference's low ground (`step = 0`) or its
   airside floor (`step = zero_y_ref`), whichever our ground at that anchor is nearer, measured from the
   reference's estimated origin (`z0_est - zero_y_ref`).
Result at g83759: `katl125_wall` 0 (our ground 4.3 m over the seated low level and 10.7 under the high; 3.2 and 11.8 on the estimate): origin
281.654, plate 301.65, +1.25 at the measured edge (today +7.66). `katl126_wall` +15.0 (14.85 over the seated low
level): origin 281.414, plate 301.41, 0.2 to 0.6 m over the mesh it lies on (today +2.17..2.57 floating).
Pure flat with no step would bury `katl126_wall` 14.8 m; the step is needed, and it is fitted on this
one group: every multi-anchor group must be read on the scorecard (KATL has 13 such groups on the old
relation, 9 with more than 0.5 m of our ground between their anchors, 6 with more than 3 m; the outline
groups will have more). L2 prints, per multi-anchor group: families, lifts, picked step, the margin to
the other candidate, and the move against the drawn frame.

If the owner says no (keep each object on the ground under its own anchor): `frame = "drawn"`, and the
wall needs a different fix (carry the reference's `zero_y` into every family's offset, one line at
`group_record.py:624`), which buries this plate 7.3 m. Not recommended.

### 3.5 Law keys (`S/law/structures.toml`, new table `[outline_groups]`; schema in `S/law/rebake_schema.py` beside `touch_gap_m :559`)

One key per number the prototype used. Existing keys are reused, never copied.

| Key | Value | Prototype source | Meaning |
|---|---|---|---|
| `outline_cell_m` | 0.25 | `plan_groups.py` `CELL` | plan grid; shapes in cells that touch, corners included, are one group |
| `vertical_face_area_m2` | 1e-4 | `plan_groups.py` | a face with less plan area is drawn as a line |
| `sheet_top_max_m` | 0.5 | `max_y <= 0.5` | a ground sheet's top stands no higher |
| `sheet_thin_max_m` | 0.3 | `h <= 0.3` | a ground sheet is no thicker |
| `sheet_aspect_cap_m` | 1.0 | `min(aspect x L, 1.0)` | cap on the thickness the aspect rule allows |
| (existing) `isolated_sheet_max_aspect` | 0.05 | `structures.toml:1301` | reused |
| `fence_min_len_m` | 30.0 | `L > 30` | a mixed row's line component is a fence from this length |
| `fence_min_h_m` | 0.3 | `0.3 < h` | lower is a kerb or marking |
| `fence_base_max_m` | 1.5 | `min_y < 1.5` | a line starting higher stands on a deck (railing) |
| (existing) `line_object_max_h`, `line_object_ratio` | 6.0, 20.0 | `structures.toml:970-971` | reused |
| `link_grid_m` | 1.0 | `links.py` `F = 4` | grid of the link test |
| `link_half_width_m` | 6.0 | `R` | a link is under 12 m wide |
| `link_min_gap_m` | 30.0 | `MINGAP` | a link is over 30 m long |
| (existing) storey | 3.0 | `STOREY` | buildings share one height within a storey; reuse the one storey key |
| `link_group_min_m2` | 800 | `area > 800` | smaller groups are not tested |
| `link_core_min_m2` | 1000 | `>= 1000` | a building's core |
| `link_core_min_radius_m` | 10.0 | inner radius `>= 10` | a building's core |
| `link_touch_m` | 2.0 | 5 x 5 dilation | a link reaches a building within this |
| `link_ring_m` | 5.0 | edge ring | where a building's need is read |
| `link_level_grid_m` | 5.0 | `G5` | grid of the pack's own level |
| `link_level_piece_max_m2` | 2500 | bbox `< 2500` | larger pieces do not vote for the level |
| `row_stray_max_m2` | 20.0 | `export.py` small-group threshold | 2.5: a smaller loose piece rides its own row's group (NEW USE of the number: master to confirm) |
| `railing_links` | false | master's proposal (13a open) | true = railings are bodies, as the prototype drew them |
| `light_contents` | true | new (2.4) | light-only objects inside one outline move with it |
| `frame` | "flat" | new (3.4) | "drawn" = today's I1 |
| `pad_skip_aloft` | true | 13b limit 1 | section 4.2 |
| `pad_yield_airside` | true | 13b limit 2 | section 4.2 |

Not rule numbers (display only): `export.py` simplify 0.8, hole 60 m2; `links.py` `CORE = 300` is unused.
The aloft bar of limit 1 reuses the storey key. No other number may be added; none may be tuned per airport.

## 4. Pads (13b)

### 4.1 One flat pad per group outline

The pad polygon of a group is ITS OUTLINE from `outline_groups` (the union of its bodies' plan, as
labelled; holes kept), carried on the cluster (`plan_clusters`, one per group) in place of the union of
member rings closed at `footprint_touch_m`. Both mints read it:
- `classify/evidence.py:605 cluster_pad_pieces` (pads `building<N>`), whose gates stay: admission
  (`pad_admission`, OSM building evidence), minimum area (`cluster_pad_min_m2`), the shade path
  (`geom.base_slab.pad_shades`), runway, patch boundary, skirt;
- `classify/group_pad_mint.py:103 group_pad_pieces` (pads `gpad:<gid>:<k>`) for a group the first mint
  left without a pad; its polygon was the root's contact footprint (12-08q) and becomes the outline less
  the limits below.
One level: the group's root, at `z0` (`group_seat.pin_pads :717`).

### 4.2 The two proposed limits, each behind its key, default ON

| Key | ON (default) | If the owner says no (key false) |
|---|---|---|
| `pad_skip_aloft` (limit 1: no pad under parts well above ground: road decks, people movers, canopies) | a cell of the outline whose lowest underside (the group's underside map, `geom/underside_map`, 1 m cells) stands a storey or more over the root and that is not within `[building_pad] contact_close_m` of a contact is left out of the pad; the ground there follows the road or apron below. This is 12-08q's rule restated on the outline. | the pad covers the whole outline. Nothing else changes in code. Consequence the spec does NOT hide: a mapped road under a deck then crosses a pad of record, so it enters and leaves at pad level by a ramp (`airport/pad_exits`, 13c run-outs); the split links are unaffected (a split link is its own group and takes no pad). Re-read the KATL deck and HECA people mover sites. |
| `pad_yield_airside` (limit 2: aprons and taxiways win where an outline reaches over them: jetways, parked aircraft) | the pad is cut at the airside (`planar/overlay.airside_clip`, today's `pad_airside_clip`), and the group's level is chosen to meet the airside it touches (12-07a (4), 12-12j). | the pad is not cut at APRON pages inside the outline and holds the group's level there, within 12-07a (7)'s 0.5 m; a runway or taxiway never moves and is always cut out (airside is king; 12-07d bar 2 is not a key). A group that would need more than 0.5 m of apron is reported `pad_conflict` and falls back to the cut for that group; the build never fails on it. |

### 4.3 Further levels

Only from the group's underside map, at the pack's own height differences: `underside_levels.flat_levels
:267` -> `GroupRecord.levels` -> `planar/low_slices.slice_pads :294` -> `pin_pads` (`z0 + y_k`), minimum
area `[building_pad] level_min_m2`. Unchanged code. What goes: the cluster floor split (D7) and any pad
level inside a group's pad that does not come from its record (P6: unit blocks cut from the DEM). With
`frame = "flat"` the underside map is the pack's geometry in the pack's own frame, which is what 13b's
wording needs. At g83759 today the record holds root y = 0 (2,868 m2) and lower y = -11.0 (13,046 m2).

## 5. Cheap gates, before any solve

Harness entries (no private wrapper): `tools/pack_stage_profile.py ICAO [--site LAT,LON ...]` runs the
build's own pack stage; `tools/group_census.py` gains `outline ICAO --proto DIR` (near-fit: it already
prints the engine view), which samples each engine component's centre in the prototype rasters
(`DIR/<ICAO>.npz` `lab`, 0.25 m, raw labels; `DIR/<ICAO>.groups.pkl` `out` and `links`, after the link
test) exactly as `export.py:26-33` does, and prints the table below. Index row in `tools/INDEX.md`.
Run the identity gates with `railing_links = true` (the prototype's reading); then print the difference
the default makes (groups that part), which is a report, not a gate.

| Gate | KATL | HECA | LDSP |
|---|---|---|---|
| G1 placed rows read | 36,756 | 3,438 | 1,916 |
| G2 components body / sheet / fence | 672,790 / 410,483 / 1,872 | 111,924 / 10,783 / 1,050 | 82,302 / 8,860 / 21 |
| G3 raw groups (over 20 m2) | 16,710 (2,703) | 4,429 (1,106) | 1,852 (844) |
| G4 links found / split | 3 / 0 | 8 / 2 | 1 / 1 |
| G5 rows with no shape, by class (2.4) | 62 | 611 | 80 |

- G3 bar: the same PARTITION, not only the count: every engine group maps to one prototype label and
  back; 0 disagreements among groups of 20 m2 or more; each smaller disagreement listed with its gap (a
  projection difference may move a contact by a fraction of a cell; more than 0.5 % of components
  disagreeing is a fail).
- G4 bar, the three split links: HECA 30.12112,31.4027 (gap 611 m, needs 12.7 m apart; the people
  mover); HECA 30.1127,31.39616 (gap 145 m, 10.4 m; T3 west link); LDSP 43.53508,16.29979 (gap 32 m,
  4.3 m). Each: split, the link a group of its own (class `long_connector`), an end on each building.
  The nine others stay joined: KATL 33.64449,-84.41827 (32 m, 0.2), 33.64406,-84.41897 (58, 0.4),
  33.62541,-84.42853 (264, 0.2); HECA 30.12693,31.40478 (35, 5.7: joined another way),
  30.12603,31.40307 (195, 2.4), 30.12572,31.40411 (74, 1.8), 30.1106,31.39847 (44, 0.2),
  30.1148,31.39907 (304, 1.1), 30.10999,31.39572 (49, 1.6). Needs within 0.3 m of these.
- G6 KATL, five sites, each in the expected group. ONE group holds `katl30_terminal_f_000`, both
  components of `katl30_terminal_f_033` (the bridge deck, 33.640999,-84.414343), `katl125_wall_000..002`
  (the retaining wall, 33.641186,-84.420892), the international garage site (33.641008,-84.418220) and
  the Terminal F site (33.640879,-84.416912): prototype group 3 (92,448 m2, 449 rows). The west garage
  site (33.639166,-84.445933) is the anchor of the `katl22_parking_entrance` set: rows `_000`, `_011`,
  `_012` and one more are ONE group of their own (prototype group 238, 202 m2, 4 rows, 14.9 m from the
  garage's group 1) and NOT in the garage's group, where the old relation put them (g17791).
- G7 HECA: the people mover site 30.1211,31.4027 and the T3 link site 30.1127,31.3962 each lie on a split
  link between two groups. LDSP: 43.5366,16.2990 is in the terminal + raised apron group (prototype group
  1, 82,727 m2, 74 rows; the owner has not yet said whether these are one), the split link is its own
  group (prototype 249, 406 m2) between prototype groups 5 and 1.
- G8 nothing cut from a group: 0 components of a row that has a body in a group left outside every
  group (after 2.5); every (row, group) pair is one body. KATL today: 180 pieces cut, 108 over 0.5 m
  off their building, 30 over 2 m.
- G9 class mix (3.3), multi-anchor table (3.4), self-placed members (3.1) and every pair of groups joined
  ONLY through a self-placed object (a parked aircraft under two outlines): printed, read by the master.
- G10 time and memory (2.3).

## 6. Replay and capture bars (12-07d template; never "0 movers", never "count <= control")

Evidence is replay; no lane builds a tile (17r). The captures hold the old relation, so L1 first makes
`tools/v2_solve_replay.py` re-derive the outline view, clusters, undersides and records on a captured
partition (in place of `_stamp_full_links :2275-2291`); where a capture's pack path is gone, one fresh
`--capture ICAO` through the machine-slot admission, one at a time. Control = the same capture replayed
on the base sha.

For every airport, the five rows of the template:
1. Observer scorecard, one row per rigid group (`tools/harness/record_card.py`, `drawn_observer.py`):
   no group worse than the control by the visibility bar (0.05 m on pavement and airside contacts, 0.5 m
   on ground); the named witnesses improve.
2. Airside: movers reported, none over 0.5 m; NO new airside violation (a runway / taxi / apron family
   row over 0.05 m where the control has none); thresholds on their pins.
3. Seat agreement, patch against object stage, per group: 0.05 m at an airside contact, 0.5 m elsewhere
   (`tools/v2_rebake_replay.py`, `tools/rebake_plan_diff.py`: diff the PLANS, body hashes miss seats).
4. Groundside rows and excepted classes in their own table, reported, never gated; with the counts of
   pads of record, pad exits and landings before and after (pad rims move with 13b).
5. Object-count counter (12-07b): every placed row written once; 0 `terrain_differs` inside a group.

| Airport | Capture | Named witnesses |
|---|---|---|
| KATL | `frames/l2415fix/KATL.pkl` (6631548c4); drawn control `frames/lbuild12m/b12m_KATL.sites.json` | deck: origin = Terminal F's (286.23 on the 1.0.625 seat; was 279.76); wall: origin = terminal origin - 4.572, plate within 0.5 m of the terminal's airside floor + 0.43 (was +6.42 high); `katl126_wall`: plate within 0.5 m of the airside floor + 0.19; international garage and Terminal F: `tools/seat_feet_census.py --rigidity` at 33.640879,-84.416912 reads no row off its pack height by more than 0.05 m (the 15.9 -> 30.2 reading accepted at lbuild12m must not recur); west garage entrance: rows `_000/_011/_012` one zero, spread 5.53 m -> at most 0.05 m |
| HECA | `frames/lhecactl/HECA.base.pkl` (e347b8424) | the two buildings at each split link each keep one zero; the people mover and the T3 link are carried between two seats, no step at either end over 0.5 m; the 448 hidden and 84 draped AGP rows written as authored |
| LDSP | `frames/lb12base/cap/LDSP.pkl` (9001fbb1a) | terminal's airside wall bottoms still seat the group (12-07a (4), +2.97 m); the split link carried; the raised apron read both ways for the owner (one group, default) |
| KEGE, BIKF, OMDB, LGAV, KMCO, KDEN, KIAH, MMUN | `frames/lb12r2/cap/<ICAO>.pkl` (599e497b7) | none named: rows 1-5 only (benchmarks: airside legal, groundside plausible) |
| KPHX | `frames/l2415fix/KPHX.pkl` | rows 1-5; with OMDB and LGAV also the roads-at-pads sites of the lallpave4 review |
| PHLI, CYYZ | `frames/lb12r1/cap/<ICAO>.pkl` | CYYZ: the class-mix table (3.3) and #2380's tunnel pieces first |
| KMCI, PHNL | `frames/lb12base/cap/KMCI.pkl`, `frames/lkatledge/PHNL.pkl` | KMCI: the 772's self-placed aircraft stays on the apron (lb12r2d's 5.45 m sink must not recur) |

Integration (the master, once per touched airport on the merged code): `tools/harness/build_airport.py
ICAO --pack-copy`, then `tools/harness/drawn_gate.py ICAO --tag T --site NAME=LAT,LON[,R] --against
BASE.json` at KATL's five sites, HECA's two and LDSP's two, and the crossing census (owner 11-20: a
changed bar population is a rule change; the `same_unit_levels` count of T6 is one). HECA's airport
stage already runs 1,881 s: schedule it last.

## 7. Tests through the real build path, and the lane split

### 7.1 Tests

Synthetic packs driven through `pipeline.build.pack_stage` -> records -> `group_write.write_groups` ->
the placement plan (never a private helper), new file `tests/auto_patch_v2/test_outline_groups.py`:
1. a deck over a building, 6 m apart in height, overlapping in plan: one group, one zero, one body per row;
2. two buildings with a fence between: two groups, the fence free;
3. two buildings with a ground sheet between: two groups;
4. two cores joined by a 10 m wide, 60 m long link: needs 5 m apart -> split, the link a `long_connector`
   with two ends; needs 2 m apart -> one group; gap 25 m -> one group; a third joining path -> one group;
5. a railing across two decks 0.5 m apart: two groups by default, one with `railing_links = true`;
6. the KATL wall as a synthetic: a reference with a floor zero of 15.0, a plate family at lift -4.572 with
   its anchor on low ground and one at -19.812 with its anchor on high ground: offsets -19.572 (step 0)
   and -19.812 (step 15.0) against -15.000 for the reference's rows, so the two plates (y = 20) stand 0.43
   and 0.19 over the airside floor; `frame = "drawn"` reproduces today's -13.156 and -17.833;
7. a row with a 5 m2 loose piece: one file; with a 40 m2 loose piece: two bodies, two groups;
8. a light-only object inside an outline: a content, moves with the group; outside: as authored;
9. draped-only, hidden-at-rest and empty objects: no node, written as authored;
10. the pad: whole outline, one level; a lower underside level sliced; `pad_skip_aloft` and
    `pad_yield_airside` each ON and OFF; a runway under an outline is never in the pad.
The cases of the tests in X1 are restated on the outline rule, site by site. Gates every lane names:
`tests/auto_patch_v2`, `test_stage_code_closure` and the registry twins, `test_v1_retired`,
`tests/test_no_airport_specific_code.py`, `tests/test_harness.py`, `tools/ratchets.py dupes --near`,
`unused`, `layers`, and the CI registry gates (windows_text_io, patch_env_classification, tile_failures,
console). `tools/blast.py <file>` before each edit.

### 7.2 Lanes (Opus; never raise the lane cap; delete scratch builds on report)

| Lane | Effort | Owns | Bar |
|---|---|---|---|
| L1 groups | high | NEW `S/airport/outline_groups.py`; `S/airport/footprint_view.py`, `pack_partition.py:877-904`; `S/pipeline/build.py` ONLY the pack-stage block `:327-358`; delete `full_links.py`, `group_touch.py`, `group_attach.py`, `stacked_contact.py` (with the minimum stubs out of `group_record._attach/_stands` and `group_write` so the tree imports: those pieces then ride their group); `S/planar/cluster.py`, `placement_family.py:561-690` (one cluster per group, outline ring, stray rule); `S/law/structures.toml` + `rebake_schema.py` (all keys of 3.5); the code lists (C1); `tools/group_census.py`, `tools/v2_solve_replay.py:2275-2307`, `tools/INDEX.md`; tests 1-5, 7-9 | section 5, all gates; replay row 5 at KATL |
| L2 seat and write | medium | `S/airport/group_frame.py`, `group_record.py`, `group_write.py`, `S/model/group_record.py` (doc), `src/auto_patch/object_stage.py:748`; the D10 census; test 6 | section 6 rows 1-3, 5 at KATL, HECA, LDSP; the multi-anchor table |
| L3 pads | medium | `S/classify/group_pad_mint.py`, `classify/evidence.py:605-700`, `S/constraints/group_pads.py`, `S/pipeline/group_pad_stage.py`, `S/planar/low_slices.py`; the P6 census; test 10 | section 6 rows 1, 2, 4 at KATL, HECA, LDSP, OMDB, LGAV, KPHX |

Order: L1 alone first (everything else reads its relation; its cheap gates need no solve). Then L2 and L3
in parallel on L1's branch; their files do not overlap. Protected airports are replayed once, on L2 + L3
merged, by whichever lane finishes second. Worktrees are at the cap of 16: each lane reuses one
(`lane_worktree.sh up`).

### 7.3 Conflicts with running work (worktree state read 2026-12-13)

- lwide2 (worktree `lhrail`, uncommitted): `S/pipeline/build.py`, `tools/v2_solve_replay.py`,
  `S/pipeline/connected_pavement.py`, `S/pipeline/wide_place.py`, `S/constraints/pad_road_reach.py`,
  `S/solve/feasibility.py`. L1 touches the first two: text conflict only if lwide2 edits the pack-stage
  block or `_stamp_full_links`. lwide2 lands first; L1 rebases. No shared rule.
- lrunroad (worktree `lgfr9`, uncommitted): `S/planar/landing.py`, `landing_runout.py`,
  `tools/harness/graded_faces.py`, `tools/INDEX.md`. No file of L1-L3 except the index row. Shared
  SURFACE: landings hang on pad rims, and 13b moves rims (L3). L3 reports landings and pad exits before
  and after (section 6 row 4) and lands after lrunroad.
- The roads-at-pads review (OMDB, LGAV, KPHX; "the run-on also starts at a pad's edge; a road never
  moves airside"): same shared surface, the pad's edge. Its sites are in L3's bar; L3 lands after its
  lane. Its file list is NOT known to this spec (section 8).

## 8. Not verified, and the owner questions

Not verified (each needs the named entry):
- Nothing here was built or replayed. Every "result" in 3.4 is arithmetic on the 1.0.625 plan files.
- Engine time and memory of the derivation: `tools/pack_stage_profile.py KATL` on L1's code.
- That the engine's map equals the prototype's: section 5's gate; the engine's projection differs from
  the prototype's metres and may move a few contacts.
- The effect of `railing_links = false` and of the stray rule on the counts: not measured.
- 3.4's step rule is fitted on one group at one airport. The other 12 multi-anchor groups at KATL and all
  of HECA's and LDSP's were not read. MSL-authored rows in a mixed group keep today's reading, unread.
- That the terminal's floor zero (15.0) is right was taken from the plan, not re-derived.
- 3.3 (class of a merged group) and CYYZ's tunnel pieces: not read.
- P6 and P7 of the census (unit blocks, relief, sunk terrace, AGP datum, door pad, upper pads): headers
  only; L3 must trace each for a level inside a group's pad that is not the record's.
- D10 (`touch_graph` and its six readers): callers not traced.
- `agp_pieces.read_agp` on library-relative piece paths (the 21 HECA pallets): not run.
- What "TermF rigidity 15.9 -> 30.2" measures exactly: the lbuild12m report was not read.
- Sources not read: `Ortho4XP/STATUS.md`; issues #2435, #2436, #2437 (sites taken from the brief);
  `frames/lallpave4rev/SPEC.md` (not in that folder: it holds only KPHX, KPHX_A, LGAV, OMDB, OMDB_I, OMDB_P);
  `frames/lrampsarch/REVIEW.md`; specs `wide-place-pairs-spec-20261213`, `runout-foot-closing-spec-20261213`,
  `groundside-all-pavement-one-solve-spec-20261212`, `beta12-riders-architecture-20261208`,
  `beta12-g3-review-20261208` section 3. Captures were listed, not opened; older KEGE..MMUN captures are MISSING.
- No brief pack exists for this scout (`docs/briefs/lgroupspec*`).

Owner questions (two):
1. "Objects in one group that the scenery author placed separately (the Terminal F retaining wall is one):
   should they keep the heights the author gave them relative to each other, as if on the author's own
   ground, instead of each following our ground under its own placement point?" Recommendation: yes
   (`frame = "flat"`). It puts the KATL wall top 0.4 m over the terminal's apron floor instead of 6.4 m
   too high, and it is what one flat pad per group already implies.
2. "A small loose piece of a building's own file that touches nothing (under 20 m2: a booth, a sign, a
   barrier): should it move with its building, or stand on the ground where it is?" Recommendation: move
   with its building. These are the pieces that were cut and left up to 5.5 m off at KATL's west garage
   entrance. Loose objects that are their own file stay on the ground.
For the master, a tension to settle in the ruling's text, not a new question: 13a lists three exceptions;
this spec keeps a fourth from 12-08c (1), self-placed objects (aircraft, vehicles on their wheels), which stay
on the ground as authored even inside an outline, because an apron slopes under a rigid group (0.83 m from
Terminal F's door line to the wall's edge) and KMCI's 772 sank 5.45 m when it took a group's height.
Still with the owner from 13a/13b (not new): the link numbers, railings, the two pad limits, LDSP's
terminal and raised apron. For the master's map check, not a question: the west garage "entrance" is its
own group, 15 m from the garage.
