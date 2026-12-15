# Pack pads beyond the airport gate: architecture review (2026-12-15, Fable scout, read-only)

TWO-ROUND-CAP-REVIEW of RULINGS 2026-12-15c after two misses (lonepad `ff7550f92`, lonepad2 `22fe798d0`). Law: 15b (+2 addenda), 15c, 12-07d, airside is king, no degradation shield, 05e/05g. Code cited at integration head `6ca173c62`; `S/` = `Ortho4XP/src/auto_patch_v2/`. (M) measured in this review on the OMDB/LGAV/KATL captures or kept replays; (G) read only; (E) estimate.

## 0. Findings

1. **The OMDB target was never pad area.** (M, `rep/OMDB_R` vs `controls/OMDB`) Of R's 1,671,538 m2 gain, 1,385,190 m2 is one cluster ring (R `building3`, 1,414,086 m2, 5,348 × 2,389 m, z −2.06..16.37, cluster unit:0#1987). In lonepad2's final map that ground is 128,069 m2 tunnel_trench, 71,648 service road, 16,780 graded strip, 4,730 junction, 3,666 apron and ~1.02 km2 bare ground inside road loops. It covers both pit rings whole (hamnen 112,972 m2, duong_2 14,255 m2). Only 21,934 m2 of that 1,402,469 m2 piece lies in a group outline with a mask. 15b (1): the pad is the group's outline; a cluster ring is not an outline.
2. **`split_links` loses the outline of every split piece.** (M) `masks_of` keeps `lab > 0` (`S/airport/outline_groups.py:427`); the split numbers pieces from `nxt = -1` (`:692`) and calls `masks_of(..., np.full(len(r), tg))` (`:713`). Every piece has an area and no mask. `group_outlines` iterates `drawn.masks` (`S/model/outline_pad.py:107`), so these groups get no outline addition, no outline stamp, nothing from lonepad2's `building_outlines`.

   | Airport | Masks before split | After, as coded | After, pieces kept | Outline lost | Of it off-gate |
   |---|---|---|---|---|---|
   | OMDB | 108 | 89 | 159 | 70 groups, 1,106,399 m2 | 471,570 m2 |
   | LGAV | 171 | 168 | 178 | 10 groups, 160,695 m2 | 8,467 m2 |
   | KATL | 785 | 784 | 788 | 4 groups, 13,756 m2 | 6,075 m2 |

   Lost: OMDB g5914 (251,031 m2), g7388 (88,972), g237 (39,034), g1811 (15,351), g7514 (13,643); LGAV g7477 terminal+station (80,079), g4576 (28,045); KATL g565 (5,470), g569 (7,627). In lonepad2 `body_beyond` returned 0 m2 for off-gate cluster pieces of 15,023, 13,352, 11,913, 5,175, 4,153 m2; R has 87,232 m2 in 20 such pieces lonepad2 lacks. lonepad's mint-cluster-piece stamp fallback (`b40b8608c`) worked around the same loss. The build calls the same function (`S/pipeline/build.py:332`). (G)
3. **Road structures are group members and take pads.** (M) g8836 (`building`): 2 rows, both in the duong_2 floor frame; outline 16,977 m2, 14,291 of it the pit ring (lonepad2 `building84`). g8842 (`building`): 1 row, `tunner_5_1.obj`; outline 4,656 m2 (`building85`). g5914 (`building`): 44 rows, 20 in the hamnen frame; its lost outline covers 112,871 of the 113,254 m2 pit. Class `pit` reads only walled plates and cut portals (`S/airport/group_record.py:254-256`, any-member `:265`). No pad shade holds an object floor (`S/geom/cluster_outline.py:183`). So finding 2 cannot be fixed alone: g5914's body would cover the hamnen pit.
4. **Structure floors can be read before classify.** (M, OMDB) `read_object_floors` (no corridor shells) + `read_portal_floors` return the same four floors as the planar stage: hamnen pit 112,441.6 m2 (22 frame rows), duong_2 pit 14,383.1 (3), hamduong deck 1,391.7 (0), tunner_5_1 portal 3,615.9 (3); 131,832 m2; 5.58 s + 0.01 s; `shell_covers` 0 at OMDB.
5. **Real OMDB ceiling.** Off-gate outline with masks restored 328,512 + 471,570 = 800,082 m2; less two cut-link groups (g6299 31,149, g6247 16,142) = 752,791; less ground class (hamnen ring 112,871, g8836 16,977, g8842 4,170) = **≤ 618,773 m2**, before airside stand-off, bank run, shades, under-minimum pieces. Head holds 38,006 m2 as door parts; lonepad2 laid +214,748.
6. **lonepad2's cause stands.** An off-gate cluster piece entered as a root is a stage-1 door piece (1,652 movers, worst 23.41 m). Additions and level pieces ungated moved 0.

