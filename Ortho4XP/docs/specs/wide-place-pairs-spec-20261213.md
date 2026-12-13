# Wide unclear pavement as pairs, not as a face cut (STEP U2, 2026-12-13)

RULINGS 2026-12-12o (3)-(9). Replaces the failed first attempt (lunclear 92ba63885). Master decision: a mapped road's own ribbon through a wide place keeps road law (12-12o (3)); only the pack pavement beside it is the sheet.

TWO-ROUND-CAP-REVIEW result: STEP U (RULINGS 2026-12-12o (3)-(9)), round 1 = lunclear 92ba63885
SRC = /Users/noah/XPTerrainBuilder/.claude/worktrees/lhrail/Ortho4XP/src/auto_patch_v2 (branch lunclear). F = /Users/noah/XPTerrainBuilderData/.harness/frames. My files: F/lunclearrev/.

VERDICT. The miss comes from one design choice: turning the wide place into a `parking_lot` FACE cut at classification. That role is read by passes the lane never listed. The fix is to drop the cut and price the place as PAIRS on the map, between the stages, the way `pipeline/lot_neck` already does the mirror case (a narrow part of a lot priced as road).

Q1. THE PASS IS THE JOINT FILTER, `SRC/pipeline/shapes.py:123-150` (`apply_joints`, the straddle test at :142). Proof (F/lunclearrev/trace.py, prefix only on 92ba63885, no solve; trace.log):
- 13,039 pairs are generated on the 77 wide faces. All 13,039 survive each of the 16 post-passes (door pad, walled plate, edge deck x2, wall ramps, water, seam, riser, yard, datums, EAT, run-out, kerb wall, public road, steep, bridge span).
- After `apply_joints`: 12,973. Lost 66 = 3 ring edges + 63 chords, the lane's numbers. All 66 have two different shape labels on their two vertices (q1.py).
- By face: objpav99 f884 47, objpav74 f2012 7, objpav99 f430 4, objpav8 f465 4, objpav394 f1259 4.
- Place 9: v22422 is shape 7, v22423 is shape 2; joint 2 (32.0 m, roles parking_lot|service_road) at 30.119774, 31.409287.
- Shape stage, control -> lunclear: 66 shapes / 7,386 vertices / 6 joints 78 m / 4 joint edges -> 69 / 7,801 / 11 joints 285 m / 8 edges. The filter drops 182 `roads` rows and 49 ceiling twins. The lane's "excluded by its count" was wrong.
- Why: a road between two shapes is unlabelled and ramps (`SRC/planar/shapes.py:397-415`, cross-section family only). A `parking_lot` face falls to "any other vertex takes the pavement's label" (:36-43) and keeps the 08k joint, so a step there is lawful to the filter.
- Two more effects of the same role swap, read from the logs only: follower pass 8,157 -> 8,526 vertices (the place is solved after stage 2, against 12-12c (1); `SRC/model/lot_ground.py:24-40, :99`), and neck rows 452 -> 1,191 (`SRC/pipeline/lot_neck.py:162` re-prices its narrow parts as road again).

Q2. THE PLACE SHOULD READ THE CHORD AT THE LOT CAP; NO READER NEEDS THE FRAMES THERE. `SRC/constraints/roads.py:339` puts lots and `groundside_pavement` in the loop and :381-383 reads the frame with no role test. Frames exist only on cross-section-family vertices (`SRC/airport/road_ramp.py:124-129, :755-757`), so a lot's rim carries its roads' frames. Verify and census do not read frames on such faces (`SRC/verify/within.py:361, :479`; `tools/check_grade.py:2544`), so the generator alone is out of step. HECA counts (an1.py q2, an1.txt):

