# The station cut is the generated taxiway deck's own cut, ended at the pad (architecture review, 2026-12-16)

Review under RULINGS 2026-12-07a (8) after lspan3/5/6/7 missed. Law: 12-15e, 12-16a/b/c/d,
11-19s, 11-17n, 11-20u, 12-15d, 12-07d (bar template). Owner 15:11Z: rails are graded already;
the road decks belong to the terminal group; the shape is "a simple road/rail grade shape
between its pad and the cut under the taxiway bridge"; no Athens case.
`S/` = `Ortho4XP/src/auto_patch_v2/`. Read-only review: nothing here was built or replayed.

## 0. Finding in one paragraph

Every piece already exists. The station pad's lower level exists (`building29/p1`, 4,832 m2 at
70.14 in control `lspan6/rep/LGAV_C1`). The cut under a taxiway bridge exists: the generated
deck's own cut (`S/planar/deck_carve.py`, 11-19s), which is already ONE trench along the most
senior covered way, RAIL FIRST, at the rail law (`_carve_law` :86 -> `rail_cap` 1.25 % with the
rail vertical curve), with every road under the deck on its floor (`CarvePath.need`) and banks
at 1V:1.5H. That is the owner's 16b picture. Two things stop them meeting: the cut's ramp only
knows the terrain as its far end (`_stretches` :213 lists generated decks only; `floor_profile`
targets `min(design, terrain)`), so it climbs back to grade before the pad and the pad keeps a
7 m riser; and a group's road deck (12-15e span) puts no ceiling on the ways under it.
lspan7 additionally hid terminal-group members. No new pass is needed: the existing cut reads
two more stretch kinds on its existing path.

## 1. Consumer census (LGAV, control LGAV_C1 unless marked E3/E4 = lspan7)