## 1. The rule

- **R1, extent.** A group's pad is its outline (15b (1)), for every building-class group of the pack, split pieces included (15c). The cluster ring only sources door pieces. The gate no longer decides whether a group has a pad.
- **R2, door pieces.** A door piece is a cluster root's airport part exactly as today (`_inside_gate`, `airport_part`: `S/classify/evidence.py:1062-1063`). Stage 1 sees door pieces only (`:385-402`, `S/pipeline/stage_one_map.py:68`), so its map is unchanged by construction. The rest of the outline is the body: stage 2, kept K = 4.0 m off airside (`outline_cells.kept_off`), never gated. A fallback footprint in no pack group keeps the gate.
- **R3, the body is cut against what was kept.** Body = outline − kept door pieces − airside K − shades − other groups' pads. Today additions subtract every pre-gate root (`S/geom/outline_pads.py:207`), leaving a hole under a root the gate then drops (cover reason `root_other`: OMDB 22,116 m2).
- **R4, ground class.** A structure floor is the pack's ground (#1903): object floor, concave shell, walled pit, portal floor. No body on its footprint, its wall band, or the bank its open edge will take (`planar/bank_cut.bank_width` of its largest rise; no new number). A group whose every member row is in a floor's frame is the structure: class `pit`, no pad (g8836, g8842). A mixed group keeps identity and seat; only its pad leaves the structure (g5914).
- **R5, roots untouched this round.** The floor shade cuts bodies only. Root area over floors is reported (OMDB head 0 m2); non-zero elsewhere is a finding.
- No gate returns as a shield. Nothing names a pack, object or airport.

## 2. Consumer census (every pass reading the gate or pad membership)

| # | Where | Reads | Verdict |
|---|---|---|---|
| 1 | `S/classify/evidence.py:1013`, `:1041-1047` | gate, near, paved, clip | Keep; computed before the mint so one door callable serves rows 2 and 8 |
| 2 | `evidence.py:1049-1063` `_name` | gate on every piece, additions and level pieces too (`:1078`, `:1087`) | Change: gate for roots and fallback footprints only |
| 3 | `evidence.py:1168` `_inside_gate`; `S/classify/pad_gate_clip.py:32` `airport_part` | door verdict | Keep |
| 4 | lonepad2 `body_beyond`, `building_outlines`, `_packs` | cluster ring ∩ outlines | Do not land; R3 replaces them |
| 5 | `S/airport/outline_groups.py:495` | ground class = terrain models | Keep |
| 6 | `outline_groups.py:427`, `:692`, `:713` | split pieces' masks | Fix |
| 7 | `S/model/outline_pad.py:69-110` `group_outlines` | `drawn.masks`, record class | Keep; gains split pieces via row 6 (readers `outline_arm` `:118`, `S/classify/pad_stamp.py:100`, `tools/outline_census.py:398`) |
| 8 | `S/geom/cluster_outline.py:755` → `S/geom/outline_pads.py:189-207` | additions cut by all pre-gate roots | Change: roots pass the door first; add cover reason `ground` |
| 9 | `cluster_outline.py:183` `pad_shade_extra` (readers `evidence.py:711`, `:945`; `S/constraints/cluster_pad.py:174`; `S/planar/landing.py:355`; `S/planar/apron_shelf.py:102`) | root shades | Keep (R5) |
| 10 | `S/airport/group_record.py:248-268` `_classes` | pit ids | Add: all rows in a floor frame → `pit` |
| 11 | `evidence.py:385-402`, `:1132`; `stage_one_map.py:68` | roots vs additions | Keep; the airside invariant |
| 12 | `S/classify/roles.py:988-997`, `:1019`; `S/classify/outline_cells.py:49`, `:95`; `S/classify/gap_mint.py:142` | body cells, K off airside, `unheld=` | Keep |
| 13 | `S/classify/ribbon_mint.py:115-123` | road extent | Keep; a pad beyond it stands without roads |
| 14 | `evidence.py:496` | DSF pavement gate | Keep |
| 15 | `S/planar/build.py:870`; `S/planar/overlay.py:579` | `pad_additions` | Keep |
| 16 | `S/planar/build.py:364`; `S/planar/object_floor_cells.py:59`, `:88`; `S/planar/pit_bank.py:55` | floors cut pavement; banks stand off cells | Keep |
| 17 | `S/constraints/group_pads.py:104`, `:113`, `:265`; `S/constraints/group_seat.py` | stamp, additions, level y | Keep |
| 18 | `S/constraints/cluster_pad.py:272`, `:370`, `:617`; `S/constraints/jetway_strip.py:153` | census re-mints additions | Take lonepad2's `_pad_of` stamp hunk; census gets no door |
| 19 | `S/pipeline/build.py:463-475`, `:501` | pack-stage shades, records | Add `attach_floor_shade` before the records |
| 20 | `tools/v2_solve_replay.py:2286-2305` | replay prelude | Call the same attach |

