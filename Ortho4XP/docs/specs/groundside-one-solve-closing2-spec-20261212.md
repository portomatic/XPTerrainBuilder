# Groundside all-pavement one solve: two-round-cap review and closing spec (lallpave3)

Review of lane lallpave (stopped at F1) and lallpave2 (I1 af6190822, I2 0e56f4532) at HECA, 2026-12-12.
Code read: worktree `/Users/noah/XPTerrainBuilder/.claude/worktrees/lallpave` at 0e56f4532 (paths below are under its `Ortho4XP/`).
Spec reviewed: `docs/specs/groundside-all-pavement-one-solve-spec-20261212.md`. Law: RULINGS 2026-12-12a..o.
Evidence: `/Users/noah/XPTerrainBuilderData/.harness/frames/lallpave3rev/evidence/` (logs, step reports, scripts, the scratch-code diffs `armA.diff`, `armB.diff`, `armC.diff`).
Nothing in any worktree was changed. Three stage-2 replays of HECA were run from scratch copies (the limit).

## 1. Verdict

1. The one-solve architecture is sound. Four of the five claimed defects are located, and three are closed by small changes proved on replay: with them all 15 sites pass against the control, the lag settles to 0.108 m (control 0.494 m), and the last feasibility check relaxes 34 rows (I2: 36).
2. The lane's lead diagnosis (claim A, the 537 joints) is wrong as a cause: removing the joints changes one site (T2glass) and nothing else, to two decimals.
3. The owner's intersection (-1219 / -3964) is not closed and is not infeasible. It is a law question, not a solver defect: the T3 pad (101.60 m) now lifts ground-level roads and lots by up to 15 m, and that lifted pavement meets a terrain-level stub and run-out 2.9 m away. One owner answer is needed (section 7, Q1).

## 2. What was run

