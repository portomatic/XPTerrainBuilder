# Groundside: all connected pavement in the one solve; fixed pads first, free pads follow (spec r2, 2026-12-12)

Round-2 scout spec for ONE Opus lane (`lgsone2`), after lane `lallpave` stopped at F1. Replaces `docs/specs/groundside-all-pavement-one-solve-spec-20261212.md` whole. No
replay, build or test was run; the numbers are offline reads of captures by scratch scripts (§8); §11 lists what is unverified. Paths relative to `Ortho4XP/`; `ap2/` =
`src/auto_patch_v2/`; code read at `6b5e6355a` (branch lallpave). `E/` = scripts and outputs in `/Users/noah/XPTerrainBuilderData/.harness/frames/lgsone2/`. Controls:
`frames/int625/{HECA,LGAV,KATL,OMDB,OMDBctl}`.

## 0. Law (docs/RULINGS.md via `tools/docq.py ruling`)
- 12-12c: connected groundside pavement is solved in the groundside solve with the roads; connected to nothing = lot rules (5 %); pavement touching a pad welds. 12-12d:
  ramp or crossing by feasibility; whole-airport bar 0.5 m. 12-12e/f: a road, and everything drivable, never has a step: joinable = our failure, not joinable = bridge or
  wrong input, unclear = flagged. 12-12g: ONE whole-airport measurement in the build tests; the critic gets flagged spots.
- 12-12h: a dead-end stub stays with the terrain (no pull through a piece or from a free pad; ramps to its end only on strong tunnel evidence). Steps inside a pad of
  record and the HECA forecourt (-1090, and -1148 by the master) are FLAGS, not passes.
- 12-12i (1): where the object is flat, pavement welds and terrain and roads are lifted as far as needed within grade. 12-12j: the weld to a TOUCHED pad is unconditional;
  a contact that looks wrong is a wrong or missing PAD LEVEL, fixed or flagged, never an unwelded road. 12-12k: order = airside, then every building group connected to
  airside with all its pads (fixed), then roads and lots; only a free building or pad moves, to what the roads can serve.
- Owner 2026-12-12T14:49Z (relayed by the master; not in RULINGS at e4bfc8147): at 30.1144, 31.3946 Airport Road (big_roads:-1219) "doesn't look like it should be
  entering the T3 pad, it's just passing by it, but the road probably has to be above the real terrain still because it has to legally serve the lots and intersections
  here: 30.11491381584831, 31.39645049415377". So passing by is not touching (§2.3); the lift reaches a passing road only through the network, by distance.
- Kept: 12-11c (pad exits seed the one road ramp; the lift spreads without steps), 12-12a (roads lead pack pavement; 13e between two fixed levels; HECA time +5 %), 12-12b
  (lot 5 % / road 10 %-2 %), 12-07d (bar template; storey 3.0 m; different level 0.5 m), 11-26c, 11-25e, 10-04q/10-06d.
- REPLACED by 12-12i/j/k: 10-13a (1) "the pad leads its road" for FREE pads (it stands for fixed pads); 10-13d/13f pad shift (fixed pads never shift; free pads follow,
  §10 Q1); 12-11c (1)'s "last-stage pad-road path stays for groundside pads seated afterwards" and K4; 12-07d principle 10 as a LIMIT on a weld's lift (it stays the
  listing threshold); round-1 §2.3 free-pad one-way row, §2.4, §2.6, §3.6 stub row; the master's round-1 directions 1 and 2 (last sentence). Consistent again: §28 (2) /
  09-10l "a pad fronting nothing airside follows".
- Reading (master, 12-12): roads, lots and pieces are solved TWO-WAY within grade; constants are airside and the fixed pads. "Roads lead" lives on as rank, targets and
  seeds (§2.8).

## 1. Why pieces are late today, and what survives
| Reason today | Where | Survives? |
|---|---|---|
| "Pieces follow, never lead" | `ap2/pipeline/stage_one_map.py:91` (`gap_free`), `:108`, `ap2/pipeline/build.py:731-738` | No (12-12c). Airside and fixed pads are constants by staging; roads keep rank; free pads follow (12-12k). |
| The 04u terrace cut reads solved neighbour levels | `ap2/pipeline/late_stage.py:151`, `ap2/classify/gap_terrace.py:302` | No: a step is a relaxed row with a proof (§3), not a knife. |
| Follow rows bind only constants | `ap2/constraints/gap_follow.py:180-207,260` | Partly: unknown neighbours get two-vertex rows (§2.5). |
| K4 free-pad runs move base roads after stage 2 (HECA 256 vertices, worst 2.67 m; LGAV 222, 9.65 m) | `ap2/pipeline/free_pad_run.py`, `late_stage.py:710-714` | No: K4 dies in I2 (§2.6). |

Evidence (int625/HECA): the gap stage relaxed 576 of 79,033 hard rows (`late.log:283-284`); 75 unique off-road steps over 1 m at the 15 sites (gap|pad 33, gap|gap 22,
gap|ribbon 13, lot|pad 5, lot|ribbon 2), worst 15.43 m at building5.

## 2. Design
### 2.1 Solve order and who is fixed (12-12k)
1. Stage 1 (airside): unchanged by construction (`stage_one_map.ribbon_free:76` drops every late cell). Bar: identity.
2. FIXED PADS: every pad part of an AIRSIDE-CONNECTED group = seat source `airside` or `held` (`ap2/constraints/group_seat.py:106`, `FREE` is the complement) OR owning a
   pad in `pads.pad_fronts_airside` (`ap2/constraints/pads.py:404`, §20). Level: `LevelPad.level` for a pad of record (`ap2/model/level_pads.py:46`), else the seat pin
   `z0 + y_k` (`group_seat.pin_pads:717`, pins `:744`). Constants of the groundside solve.
