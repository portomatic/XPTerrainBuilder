# S5 closing spec: the run-out's side bank stops at a passing road (HECA T3 ramp feet)

Fable review of round 1 (lane lramps ce7f7f24a, missed), 2026-12-13. Evidence, scripts and pictures: frames/lrampsrev/. Law: RULINGS 2026-11-04a (8) (#1093 rule 1: the bank stops at the road edge, never across it), 2026-10-14a (2), 2026-12-12h, 12-12p.

## Cause
- The run-out's side banks cut about 55 m out of Airport Road's own pavement: `landing_cut` cuts lot `dsf:pol10` in two, and mapped roads inside a lot have no face of their own (classify/lot_roads.py), so -1219, -3964, -1223 are drawn on bank faces no road row can hold (193.8 m of passing road at HECA).
- Tying the one stub corner (v40320) passes 0.5 m (0.33 / 0.19) but leaves 16-31 % over 10 m: refuted as the fix.
- The regression (-21232 +2.67 m lift) is `foot_chords` added after `alone` (connected_pavement.py:226-227): the landing's level runs through its own strip into the roads at the foot.
- `lunclear` does not cover this spot.

## Build (branch from lramps)
S5-1 `planar/landing.py landing_cut`, new keyword `ways`; call site planar/overlay.py:601 passes `airport`. A LOT is not cut by a run-out's SIDE BANK under a passing mapped road: `passing = union(line.buffer(ribbon_half_width_m(w.tags, law), flat caps)) ∩ union(pad regions with pad_base_ref in runouts)`; lots use `cut = L.difference(passing)`. Ways from `airport/road_ways.road_ways`; a way passes a run-out when its line touches neither that run-out's landing platform nor its block. The strip still cuts the lot; landings and their collars cut as now; road strips unchanged; the lot wins the finger at the face claim; PASS 3 untouched.
S5-2 `constraints/ramp_runout.py`: `foot_ceiling` becomes `runout_ceiling(cs, floor, visual_m)`: every `LANDING_RUNOUT_RULING` Band whose `hi` is under `whole[v].lo + visual_m` is raised to it; called where `foot_ceiling` is now, for all strips.
S5-3 DELETE: `pad_exits.RunoutFoot`, `runout_feet`, `_over_the_bank` + `__all__`; `ramp_runout._road_cap`, `foot_rows`, `foot_chords`; their uses in connected_pavement.py (replace the RUN-OUT FOOT lines by one line per strip: vertices opened, worst m); the stage_code.py pair `("constraints.landing_runout", "constraints.gap_follow")` if no longer imported; the five foot tests of test_runout_foot1212p.py. KEEP the `road_touch` edit and its test, and `constraints.ramp_runout` in the solve stage's modules.
S5-4 TESTS beside test_landing_runout711.py:138: the lot keeps a passing road's width across both banks to the strip's kerbs, no bank face under the way; a road that reaches the landing keeps the bank; a run-out ceiling never stands under its window floor; `join_pavement` gives no lift whose holder is a landing reached through its own run-out. Run the stage/partition/registry/patch/step closure twins, test_no_airport_specific_code, `ratchets.py layers` (planar imports `airport.road_ways`, not classify).

## Gates before the single replay (no solve)
D1 MAP: passing mapped road on a run-out bank over lot ground = 0 m (now 193.8). Residue allowed and listed, 126.0 m: -21232 15.1, -1282 53.0, -1090 56.3, -1149 1.6. Build into tools/harness/roadstep.py as a faces report by `is_bank_ref` (prototypes chk_bank.py, corr.py).
D2 WINDOWS: `join_pavement` on the prefix problem with lallpave3/m/HECA/levels.pkl matched by position: no empty window; no LIFT held by `building5/landingK`; new LIFTs only for building5 on pol10's east part and -1219 / -1223. An empty window = STOP, name the two holders, never tune.
D3 AFTER THE REPLAY: worst 4 m and 10 m grade per way against cap + crossfall (12 %); no way over 12 % that the control did not have (prototype prof.py).

## Bars (control lallpave3/m/HECA, compare graded.json)
- -1219 at 30.115332,31.396764 and -3964 at 30.115277,31.396806: step <= 0.5 m, 10 m grade <= 12 %.
- -1223 at 30.115717,31.397033: no dip, step <= 0.5 m, 10 m grade <= 12 %.
- -21232 at 30.111005,31.390168: 87.0-87.25 within 0.5 m, as control.
- -19324: step <= 0.5 m, 10 m grade <= 12 %.
- Whole airport: relaxed rows not up; airside levels identical by position; no new step over 0.5 m.
Not verified by the review: the new map, the windows and the ceiling counts (the memory gate refused the prefix run).

## Left for later
landing4's lip: -1090 22.1 % and -1282 15.9 % over 10 m (after the owner's forecourt review); PASS 3 banks landing3's whole axis though its strip stands only near the lip.
