# One pad per group: architecture review (2026-12-15, Fable scout, read-only)

Owner request 2026-12-15T05:09:46Z (RULINGS 2026-12-15b + addenda 1, 2). Code read at lpadsB 48a6d935f. `S/` = `Ortho4XP/src/auto_patch_v2/`. (G) = checked by grep/docstring only; (E) = estimate. Committed by the master from the scout's report.

## 0. Headline findings

1. **The LGAV numbers lpadsA/lpadsB chased are a replay artifact.** `tools/v2_solve_replay.py:2292` draws outline groups with `_og.labels(airport, part.units, (), cache, law)`: the empty tuple names no terrain model, so the pack's trench model (`Trench/Trench_06.obj`, dsf:obj618, 532,475 m2, in `airport.terrain_models`) is drawn into the outlines. The real build passes the objects (`S/airport/pack_partition.py:901-904`), so terrain models are left out (`S/airport/outline_groups.py:495-496`).
   - Measured on the LGAV capture (replay to classify, terrain model named): building groups 102 → 114, records 170 → 365, links read 0 → 2 (both cut).
   - The 647,656 m2 "g4576" super-group does not exist in the real build. The terminal/station group becomes g7477 at 37.9364076,23.9469394: root 0.0 (7,141 m2), lower -3.24 (1,240 m2, accepted), lower -7.29 (652 m2, refused "unwitnessed").
   - So coverage 1,178,371 m2, "building135 unseated", the trench regression, G5 roads 63,383 m2 and probably the stage-1 stall were measured on a group the real build never makes. Re-measure before treating any as fact. The +14.35 m post figure also carries a ~6 m seat error (pad − (z0+y) = -6.03 at z0 77.424).
2. **Roads are never folded into pads today; they appear where a pad was dropped.** Every listed road inside the big outline lay 100 % inside the raw addition and 0 % inside any laid pad. Droppers per naming pass:
   - LGAV: skirt rule (`S/classify/evidence.py:1355-1407`) 312,435 m2; airport gate 44,571 m2 (1 piece).
   - OMDB: gate 1,695,622 m2 in 98 pieces, 2 kept in part (38,006 m2); skirt 0. One dropped piece is 1,402,469 m2 with 79,916 m2 in the airport (unexplained).
   - KATL: gate 20,017 m2 in 4 pieces; skirt 0.
3. **The solve order already matches the owner's order** (airside → pad seat → roads → rest). Departures are in geometry and bookkeeping (§2).
4. **No group exceeds 5 levels** at KATL, LGAV or OMDB (§4).

## 1. Consumer census