3. Groundside solve (stage 2): roads, lots, ALL connected pieces, and the free groups as followers (§2.6).

Not fixed at step 2 in the code today (HECA, `lhecactl/HECA.base.pkl`): (a) 11 held blocks without a predicted datum (building102, 149, 151, 154, 156, 158, 161, 166, 176,
186, 38: 107 stage-2 unknowns) in 4 groups seated `groundside` (47839, 54679, 54735, 54930): §20 and the seat source disagree, §20 wins; (b) `pin_pads` pins 0 vertices
(rigid 4,089; refused: landing 44, riser 6, apron 3, structure 2, plateau 1); (c) pad-of-record faces carry 1,855 vertices outside stage 1, held by pad rows, not
constants. I3 makes all three constants in `_stage2_rewrite` (`ap2/pipeline/build.py:835`, after `group_seat_rewrite` `:852`). Round 1's pads building60, 146, 14/p1, 25,
31, 112 (and 81, 129, 131) are all seated `groundside`, no airside stretch, no door line: truly free.

### 2.2 Map, connected, class
All §53 gap pieces (`model.planar.is_gap_ref`) stay in the base map (`gap_free`). CONNECTED = adjoins (§2.3) a road, pad, airside pavement, lot or connected piece
(transitive). DISCONNECTED = none: `parking_lot`, 5 %, follows its ground (11-25e), no contact rows. Class from `classify/lot_evidence.class_gap_pieces` of the unbuilt
patch `frames/lgfr8/m8_not_replayed.patch` (E1-E3 witness = lot, else `groundside_pavement` 10 %/2 %); `gap_mint.slab_role` is deleted; caps per face through `role_cap`.

### 2.3 "Touches a pad": entering, not passing by (the general rule for owner 14:49Z; no new number)
ADJOINING is the engine's own contact geometry (`gap_follow._StandingRings.bounds:180`): the foot on the pad ring within `reach_m(law, pad=True)` = 2.807 m
(`gap_follow.py:147`), allowance `cap x max(0, d - knife)`, knife 0.954 m; pavement|pavement uses `reach_m(law)` = 1.954 m. An adjoining contact is a TOUCH, and welds
always (12-12j), only by:
- ENTERING ROAD: its mapped way ENTERS the pad: the centreline crosses the pad's rim, or ends on it (a free end within the pad reach). This is the existing exit of
  `airport/pad_exits.py:1-11,171` ("the witness is the crossing itself ... a road passing beside it is no exit"), extended from pads of record to every pad. A road
  without a mapped way (pack or apt.dat road) enters where its ribbon shares the pad's rim.
- SHARED RIM: a road or lot vertex that IS a vertex of the pad part's ring (the classifier's one touch witness, `roles._cut_back_groundside`, left it flush).
- SERVED PIECE OR LOT, across the stand-off: the road that serves the piece at that contact, i.e. the nearest road ribbon among those the piece touches, enters THAT pad;
  or the piece touches no road at all.

Otherwise the contact is ALONGSIDE: no row to the pad, the piece follows its road (§2.5), and the difference at the pad's rim is the PODIUM EDGE: ground (the existing
fill riser or bank, `airport/riser_wall.py`), listed with pad, length and height; it is not a drivable step because no road enters there. Over one storey it is put on the
flag list once per pad edge, because the data carry no landside entrance to rule a kerb frontage out (HECA: door lines on 2 of 1,023 group records, both airside). The
decision is per CONTACT, never per piece, and nothing is cut: one piece may weld at an entering road's mouth and run alongside elsewhere; its own cap rows carry the lift
between.

Never a touch: (a) the foot segment crosses the `line` of a wall record (`pm.road_terrace['wall']`: pack walls `airport/road_ramp.wall_terraces:2145`, fill
risers; the reading `constraints/road_ramp.wall_release:330` makes) or the nearest ring edge is a drop edge (`model/planar.drop_edges:1562`); (b) the pavement passes
UNDER: the way carries `tunnel` / `covered` / `layer<0`, or is a bridge way over a deck landing (kind deck or piers, `registries.landings`); (c) the ring is a bank or
collar (ground, never a holder) or a G3b group pad (a follower laid last).

Measured (`E/f1_windows_r3.py`, int625): HECA 2,327 piece and lot stand-off contacts: 38 behind
a wall record, 719 weld as served pieces (fixed pads 293 with the 38, free 464), 1,570 alongside (fixed 143, free 1,427); alongside and over 0.5 m today: 408 at 41 pads;
over 3.0 m: 89 at 6 pads (building5 up to 15.43 m; building146, 31, 129, 60 among them). Road faces sharing a pad rim: HECA 247 (mapped way enters 159, no mapped way 61,
way passes or runs under 27); LGAV 104 (68, 2, 34): the 27 and 34 are named in F2, they should stand off the pad; in the read they stay welded.

THE TERMINAL 3 CONTACTS (building5, flat at 101.60;
`E/f1_windows_r3_HECA.txt`):
- big_roads:-1219 at 30.1144, 31.3946: the object DOES stand there at the pad's level (`titles_1.obj`, a 2,501 m2 part of the T3 group from y -0.48 to 25.54, 1.2 m from
  the contact; one object file spans terminal and hotel wing, so the pack holds them rigid); outline and level are right, no lower part, no wall record, nothing to cut.
  But gap:382 (1,738 m2, one strip about 190 m along the road) is ALONGSIDE there: its nearest road, -1219, does not enter building5. No weld; the 14 m at the rim is the
  podium edge. -1219 there: terrain 87.1, today 87.0, this design 87.0.
