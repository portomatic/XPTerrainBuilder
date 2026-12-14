# Group pads respec (L3 round 2), 2026-12-14

Fable review (TWO-ROUND-CAP-REVIEW, lpads round 1, head 3d7298b68), committed by the master.
Replaces round 1 of lane L3 (lpads; `outline-groups-spec-20261213.md` §4, L3 row :486).
Law: RULINGS 2026-12-13a/b/d/e/f, 12-14a/b/c/d, 09-30z (1), 09-23a, 09-30f, 12-07a (7), 12-07d, 12-11c, 12-12a/b/c/j.
Code lines are at lpads 3d7298b68. `S/` = `Ortho4XP/src/auto_patch_v2/`; `F/` = the data repo's `.harness/frames/`.
Build-time impact: none expected (one more polygon difference per padded group at classify).

## 0. Why round 1 missed (measured)

KATL, arm4 against r2 (`F/lpads/scratch/KATL_r2/avd.txt`): 680 solve-owned airside vertices moved over 0.01 m, worst 0.18 m (strip 91, taxi 257, apron 332). The chain:
1. Round 1 unioned the group outline into the cluster's root pad polygon (`S/geom/sunk_cluster.py:34-59`). The yield is `drawn.difference(yield_to)` at :58-59, then the union.
2. The yield is the pavement grown by exactly `pad_frontage_m` (`S/classify/evidence.py:605-615`), which is 3.0 m (`S/law/emit.toml:787-800`). The frontage test is `distance <= near` with the same 3.0 m (`S/geom/pad_front.py:24-34`; `S/planar/platform.py:116-124`), so a rim at exactly 3.0 m still fronts the apron.
3. The hangar pad changed:
   - Before: `building43`, 164,712 m2, 776 contacts, 431 held (arm4 replay.log PAD BLOCKS).
   - After (r2): `building44`, 169,135 m2, 833 contacts, 487 held, plus a second held piece of 5,058 m2 with 147 contacts.
4. The solved datum moved from `pad:building43: delta +1.043 m` (arm4 replay.log:654) to `pad:building44: delta +1.207 m` (r2 replay.log:672). Plan D is 289.91 in both, so the solved level went from 290.95 to 291.12. Patch node 33.64257134457,-84.41581043080: 290.95 → 291.11.
5. The apron, taxiway and strip are held to that datum, so they rose with it. Node 33.64496514935,-84.41686110424: 292.02 → 292.20.

## 1. The mechanism: how a pad level reaches airside today

| Step | What happens | Where |
|---|---|---|
| Polygon | Cluster pads are noded with the airside, and the apron is cut back to the pad edge | `S/planar/overlay.py:537,550`; `S/planar/pad_cut.py:69-80` (09-23a) |
| Held or not | A pad region of `cluster_pad_min_m2` (5,000 m2, `S/law/structures.toml:1113`) or more, with airside within `pad_frontage_m`, is planned as a held block | `S/planar/platform.py:187` (`platform_split`); `S/planar/overlay.py:570` |
| Contacts | Every vertex of the pad face that an airside face also carries is a welded contact | `S/constraints/platform.py:693` (`_contact_sets`), :835-902 (`hold_sets`) |
| Near miss | Soft airside vertices within `frontage_near_miss_m` (1.0 m, `structures.toml:763`) join | `S/constraints/platform.py:905-986` |
| Pass 1a | Stage 1 is solved once with the hold rows stripped | `S/solve/design.py:213-216`; `S/constraints/no_step.py:957-975` (`HoldPass.strip`) |
| Datum | D = the feasibility-interval point nearest the median of the contacts' pass-1a values | `S/constraints/no_step.py:456-490`, :571, :624-628 |
| Pass 1b | One hard two-sided row `z_contact - z_D = 0` per held contact; every own vertex of the block at D | `S/constraints/platform.py:989-1004`, :1058-1096, :491-573 |
| Stage 2 | The group seat pins only stage-2 unknowns; a vertex an airside face carries is never pinned | `S/constraints/group_seat.py:780-789` |