| face class | two routes, no row | of them over the role cap as built in the control | one route, box looser than chord | over cap |
|---|---|---|---|---|
| the lane's 77 wide faces | 2,299 (lane: 2,291) | 89 | 380 | 18 |
| other `parking_lot` | 4,858 | 213 | 425 | 144 |
| `groundside_pavement` | 6,729 | 40 | 1,128 | 62 |
| `groundside_pavement` default road | 1,150 | 0 | 417 | 0 |

Worst on a true lot: 53.7 % over 7.0 m, gap:338, 30.110855, 31.394715. Frame users elsewhere (`public_road_release.py:181, :320`, `emit/road_join.py:146`, publication :771) act on road faces. The general one-line fix (`if frame and f.role in roads`) is a law change on every lot at every airport: NOT in this lane. Record it with these numbers.

Q3. THE DERIVATION SITE IS THE MAP STAGE 2 SOLVES, on the union of connected road-graded pack pavement. Classification cannot see what the map draws once the pads are taken out, and paging is gone in a union. On the lunclear-tree map (an1.py q3): the union's opening at 25 m covers all ten places, 10/10; the lane's nearest wide face is 54, 155, 16, 99 and 90 m from places 1, 2, 3, 4, 10.
- Pack pavement only (mapped-road ribbons out): 777 faces, 85 bodies, 333,879 m2, 1,068 vertices (largest body 101), about 16,500 pairs whose chord stays inside.
- Body areas at places 1-10: 10,128; 7,737; 9,230; 5,783; 4,987; 5,296; 4,540; 4,435; 30,702; 3,564 m2. Places 2, 3, 6, 9 span 2-3 pages.
- With ribbons in: 135 bodies, 593,481 m2. Do not use; it makes sheets of ordinary junctions.

CONSUMER CENSUS of the new region (RULINGS 2026-08-30l):
| reader | takes | change |
|---|---|---|
| `pipeline/wide_place.wide_rows` (new) | bodies, their vertices | mints and re-prices |
| `pad_road_reach.wide_place_reach` | a body's vertex set | re-key from faces |
| `pad_road_reach.pad_grade_release` :328 | a record's vertices | accept a `vertices` key |
| `pad_road_reach.pavement_windows` :100 | the rows, as hard chords | none |
| `connected_pavement.join_pavement` :199, `empty_windows` :269, `_lines` | `rep["wide"]` | call, report, flag (7) |
| hard set, `law/emit.toml:940` | head "rulesets.common.pavement_max_grade ceiling, connected pavement" (exists) | none |
| ceiling, pavement cap, joint filter, stage 1 | not reached: rows are minted after the prefix | none |
| `lot_follow.lot_follow_rewrite` :120, `lot_neck.neck_release` :162 | stage-2 set on default-road followers | check the rows survive and are not re-priced |
| `car_lot_stage.carry_published` :84 | pair list by XY | carry to the late map |
| publication :771 -> `emit/osm_adapter.py:158` -> `check_grade_lib/context.py:236` | pair bounds | publish |
| `verify/within.py:479-495`, `check_grade.py:2544` | a published bound wins over the frame | 1-2 lines each |
| `roads.road_within_shape`, road_ramp, public_road_release, contiguity, planar/shapes, lot_ground, lot_neck | nothing: faces keep their role | none |

Q4. ACCEPTABLE IN KIND, NOT A LEAK OF THE CUT; THE COUNT IS ONLY PARTLY PROVEN. The stage-1 map on 92ba63885 has 1,984 faces, 0 wide, 38,327 vertices, the control's 38,327. The difference is change A (`roads.py` ring edge between two routes -> road cap): on the stage-1 map 184 such edges with no airside foot change reading, 229 keep the same row, and 55 with an airside foot are guarded. That gives 184 of the 207 directly; the other 23 and the 20 extra are probably ceiling twins, not itemised. The full map does change: 76,611 -> 76,740 vertices, unmapped 727 -> 791. In the spec below the prefix is untouched, so the bar becomes 0 / 0.