- The lots and junction at 30.114914, 31.396450: small_roads:-3982 and -3981 ENTER building5 (crossings at 30.114449, 31.396067 and 30.114379, 31.396026) and stand at
  101.5 today; the pieces at their mouths weld (served piece) and the network takes the lift up by distance. Least level of -1219 at the hard cap (and at the 5 % design
  grade), by station from its west end: 475 m 86.4 (87.4); 500 m 87.2 (88.5); 550 m 89.6 (91.6); 600 m 92.2 (93.8); 650 m, at 30.115054, 31.396361: 94.0 (95.1), terrain
  86.3, today 90.8; 700 m 91.6 (92.7); from 775 m on the terrain, 87.3. -3965 at 30.114924, 31.396415: no pad contact; lifted 5.02 m at 53.5 m of network from the pad.
- small_roads:-1537 at 30.110666, 31.395643: gap:339's 9 contacts are alongside; the road is not moved.
- small_roads:-19322 at 30.110919, 31.395664: gap:336 is alongside (nearest road -19322); the 3.83 m in the read is an artefact of today's terrace part gap:336/s2 (cut
  off, touching no road), which the design does not cut.
- dsf:objpav379 at 30.114275, 31.399637: the pack lot dsf:objpav378 shares the rim of plate landing9 (shared rim) beside airside gapapron:9: the pack's pavement really
  meets the terminal; the lift holds (3.38 m at 13.7 m).
- -1090 / -1148 forecourt at 30.11136, 31.39239: -1090 enters building5; lot dsf:pol10 welds; flagged (§2.4, 12-12h).

### 2.4 The pad-level check (a CHECK at touching contacts, never a weld test; 12-12j)
Per touching contact with a pad of a pack group, authored frame, before the solve: `bottom` = lowest ground-meeting bottom of the pad's OWN group's perimeter stations
within the contact distance + `pad_frontage_m` 3.0 (`airport/group_perimeter._stations:57`, `_lowest_near:135`), `dy = z0 + bottom - pad part level`. Needs the stations
kept on the record (`group_perimeter.read:147` keeps stretches only). New file `constraints/pad_level_check.py`.

| Reading | Meaning | Action |
|---|---|---|
| agree, abs(dy) <= 0.5 m (the split) | the pad part is the object's ground level there | weld; over one storey from the DEM = the 12-12i lift, listed |
| LOWER, dy < -0.5 m | the object meets the ground under the pad part: a lower pad part is missing or was refused | weld; PAD-LEVEL DEFECT, flagged with both levels; fix = a pad part at `bottom` (pad-level lane) |
| raised, dy > 0.5 m | canopy, overhang or upper floor over the pad part | weld |
| no station | no object evidence | weld; listed by pad; flagged where the pad is over one storey from the DEM at the contact |

Measured over ALL adjoining contacts (`E/pad_level_{HECA,LGAV}.txt`; not re-split by §2.3). HECA 3,788 at 135 pads: agree 2,611, raised 323, LOWER 22, no station 832 (379
of them over a storey, at 12 pads). LOWER: the building5 forecourt, 13 contacts (pad 101.60, object about 100.2, DEM 91.8, at 30.111338, 31.392385: the group's level
-1.44, 17,062 m2, is `accepted False`, "unwitnessed"); building49 7 (-0.77, at 30.118225, 31.391507); building126 2 (-0.56, at 30.124743, 31.394676). LGAV 213 at 27 pads:
agree 135, raised 19, LOWER 2 (building33, -0.62, at 37.946114, 23.959557), no station 57. So the existing code (`underside_levels` levels, `planar/low_level`
`<block>/p1` at 3.0 m or more, landings) gives the right part at 2,934 of 2,956 evidenced contacts at HECA and 154 of 156 at LGAV; it misses a level refused as
unwitnessed and levels between the 0.5 m split and the 3.0 m threshold. T3 models nothing lower for a road to reach: 10 of 10,470 stations are below -3 m (all -6.46, at
30.1096, 31.3958). OSM maps T3's upper roadway as bridges (layer 1: -1143, -1150, -4024, -1145, -1142, -1144) and three tunnels (-20899, -19181, -3949); the pack draws
them flat (`T3_road.obj`, a hard-deck plate of 10,647 m2 at y -0.23).

### 2.5 Rows (ONE generator: `constraints/gap_follow.py` generalised, called once in `_stage2_rewrite`)
- Unknowns: every piece vertex that is not fixed. Prefix rows on piece faces as the late derive makes them today.
- TOUCH of a FIXED holder (stage 1, fixed pad): today's one-term bound against the level at the foot (`bound_row:328`), hard; a shared-rim vertex is the constant itself.
  13e stays (`pad_grade_release:218`).
- Pavement|pavement (road, lot, piece), both unknown: a two-vertex cap row, TWO-WAY. Free pad: §2.6. Stub: §2.7.
- ALONGSIDE contact: no row. 06d lot terrace: `_lot_rows:357` as a `preferred_z` target at the road's level.