The datum already comes from the airside (pass 1a). The pull is the hard hold in pass 1b. It follows the contact set, which follows the pad polygon, so any change to a held root's rim near pavement moves airside.

## 2. The change: outline additions are separate stage-2 pads, and the root is untouched

- **R1. The root is byte-identical to the base lane's.** `closed_outline` goes back to the rings closed (`S/geom/sunk_cluster.py:64`, `_rings_closed`); the union with the outline and `yield_to` are deleted. Every root's polygon, ref and PAD BLOCKS line must equal the OFF arm's.
- **R2. An addition** is `outline_polygon(c)` (`sunk_cluster.py:93`), less:
  - every root pad of every cluster;
  - every earlier addition;
  - the airside keep-off (R3);
  - the pad shades that are not the group's own deck (round 1's `aloft` argument is kept, 14a (1)).

  Pieces under `[building_pad] level_min_m2` are dropped and counted.
- **R3. Keep-off.** All airside pavement and runways are grown by K = `pad_frontage_m + frontage_near_miss_m` = 3.0 + 1.0 = 4.0 m. Both keys already exist, so there is no new tuned number. K lies strictly beyond both stage-1 proximity tests in §1, so an addition can never front, be planned, be held, or share a vertex with an airside face. The G3b mint already applies this rule to new footprint pads (`S/classify/group_pad_mint.py:26-29`); R3 makes it strict.
- **R4. Minting.** Additions are minted in `cluster_pad_pieces` (`S/classify/evidence.py:617`) as extra pieces of the same cluster, after all roots of all clusters. Root refs then keep the OFF arm's numbers, and ownership follows provenance (`S/constraints/group_pads.py:1-27`). Do not use the last-stage `gpad` class: it is laid after the solve, takes no ground a road holds and couples to nothing (`S/pipeline/group_pad_stage.py:1-33`), so it fails 14b (1) and (2).
- **R5. Level.** One height per group (13d, 13f). An addition that shares a rim with its root takes the root's level (`group_pads.py:1-27`: two pads of one group sharing a vertex are one level). Otherwise it takes the group seat's `z0 + 0` (`S/constraints/group_seat.py:780`). Underside levels stay the slicer's job (`S/planar/low_slices.py:294`).
- **R6. A group with no root** (round 1's `outline_pads`) gets its whole pad by R2-R5. It is never held and is seated in stage 2.
- **R7. One law key**, `[outline_groups] pad_outline`, arms R2-R6. It is an experiment knob, removed once adjudicated, and it replaces `pad_skip_aloft` and `pad_yield_airside` (`S/law/structures.toml:1853-1854`).
- **R8. Counter** `outline_pads_fronting` counts additions that `platform_split` would plan. It must be 0, and it is unit-tested.

Why this holds at every airport: stage 1 reads pads only through the rows in §1, and every one of them needs a pad vertex within 3.0 m (or 1.0 m) of an airside face. R1 leaves every such vertex as it was, and R3 forbids new ones.

## 3. The pad polygon over airside pavement, and the rings outside the outline

- **P1.** Additions never lie on airside pavement (R3). 14a (2): where an outline reaches over an apron or taxiway, the apron or taxiway wins.
- **P2.** Roots keep 09-23a: under a group's ground contact the pad keeps its footprint and the apron is cut back. Over pavement, a root keeps only its ground-contact plan: the underside map's root contact cells, closed across `contact_close_m` (3.0 m, `structures.toml:773`), using the existing utility `S/classify/group_pad_mint.py:67` (`_root_footprint`). The rest of the rings over pavement yields. (OWNER Q3)
- **P3.** P2 changes roots, so it moves stage 1. It is a separate step (step 4), measured against the control with its own bar (§6, OMDB), and it runs only after step 2 has shown 0 movers.
- **P4. OMDB evidence.** This is a base-lane effect, already in `F/lgroups/scratch/OMDB_arm5`.
  - The site 25.257131,55.340404 is apron `dsf:pol266#apron1` in the control and inside pad `building25` in arm5.
  - The Concourse D root grew from 55,095 m2 (`building17`, 604 contacts, D 3.38) to 88,844 m2 (`building25`, 588 contacts, D 3.49).
  - Apron cut: 838,201.9 → 858,103.8 m2. Apron re-roled to groundside (`S/planar/reach_after_pads.py:60`): 10 pieces / 97,597.2 m2 → 16 pieces / 131,258.0 m2.
  - The plan puts group 7388's ground contacts 10-29 m from the site (y -0.059), so part of this pad is lawful under 09-23a. Step 0 produces the table that splits it (§7).
- **P5. Rings outside the outline: the outline is right and the rings are wrong.**
  - At KATL 33.6444,-84.4471, no group's outline contains the point; the nearest is `unit:300#116142`, 72.6 m away.
  - Sheet-class parts and railings join their host group as contents and draw nothing (`S/airport/outline_groups.py:557-589`; masks from drawn cells only, :611-614). A cluster's `rings`, however, still carry every live part (`S/airport/placement_family.py:717-748`, :685). Root `building26` is 413,857 m2 in both arms.
  - This round leaves root rings alone (R1). Whether a ground sheet is pad or lot is an owner question (OWNER Q2). The recommended answer, lot (12-12b), is a later, separately measured step.

## 4. 14b: no roads inside, weld at the pad edge, descent outside

- **B1. No road faces inside.** Classify already clips every groundside pavement cell at every pad as drawn: `_cut_back_groundside` (`S/classify/roles.py:1351-1381`, called at :1005 and :1054) and the ribbon clip (`S/planar/ribbons.py:37-38`). Because additions are pad cells at classify (R4), roads and lots inside a padded outline are dropped there. No new ingest filter is written.
- **B2. Weld, no step.** A touching cell is clipped at the pad footprint and shares its rim (roles.py:1351-1381). For an addition, the road call uses `hold=False`: no hillside knife, the 10-13a (3) form already used at `S/classify/pad_road_exit.py:258`. The weld to a touched pad is unconditional (12-12j).
- **B3. Descent outside.** The road leaves at the pad's level, and the one road ramp spreads the lift through the network (12-11c; `S/airport/pad_exits.py`, `S/airport/deck_ends.py`). Step 0 must confirm that an addition beside a held root is a pad of record for `level_pads` and `pad_exits`. If it is not, it is registered in `reg.landings` as a level of its block (`y_lo = 0`, `source = "outline"`) at the slicer's call site (`S/planar/platform.py:394`), after planning.
- **B4. Excepted classes** (bridge, long connector, soft, pit, isolated: `model/group_record.EXCEPTED`) take no pad and keep their roads. They are reported by class and are not counted.
- **B5.** Round 1 left 10 faces / 1,022 m2 inside outlines (18 / 1,210 m2 before), all in groups with no pad. R6 pads those groups. Whatever remains must be B4 classes or the K band.

## 5. The g116142 "float +4.82 (21/112)" is a scorecard artifact

Record 116142 has the root (10,257 m2) and one accepted upper level (y +4.352, 269.0 m2, at 33.6441803,-84.4425733). Of its 48 post samples, 15 stand at y 3.7-4.9, and 13 of those are 104-779 m from that level.
- `S/airport/group_record.py:801-808` selects as a post every upright cell whose bottom is within the band of any accepted floor height, anywhere in the group. That is a height test with no plan test.
- `tools/harness/record_card.py:129-148` then judges each of them at `z0 + y` against the ground under it.

Fix, in `S/airport/group_record.py:801-808`: a post counts for an accepted level only where its cell lies on that level's own cells (within `contact_close_m`); for the root, it counts anywhere. The other posts are listed as "on own deck" and not judged. `posts` feeds only the scorecard and the plan JSON (`S/model/group_record.py:198-206`). This file belongs to the base lane, so land the fix with or after lgroups round 4. Test: a two-level synthetic group with a far post at the upper height gives 0 float rows.

## 6. Bars

There are two comparisons:
- **A/B:** the same tree with `pad_outline` off against on.
- **ARM:** the landed lgroups head's replay (`F/lgroups/scratch/<ICAO>_arm6`, or the landed round's arm).