| Pass (file:line) | Reads / writes | At LGAV today |
|---|---|---|
| Lower level, underside reader (`S/planar/low_slices.py`, 12-04k) | writes `<block>/p1`, landing kind `low_level` | `building29/p1`: 3 faces 822 / 2,058 / 1,953 m2 at 70.14 (g7477 level y -7.727). Rails -4132, -1951, -2561, -1949 run 193 / 119 / 65 / 104 m inside it; motorways -2912 / -3978 pass 6.7 / 8.1 m beside it, not through |
| Level rows (`S/constraints/platform.py:594 landing_rows`) | hard `z = D + y_lo`, stage 2 | holds the level; correct |
| Level run-outs (`S/planar/cut_runout.py:136 cut_runouts`; caller `S/planar/low_level.py:605`) | rail-grade strip off a level's ends (1.25 %, max 3.5 %, 400 m) | `landing_runouts 0`. Called only for TAGGED covered cuttings, `rail=False`. The station/open-rail arm (`rail=True`, 11-03b (6)) and the road arm (`roads=True`) lost their callers in 51e05f152 (12-04k). The rail arm never climbs (`climbs` is counted and skipped). LGAV rails are plain `railway=rail` |
| Riser exemption (`S/constraints/riser.py:93`) | withdraws rows spanning a low and a high vertex | symptom, not cause: the ground beside the level stands at 76-78, so every row across the rim is withdrawn |
| Road ramp cut (`S/airport/road_ramp.py:1070-1115`, #1531) | road leaves a held pad at the pad's level, climbs at road law | works at the few road vertices touching the level: -3978 70.9 -> 76.5 in 40 m, -2912 70.87 at one node. Road law (5 % design, up to the 20 % terrain cap), not the corridor's strictest (16b amended) |
| Road profile (`S/airport/road_profile.py:557 _osm_levelled`, :626 `core_profiles`) | `preferred_z` for road faces | highway-only admission; the rail cap is already read at :683 (`steep_limits`, 11-18e) and never reached (16a (2)). Rails have no ribbon face, so a rail profile alone moves no ground |
| Rail grade elsewhere | | EXISTS: core levelling outside the patch (`O4_Vector_Map.py:118`, `O4_Road_Grade.py:44`), `law/emit.toml:275` class rows, `law/structures.toml:32-33` rail ramp 1.25 / 3.5 %, `cut_runout`, and `deck_carve._carve_law` (rail first, `_rank` :103). The cut below uses the last one |
| Pad span trim (`S/classify/pad_span_cut.py:47/69`, 12-15e) | pad stops at span abutments | works: -926 (DECK1), -490/-18/-19 (DECK2) are unpadded. Nothing sets the ground under them: rails at 76.6 / 77.5 against undersides that need <= 70.44 / 70.52 |
| Object floor (`S/airport/object_floor.py`) | pack trench floor frame | unit 28 = Trench_00/01/02 + fences at 77.352; blocks generated decks ("a pack trench / corridor / floor stands on it") |
| Deck bridge 22n (`S/planar/deck_bridge.py:425`) | pack hard-deck pieces | Trench_00's taxi pieces refused before lspan7 16254adcd |
| Deck takeover (`S/planar/deck_takeover.py:383 take_frames`, :262 `_frame_members`) | hides a taken frame | control hides 0 of 669. lspan7 226e4c413 takes the object-floor frame (right). e66960a0c also hid Trench_03/04/07/08 (wrong, see 3.1) |
| 17n beside (`S/planar/deck_pack_cover.py:370 _beside`) | refuses a generated piece beside a pack hard deck | E3: "-379 REFUSED (Trench_07 abuts)". Trench_07's plan includes 700 m of trench wall and its road decks |
| Generated decks + cut (`S/planar/deck_carve.py:748`, `S/constraints/deck_carve.py:379 carve_levels`) | cut cells `deck_carve:<id>:<part>` (`graded_strip`), stage-2 constants | none in control. E4: -379 floor 70.639, -6 floor 73.373, cut 29,264 m2, ramps end at terrain |
| Road bridges, airport stage (`S/pipeline/build.py:684 attach_road_bridges`; `S/planar/road_bridge_gen.py:122`) | generated road bridges, before classify | -35: "REFUSED: the pack's hard deck dsf:obj611 (Trench_00) stands on it". -926/-490/-18/-19: no note (page cover under `page_cover_frac`, not in an aeroway deck's approach run) |
| Road bridge clearance (`S/planar/road_bridge_clear.py:178 span_cuts`, `S/constraints/road_bridge_ceiling.py:33`) | cuts lower roads under GENERATED road bridges | never reads a pack-provided bridge |
| Channel §45 (`S/law/structures.toml:556`, `S/constraints/channel.py`) | open channel under a stated crossing | none built at LGAV (not re-derived in this review; lspan6/7 STATE) |
| §34 (5) (`S/planar/structure_underpass.py:155/197`) | bores under aeroway decks | nothing built in control (pack frame in the way). -838/-835 under -6 are tagged `tunnel=yes layer=-1` |
| Census (`tools/check_grade.py:8126 stamp_deck_ground_tears`) | stamps `deck_ground:` refs out of scope | `deck_carve:` refs are NOT stamped; their cells are `graded_strip` (airside side). E4's 4,555 airside rows sit on them |

## 2. The order problem

`attach_road_bridges` (`S/pipeline/build.py:684`, replay mirror `tools/v2_solve_replay.py:2724`)
decides road bridges before classify, on the unhidden pack; the pavement span clip follows at
:716-717. The takeover runs later, in the planar stage. So a bridge refused because "the pack
always wins" loses its deck when the takeover hides that pack object, and a second
`attach_road_bridges` call is a no-op.

Minimal answer: no reorder. The later pass honours the earlier decision.
- DECK1/DECK2 are never in question: their decks are members of the terminal group (3.1).
- -35's deck is one of Trench_00's three plates (2,110 m2; the taxi plates are 7,073 and
  5,960 m2, three separate bodies). The takeover hides only the pieces its generated decks
  replace (the existing 11-20u piece-wise hide: `deck_takeover._with_pieces` :819,
  `S/airport/dsf_row_hide.py:72 pieces_within`), and a piece whose carried route is a road
  (the witness lspan7 added at `deck_bridge.py:425`) stays.
- Fallback only if the object stage did not split Trench_00 (`pieces_within` hides nothing on
  an unsplit placement): re-offer the refused bridge after `take_frames` with the hidden
  objects removed (about +20 lines in `road_bridge_gen.attach_road_bridges`). Stop and report
  before taking it: its span cells are clipped before classify.

## 3. Change set (existing functions only; no new module, no new public symbol)

### 3.1 Base and hide (keep / drop)
Cherry-pick lspan7 `16254adcd` (22n taxi-route witness) and `226e4c413` (object-floor frame
takeover). Do NOT take `e66960a0c`. Control rebake plan: Trench_07 (`dsf:obj617`), Trench_08
(`dsf:obj616`), Trench_03, Trench_02 are members of terminal group g7477 (37 rows, seat z0
77.35); the gate sites DECK1 and DECK2 read "g7477 (0 m off its outline)". The owner is right:
the road decks are the terminal group's (12-15e: group unchanged). Shell = the taken frame only.

### 3.2 `S/planar/deck_pack_cover.py:370 _beside` (about +8)
A pack hard deck that carries a mapped road or rail bridge (the 12-15e span,
`pad_span_cut.span_footprints`; same `carried_route == "road"` witness as 22n) does not model
the TAXIWAY crossing: skip it in both arms (abuts, runs-on-under). Blocks today: Trench_07
abuts -379 (E3), and the kept -35 plate lies 55 m along the same ways. Check the 11-17n
precedent test still refuses.

### 3.3 The pad level ends the cut: `S/planar/deck_carve.py:213 _stretches`, `_deck_paths` :281; `S/constraints/deck_carve.py:107 _deck_floors`, :185 `_profiles`, :379 `carve_levels` (about +45)
- A held LOWER LEVEL (`registries.landings`, kind `low_level`) that a path runs through is a
  stretch `(s0, s1, "level:<ref>")` over the path's run inside the level's polygon. Its floor
  is the level's own height: the pinned value in `fixed`/`values` if the seat rewrite pins it
  before `deck_floor_follow`, else `model.platform.fill_levels(pm)[ref]["z_hi"]` (the reader
  road_ramp's cut already uses, #1531). CHECK FIRST which holds.
- `_profiles` already builds `st` from `floors[oid]`; `floor_profile` and `merged`
  (`S/geom/carve_profile.py:97/138`, 19s (3) (b)) need no change. -379 to the level's rim is
  476 m, inside `_reach_m` (600 m); the gap is shorter than up + down at 1.25 %
  ((77.1-70.64) + (77.1-70.14)) / 0.0125 = 1,074 m, so the floor runs 70.64 -> 70.14 on one
  grade. DECK1 (55 m from the rim) then reads about 70.20, under 70.44, with no deck-specific
  hold.
- The level is never a carve cell (`_untouched` :488 already keeps `building`) and its
  vertices take no carve constant (skip them in `carve_levels`): the pad holds itself, the cut
  welds to its edge. The track bed between the platform faces takes the floor.
- No width change: the floor band stays the deck's `need`; `span` applies under a generated
  deck's ring only.

### 3.4 Ceiling under a group road span on that same path (about +35) — OWNER DECISION D1
North of the pad no taxiway-bridge cut lies in reach: DECK2 is 388 m from the rim, the last
rail node 194 m past DECK2, -6 another 266 m on. From the pad at 1.25 % the rail reaches 75.0
at DECK2, 0.6 m under its underside. 16b (4) asks for a clearance ceiling under the terminal
road decks; no existing pass gives one for a pack-provided deck. Smallest admission: a 12-15e
span the existing path passes under is a stretch `(s0, s1, "span:<way>")`, floor = underside -
`design_clearance_m`, underside from the underside map (group z0 + low: 16a (1)'s witness).
The path is chained past a level or span stretch as it is past a deck (`_past_every_deck`).
Spans never seed a path and never set its width (the two reasons lspan5 missed: 187,000 m2,
KATL rails +13 m). Where the mapped rail ends the path ends; the ramp out from the last
stretch runs at the road cap (16b (4)). If D1 is refused, DECK2 stays unmet and is recorded.

### 3.5 `S/airport/road_profile.py:557 _osm_levelled` admits railways (+6, lspan5 `18a43920b`)
16a (2) / 16d (1). Separate commit, last. It is not what makes the cut (rails have no face);
drop it from the round if any face outside the corridor moves more than 0.5 m at KATL/OMDB.

### 3.6 Not in this round
16c (1) retaining walls: `carve_levels` lowers any road vertex inside a bank; a way outside
the floor band needs a wall face with census wall semantics. Report every mapped way a bank
lowers more than 0.5 m; the pack's own Trench_07/08 walls stay and stand along the corridor.
Expected net: about +130 / -20.

## 4. Owner decisions

- D1 (3.4): admit a group road span as a ceiling stretch on an existing generated-deck path
  (recommended), or leave DECK2.
- D2: bars. "Census <= control" and "no airside node over 0.05 m" contradict 12-07d and root
  CLAUDE.md. 16b (5) "no airside surface moves" contradicts 12-15d for the taxiway over a
  taken plate. Recommended: the 12-07d template below.
- D3: cut cells are `graded_strip`, so their seam rows count as airside. Either stamp
  `deck_carve:` refs as `deck_ground:` are (`stamp_deck_ground_tears`, +2 lines, a
  bar-population change) or report them in their own table. Baseline at an airport that
  already has generated decks was not measured.

## 5. Bars, replay, sites

Bars (12-07d template):
1. -379 and -6: generated decks present, clearance >= 5.0 m (E4: floors 70.639 / 73.373).
2. Along the rail from -379's deck to the level's rim: grade <= 1.25 %, no step over 0.5 m at
   2 m stations, |cut - level| <= 0.5 m at the rim. DECK1 rail ground <= 70.44.
3. With D1: DECK2 rail ground <= 70.52.
4. Hidden placements = the taken frame only; Trench_03/07/08 drawn; -35 has a deck.
5. Airside: movers <= 0.5 m, except vertices inside a taken plate's ring or end landing
   (12-15d), each listed; no new runway/taxi/apron family row over 0.05 m where control has
   none. E4's 0.77 m at 37.931862,23.938915 (pav50, the north-west end of -379) must be
   attributed.
6. Groundside rows reported, never gated; cut rows in their own table; cut plan area and
   floor-band width per path reported (E4 29,264 m2; lspan6 136,000 m2 was the miss).
7. OMDB, KATL, KPHX: airside legal, movers <= 0.5 m; expected no change (no lower level on a
   generated-deck path; KATL/OMDB have no generated deck).

Replay (per `lspan7/run.sh`; captures `/Users/noah/XPTerrainBuilderData/.harness/frames/lb12r2/cap/{LGAV,OMDB,KATL,KPHX}.pkl`,
control `.../lspan6/rep/LGAV_C1`), from `Ortho4XP/`, airports in parallel by memory headroom:

    venv/bin/python tools/v2_solve_replay.py --replay <cap>/LGAV.pkl --from classify --emit <out> --rebake-plan --verify --site ...
    venv/bin/python tools/harness/census.py <out>/LGAV_auto.patch.osm --json <out>/census.json --rows-json <out>/rows.json

Order: 3.1 + 3.2 (expect E3 with -379 generated), then 3.3, then 3.4, then 3.5; one replay each.
Stop at replay evidence (11-17r). Never raise the lane cap; delete scratch builds on report.

Integration `--site` list: LGAV DECK1=37.934321149,23.942289630 DECK2=37.940491464,23.948212453
STATION=37.9350,23.9429 BR379=37.931237,23.939507 BR6=37.943828,23.951319 RB35=37.9309,23.93898;
OMDB P5=25.234392,55.382379 P3=25.2370079,55.3867074 G1935=25.233581,55.3843481; KATL
SHED=33.6263238,-84.4475477 G115853=33.6398672,-84.4116124 G565=33.657954,-84.4236093.