Heightfield emittability: bodies are flat pad cells of the existing kind; no new region type.

## 3. Change list (base `6ca173c62`; one Opus lane, ≤ 2 h)

1. **S1, masks.** `outline_groups.split_links`: each split piece keeps its mask. Test: two-building view with one link → two pieces whose masks union to the parent's less the cut cells. ~+6/−2.
2. **S2, body from the outline after the door verdict.** `OutlineArm.door` (callable, piece → kept parts; `None` = whole); `outline_additions` applies it to `roots` and `owners` first; `evidence._pads` builds the door closure once from rows 1 and 3 and uses it in `_name` for roots; `_name(adds)` and level pieces take no gate; `cluster_pad.py`: lonepad2's `_pad_of` hunk only. Nothing else from `22fe798d0`. ~+30/−10.
3. **S3, ground class.** New `S/airport/floor_shade.py` `attach_floor_shade(airport, pack_objects, ocache, law)`: reads through `planar/pack_reads.held_read` with the planar stage's key; sets `Airport.floor_shade` (footprint + wall band of every floor that `owns_ground`, banked floors grown by bank width) and `Airport.floor_frame_ids`. The arm's cutters take the shade (reason `ground`). `_classes`: `ids <= floor_frame_ids` → `pit`. Called from `build.py` beside `attach_entrance_shade` and from the replay prelude. ~70 new + 15.
4. **Tests** (synthetic): S1; off-gate group with no door gets its whole outline as body and stage-1 pads unchanged; straddling root keeps its airport part as door and the rest as body; body never overlaps floor shade; two-row all-frame group is `pit`; mixed group stays `building`.
5. **Gates:** `tools/blast.py` first; `ratchets.py dupes --near`, `unused`, `layers`; `tests/test_no_airport_specific_code.py`; `tests/auto_patch_v2` once (7 pre-existing failures at base).
6. **New public symbols:** `attach_floor_shade`, `Airport.floor_shade`, `Airport.floor_frame_ids`, `OutlineArm.door`. Net source ≈ +110 (E).

Timetable: 0:00 branch + head replays at `6ca173c62`; 0:10 S1 + test, arm M (S1 only) `--pad-read` ×3; 0:30 S2 + S3 + tests; 1:05 `--pad-read` ×3; 1:20 full replays ×3 (`--emit --rebake-plan --verify`), census, card; 1:50 report. Replay evidence only (17r). If short, cut nothing from S1–S3; drop KATL's full replay last.

## 4. Acceptance bars (12-07d; control = `frames/lonepad/controls/*`, head = `6ca173c62` replay)