### 2.6 Free pads follow the roads (12-12k (3))
A FREE group (not airside-connected) stays flat and rigid: one datum per group, each part at its `y_k` (`pin_pads` rigid rows, `group_seat.py:762-766`). At each touch
(§2.3) it gets a weld row, two-vertex, TWO-WAY, hard, in the sheet tier (below the road heads and the pad's flat head): the flat pad equalises the roads that enter it,
"the roads bring the difference within grade"; a weld that cannot hold relaxes first and is FLAGGED "free pad cannot serve" with both levels. With a touch it carries NO
level target of its own (seat estimate or DEM), so it exerts no pull; without one it keeps today's rows (§28 (2) frontage). A free pad touching airside pavement or a
fixed pad welds there and is thereby held. Dropped for free pads: the one-way `roads.groundside_road ramp from the pad` (`law/emit.toml:1202`,
`constraints/pad_ramp.pad_ramp_rewrite:222`; it stays for fixed pads); K4 (`pipeline/free_pad_run.py`, whole file); the pad shift
(`pad_road_reach.free_standing_pads:263`, `pad_shifts:302`, `shift_pads:318`, `pad_shift_max_m` `emit.toml:291`); the late pad-road stage (every pad road is a stage-2
road). G3b group pads are unchanged. Two-way, not one-way, because the lag is not settled at int625 (3,383 of 51,913 rows over 0.01 m, worst 0.4939 m): this removes
one-way rows. Measured HECA: 117 free pads adjoin pavement; the DEM under one pad's contacts spreads over 0.5 m at 80 pads, 1 m at 55, 3 m at 16; today's pad level is off
the median DEM of its contacts by over 0.5 m at 46 pads, 1 m at 31, 3 m at 9: a 0.5 m cap on following could not hold (§10 Q1).

**As built (I2).** `constraints/free_pads.py`: a pad is free when no face of its block fronts airside, is a pad of record or carries a level stage 2 takes as a constant;
free blocks of one object group move together at their `y_k`. The weld row is `gap_follow.contact_rows`' (the pavement's own meeting row, head `MEETS_RULING`); a road that
enters a free pad and shares no rim vertex with it takes ONE row, at its nearest point. A touched group's vertices go to the assembly as `stage2_follow`: no body datum, no
trend, no DEM row. The pad's SERVED LEVEL (the median over its entering roads of the level each one's own target gives it, inside the windows) opens those roads' ramp
targets and ceilings, and binds nothing. Also deleted, because every pad road is now a road of the base map: `classify/base_pad_road.py`, `classify/pad_road_exit.py` (lane
`lkatledge`'s `road_extent` takes the runs past the patch edge) and the whole of `constraints/pad_ramp.py` (it had no other user: a fixed pad's road is held by §2.3 and
13e, `pad_road_reach.pad_grade_release`, which now runs between the stages). The late stage keeps the ramp-foot run-outs (#669) and the car lots.

### 2.7 Stubs (12-12h)
On the ramp's own mapped-road graph (`airport/road_ramp._graph:537`), the STUB PART of a way is the maximal chain from a FREE END (a node of degree 1 that is not on the
coverage join and not at a pad, airside mouth, deck end or tunnel mouth) inward to, excluding, the first node of degree 3 or more. HECA: 4,095 of 40,457 road-ribbon
vertices.
1. AS BUILT (af6190822; accepted by the master 2026-12-12): a stub part keeps its terrain target and takes its ramp ceiling's row as a FLOOR too: +-0.5 m round the
   target (`road_ramp.raise_targets(stubs=)`), in the roads' tier. A contact between a stub vertex and a piece stays TWO-WAY, in the sheet's tier, so the piece follows. No
   window and no lift reaches a stub through a piece, a contact or a hold: only its own road's rows move it, under that road's own caps. The one-way contact first
   specified here was removed: at HECA 139 of 139 such rows led from a road vertex the follower itself moved, and the lag ran away (21 m a round). Measured (HECA, 4,095
   stub vertices): 111 stand over 0.5 m off their terrain because their own road was raised, 8 by their own road's cross-section rows. LISTED EXCEPTION: small_roads:-18779
   at 30.109930, 31.393039 stands 0.77 m off the control; it carries no terrain target, so it has no floor.
2. A chain whose end ENTERS a fixed pad is a pad road, not a stub: it welds and ramps (12-12k (2)).
3. Strong tunnel evidence (the way's `tunnel` / `covered` / `layer<0`, or a tunnel-mouth record at its end): it ramps to its end. None on any forced way at HECA (round 1:
   17 tunnel ways in the area).
4. A piece that cannot meet both its stub and its other holder relaxes THERE (the contact yields first): FLAG "stub", never a pass.

Measured (`E/stub_parts.py`): under §2.3 none of the 102 forced road vertices is on a stub part (with every adjoining contact welded it was 47 of 190, all through free
pad building146). Stubs as CONSTANTS are not the rule: that model gives 1,757 to 1,833 stub|stub empty-window vertices (a stub's own profile exceeds the caps).

### 2.8 Roads lead the sheet
(1) No level target on a default-road piece; the lot terrace targets the ROAD's level. (2) Rank: every sheet head (contact rows, the piece faces' `pavement_max_grade
ceiling` / `road_max_grade pavement fallback`, re-headed as `stage_one_map.last_stage_head:340` does) goes BELOW `roads.groundside_road ramp ceiling` and
`road_cross_section` in `hard_conflict_ranks` (`emit.toml:1009`): a cut that must be falls in the sheet. (3) Seeds: `road_ramp_targets` (`airport/road_ramp.py:932`) gets
a seed at every fixed level the network welds to through a piece, by generalising `airport/pad_exits.bank_seeds:247` (class cap instead of the bank slope), and
`pad_exits` runs for every fixed pad.