All five airports (KATL, HECA, LGAV, OMDB, KPHX), A/B:

| Row | Bar |
|---|---|
| Airside movers caused by pads (`tools/airside_value_delta.py`, solve-owned frame) | 0 over 0.05 m; report the count over 0.01 m, expected 0 |
| Stage-1 unknowns, every PAD BLOCKS line, every `pad datum (12-11c)` delta | identical to off |
| `outline_pads_fronting`; additions' area on airside pavement | 0; 0 m2 |
| Apron cut m2, `reach_after_pads` pieces and m2 | identical to off |
| Road and lot faces inside padded groups' outlines (roadsin, promoted) | 0 |
| Road-to-pad steps over 0.5 m (`tools/harness/roadstep.py`) | 0 |
| Pad-to-airside steps | 0 |
| Addition level less its group's level | 0.05 m or less |
| 12-07d template rows 1-5 (`tools/harness/record_card.py`) | no row worse than ARM by more than its bar |

A pad-to-airside step is either of:
- any |dz| over 0.05 m at a vertex or edge that a pad face shares with an airside face;
- a rise over 0.5 m across the K band, between an addition's edge and the nearest airside rim, sampled every 5 m.

Instrument: extend `roadstep.py` with `--pad-air`, and add its `tools/INDEX.md` row.