1. **Scorecard.** Record card WORSE ≤ head (LGAV 0, OMDB 0, KATL 4: g4721, g9314, g9347, g99712). Witness: OMDB g7514 (13,643 m2, off-gate) has its pad, contact within 0.5 m.
2. **Airside.** Solve-owned movers ≤ 0.5 m vs control. No new airside violation (no runway/taxi/apron family row with excess > 0.05 m where head has none). Census airside law-true rows ≤ head (817faa881: 5,421 / 981 / 16,859). Row-side strip and structure movers ≤ head. Stage 1: `pads_main` = head (OMDB 81); `pad_trimmed_by_runway_taxi_m2` = head (OMDB 12.0). Stage-1 wall ≤ 2 × control.
3. **Seat agreement** per group 0.05 m (airside contact) / 0.5 m (other); `pads_voted` 0.
4. **Reported, not gated:** groundside movers > 0.05 / > 0.5 m; roads in pads; `pit_bank_clipped` vs head; tunnel_trench area within 1 % of head (OMDB 131,640; LGAV 213,716); root area over floor shade; each body pinned > one storey (3.0 m) from the DEM under it (principle 10: listed).
5. **Coverage.** Building-class groups without an outline = 0 (head OMDB 67, LGAV 10, KATL 4). Pad cells over floor shade = 0 m2. `outline_cover_m2` sums to the outline total, no `root_other` under a dropped root. OMDB off-gate pad ≥ 90 % of (618,773 less itemised airside/ground/shade/apart/under-minimum m2); LGAV ≥ head +44,571; KATL ≥ head +8,969.
6. Object-count counter (12-07b) unchanged. Arm M reported beside the final arm.

`drawn_gate.py --site` (integration, one build per airport, `--pack-copy`, `--against` control):
- LGAV: `station=37.9368,23.9458 stationpit=37.9351,23.9429 trench=37.9306,23.9395 lot13e=37.9565,23.9572 g7477=37.937254,23.947753 g4576=37.922104,23.930033 g4365=37.911034,23.920921`
- OMDB: `strip=25.23391,55.38380 taxiF=25.22957,55.39445 pit=25.24465,55.35624 trenchD=25.2444,55.3571 hamnen=25.2443373,55.3620524 tunner=25.2431232,55.3640028 concD=25.257131,55.340404 g7419=25.2580713,55.3385803 g8178=25.2475001,55.3508474 g7514=25.251007,55.344195 g5914=25.244883,55.359715 g1811=25.22967,55.391627 g6510=25.256256,55.339876`
- KATL: `g4721=33.6332811,-84.4544232 g9314=33.6233375,-84.4322807 g99712=33.652925,-84.4161068 strip=33.63611845875,-84.4539027545 g565=33.658336,-84.422212`

## 5. Build-time impact

One object-floor read moves to the pack stage (OMDB 5.58 s; `pack_reads.py:198` ~16 s at KMCI); net 0 where the planar pass reuses the held read (store key unverified; worst case one extra read per build). ~70 more outline polygons at OMDB in a 79 s classify. Stage 1 unchanged. Lane reports stage-1 and classify wall vs head.

## 6. Risks

1. In-gate bodies appear for restored split groups (LGAV 152,228 m2 in-gate incl. terminal/station; OMDB 634,829 m2); airside protected by R2 and K but unmeasured. Watch LGAV trench and station; arm M isolates it.
2. g5914's remaining body (~138,000 m2) pinned at one level (z0 3.339) across a road system; bar 4 lists it.
3. Pack-stage floor read not yet proven outside the planar stage.
4. Census re-mints additions without the door (row 18): if `pad_cluster_mismatch` or `pads_voted` rises, report; do not paper over.
5. Class `pit` for g8836, g8842 removes two group seats (OMDB 153 → 151).

**Wrong if:** stage-1 `pads_main` changes; a body touches a floor shade; arm M alone moves airside; planar floors differ from pack-stage floors.

## 7. Not verified

Head numbers at `6ca173c62`; floors and root-over-floor area at LGAV/KATL; why `big_roads:-4215` exists only in lonepad2; split of lonepad2's +1,710 rows; `held_read` store key; classes of g6299/g6247; bank width per floor; LGAV `lot13e` after the fix; whether the build path shows the same mask loss.

## 8. Owner questions (plan proceeds on the recommended answer)

1. Mixed building + road-structure group (OMDB g5914): recommended — one group; its pad leaves the structure's floor, walls and bank.
2. A pack's at-grade road bodies inside a building group's outline are pad under 15b: recommended — lay them; list any body > one storey from the ground.
3. A cluster the pad-admission gate refuses (no building evidence; OMDB 14) still gets its outline as pad: recommended — keep, per 15c "every group".