Q5. SIMPLER FORMULATION: YES. A wide body is a set of map vertices. Between the stages, every pair of its vertices whose chord stays inside is one hard 5 % row; rows are raised toward 10 % only where the windows prove 5 % cannot join the fixed holders; what 10 % cannot join is the existing empty-window flag. No cut, no role change, no stage-1 mechanism. It is the owner's rule read literally.

SPEC U2, one fresh Opus lane (high), from 62287effe or the merged head
1. NEW `SRC/pipeline/wide_place.py` (sibling of `lot_neck.py`; reuse `classify/neck` `_dilated`/`_polygonal` and `constraints/geometry.face_cover`/`pairs_outside`, no copies):
 - `wide_bodies(pm, law)`: U = faces of `gap_follow.connected_pavement(pm, law)` with role in `tables.road_family_roles` minus `parking_lot`, not `is_osm_ribbon_ref`, not user-classed. Bodies = parts of the opening of U by `service.free_max_width_m` over `cells.min_area_m2`. Members: U vertices within tolerance of a body.
 - `wide_rows(pm, law, cs, fixed, stubs)`: for each body and each member pair with chord inside and d >= `identity.min_distinct_spacing_m`: drop the `roads`, ceiling-twin and fallback Diffs on that pair, mint one Diff at `cap_of(law, "parking_lot")` under the existing connected-pavement head. One fixed foot: one-way. Two fixed feet or a stub vertex: no row.
 - `wide_pair_bounds(pm)` for the publication.
2. `pipeline/connected_pavement.join_pavement`: call `wide_rows` right after `_ranked_under_roads`; pass `wide_place_reach` records into the existing `pad_grade_release` call; store pairs and grades in `rep["wide"]`; one `_lines` line per released body.
3. `constraints/pad_road_reach.py`: keep `wide_place_reach` from the lunclear diff, re-keyed to bodies. Its line between the two caps never understates (the shortfall is convex in the cap). It must take the same chord list as the windows.
4. Publish through the `lot_neck_pairs` record shape; `with_released_roads` and `carry_published` carry the pairs; both readers take a published bound before the frame.
5. `stage_code.CODE_MODULES`: key the new module in "solve late_cut late_solve" and the publication stage. The lunclear diff added `classify/wide_place.py` with no key.
DELETE from the lunclear diff: `classify/wide_place.py`; in `classify/neck.py` `wide_places`, `_standing`, `_to_corner`, the `_split` refactor; `classify/roles.py` `whole_pages`; both `stage_one_map.py` hunks; `planar/build.py`, `planar/overlay.py`, `Face.wide_place`; the `lot_ground.py` hunk; the `_lot_targets` hunk; the old tests. Change A (`roads.py` `stage_one_rings`, `within.py`, `check_grade.py`) leaves this lane: it is a separate law change, and 214 of its rows carry a contiguity cap under 2 %. `rim-cap-untested.patch` stays out.
SHARED WITH lramps (ce7f7f24a): `join_pavement` and `_lines` (both insert between lines 205-250; lramps adds `rep["feet"]`, `foot_rows`, `foot_chords`, `foot_ceiling`); `pavement_windows` (both call, neither edits; foot chords must reach `wide_place_reach`); `gap_follow.connected_pavement` (both call; if S5 widens it, U follows); the `CODE_MODULES` "solve" tuple (textual conflict); `pad_grade_release` (U2 edits, lramps does not).