Per airport:

- **KATL** (capture `F/l2415fix/KATL.pkl`):
  - The 680 movers of round 1 become 0.
  - `building43` keeps 776 contacts, 431 held, plan D 289.91, delta +1.043 (arm4 values; equal to off on the new base).
  - Node 33.64257134457,-84.41581043080 stays at 290.95, and node 33.64496514935,-84.41686110424 at 292.02.
  - Roads inside outlines: 18 faces / 1,210 m2 → 0.
  - Lot steps over 1 m: not above 41, with each new one listed with both levels.
  - Roads over 12 %: not above 106.
  - The g116142 float row is gone (§5).
  - Root `building26` stays 413,857 m2.
- **OMDB** (`F/lb12r2/cap/OMDB.pkl`): the A/B rows as above, plus step 4 (P2) against the control:
  - 0 m2 of pad over airside pavement outside the ground-contact plan.
  - Re-roled apron: 10 pieces / 97,597 m2 or fewer, plus only what the step-0 table shows under ground contact.
  - `dsf:pol266#apron1` cut: 83,065 m2 or less, on the same terms.
  - West-end vertices over 0.5 m (28 in the arm, 25.256-25.258,55.340-55.345): → 0, or listed with the contact evidence for owner sign-off.
  - No root's movers over 0.5 m (12-07a (7)), and no new airside violation.
- **LGAV** (`F/lb12r2/cap/LGAV.pkl`), the 13e lot at 37.9565,23.9572:
  - The lot's group is one pad at one level.
  - Roads -1852, -1853 and -920 meet the pad edge within 0.05 m and descend outside within the road grade cap.
  - No step over 0.5 m inside the outline.
  - Airside A/B: 0 (the arm stands 0.16 m from the control).
- **KPHX** (`F/l2415fix/KPHX.pkl`) and **HECA** (`F/lhecactl/HECA.base.pkl`):
  - The A/B rows.
  - Airside worst against the control: not above the arm's (0.27 and 0.25 m).
  - HECA runs last (its airport stage takes about 1,881 s).

Integration (17r) builds each touched airport once on the merged code. `drawn_gate.py --site`s:
- KATL: `hangar=33.64497,-84.41686`, `garage=33.6444,-84.4471`
- OMDB: `concD=25.257131,55.340404`
- LGAV: `lot13e=37.9565,23.9572`

## 7. Files, effort, order