### 2.9 Landing banks (OMDB `road_cross_section` 337 -> 847)
Cause (read of 68680fb0f and `frames/lallpave/omdb_xsec_trace.txt`; no revert was run): since 68680fb0f a mapped road runs THROUGH a landing's bank
(`planar/ribbons.py:69,82` `_clip_of(False)`; `planar/overlay.py` lets the ribbon win), and the late pad-road stage solves it with one kerb on a standing constant
(`stage_one_map.late_fixed:156`): of 847 relaxed rows 416 are on late roads, 290 with exactly one vertex on a standing face (building11's landing collars about 134,
ribbon 83, building11 61, landing pads 31). Fix inside this design: (1) I2 removes the late pad-road stage, so both kerbs are stage-2 unknowns; (2) ROADS LEAD BANKS: a
bank or collar vertex on a road-family ring is the road's vertex: no `platform_collar bank` / `rim` row (`constraints/platform.py:56,61`), never a late constant; the bank
is ground and follows. Twin: a road through a landing's bank, cross-fall row not relaxed. Bar: OMDB relaxed `road_cross_section` <= 337 after I2 (<= 847 after I1).

## 3. Measurement, drivability, proof and verdict
### 3.1 One measurement (12-12g)
Extend `tools/harness/drawn_roads.road_layer:332` (read on the patch by `roadstep.site_row:64`, on the drawn mesh by `drawn_gate.py`): whole airport instead of sites; off-road bar 0.5 m (`graded_faces.off_road_steps:103`, `bar_m`); steps read inside a face too; each step joined to its record (§3.3) and its contact class (§2.3). Same code on the lane's replay (evidence) and at the integration drawn gate (the bar). No critic reader.
### 3.2 "Actually drivable", from evidence in the data
| Class | Evidence | Held to |
|---|---|---|
| D1 road | mapped vehicle way (`rules.toml:110` `ribbon_highways`), apt.dat / pack road, pad road | followed end to end along its centreline, into every pad it enters |
| D2 lot | `parking_lot` on E1-E3 (11-26c) with a road contact | no step between its road contacts and any point of it, or to a pad it touches |
| D3 connected pavement | default-road piece adjoining D1/D2 | no step from that contact across it to its other touches |
| U unclear, flag list | connected piece with no D1/D2 contact; a way tagged `access=no/private` drawn on the surface; a way inside a pad of record | reported, never passed |
| not drivable | disconnected piece; PODIUM EDGE (alongside contact, §2.3); faces parted by a wall record, drop edge, deck end; the riser between two parts of one pad (`<block>/p1#strip`, `constraints/riser.py:137`) | listed with height; podium edge over one storey also flagged |
A building's lower storey is therefore never a place to hide a step: pavement that touches the pad there welds to the pad part at that level (the riser is inside the pad); if the part is missing the pad-level check flags it (§2.4); if the pavement only passes by, the edge is listed with its height and no road crosses it.
### 3.3 Proof, read from the solve
`constraints/pad_road_reach.network_windows:97` (branch lallpave `6b5e6355a`, with its tests): between the stages, over the hard-cap graph (edge weight cap x length; a free pad part is one flat node), from every fixed holder, each vertex gets `[lo, hi]`; `short_m > 0` (empty) is the proof that no surface within the caps joins the two holders. Record per empty set: `{holders x 2 (ref, level, source), dz_m, length_m, cap, need_grade, shortfall_m, class, at}`. After the solve each `hard_conflict` record (`solve/feasibility.py:443-457`) of the groundside and sheet tiers is joined to its window by vertex.
### 3.4 Verdict per step over 0.5 m, whole airport
1. Not a touch (§2.3: wall record, drop edge, under a deck or tunnel, podium edge, pad riser): listed with the structure and height; podium edge over one storey: FLAG "pad edge, no entrance known".
2. A touch or a pavement|pavement pair with a NON-EMPTY window, or a relaxed row whose support is not two fixed holders: JOINABLE = solver FAIL.
3. Empty window on a pad road of a fixed pad with `need_grade <= service` 0.20 (`law/emit.toml:273`): 13e release, a ramp, listed in `lifted_caps`.
4. Empty window otherwise on D1/D2/D3: FLAG (a bridge is needed or an input is wrong). Also FLAG, never a pass: a pad-level LOWER contact; a relaxed free-pad weld ("free pad cannot serve"); a relaxed stub follower ("stub"); steps inside a pad of record; the T3 forecourt (-1090 with -1148). 5. Empty window, class U: FLAG "drivability unclear". 6. Empty window, not drivable: 04u step line, listed.
Airport verdict: FAIL if any (2); FLAGGED n; else PASS. Flag record (sidecar `drivable_flags`): `{at, landmark (runway end / named road), way or face refs, class, levels either side, drop_m, length_m, cap, need_grade, holders x 2, contact class (entering road / shared rim / served piece / alongside), pad-level reading, bridge evidence (OSM bridge/layer/tunnel/covered, deck records), likely mistake}`.
### 3.5 The 12-12a (c) exceptions after 12-12h
Steps inside a pad of record: FLAG (class U). Dead-end stubs: no exception, the stub rule (§2.7). HECA forecourt -1090 and -1148: one FLAG, "pad level 1.4 m over the object's ground; a ground road under a forecourt the pack draws flat".