OFFLINE GATES, before any replay (prefix about 10 min, about 17 GB; unit tests):
- G1, cause 2: prefix log identical to the control: 66 shapes, 7,386 vertices, 6 joints 78 m, 4 joint edges; follower pass 8,157 followers and 452 neck rows. Every minted pair is in the set handed to stage 2 (trace.py's test, lost = 0).
- G2, cause 1: per body, minted pairs = inside-chord pairs (HECA about 16,500), 0 pairs without a row, 0 `roads` or `road_cross_section` Diff left between two members.
- G3, cause 3: bodies cover the ten places 10/10, areas within 5 % of the list above.
- G4: stage-1 report equals the control ({vertices 38,327, full 76,611, unmapped 727}); stage-1 rows 0 left, 0 came.
BARS on the HECA replay against F/lallpave3/m/HECA graded.json, then LGAV:
- Every member pair with chord inside its body: at most 5.0 %, or at most the body's released grade, itself at most 10.0 %. Anything over is in the empty-window list with both holders.
- No release expected at places 3, 4, 7, 10 (control needs 2.0, 2.6, 0.4, 1.3 %). Releases expected at 1, 2, 5, 6, 9 (5.4, 5.5, 6.1, 8.5, 6.6 %). Place 8 at 10.0 % or flagged (1.67 m over 17 m between airside contacts).
- Named pairs: place 9 v22422-v22423 (7.3 m, was 14.9 %) and place 3's 7 m pair (was 10.8 %) within their body's grade.
- No new road step over 0.5 m, none worse by 0.1 m. Airside 0 vertices moved over 1 cm. Relaxed rows at most 570. Empty windows at most the control's 18, each listed.
- Per body, median |z - DEM| not up by more than 0.5 m; list those over 0.1 m.
- Whole HECA build within the +5 % budget (1,881 s base, 1.96 % spent).
- LGAV: bodies only on the two wide default-road sheets (7,462 m2 by the lane's count), 0 releases, 0 new empty windows, levels under TWY H and K unchanged, no new step over 0.5 m.
COST: about 150 lines new file, about 60 elsewhere, about 120 tests; about 330 of the lunclear diff's 441 added lines go. About +16,500 rows at HECA (0.8 % of 2.0 M). No prefix change.
TESTS, `tests/auto_patch_v2/test_wide_place1212.py` rewritten:
- two 15 m pages side by side give one body, each alone none; a page with its pad removed;
- a plaza with four arms on four routes: every inside pair has one 5 % row, no cross-section row left, arm rows untouched;
- a concave body: a chord that leaves it has no row; a fixed foot is one-way; a stub is skipped;
- two holders 8 % apart are released between 8 and 10 %; 12 % apart gives the cap plus an empty-window record;
- no body: `join_pavement` returns the set unchanged; the published bound round-trips through verify (4 % passes on a road face, 6 % fails).
Also: the stage_code closure twin, `test_no_airport_specific_code`, the CI registry gates. No new number: 25 m, 5 %, 10 % and the head all exist.

NOT VERIFIED
- Any solve: feasibility of hard 5 % rows against the 2 % mouth sections and ramp ceilings, the bars, the time.
- LGAV: no map read; its numbers are the lane's count.
- The 23 + 20 stage-1 rows of Q4 beyond the 184; the 18 airside vertices unmatched each way in the lane's comparison.
- The follower-pass and neck-row causes: log counts only, no row trace.
- Whether the over-cap pairs on true lots (213) are declared steps, and what verify and census say about them.
- Control joints inside bodies; `lot_follow` and `neck_release` on default-road followers carrying the new rows.
- The build's publication order for a carried field (read `carry_published` only). How a user-classed page is marked on a face (no mark found).
- Body counts come from the lunclear-tree map; a clean tree will give slightly fewer vertices.
- The sibling review's text was not read.

OWNER QUESTIONS: none. For the master: (a) a mapped road's own ribbon through a wide place keeps road law (12-12o (3)) and only the pack pavement beside it is the sheet, against 10-14a (2) "a road inside a lot is the lot"; reversible. (b) Schedule the Q2 lot fix and change A as separate lanes.

Process: the lane's pickles were gone, so the Q1 proof needed one prefix-only run on the lhrail tree (9 min 41 s, 17 GB, through `O4_Machine_Jobs.admit`, bytecode off, tree clean after). That is heavier than "small offline reads". F/lunclearrev/p.pkl (505 MB) is kept for re-reads; delete it when done.