- **Effort:** high (solver-adjacent geometry). Opus lane, at most 2 fix iterations per target, then stop and report.
- **Wait for lgroups round 4 to land**, and start from the landed head: the files below are shared with it, and lpads' closure twins were red on its modules.
- **From lpads, keep** the tests and the `aloft` argument (0b10a5b7b). **Drop** the union and dec84052d's yield.

| Step | Work | Files |
|---|---|---|
| 0 | Censuses, before any edit (08-30l): P6 traced line by line (outline spec :72). Every reader of a pad piece that is not ring-backed (P1-P8, :66-74), including `level_pads`, `pad_exits`, `group_seat._pins`, `free_pads` and the car-lot cut. The OMDB table per group: apron m2 under ground-contact cells / under other member rings / under outline additions | read-only; `tools/outline_census.py` |
| 1 | R1-R8 | `S/geom/sunk_cluster.py`, `S/geom/cluster_outline.py`, `S/classify/evidence.py`, `S/law/structures.toml`, the outline-groups schema, the stage-code keys and closure twins |
| 2 | KATL replay `--from classify`. Stop at the PAD BLOCKS lines: if any root's line differs from off, fix it before solving. Then the A/B rows | harness only |
| 3 | B1-B3 and the instruments | `S/classify/roles.py` (road call for additions); `S/planar/platform.py` only if B3 needs the registration; `tools/harness/roadstep.py`; roadsin promoted from `F/lpads/scratch/roadsin.py` with its index row |
| 4 | P2 root trim over pavement, with its own bar | `S/classify/evidence.py` or `S/geom/cluster_outline.py`, reusing `_root_footprint` |
| 5 | §5 scorecard fix | `S/airport/group_record.py` (the base lane's file: coordinate) |
| 6 | Replays: OMDB, LGAV, KPHX, HECA. Never two captures or replays at once in the lane | harness only |

Tests (`Ortho4XP/tests/auto_patch_v2/test_outline_pads.py`, headless):
- **T1:** root polygons are equal with the key on and off.
- **T2:** no addition lies within K of pavement; `outline_pads_fronting` is 0.
- **T3:** `hold_sets` and the airside face vertex set are equal on and off, for a synthetic held root with an outline beyond it.
- **T4:** an addition beside a held root ends at the block datum; beside a free root, at `z0`.
- **T5:** a road crossing an addition is clipped at its edge and shares the rim.
- **T6:** the §5 two-level group.

Out of scope:
- removing the frontage hold (OWNER Q1);
- the sheet-rings change (P5);
- car-lot welds to pads (if lot steps rise above 41, stop and report);
- a graded skirt in the K band (OWNER Q4; it is the next mechanism only if the pad-to-airside count is not 0).

Never raise the lane cap. Delete your scratch builds when you report.

## 8. Not verified

- The cause of round 1's failed yield is inferred from code (§0 items 1-2), not measured.
- Which control gate kept the OMDB site out of the control's pad, and whether the site is under walls.
- The part kind of the KATL north-garage ring (needs `tools/outline_census.py STAGE.pkl --probe`).
- How `level_pads`, `pad_exits` and the group seat treat an addition beside a held root (step 0).
- The car-lot cut against new pads; HECA, KPHX and LGAV beyond the lgroups STATE file; the arm6 numbers.

## Owner questions (the spec proceeds on the recommended reading)

- **Q1.** 14b (3) against the standing frontage hold (09-30f, 12-07a (7)). Recommended: the hold stays for the building's own root frontage, and never applies to outline additions.
- **Q2.** Are ground sheets in a group's member rings pad or lot? Recommended: lot (12-12b), as a later measured step.
- **Q3.** Under a building's walls standing on mapped apron (OMDB Concourse D `d_6.obj`), 09-23a keeps the pad. Recommended: keep 09-23a under ground contact, and apply 14a (2) everywhere else over pavement.
- **Q4.** Additions stop 4.0 m short of airside pavement, and the mesh grades the band. Recommended: yes for this round.