All replays: capture `lhecactl/HECA.pkl`, `tools/v2_solve_replay.py --replay … --from classify --gap-free --solved-out`, then `--late-from … --emit --rebake-plan`, `tools/harness/census.py`, `tools/harness/roadstep.py` at the 14 sites of `frames/lgfr7/sites.txt` plus `B125=30.122269,31.406552,80` and `ALL=30.1150,31.4050,9000` (my own ALL window: 14,542 road runs against the lane's 11,056, but it reproduces control 37 / 18 and I2 31 / 10).

| | control int625 | I2 0e56f4532 | arm A | arm B | arm C |
|---|---|---|---|---|---|
| change | - | - | pack pieces mint no shape label | A + contact rows two-way against variables + stub runs on a pad rim are no stubs + run-out side meets + run-out ceiling raised to its window floor | B without the side meets, lots and pieces capped at 10 % instead of 5 % (probe of 12-12o (6)) |
| base shapes / joints | 66 / 6 | 492 / 537 | 66 / 6 | 66 / 6 | 66 / 6 |
| ways over 0.5 m / over 1 m | 37 / 18 | 31 / 10 | 31 / 10 | 32 / 9 | 31 / 10 |
| off-road steps over 1 m | 125 | 79 | 76 | 75 | 76 |
| site misses against control | - | T2glass, PHfore, OBasph3N | PHfore, OBasph3N | none | none |
| -1219 at the owner's intersection | <= 0.5 | 1.55 | 1.55 | 1.15 | 1.23 |
| -3964 | <= 0.5 | 1.38 | 1.38 (now at 30.115277, 31.396806) | 0.64 | 1.10 |
| census ADJUDICATED | 8,134 | 5,377 | 5,348 | 5,355 | 5,372 |
| lag: worst leader move, rows unsettled | 0.494 m, 3,383 of 51,913 | 1.347 m, 2,438 of 51,113 | 1.347 m, 3,034 of 54,264 | 0.108 m, 188 of 31,014 | 0.108 m, 184 of 31,014 |
| last feasibility LP: rows relaxed | 40 | 36 | 37 | 34 | 28 |
| stage 2 active-set rounds | 948 | 1,215 | 1,147 | 997 | 934 |
| `solve clock stage2` total | 43.38 s | 79.92 s | 75.14 s | 65.86 s | 61.14 s |
| "stage 2 … s" line | 52.99 s | 95.36 s | 91.71 s | 79.89 s | 74.27 s |

Times are single background runs under my wrapper (QP trace on); they are not timings. The brief's "79.9 s against control 53.0" mixes two log lines: 79.92 is `solve clock stage2` (control 43.38), 52.99 is the "stage 2 … s" line (I2 95.36).

## 3. Findings on the five claims

### A. Joints (537 / 19,242 m against 6 / 75 m)

The counts are confirmed (frames `base.log`). My prefix dump of the I2 problem counts `joint_filter` 44,013 rows withdrawn (roads 31,669, pavement_ceiling 9,100, road_ramp 2,980, zones 98, groundside_frontage 58, groundside_ramp 40, pavement_road_cap 28, taxi 21) and 3,167 bands; 530 of the 537 joints touch a piece's shape, 503 lie between two pieces. Cause: `planar/shape_parts.py:32 label_gap_parts` mints one label per pack piece, and the pieces are now in the base map. In the control the same labels existed only in the late stage (late `shapes (08k)`: 523 shapes, 602 joints).

Intervention (arm A, one line: `label_gap_parts` returns `{}`): shapes 66, joints 6, as the control's base. Result: T2glass passes (0.23 -> 0.11; I2 1.38). Every other number on the list is the same as I2 to two decimals: -1219 1.55, -3964 1.38, -20348 0.74, -1390 0.69, -1283 0.68, -20603 0.55, -20276 0.51; PHfore and OBasph3N still miss. Stage 2 rounds 1,215 -> 1,147. The 537 published `terrace_joints` bought no census forgiveness: ADJUDICATED 5,377 with them, 5,348 without.

So A explains T2glass and about 70 QP rounds. It does not explain PHfore, OBasph3N, the owner's intersection, or any of the five new steps. The fix is still right and is a deletion (section 4, S1). The lane's wider variant ("groundside gets no label") was not tested and is not needed.

### B. -1219 and -3964 at 30.115332, 31.396764

The claim as stated ("building5 101.60 against the ceiling of `runout:building5/landing2`, 2.11 m short at 10 %") is not an infeasibility proof. Measured on arm A's saved solve:

- One fixed holder only: `building5` at 101.60 m. The lot `dsf:pol10` takes its floor (92.2 to 93.5 m at the intersection, ground 86.3 to 87.2 m) through the pack piece `gap:406` and the entering road `small_roads:-3982`, held to the pad at 30.114685, 31.395959 where the pad stands 15.06 m over their ground. The big face of pol10 (291 vertices) has no touch of its own; only its 14-vertex face at 30.11136, 31.39238 touches building5 (7 contacts within 1.17 m). The hold is a real geometric touch (allowance 0.01 m), so 12-12n does not remove it.
- The other side is not a fixed holder. It is terrain: the run-out strip of landing2 (hard ceiling 90.84 m at v40244, the design profile down to the ground, `constraints/ramp_runout.py:344 landing_runout_rows`) and the dead-end stub `small_roads:-19324` (12-12h: target 89.20, ceiling 89.70).
- The two families are 2.9 m apart across the run-out's own side collar (a 1:3 bank face). The network does not join them: no contact row, and the windows of both are non-empty (pol10 floor 92.24, strip 88.12 to 115.06). The saved solve has pol10 at 93.71 and the stub at 88.96: 4.75 m across 2.92 m. The control had all of them between 88.3 and 89.8 m.
- Joined along the network, the grade needed from the pad to the stub's ceiling is (101.60 - 89.70) / 186 m = 6.4 %, to the run-out's ceiling 5.7 to 6.3 %: over the 5 % sheet, under the 10 % road limit. That is the case 12-12o (6) describes. 12-12o is not built in I2.

Spec section 2.9 does not make the ceiling yield: it removes `platform_collar bank` / `rim` rows on road ring vertices and says nothing about the run-out's ceiling.

Interventions:
- Arm B (run-out ceilings raised to their own window floor: 17 ceilings, worst 4.97 m; plus 110 meets rows across run-out side collars): the collar step falls 4.75 -> 2.21 m, -1219 1.55 -> 1.15, -3964 1.38 -> 0.64. It opens -19324 at 0.98, and 58 meets rows are relaxed, worst 4.23 m (a road beside a run-out at another level only passes it). The side meets are too broad. The ceiling raise was not tested alone.
- Arm C (lots and pieces at the road limit, no side meets; final -1219 1.23, -3964 1.10): the hard floor falls to 83.6 to 85.9 m, yet pol10 stays at 92.7 to 93.6 m and the collar step is 3.73 m in the base solve. The lift is not carried by the 5 % cap. It is carried by the road targets that `pipeline/connected_pavement.py:179 join_pavement` raises at the design grade (`built = pavement_windows(…, grade, …)`, then `raise_targets`): -1219 target 95.33, -3964 94.97, each with a hard ceiling 0.5 m above.

Size of the lift at T3 (arm A): 155 roads lifted more than 0.5 m, worst +15.01 m over the ground (`small_roads:-3982`), `big_roads:-1219` +12.52 m; 211 of 264 holds on a pad of record stand more than 3 m over the held vertex's ground, 100 more than 6 m; 2,967 network vertices have a floor more than 3 m over their ground. Offline (`evidence/scripts/w2.py`, `w3.py`, no solve): dropping the 156 holds that are over a storey and on no road vertex changes the floor at the intersection by 0.05 m; dropping all 211 holds over a storey lowers it by 1.11 m only (92.24 -> 91.13, holder still building5, run 211 m). The lift is carried mainly by roads and lots that share the pad's own rim vertices, not by the holds across the stand-off.

Conclusion: neither "<= 0.5 m" nor "infeasible" is shown. A new owner ruling is needed, but not the one asked: not "may the ceiling yield" (it may, 12-12i (1) and 12-12n (2) cover it) but what happens where pavement lifted by a pad meets a terrain-level stub or run-out (Q1).

### C. building131 (PHfore, OBasph3N, -20603)

A level exists against the fixed holders: the touching vertices' windows intersect to 68.82 .. 83.75 m. The conflict is between two derived rows, neither a fixed holder:
- the dead-end-stub floor of `small_roads:-18901` (12-12h, written by `constraints/road_ramp.py:1390 raise_targets`: band 77.71 .. 78.71 m at 30.125858, 31.405307), 1.1 to 1.6 m from the pad's rim vertex v27763, which holds the flat pad at 77.59 or higher;
- the ramp ceilings of the other roads and pieces at the served level 76.77 + 0.5 = 77.27 m (-20603, -16317, gap:244, gap:197, gap:148).
The gap is 0.33 m, the lane's "worst 0.33 m". `constraints/free_pads.py:93 served_levels` takes the median road target and does not see the stub floor.

Cause: `airport/pad_exits.py:253 road_touch` calls a run a stub unless its centreline crosses a pad or its free end is within reach of one. The ribbon of -18901 shares a rim vertex with the pad but its centreline does not cross it. The function's own rule is "unless that run enters a pad: it is the pad's road".

Intervention (arm B): a run whose ribbon shares a vertex with a pad's rim is not a stub. Five runs change (-21036, -20986, -20495, -18901, -14601). building131 solves at 76.51 m with 0 relaxed rows naming it (was 15, worst 0.335 m). PHfore 0.55 -> 0.17 and OBasph3N 0.55 -> 0.11 pass; PrivHallSW 0.44 -> 0.12; -20603 leaves the list.

### D. Lag not settled (1.347 m at 30.111414, 31.391617)

It is a loop of one-way rows, as suspected. The follower v40849 (road vertex of `runout:building5/landing4`) follows v40366 (the run-out's own collar, weight 96.6 %) by `roads.groundside_road airside contact`, and the `platform_collar bank` row of v40366 follows v40849. Neither is a stage-1 vertex.
Whole problem (I2 prefix): 66,518 one-way rows; 121 loops of one-way rows over 248 vertices, 115 of them of `airside contact` rows alone (road against piece or road, for example `gap:90` with `small_roads:-19839`). 12,058 of the 13,569 `PlanarMap.road_contact_edge` entries have a leader on no airside-stage face (building 5,244, lot and road 4,681, lot 740, collar about 550). The row is written one-way so that "a road can never lift or sink the pavement it meets" (`constraints/road_ramp.py:162 road_contact_rows`); against a variable of the same stage that reason does not hold.

Intervention (arm B): a contact row with any leader that stage 2 solves is read two-way (23,250 rows). Lag: worst move 1.347 -> 0.108 m, unsettled rows 3,034 -> 188 of 31,014. Still "not settled" by the 0.01 m test, as the control is (0.494 m). Stage 2 rounds 1,147 -> 997.
Not verified: the loop count on the control's code.

### E. Stage 2 time

Neither single cause. Measured:
- Torn rows (A): 1,215 -> 1,147 rounds; the cold QP ends at 305 rounds "optimal" instead of the 400-round cap.
- Lag loops (D): 1,147 -> 997 rounds (control 948).
- The exit test is not the cause. In arm B's cold QP (292 rounds) the iterate at round 100 still differs from the final one by more than 1 cm on 3,032 columns and by up to 5.61 m; at round 200 on 1,187 columns, up to 4.69 m. The tail is real movement, so a looser `qp_rel_tol` would change the surface.
- What remains is size: 60,190 unknowns against 53,866, and 66 ms per round against 46 ms (`solve clock stage2` total / rounds). The follow pass did not shrink (control 7.04 s, arm B 10.85 s).
`solve clock stage2`: control 43.38, I2 79.92, arm B 65.86, arm C 61.14 s (single runs, not timings). The spec's STOP of 65 s needs a foreground `ab-time` measurement on the lane's build; I did not time anything.

### The other new steps

- -1283 (0.68) and -1390 (0.69): the road passes the collar of `building5/landing12` / `landing11` 1.5 to 3.8 m from the landing, 1.9 to 2.3 m below it in the base solve, in every arm. Not root-caused. Same family as B (a road at another level beside a T3 landing).
- -20348 (0.74, lot `dsf:objpav360#0` / `pav48`) and -20276 (0.51, `gap:29` / `route0`): no steep pair in the base solve near either; the step appears after the late stage. Not root-caused.
- Arm B adds -19324 0.98 (its side meets; absent in arm C). -20274 reads 0.61 in arms B and C (control 1.11, arm A <= 0.5).

## 4. Closing spec for one Opus lane

Scope: `src/auto_patch_v2` only, the files named. No airport-specific rule, no new number. Order matters: each step has an offline check that must fail before the change and pass after, before any solve.

### S1. Pack pieces mint no shape label (deletion)

- Delete `planar/shape_parts.py` (`label_gap_parts`, `part_shape_of_face`) and its two calls at `planar/shapes.py:915` and `:932`; delete `model/planar.py:1466 shares_gap_part` and its reads at `planar/shapes.py:581` (`straddles`) and `planar/shape_airside.py:167`.
- Leave `planar/shapes.py:777 _gap_joints` and `planar/shape_pad_corner.py` in place; at HECA they then mint 0 joints. Remove them only if `tools/ratchets.py unused` and the OMDB replay show no producer.
- Tests: `tests/auto_patch_v2/test_shape_parts.py` goes with the file; `test_padgap883.py`, `test_lotjoint253.py`, `test_v2shapes.py`, `test_apronjoint189.py` are re-read for piece-label assumptions.
- Offline check: on the HECA prefix (`tools/v2_solve_replay.py --replay … --from classify` up to the shape stage), base `shapes (08k)` reads 66 shapes, 6 joints, 75 m; `joint_filter` withdraws fewer than 1,000 rows (I2: 44,013).

### S2. A road contact row is one-way only against levels the stage holds constant

- In `pipeline/connected_pavement.py join_pavement`, after `rep["followers"]` is known: every `Linear` with ruling `road_ramp.CONTACT_RULING` and a `follows` whose leader terms are not all in `fixed` less the free-pad followers loses `follows` (it is then a two-way row at the same weight). One helper in that file; the build and the replay both call `join_pavement`, so there is no twin.
- Do not trim `road_contact_edge` at its derivation (`airport/road_ramp.py:2792`) in this lane: `constraints/frontage_ramp.py:152-184` reads the same channel, and whether every lot or piece contact is covered by a `gap_follow` meets row was not checked.
- Offline check: `evidence/scripts/d2.py` on the prefix problem: loops of one-way rows 121 -> at most 6 (the 4 `road_ribbon airside follower` against `pavement_max_grade ceiling` loops and the mixed ones remain; name them in the report).

### S3. A run that shares a pad's rim is the pad's road, not a stub

- In `airport/pad_exits.py road_touch`, at the derivation of `on_stub`: a stub run with a ribbon vertex on a rim vertex of a pad block (the same `faces` set the function already builds) is skipped, exactly as a run whose centreline crosses the pad.
- Readers of `RoadTouch.stubs` (consumer table, section 5): `join_pavement` (windows, `raise_targets`), `pavement_windows`. None needs a change.
- Offline check: `evidence/scripts/c1.py` logic on the rewritten set: for every free pad, the hard bounds of its touching vertices intersect (building131: empty by 0.33 m before, non-empty after). Make this a standing line of the `connected pavement (12-12c)` report: "free pads whose roads cannot serve one level: N", with the two rows named.

### S4. A run-out's ceiling never stands under its own window floor

- In `join_pavement`, after `raise_targets`: a `Band` with ruling `ramp_runout.LANDING_RUNOUT_RULING` whose `hi` is under `whole[v].lo + visual` is raised to it. Same form as the `RULING_CEILING` raise; extend `raise_targets` rather than adding a second loop if the row shapes allow.
- No meets rows across the run-out's side collar (arm B: 58 relaxed, worst 4.23 m).
- This step was tested only together with the side meets. If on its own it does not improve -1219 / -3964 or worsens any way by more than 0.1 m, drop it and say so.

### S5. The owner's intersection: after Q1 is answered

Do not build before the owner answers Q1. Whatever the answer, the mechanism is in `join_pavement`'s lift (`built` windows and `raise_targets`), not in the 5 % cap (arm C). If the answer is yes, the change has two derivation sites and needs one consumer table for the new contact class (12-12i (3): read per contact): the stand-off contacts (`constraints/gap_follow.py:343 contact_rows`, `touch = road is None or enters(...)`) and the levels `join_pavement` takes as fixed on a pad rim the network shares (`_pad_levels`, `fixed`). First step is offline: `evidence/scripts/w3.py` extended to the shared rim, floor at v40081 / v40066 within 0.5 m of the stub's ceiling 89.70 before any solve. If the answer is no, build nothing here: report -1219 / -3964 as a 12-12o (7) flag with the two families named.

### S6. Time

After S1 to S4, measure stage 2 with the `ab-time` protocol in the foreground against int625. Report `solve clock stage2`, rounds, and ms per round. Do not change `qp_rel_tol` or `_ROUNDS_MAX`. If the STOP of 65 s on the "stage 2 … s" line is still missed, stop and report; the master decides whether the bar moves (60,190 unknowns against 53,866 is the design, not a defect). Untested idea, for the report only: a warm start for the cold stage-2 QP.

### Twins and registries

`pipeline/stage_code.py` lists `planar.shape_parts` and the constraint modules by name (closure / registry twins): update it with S1. CI registry gates to run: closure and registry twins, `test_v1_retired`, `windows_text_io`, `patch_env_classification`, `tile_failures`, `tests/test_no_airport_specific_code.py`, `tools/ratchets.py dupes --near`, `unused`, `layers`. Run `tools/blast.py <file>` before each edit.

## 5. Consumer census: every reader of shape labels and joints (RULINGS 2026-08-30l)

| Reader | Reads | After S1 |
|---|---|---|
| `planar/shapes.py` `_label_pavement` :272, `_label_roads` :399, `build_shapes` :903 | derivation | pieces unlabelled; standing pavement and roads as now |
| `planar/shapes.py` `straddles` :566 | labels; exempts `inside_apron_body`, `shares_gap_part` | second exemption deleted |
| `planar/shapes.py` `joint_planar_edges` :610, `_contour_joints`, `_gap_joints` :777 | labels | 6 contour joints, 0 gap joints at HECA |
| `planar/shape_parts.py` | mints piece labels | deleted |
| `planar/shape_airside.py` (`inside_apron_body`, `declarable_pairs` :167, `separated_label_pairs`, `weld_airside_faces`) | labels, `shares_gap_part` | one read deleted |
| `planar/shape_pad_corner.py:52`, `planar/shape_mouths.py` | labels | unchanged |
| `model/planar.py` `bears_shape` :1453, `gap_piece_of` :1460, `shares_gap_part` :1466, fields :851-873 | labels | `shares_gap_part` deleted |
| `pipeline/shapes.py` `shape_stage` :89, `apply_joints` :123, `joint_filter` :164, `joint_steps` :179 | labels (the row filter) | unchanged; withdraws far fewer rows |
| `pipeline/constraint_records.py:208-254` | joint_filter counts | unchanged |
| `pipeline/prefix.py:387`, `pipeline/xplat.py:333`, `pipeline/planar_report.py:54` | stage plumbing, report | unchanged |
| `pipeline/publication.py:503-571` (pair caps across joints), `:1190-1224` (`terrace_joints_ll`) | joints | publishes 6 joints, not 537 |
| `solve/rows.py:644-720` (`orphan_shapes`, `_shape_bodies`) | labels (body datum membership) | check: pieces now fall in no shape body; read the `detached` count (I2 1,243, arm A 1,243) |
| `constraints/pads.py:1218` | a pad never fronts across a joint | fewer joints; unchanged code |
| `verify/steps.py:118-250` | `terrace_joints` | fewer forgiven steps |
| `tools/check_grade.py` `_terrace_step_allowance` :7165, :7222 | sidecar `terrace_joints` | census 5,377 -> 5,348 at HECA with 6 joints |
| `tools/drawn_site_joints.py`, `tools/v2_solve_replay.py:3229`, `tools/harness/census.py` | sidecar | unchanged |

Readers of `road_contact_edge` (S2): `constraints/road_ramp.py:200`, `constraints/frontage_ramp.py:164, :184`, `model/planar.py:789-791`. Readers of the run-out ceiling (S4): `constraints/ramp_runout.py:344` (writer), `:470 runout_exempt`, the feasibility ranking in `law/emit.toml:957`.

## 6. Bars

Offline, before any solve: the checks of S1 to S3.
HECA, one stage-2 replay per iteration, then the chain of section 2:
- the 15 sites against the control: no MISS (arms B and C both reach this; arm C is S1 to S3 plus the 10 % probe, without the side meets, and has no -19324; -20274 reads 0.61 in both, control 1.11, arm A <= 0.5, so S2 or S3 costs about 0.1 m there and the lane names it);
- base shapes 66 / joints 6; lag worst move <= 0.55 m (arm B 0.108); last LP relaxed <= 36;
- whole airport: no way worse than the control by more than 0.1 m unless named with its two holders. Expected names after S1 to S4, each needing Q1 or its own cause: -1219, -3964, -19324 (the owner's intersection), -1283, -1390 (landing collars), -20348, -20276;
- -1219 and -3964 <= 0.5 m only after S5; until then report them as open with the Q1 evidence, not as infeasible;
- airside: stage-1 LP rows and relaxed counts equal to I2 (347,674 rows, 1 relaxed) and census airside not above 3,403.
Then OMDB: the same chain, the lane's sites, whole-airport list against its control.
The integration, not the lane, runs the tile build and the drawn gate (RULINGS 2026-11-17r).

## 7. Owner questions

Q1 (needed). At T3 the terminal pad stands at 101.60 m and the ground beside it is 86.5 to 92 m. The one solve now ramps every road that runs into the terminal footprint up to the pad: 155 roads, up to 15 m over the ground, and the lots with them. Where that lifted pavement meets pavement left on the ground (a dead-end stub, the foot of a viaduct ramp) there is a step: the 1.55 m on -1219 by the T3 car park, where the control had everything within 1.5 m. Should a road or lot that meets a pad more than one storey (3 m) below the pad's level stay on the ground, with the pad as a wall or roof there? Recommendation: yes. It is the 12-12i (2) case read by height, and it uses the storey constant the law already has. What I could not show: that it brings this intersection back to the control's levels. Offline, treating only the stand-off holds this way lowers the floor there by 1.1 m; the rule must also cover pavement that shares the pad's rim, and that needs a replay. Risk: the forecourt gains at -1090, -1527, -18823 and -18825 (2.3 to 3.6 m gone) may come from the same lift; the lane must show them kept before it lands. If the answer is no, 12-12o (7) applies as written: the spot is flagged for the critic and the step stays.

Q2 (only if Q1 is no). Instead of a flag, should a dead-end stub or viaduct foot beside lifted pavement be lifted with it? That reverses 12-12h (1) at those stubs. Recommendation: no.

For the master, not the owner: whether the stage-2 STOP of 65 s moves, after the foreground timing of S6.

## 8. Not verified

- The ceiling raise of S4 on its own; any change for Q1 (no replay left). Arm C is a probe with a crude cap change, not the 12-12o (6) design.
- Whether the T3 object's own geometry reaches the ground at the holds (12-12i (3)); I read heights, not the object.
- The cause of -1283, -1390, -20348, -20276.
- "Airside unchanged": I did not compare airside levels. Stage-1 hard rows differ between the control and I2 (347,690 against 347,674); census airside is 3,417 (control), 3,403 (I2), 3,397 to 3,398 (arms).
- The one-way loop count and the per-QP rounds on the control's code; the control's cold stage-2 QP.
- The lane's ALL site definition (mine differs in run count, agrees on the counts over the bars).
- All times: single background runs.
- OMDB: nothing was run there.
- The lane's scratch pickles for I2 are gone; I2 was re-derived from the capture with the worktree's code, and its step list was reproduced from the saved patch.

## 9. Master decisions (2026-12-12, after the review)

- Q1 is NOT open. The owner refused a one-storey weld limit in RULINGS 2026-12-12i ("That's exactly the solution at HECA ... we have to lift a lot of terrain ... then spread that out through the road network") and made the weld unconditional in 12-12j. The answer is no: the lift stays. The recommendation in section 7 is void.
- Q2: no (12-12h stands).
- S5 waits for the owner's answer to another question (asked 21:05Z): do the two T3 ramps at 30.1153, 31.3968 and 30.1156, 31.3971 join Airport Road and the lot, or only pass beside them (12-12n). Build nothing for it.
- S1, S2, S3, S4, S6 are approved as written. The 65 s stage-2 STOP is withdrawn; the bar is the whole HECA build, cumulative +5 % (about 1,881 s base; +1.96 % is already spent).
- Then STEP M: merge claude/project-thread-kcrnfr and keep the boundary run-on (brief of the lane).