## 4. Census: every place the connected network ends, releases or steps today
| Cut | Where | What this spec does |
|---|---|---|
| Gap piece: terrace knife, follow bound, knife exemption | `classify/gap_terrace.py:302`, `pipeline/late_stage.py:151`, `constraints/gap_follow.py`, `constraints/pavement_cap.py:206` | replaced by §2.5 rows; a step only by §3.4 |
| Pad rim: stand-off, pruned dead ends, held terrace pairs, upper-pad riser | `constraints/pad_ramp.py:38,222`, `classify/pad_road_exit.py`, `constraints/pad_frontage_gs.py:462`, `constraints/riser.py:137` | touch or alongside (§2.3); riser = pad interior |
| Free-pad run, pad shift | `pipeline/free_pad_run.py`, `pipeline/group_pad_stage.py`, `constraints/pad_road_reach.py:263-318` | deleted (§2.6) |
| Landing bank / collar | `airport/pad_exits.py:247`, `constraints/platform.py:56,61` | ground; roads lead it (§2.9) |
| Airside stand-off / band kerb | `airport/road_ramp.py:239,423`, `constraints/road_ramp.py:637,1424` | unchanged; no mouth = not connected |
| Trench floor, tunnel ramp, wall release | `constraints/airside_top.py:44`, `planar/structure_approach.py:583-643`, `constraints/road_ramp.py:330` | a result of the same solve (12-12m): iteration IT, `groundside-trench-as-result-spec-20261212.md`; `ltrenchramp` not needed |
| Patch edge: coverage join pin and its yield | `classify/ribbon_mint.py:111`, `constraints/road_ramp.py:53` | lane `lkatledge`; F1 (d) checks the lift ends inside |
| Lot: follower pass, car-lot cut, drop edges, neck release | `pipeline/lot_follow.py:120`, `pipeline/car_lot_stage.py`, `model/planar.py:1562`, `pipeline/neck_release.py:48` | unchanged; D2 judged by §3.4 |
| Deck end; pin yield; 13e and 20 % lifts; relaxed hard rows | `airport/deck_ends.py:35`; `solve/pin_yield.py`; `pad_road_reach.py:218`, `airport/public_road.py`; `solve/feasibility.py:347,443` | unchanged; a relaxed row passes only with a §3.3 proof |
| Stage boundary: late fixed rims | `pipeline/stage_one_map.py:156,210` | dies for pieces (I1) and pad roads (I2); stays for car lots and G3b |

## 5. What remains of the late stage; what is deleted
Remains: car-lot cut and solve, G3b group pads, the one derive. Deleted, not gated: I1b `gap_terrace.terrace_cut` and `step_lines` as knives; `late_stage` `late_stations`, `cut_classification`, the gap branch of `late_cut` / `late_solve` / `_junior_faces` / `run_last_stages`; `gap_follow.PartStations`, `BehindStep`; `pavement_cap.gap_parts_across_knife`; the gap half of `stage_one_map.late_followers` / `late_fixed` / `late_rim_levels`; `gap_mint.slab_role`; gap part records in `publication`; the gap reads of `tools/v2_late_read.py` / `v2_late_site.py`; the `--gap-free` arm. I2: `pipeline/free_pad_run.py`, the pad-road cut and solve, `free_standing_pads` / `pad_shifts` / `shift_pads`, `pad_shift_max_m`. 04u step lines remain only for §3.4 cases 1 and 6, published from the proof with a `lifted_caps` entry.

## 6. Consumer census (readers of `is_gap_ref` / `is_late_ref` / `is_late_cell` / `gap_part_kind` / `gap_free`; lines as round 1 read them at d41650748)
| Reader | Change |
|---|---|
| `pipeline/build.py:733`; `pipeline/stage_one_map.py:80,91,100,126`; `pipeline/late_stage.py:107,155,167,720,728` | pieces stay in the base map; gap branch deleted |
| `constraints/gap_follow.py`; `constraints/pavement_cap.py:62,129` | the generator (§2.5); knife exemption deleted |
| `constraints/slab_weld.py:53,59`; `constraints/pads.py:248,302,536`; `constraints/pad_fronting.py:151`; `constraints/pad_frontage_gs.py` | VERIFY each with a piece present in stage 2 |
| `classify/gap_carve.py`, `lot_roads.py:45`, `apt_shoulder.py:254`, `ribbon_mint.py:568`, `centreline_gaps.py:100`; `planar/structure_approach.py`, `shapes.py`, `landing.py:603`, `overlay.py`, `cell_knife.py`, `zones.py:425` | none expected; confirm by the F2 dump diff |
| `model/planar.py:1462-1580`, `classify/roles.py:1187,1198`; `emit/rebake.py:47`, `emit/osm_adapter.py:280` | `gap_part_kind` goes with the parts; followers list names no gap part |
| `tools/check_grade.py:8270-8275,9609-9628,9700`; `tools/harness/graded_faces.py`, `census_class.py:38`, `census.py:1815`, `roadstep.py`, `drawn_gate.py` | gap ways no longer free, skip set = `lifted_caps`; §3.1 |
| `tools/v2_solve_replay.py`, `replay_arms.py`, `prefix_twice_arm.py`, `pavement_admission_report.py`, `pad_edge_read.py`, `v2_late_read.py`, `v2_late_site.py`; tests `test_gap_terrace`, `test_gap_follow`, `test_late_stage`, `test_late_one_map`, `test_late_reuse2206`, `test_late_reuse_2b`, `test_road_through_gap1212`, `test_stage_code_closure`, `test_solve_late_records` | updated or deleted with the code they cover |

## 7. Size and time (estimates, not measured)
int625/HECA stage 2: 53,866 unknowns / 204,889 rows / 709,010 hard rows, 52.99 s. Pieces add about 6,000-6,700 unknowns (+11-12 %) and about 79,000 hard rows: stage 2 +6 to +8 s; windows < 1 s. Removed: the gap cut and gap solve (I1), K4 and the pad-road solve (I2). Expected inside the remaining +3 % of the HECA baseline (1,881 s per the architecture spec); over +5 % in total is a STOP for the owner.