| # | Where | What it does | Verdict |
|---|---|---|---|
| 1 | `S/airport/outline_groups.py:486-500` `labels` | Outline groups from above; ground class left out | Keep |
| 2 | `S/airport/pack_partition.py:901-904` | Real build names terrain models | Keep |
| 3 | `tools/v2_solve_replay.py:2275-2297` `_outline_groups` | Replay draws groups with `()` | Replace: pass `airport.terrain_models` as objects with `.id` / `.terrain_model` |
| 4 | `outline_groups.split_links` | Link verdicts | Keep |
| 5 | `S/airport/placement_family.py` `plan_clusters` (G) | Re-cuts groups into clusters (deck/connector cut) | Keep tonight, only as reader of door pieces; removing it moves stage 1 |
| 6 | `S/airport/underside_levels.py`, `unit_underside.py` (G) | Underside reader | Keep; the one level reader |
| 7 | `S/airport/group_record.py:740-795`, `S/model/group_record.py` `Level` | Root / lower / upper levels with rings, pieces, witness | Keep; add "members standing at this level" to the level footprint |
| 8 | `S/airport/level_witness.py:60-90` `judge` | Beyond one storey needs terrain / airside / connector witness within 0.5 m | Replace: add author-ground and channel witnesses (§3) |
| 9 | `S/classify/evidence.py:310`, `384-405` `base_pads` / `_roots_only` | Stage-1 pad set = main root pads; additions excluded | Keep; the airside invariant |
| 10 | `evidence.py:626-756` → `S/geom/cluster_outline.py:373-757` | Cluster roots (rules 1-8); additions appended 754-757 | Keep roots as door pieces; replace the append with the one group mint |
| 11 | `evidence.py:829-920`, `946-985` (E) | Footprint-cache fallback pad | Keep only for buildings in no group; delete under a group outline |
| 12 | `evidence.py:1040-1061` `_name`, `1163-1203` `_inside_gate`, `S/classify/pad_gate_clip.py` | Per-piece runway cut, min area, airport gate | Replace: one verdict per group, before roads |
| 13 | `evidence.py:1066-1069` | Additions named after roots | Replace: pieces named under the group |
| 14 | `evidence.py:1070-1081` `late_group_pads` | Feeds last-stage gpads | Delete |
| 15 | `evidence.py:1099`, `1355-1407` `_drop_skirted` | No pad under skirted placements on a slope | Keep the rule; apply per group |
| 16 | `S/geom/outline_pads.py` `outline_additions` | Outline less roots, airside band, shades, prior additions | Keep geometry as "pad body"; ids move to the group |
| 17 | `S/model/outline_pad.py` `armed`, `keep_off_m` (K = 4.0 m) | Switch and airside stand-off | Keep K; delete the switch once bars pass (`structures.toml:1853`) |
| 18 | `S/classify/outline_cells.py` `kept_off` | Lays pad cells off airside | Keep |
| 19 | same, `yield_to_gap_aprons` (`roles.py:1031`) | Re-cuts pads after gap aprons arrive | Keep tonight; flagged as the one remaining after-the-fact re-cut |
| 20 | same, `absorb_leftovers` (`roles.py:1070-1075`) | G5 list of roads left in outlines | Delete; becomes a census in the `roadsin` tool |
| 21 | same, `is_addition_cell`, `addition_refs` | Tells additions from roots | Replace with a group-id stamp on pad cells |
| 22 | `S/classify/roles.py:860-884` | Service roads minus pad union | Keep |
| 23 | `roles.py:985-995` | Pads laid | Keep |
| 24 | `roles.py:1011`, `1062`, `1367-1519` `_cut_back_groundside` | Roads clipped/welded at pad rim | Keep (this is 14b); drop `unheld=` once pieces are uniform |
| 25 | `roles.py:1018, 1023, 1028, 1035-1036, 1050, 1056` | Facade lots, ribbons, gap pieces, reach/through ribbons, pad roads, frontage roads | Keep; already after pads |
| 26 | `S/classify/ribbon_mint.py:58, 111-137, ~465, 673` | Road extent; `_Occupied` keeps ribbons off standing cells | Keep; add the by-construction assert |
| 27 | `S/classify/group_pad_mint.py`, `group_pad_cut.py` | Last-stage gpad mint and cut | Delete |
| 28 | `S/pipeline/group_pad_stage.py`, `group_pad_weld.py` | Last-stage gpad solve and weld | Delete |
| 29 | `S/model/planar.py` `PlanarMap.group_pads`, `is_group_pad_ref` (G) | gpad registry | Delete |
| 30 | `S/pipeline/stage_one_map.py` `base_pad_map`, `gap_free` | Stage 1 on the ribbon-free map | Keep; delete the gpad branch of `gap_free` |
| 31 | `S/pipeline/build.py:656, 684-690, 720-722, 785, 828-869, 885, 904-914, 972-989` | Stage sequence | Keep the order; remove the gpad stage |
| 32 | `S/planar/overlay.py:555-585` `platform_split(adds=…)` | Splits pads, additions passed apart | Replace the parameter with the stamp |
| 33 | `S/planar/low_slices.py:313` `slice_pads` (`S/planar/platform.py:394`), `:169 _free_cells`, `:197 _beyond` | Cuts lower slices after roads exist; may take ground outside the pad | Tonight: forbid ground outside the group's pad. Target: level pieces cut at mint |
| 34 | `S/planar/structures.py:1990-2075`; lpadsB channel yield `2001-2009`, `2064` | Channel cells; channel cuts additions | Delete the yield; restore "an object floor owns its footprint, channel trimmed to its rim" (#1903) for level pieces |
| 35 | `S/planar/channel_claims.py` | Channel claims | Keep |
| 36 | `S/planar/low_level.py`, `covered_cut.py`, `storey_pad.py`, `group_up.py`, `sheet_cut.py`, `landing.py`, `landing_runout.py`, `apron_shelf.py`, `level_regions.py` (G) | Older level mechanisms | Not touched tonight; each may be a seventh population; needs its own read |
| 37 | `S/planar/pad_cut.py`, `pad_blocks.py`, `pad_sliver.py`, `platform.py` (G) | Pad arrangement | Keep |
| 38 | `S/constraints/group_pads.py:79-106` | Ownership by vote through a second mint (`cluster_pad._face_map`) | Replace with the stamp |
| 39 | same, level reader (`LEVEL_DZ` 0.25, `LEVEL_CELLS_MIN` 50) | Second level reader | Follow-up: read the record's levels; changes every seat |
| 40 | `S/constraints/group_seat.py:499, 843, 923` | Seats, pins, rewrite | Keep |
| 41 | `group_seat.py:727-777` `_addition_ties` (`:870`) | Rigid ties of additions to root vertices | Delete if pins by stamp reproduce the seats; else keep and say so |
| 42 | `S/constraints/cluster_pad.py:278, 454, 692, 759` (G) | Face map, plane groups, offsets | Keep tonight (stage 1 reads them) |
| 43 | `S/constraints/free_pads.py`, `gap_follow.py`, `pad_frontage_gs.py`, `pads.py`, `platform.py`, `riser.py`, `sheet_pins.py`, `door_pad.py`, `jetway_strip.py`, `group_publish.py` (G) | Pad rows | Keep; remove `is_group_pad_ref` uses |
| 44 | `S/pipeline/connected_pavement.py` | Roads, lots, pavement as one network welded to pads | Keep; step 3 of the owner's order |
| 45 | `S/classify/pad_touch.py`, `frontage_road.py`, `pad_road_exit.py`, `facade_mint.py`, `car_lot.py`, `floor_yard.py`, `fence_yard.py`, `storey_edge.py`, `pad_sunk.py`, `ramp_runout.py`, `gap_mint.py`; `S/airport/pad_exits.py`, `group_routing.py` (G) | Roads/lots placed relative to pads | Keep |
| 46 | `S/pipeline/publication.py`, `upper_pad_publication.py`, `stage_code.py` (G) | Publication and module lists | Update lists for deleted modules |
| 47 | `S/law/structures.toml:1831-1853` | `[outline_groups]`, `pad_outline = true`, gpad keys | Delete the switch and gpad keys |

## 2. Target pipeline, and where today's code departs

1. **Pack stage.** Outline groups with terrain models left out; links split; underside levels read once into the group record, each level judged once.
2. **Classify, airside.** Unchanged; stage 1 later solves and holds it.
3. **Classify, one pad per building-class group, before any road.** Pad = group outline ∩ patch extent − airside (aprons and taxiways win). Three kinds of piece, all stamped with the group id: door pieces (walled footprints fronting airside = today's cluster roots, the only pieces stage 1 sees); the body (rest of the outline); one piece per accepted underside level, cut from the body by the record's level footprint (same-level polygons are one piece). Gate, skirt and min-area verdicts taken once per group here.
4. **Classify, roads, lots and rails.** Minted only on cells no pad piece holds; clipped and welded at piece rims and airside. Channels follow the same rule.
5. **Stage 1** (airside + door pieces), **seat rewrite** (every piece pinned at z0 + its level), **stage 2** (connected groundside network), **last stages** (run-outs, car lots, remaining ground).

| Departure today | Rows |
|---|---|
| Pads keyed by re-cut cluster, not the group | 5, 10, 13 |
| Six populations under one group, each with own footprint, level and stand-off rule | 10, 11, 14, 16, 27-29, 33 |
| Verdicts (gate, skirt, min area) per piece: part of a group's pad vanishes and roads are minted there | 12, 15 |
| Pits cut in planar after roads exist, may take ground outside the pad | 33 |
| gpads laid after roads and lots | 27-28 |
| Leftover roads listed after the fact | 20 |
| Pads re-cut after gap aprons arrive | 19 |
| Channels cut into pad additions | 34 |
| Ownership voted through a second mint; two extra level readers | 38, 39, 33 |
| Pad gate (airport only) narrower than road extent | 12, 26 |

Deleted: the four gpad modules (~1,008 lines) with `PlanarMap.group_pads`, `is_group_pad_ref`, `late_group_pads` and their tests; `absorb_leftovers`; the channel yield; `_addition_ties` (conditional); `_beyond` / `_free_cells` ground outside the pad; the `pad_outline` switch and gpad law keys. gpads minted with outline pads on: KATL 1 (53.5 m2), LGAV 0, OMDB 9 (all gated, 0 named).

Survives: cluster roots as door pieces (09-23a, 12-07d principle 1; stage 1 identical by construction); `outline_additions` geometry as the body; `_cut_back_groundside` and `connected_pavement` (already 14b); K = 4.0 m airside stand-off.

## 3. Airside, channels, tunnels, LGAV station

**Airside untouched**: stage-1 map unchanged (ribbon-free map + `base_pads` = door pieces only, `evidence.py:384-405`, `stage_one_map.py`). No body or level piece may enter it (lpadsB's attempts that did stalled LGAV stage 1 > 15-20 min vs 23-32 s). Guard: stage-1 time ≤ 2 × control, abort at 5 min. Aprons/taxiways win by `kept_off`.

**Station (owner 05:18Z witness)**, general rule, no airport-specific code:
- No slice today: the -7.29 level (652 m2) is beyond one storey (3.0 m) with no terrain/airside/connector witness, so `judge` refuses it; the rail channel then owns the floor and posts stand over it.
- Witnesses added to `judge`, in order: (1) author ground: a pack terrain model whose surface under the level footprint agrees with z0 + y within 0.5 m; (2) channel: a rail or road trench claim crossing the level footprint. Both satisfy 12-07d principle 10.
- Extent: level piece = level footprint rings ∪ footprints of the group's members whose own floor stands at that level (platforms, posts), clipped to the pad. Inside the pad by construction; `_beyond` not needed.
- Channel and roads are made after the piece: channel trimmed to the piece rim, its floor welds to the piece level there, then grades away by rail rules; roads by road rules. lpadsB channel yield removed.
- Tunnels/pits (14c): a pit or tunnel member stays in its group and becomes a level piece if the underside reader finds a floor; otherwise the root-level pad covers it (12-14a) and the road ends at the rim on both sides.
- Check how a terrain model's surface is sampled (`S/airport/terrain_model.py`).

## 4. Level and piece census (today's records; design = root + accepted levels, one piece per level)

| Airport | Building groups | Levels per group | Record pieces per group | Over 5 levels |
|---|---|---|---|---|
| KATL | 274 | 272 × 1, 2 × 2 | 272 × 1, 1 × 2, 1 × 21 | none |
| OMDB | 153 | 153 × 1 | 153 × 1 | none |
| LGAV, corrected groups | 114 | 112 × 1, 2 × 2 | 112 × 1, 1 × 7, 1 × 9 | none |
| LGAV, artifact groups (lpadsB) | 102 | 101 × 1, 1 × 4 (6 read) | 101 × 1, 1 × 13 | none accepted |

| Group | Site | Levels today | Record pieces | Design levels / pieces |
|---|---|---|---|---|
| KATL g116142 (275,015 m2) | 33.6409937,-84.4449394 | root 0.0; upper +4.35 (269 m2, airside witness) | 2 | 2 / 2 |
| KATL g124446 (92,071 m2) | 33.6403058,-84.4176808 | root 0.0; lower -11.0 (11,594 m2); refused -5.54 (122), -4.0 (2,840) | 21 | 2 / 2 |
| LGAV g7477 terminal+station | 37.9364076,23.9469394 | root 0.0 (7,141); lower -3.24 (1,240); refused -7.29 (652) | 7 | 3 / 3 with new witness |
| LGAV g4576 (corrected) | 37.9263268,23.9348466 | root -1.86 (5,628); lower -3.58 (6,908) | 9 | 2 / 2 |
| OMDB g8839 (174,545 m2) | 25.2501117,55.35872 | root; refused -3.93 (690) | 1 | 1 / 1 |

Piece count is far from level count where one level is read as many footprints (KATL g124446: 20 footprints of one level); the design merges them into one piece per level. KATL/OMDB ran without the terrain-model fix; counts may shift.

**Author's ground.** None of the three packs ships a hand-made base mesh (LGAV/OMDB overlay DSFs only; KATL an Ortho4XP tile, not sampled). Author ground is in OBJ terrain models. LGAV up-facing area binned at 0.5 m (object coords): `Trench_06.obj` 149,852 m2 in the -8.0 bin (floor -12.0 to -5.5); `Trench_01.obj` 7,430 m2 at -3.5; `Trench_02.obj` 5,184 m2 at -3.5; `Trench_00.obj` 13,474 m2 at 0. So ~3 author levels around terminal/station (ground, underpass ~-3.5, rail trench ~-8) vs the design's 3 (0.0, -3.24, -7.29); datums differ, estimate. KATL (`ORBX_A_KATL_Atlanta/GROUND`, 63 objects) and OMDB (`FLAT`) not read. Lane method: ~40 lines in `padlevel`: per outline ≥ 5,000 m2 grown 30 m, bin up-facing area of terrain/ground-class models at 0.5 m, count bins ≥ min floor area and > 0.5 m apart, print beside the record's level count.

## 5. Implementation plan: one Opus lane, ~4.5 h, from lpadsB 48a6d935f

| Time | Step | Files |
|---|---|---|
| 0:00-0:25 | Step 0: fix the replay shim (row 3). Re-run control and lpadsB replays to classify at LGAV; record the new baseline. Control and arm use the same shim. | `tools/v2_solve_replay.py` |
| 0:25-1:15 | Delete the gpad stage (rows 14, 27-31, 47), `absorb_leftovers` (row 20 → `roadsin` census by drop reason), the channel yield (row 34). Assert no road/lot cell overlaps a pad cell. | as cited |
| 1:15-2:15 | Stamp group id on every pad cell at mint; `group_pads` ownership reads the stamp, vote only as counted fallback (row 38); replace `addition_refs` / `unheld=` (rows 21, 24, 32). Delete `_addition_ties` if seats reproduce within 0.05 m, else keep and report. | `evidence.py`, `outline_cells.py`, `group_pads.py`, `group_seat.py`, `overlay.py` |
| 2:15-3:30 | Station: witnesses in `judge` (row 8); level footprint ∪ members at that level (row 7); slicer confined to the group's pad (row 33); channel trimmed to the piece rim. | `level_witness.py`, `group_record.py`, `low_slices.py`, `structures.py` |
| 3:30-4:30 | Replays KATL, LGAV, OMDB (`tools/v2_solve_replay.py --replay CAP --from classify --emit DIR --rebake-plan --verify`; captures `l2415fix/KATL.pkl`, `lb12r2/cap/LGAV.pkl`, `lb12r2/cap/OMDB.pkl`, remapped with `tools/capture_remap.py`), one at a time, niced; bars; report. | — |

If time runs short, cut the station step, not the deletions.

Tests: delete tests of removed modules; add synthetic tests for (a) terrain models left out of replay outlines, (b) one stamped pad per group, (c) a level beyond one storey accepted with author-ground or channel witness and refused without, (d) channel trimmed at a level-piece rim. Run `tools/ratchets.py dupes --near`, `unused`, `layers`, `tests/test_no_airport_specific_code.py`. Expected net ≈ -900 lines (E), tests excluded.

Bars (12-07d template):
- Airside movers ≤ 0.5 m, no new airside violation, all three airports.
- Every building-class group has exactly one pad (one stamp), one piece per accepted level; fallback-vote count reported (target 0).
- Road/lot area inside laid pads = 0 by the assert; roads inside unpadded outlines reported by drop reason.
- Seat agreement 0.05 / 0.5 m; groundside movers reported.
- LGAV station 37.9368,23.9458: -7.29 accepted, its piece covers the platforms, posts on it within 0.5 m. LGAV trench 37.9306,23.9395: channel floor within 5 % of re-baselined control. LGAV lot13e 37.9565,23.9572: pads plus graded lot.
- KATL g4721, g9314, g9347, g99712 (0.07-0.21 m contact) reported again.
- Stage-1 time ≤ 2 × control.

## 6. Risks, and what would prove this wrong

- Step 0 changes group identity on every capture taken before lgroups; old-shim controls are not comparable.
- New witnesses could accept false pits: census every newly accepted level; each must sit on a terrain model or a channel.
- gpad deletion: confirm nothing was seated on KATL's 53.5 m2 or OMDB's 9 gated candidates.
- Row-36 modules unread; any may still lay a level under a group.

Wrong if, after step 0: LGAV still shows road/lot cells inside a laid pad; door pieces alone don't hold stage 1 (airside mover > 0.5 m); a real group reads > 5 levels; trimming the channel at the piece rim reproduces the trench regression (floor area down > 5 %); confining the slicer leaves a member footprint with no ground under it.

Owner question (not blocking; plan proceeds on recommended): should a group outside the airport gate but inside the road extent get its pad? Tonight no. Recommended: yes as a measured follow-up with one extent for pads and roads (earlier OMDB trial moved a junction 1.18 m).

## 7. Not verified

Why absorbed roads or joined keys stall LGAV stage 1; whether the slicer already handles additions; row-36 modules; terrain-model sampling API; row-11 line ranges; KATL/OMDB group counts after step 0; the OMDB 1,402,469 m2 dropped piece; LGAV g7477 outline area; corrected LGAV roads inside outlines; full replay wall time with `--verify`; KATL/OMDB author-ground counts; lstation f20b3e0e3 not in lpadsB.