## 8. Falsification before any HECA solve, then bars
Measured offline (`E/f1_windows_r3.py`, outputs `E/f1_windows_r3_{HECA,LGAV}.txt`; int625 levels; ring-edge cap graph; "forced" = least move into the window):
| HECA, 40,457 road vertices | forced > 0.5 m | > 1 m | > 3 m | max | empty windows |
|---|---|---|---|---|---|
| A today's network (no pieces, free pads hold) | 82 | 57 | 7 | 4.29 | 10 road, 2 other |
| B0 round-1 premise (pieces in, every adjoining contact welds, free pads hold) | 598 | 430 | 140 | 13.49 | 27 road, 48 other |
| B every adjoining contact welds, free pads follow (12-12j read without 14:49Z) | 190 | 164 | 83 | 13.49 | 2 pairs, both airside against airside |
| C THIS DESIGN (§2.3 touch rule, fixed pads hold, free pads follow) | 102 | 94 | 37 | 5.02 | 1 pair: airside route8 against airside gapapron:7, 7 road vertices, 0.20 m, at 30.129633, 31.403075 |
C's moved roads (holder: way, vertices, worst): building5: big_roads:-1219 29, +4.16 at 30.11496, 31.396286 (71 m of network from the pad); small_roads:-3965 28, +5.02; -19322 9, +3.83 (artefact, §2.3); -1148 8, +1.41 and -1090 6, +4.29 (flagged); -3964 4, +2.19; -3970 4, +1.17; -1390 2, +0.69; landing9: dsf:objpav379 9, +3.38; airside: -1527 2, +1.57; dsf:objpav99 1, -0.72. None on a stub part; 0 on the coverage join (278 join points). LGAV: A and B0 13 forced (max 3.47, 9 empty road windows, all from free pads holding); B and C 0 forced (max 0.36), 0 empty.

| Check | STOP (a list to reconcile, never a count bar) |
|---|---|
| F1 the read above promoted into `pad_road_reach` (windows + the touch rule), run on the int625 HECA and LGAV captures; it LISTS every road moved over 0.5 m with holder, way, vertices, worst, run | (a) -1219 at station 450 m (30.114402, 31.394445) moved over 0.5 m; (b) an empty window with a fixed pad as a holder (measured 0); (c) an airside-against-airside empty window over 0.5 m (measured 0.20); (d) a moved road vertex on the coverage join or beyond lane lkatledge's extension (measured 0); (e) a moved road held by a free pad (measured 0); (f) a moved road whose holder contact reads LOWER and is not on the flag list (measured: only -1090, -1148) |
| F2 constraints-only dump with pieces in the base map | stage 1 not 15,725 unknowns / 71,129 rows / 347,689 hard rows; a non-piece row differs outside contact rows; road faces sharing a pad rim whose way does not enter (HECA 27, LGAV 34) not named one by one |
| F3 windows between the stages on the engine's own graph | any empty-window group besides HECA's one airside pair: name it and its §3.4 case before solving |
| F4 twins: two fixed levels 20 m apart, dz 1 m (joins) and dz 3 m (empty, cut in the sheet, road unmoved); a road passing 5 m beside a fixed pad 10 m higher with a piece between (road unmoved, no row, podium edge listed); the same road entering the pad (welds, ramps; a passing road beyond lifts by distance only); a free pad entered by two roads (equalised; too far apart: weld relaxed and flagged); a stub beside a lifted piece (unmoved, one lag round); a road through a landing bank (cross-fall not relaxed) | any twin fails |
| F5 first replay (`tools/v2_solve_replay.py --capture HECA`, `--replay --from classify`) | stage 1 differs; a relaxed road-tier row with a non-empty window; -1219 at station 450 m over its terrain by more than 0.5 m; stage-2 relaxed > 1,463 (887 + 576); lag worst > 0.55 m; stage 2 > 65 s |
This is round 2 on one objective: a second miss goes to an architecture review and the owner (12-07a (8)).
Bars (12-07d template), HECA against int625/HECA `rs.txt`: (1) the 15 sites (14 of `lgfr7/sites.txt` + B125): road verdict no worse; (2) off-road steps over 1 m there (75 unique today) reported by pair class and split touch / podium edge / flagged; (3) JOINABLE = 0 whole-airport; (4) every remaining step named (§3.4), podium edges and flags listed with records; (5) stage-1 identity; (6) roads moved over 0.5 m and free pads moved over 0.5 m listed with holder; (7) relaxed rows by head against 887 / 576; (8) HECA time <= +5 %; (9) OMDB `road_cross_section` <= 337 after I2. Replay only: LGAV and KATL against int625 `ALL` (road runs over the bar 25 / 13; off-road over 1 m 1 / 47), PHNL, KPHX: stage-1 identity, JOINABLE = 0, counts not above control. Integration drawn-gate sites: the 15 HECA sites, T3 at 30.1144, 31.3946 and 30.114914, 31.396450, LGAV s1, s2, KATL TermF, W986.

## 9. Iterations (replay evidence each; one PR)
- I1, the smallest step that shows the gain at HECA: pieces in the base map; rows for touches of holders that are constants TODAY (stage 1, pads of record), two-way pavement rows, alongside = no row, stub one-way; windows and the F1 list in the replay report; sheet ranks; seeds. Contacts with free pads get no row yet and are listed. Gain to show: gap|ribbon 13 and gap|gap 22 steps and the touching gap|pad steps gone at the 15 sites, -1219 as §2.3. Files: `pipeline/stage_one_map.py`, `pipeline/build.py`, `constraints/gap_follow.py`, `constraints/pad_road_reach.py` (cherry-pick `network_windows` and tests from `6b5e6355a`), `airport/pad_exits.py` (exits for every pad; sheet seeds), `airport/road_ramp.py` (stub parts), `law/emit.toml`, the class half of the M8 patch (`classify/lot_evidence.py`, `gap_mint.py`, `roles.py`, `sources.py`). I1b: the §5 gap deletions, replay identical to I1.
- IT (after I1, own PR, blocks nothing here): the trench as a result, second file `groundside-trench-as-result-spec-20261212.md` (12-12m). I2: free pads follow, banks: `constraints/group_seat.py`, `constraints/pad_ramp.py`, `constraints/pad_road_reach.py`, `constraints/platform.py`, `pipeline/late_stage.py`, `pipeline/stage_one_map.py`, `pipeline/free_pad_run.py` (deleted), `law/emit.toml`. OMDB replay for §2.9.
- I3: every airside-connected pad a constant (§2.1 a-c: `constraints/group_seat.py`, `pipeline/build.py`); the pad-level check (`airport/group_perimeter.py`, `model/group_record.py`, new `constraints/pad_level_check.py`); the whole-airport measurement and flags (`pipeline/publication.py`, `tools/harness/drawn_roads.py`, `roadstep.py`, `graded_faces.py`, `drawn_gate.py`, `tools/check_grade.py`, `tools/v2_solve_replay.py`), tests of §6.
New public symbols expected: `lot_evidence.class_gap_pieces`, `mapped_evidence`, `pad_road_reach.network_windows`, one touch reader beside `pad_exits`, `pad_level_check`, `publication.drivable_flags`. Ratchets: `../tools/ratchets.py` (dupes, unused, layers).

## 10. Owner question (yes/no)
1. May a free pad follow its roads by more than 0.5 m, the working cap 10-13d left "to confirm" (listed above 0.5 m, flagged above one storey from its ground)? Recommendation: YES; at HECA 46 free pads already stand over 0.5 m off the ground at their contacts.
For the master, not the owner: record the 14:49Z statement as a ruling; §2.3's podium-edge flag over one storey is this spec's choice.

## 11. Not verified
No replay, build or test was run. The window model is a ring-edge graph on int625 SOLVED levels (late stage included), with no transverse 2 % rows; a free pad is one flat node per pad ref; fixed pads are taken from seat sources and the `building5` block; stations come from `lhecactl/HECA.base.pkl` and `lkatledge/LGAV/base.pkl` (older code; pad refs differ from int625 except building5), levels from int625: the T3 forecourt's 1.4 m carries that mix. The nearest-road choice of §2.3 is straight-line distance to the ribbon; "touches no road" was read on today's terrace PARTS, not whole pieces. Free ends for "ends on the pad" use OSM node degree; a passing road that shares a pad rim stays welded in the read; the object read at the T3 contacts is `E/t3_object_at_contacts.txt`. Rulings 12-12i to 12-12l were read from the branch file at e4bfc8147, not through docq. Not read: how a free group's own level targets and the §28 (2) frontage rows are generated (which rows §2.6 drops), why `pin_pads` refuses each of the 56 pads, `constraints/pads.py`, `slab_weld.py`, `lot_follow.py` with pieces present, lanes `lkatledge` and `ltrenchramp`. OMDB: cause read from the diff and round 1's trace only; 94 of the 510-row rise are unattributed; whether building11 is free is inferred. KATL, PHNL, KPHX not opened; `tools/harness/frames.py list` not run (not found in the lallpave tree). §6 line numbers and all of §7 are carried from round 1. `service = 0.20` as the release ceiling is round 1's choice. Whether OSM `access` tags reach the evidence. No landside entrance evidence exists, so a kerb frontage with no entering road is only flagged.

## 12. History
Round 1 (lane lallpave) stopped at F1: 46 to 119 road vertices forced over 1 m at pads of record against a bar of 20, worst 13.4 m at building5; its count bar, its one-way free-pad row and the master's one-storey weld limit are withdrawn (12-12i, j, k). Master decisions kept: the two-way reading; the OMDB bar; round-1 Q2 closed by 12-12h. Round-1 Q1 (keep the 0.5 m shift cap) is reopened by 12-12k as §10 Q1.

## Master decisions on this revision (2026-12-12)

- Owner question answered by RULINGS 2026-12-12k ("Only free buildings/pads not connected to airside may move based on what the roads can serve"): a free pad follows its roads beyond the 0.5 m cap of 10-13d; list moves over 0.5 m, flag moves over one storey.
- 14:49Z is recorded as RULINGS 2026-12-12n. Named check: the junction at 30.114914, 31.396450 joins within grade (int625: 91.5 against 98.7).
- The lane runs I1, then I2, then I3, each with its own commit and its own STOPs; a miss in a later one does not undo an earlier one that passed.
- (16:10Z, after lane lallpave2's offline stop at 272efec3a) F1 (a) is WITHDRAWN: it contradicts RULINGS 2026-12-12i/n (Airport Road is lifted as far as the lots and junctions it serves need). Replaced: no row joins -1219 to building5's pad itself. A kerb shared by a road and a lot or piece is governed by the road's caps along the road; the lot's 5 % binds inside the lot. Ramps keep 5 % design, 10 % cap. STOPs are read on the solver's hard rows, not the ring model.
