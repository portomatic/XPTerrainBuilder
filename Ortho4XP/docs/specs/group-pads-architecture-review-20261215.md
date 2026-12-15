# Group pads: architecture review after two misses, 2026-12-15

Fable scout, read-only (TWO-ROUND-CAP-REVIEW; RULINGS 2026-12-07a (8): two misses on one objective).
This goes to the owner before any further implementation round.
Objective: group pads (RULINGS 2026-12-13b, 14a, 14b, 14c; groups 13a/13d/13f/14d).
Failed rounds: lpads round 1 (`outline-groups-spec-20261213.md` L3) and lpads2 (`group-pads-respec-20261214.md`, branch `lpads2` a9fcfdd9e).
Code lines are at lpads2 a9fcfdd9e. `S/` = `Ortho4XP/src/auto_patch_v2/`; `F/` = `/Users/noah/XPTerrainBuilderData/.harness/frames/`.

## 0. Verdict in five lines

1. The "pid space" lead is refuted as stated. Records and the view share one part-id space. The lane's probe indexed the view's group array by part id; the array is not in part-id order.
2. The real cause is confirmed: the pad clusters cut deck bodies out of their group, and that cut renumbers the whole group. The renumbered ids have no outline, so the group gets no outline pad. At LGAV this removes 62 % of the building outline area from the pad path, the whole terminal-and-station group included.
3. It explains the LGAV station. It does not explain the KATL misses or the LGAV lot; those have three other causes (§2).
4. The existing pad system already holds every mechanism the owner described. The additions design is the right shape. It was keyed to the wrong id, has no level rule of its own, and was held to bars stricter than the law.
5. Recommended: keep lpads2's code, key the outline pad by group, give it the one level rule the last-stage group pad already has, and restate the bars on the 12-07d template (§4).

## 1. Question 1: the pid-space lead

### 1.1 Refuted as stated

| Check | LGAV | KATL |
|---|---|---|
| Parts in the partition / in the view | 14,353 / 14,353 | 124,467 / 124,467 |
| `view.pids` equals 0..n-1 in order | no | no |
| Record's parts by `view.group_of()` (the correct read) | g4576: 3,199 of 3,199 in group 4576 | g4226: 6,455 of 6,455 in group 4226 |
| Same parts by `gids[pid]` (the lane's read) | 4576: 449, 6798: 446, 12922: 215, 0: 208, 5796: 158 | 98238: 2,862, 116142: 2,128, … |

- The view stores `pids` and `gids` in partition order (`S/airport/footprint_view.py:95-96`); the correct read is `group_of()` (:133-136).
- The lane's probe read `gids[int(p)]` (`F/lpads2/scratch/tools/lgprobe4.py:23`). Its numbers are reproduced exactly by that wrong index, so they are an instrument artifact.
- Group records take their groups from `seat_groups` (`S/airport/group_routing.py:57-60`, read at `S/airport/group_record.py:497-498`): the view's ids, re-cut only for connector verdicts. LGAV has 0 cut connectors, so its record ids are the view's ids.

### 1.2 The real cause: the deck cut renumbers the group

1. `plan_clusters` collects every deck body's parts (`S/airport/placement_family.py:625`) and asks for the groups with those parts cut out (:626, `parted_bodies`, :172-184).
2. `cut_groups` drops every group that holds a cut part (`S/airport/footprint_view.py:527-528`), links the group's other parts again by the pre-outline touch relation, and gives each component a new id above every existing id (:559-561).
3. The cluster key is that new id (`placement_family.py:639-642`). The outline is looked up by it (:685). `Outline.rings_ll` returns `()` for an id with no mask (`S/airport/outline_groups.py:378`, :410).
4. `outline_additions` skips a cluster with no outline (`S/geom/outline_pads.py:160`). No addition is minted.

Measured (scratch probe, replay prelude stopped before the planar build; logs and script in `F/padsarch/`):

| | LGAV | KATL |
|---|---|---|
| Deck parts cut | 479 | 1,166 |
| Groups hit | 2 (g4576 672,677 m2; g4431 44,487 m2) | 8 (g124446 88,670 m2; g2 23,795 m2; six under 4,000 m2) |
| Highest view id / lowest renumbered id | 13,644 / 13,645 | 124,466 / 124,467 |
| Building-record outline area lost / total | 717,164 / 1,154,685 m2 (62 %) | 112,466 / 1,146,079 m2 (10 %) |
| Outline area that reaches a cluster / all outline area | 444,104 / 1,197,000 m2 | 1,063,396 / 1,201,923 m2 |
| g4576 as clusters | 952 clusters under 951 new ids, none with an outline | not applicable |

- The docstring says "ONE CLUSTER PER GROUP" (`placement_family.py:580-590`). That is false for every group that holds a deck: the LGAV terminal group is 952 clusters.
- The instruments share the defect. The roads-inside count reads outlines from the clusters (`F/lpads2/scratch/tools/lgprobe.py`, `Ortho4XP/tools/harness/roadsin.py`), so at LGAV it never looked inside the terminal group.
- Round 1 had the same defect: it unioned the outline per cluster.

## 2. Did pads ever see the outline groups correctly?

Partly. Groups with no deck are seen correctly. Each miss, by cause:

| Miss | Deck cut? | Cause |
|---|---|---|
| LGAV station 37.9368,23.9458, post bottoms +14.35 m | yes | §1.2. No outline pad was ever minted for g4576 |
| KATL additions off the group level: g381 +2.73, g102550 +0.68, g4226 -0.25 | no (each is one cluster with its outline) | An addition has no level rule of its own. g381 is a leaf cluster (not walled, 1,487 m2) and g102550 is under the 5,000 m2 minimum (562 m2): neither has a root, so the addition is a new pad whose level comes from one derivation and the group's zero from another |
| KATL roads inside outlines 17 faces / 1,091 m2 | no for the named rows | The rest are classes the mint leaves on purpose: the 4.0 m band beside airside, the gap between two groups' pads, gap pieces (`gap:16` 657 m2, `gap:43`, `gap:60`), apron pieces cut off by pads (`dsf:objpav292#beyond1` 682 + 548 m2), excepted groups. The bar "0" named none of them |
| KATL pad-to-airside steps 10 | no | 9 of the 10 are on root pads and exist with the arm off. One is on a new pad (building130). The bar "0" was not reachable in the A/B |
| KATL lot steps 43 against 41 (33.6528,-84.4245) | no | A car lot against a new pad (carlot:137 against building138, 1.23 m). The respec put car-lot welds to pads out of scope and then gated on them |
| LGAV lot 37.9565,23.9572 | no (g6753 is one cluster with its outline) | The point is 14.8 m outside the outline and the outline has no hole there (`F/lpads2/results/LGAV.outlines.json`). Flat painted ground draws no outline (13a (2)), so no pad rule can reach it. It is an outline question for the owner (§6 Q1) |

Two bar defects made both rounds read worse than they were:
- Round 1's second run moved airside 0.18 m at worst (680 vertices). The law is "airside movers at most 0.5 m, no new airside violation" (12-05c, 12-07d row 2; root `CLAUDE.md`: never "0 movers"). Whether a new violation appeared was not recorded, so that run was stopped on a bar the law does not set.
- The respec then required stage 1 to be identical. That forced the 4.0 m stand-off, and the stand-off makes 14b (3) ("a pad touching airside welds smoothly") unreachable where an outline meets pavement.

## 3. Question 2: does the existing system already express the owner's model?

Yes. Each sentence, against what exists:

| Owner's sentence | Existing mechanism | Missing piece |
|---|---|---|
| "a pad under the whole group" | Cluster root pad for the building's own footprint (`S/geom/cluster_outline.py:373`, rules 2-10; mint `S/classify/evidence.py:626-738`); lpads2's additions for the rest of the outline (`S/geom/outline_pads.py:137-196`) | The outline is keyed by the re-cut id (§1.2). Key it by the group |
| "inside the group everything should get a pad" | Additions keep the group's own decks' ground (`_less_shades`, `outline_pads.py:108-121`) | Leaf and under-minimum groups get an addition with no root; see the level row |
| "cut pads lower at the foot of the station, which would create the pit" | The slicer cuts a root pad at its group's lower underside levels, including cells beyond the root (`S/planar/low_slices.py:294`, `_beyond`) | Not verified that the slicer cuts an addition. No slicer, seat, level-pad or pad-exit file names additions (grep). The respec's step 0 census was to answer this and was not run |
| "at one level, further levels from the underside map" | One seat per group, pads pinned at `z0 + y_k` (`S/constraints/group_seat.py`; ownership and level `S/constraints/group_pads.py:1-27`) | An addition with no contact cells takes "the nearest witnessed pad" or a free stage-2 seat. The last-stage group pad already has the right rule: the record's root level, never the tread plurality (`S/classify/group_pad_mint.py` module doc). Additions need the same rule, and all pieces of a group must ride one zero |
| "the pads will carry the roads inside" | Classify clips every groundside cell and ribbon at a pad (`S/classify/roles.py:1351-1381`; `S/planar/ribbons.py:37-38`) | The leftover classes of §2 have no rule: absorb or list |
| "road shapes weld to the pad edges" | The clip shares the rim; the weld is unconditional (12-12j); additions switch the hillside hold off (`roles.py:990`, `S/classify/outline_cells.py:32`) | Pads of record and pad exits (`S/model/level_pads.py`, `S/airport/pad_exits.py`) for an addition: not verified (lpads2 STATE: not done) |
| "our grading rules should grade the roads and rails from that pad outward" | Pad exits seed the one road ramp (12-11c, `S/airport/deck_ends.py`); the rail link is flat at stations and follows terrain between (14d) | Same as the row above |
| "pads touching airside must weld smoothly" | Under a building's walls: apron cut back to the pad (`S/planar/pad_cut.py:69-80`, 09-23a) and the frontage hold (`S/constraints/platform.py:835-1004`, 09-30f) | For outline ground that is not under walls there is only the 4.0 m stand-off and bare ground (§6 Q2) |
| "aprons/taxiways win over pads" | Rule 4 of `cluster_outlines`; the stand-off K = 3.0 + 1.0 m (`S/model/outline_pad.py:44-48`); a vertex an airside face carries is never pinned (`group_seat.py:780-789`) | Nothing. lpads2 measured 0 solve-owned movers at KATL (18,396 vertices) and LGAV (4,399) |

### 3.1 Additions, or the outline as the root polygon?

Keep the additions. One owner (the group), one surface per level, two solve stages.
- The outline as the root polygon was measured twice: 0.86 m and 0.18 m of airside movement at KATL. Stage 1 holds whatever the root's rim touches (respec §1), so a forecourt would pull the apron. That is groundside pulling airside, which 14a (2) and "airside is king" forbid, and it buys nothing.
- An addition is already "an extra piece of the same cluster" (`cluster_pad.py:613-620` merges it with its root). It differs from the root only in never fronting airside. That is the owner's model with the building's own frontage left in stage 1.
- The owner is right that this is a modest revision. What failed is the key, the level rule and the bars; no new machinery is needed.

The ground under one group has six pad populations today, each with its own footprint rule, level rule and airside stand-off: root, footprint-cache pad (walled, under 5,000 m2), underside slice, registered landing or upper level, last-stage group pad (`gpad`), outline addition. The recommendation removes one (the `gpad` mint yields to additions wherever both apply, and is deleted once the round is adjudicated) and gives the additions the `gpad` level rule.

### 3.2 Consumer census (RULINGS 2026-08-30l): every pass that reads a pad, a cluster or an outline

"Read" = I read the lines. "Grep" = found by search only; the lanes trace these before editing.

| # | Pass | Where | Reads | Effect of the design | Checked |
|---|---|---|---|---|---|
| 1 | Cluster derivation | `S/planar/cluster.py:261`; `S/airport/placement_family.py:567-697` | partition, view groups, deck and connector cuts | Clusters, keys and rings unchanged. Only the outline lookup changes (:685) | Read |
| 2 | Group re-cut | `S/airport/footprint_view.py:503-572` | view groups, cut parts | Unchanged this round (§7) | Read |
| 3 | Pad mint | `S/classify/evidence.py:626-760`, :929; `S/geom/cluster_outline.py:373`, :754 | clusters, shades, airside, outline arm | Roots identical; additions per group | Read |
| 4 | Outline additions | `S/geom/outline_pads.py:137-196`; `S/model/outline_pad.py` | cluster outline, roots, K, apart gap, shades | Iterates groups, not clusters | Read |
| 5 | Pad census (pad to cluster) | `S/constraints/cluster_pad.py:113`, :278, :613-620 | the same mint, planar faces | Must take the same per-group additions (one population, two readers) | Read in part |
| 6 | Ownership and level | `S/constraints/group_pads.py:79-81` | pad to cluster to group by parts | Ownership already resolves by parts. Level rule for additions changes | Docstring read |
| 7 | Group seat and pins | `S/constraints/group_seat.py:780-789` | records, owned pads | All pieces of a group on one zero | Docstring read |
| 8 | Block planning and hold | `S/planar/platform.py:187`; `S/planar/overlay.py:570-580`; `S/planar/pad_blocks.py:485`; `S/constraints/platform.py:693-1096` | pad regions near airside | None: additions never front (R8 counter stays 0) | Respec §1; not re-read |
| 9 | Apron cut and clip | `S/planar/pad_cut.py:69-80`; `S/planar/reach_after_pads.py:60` | root pads | None | Docstring read |
| 10 | Underside slicer | `S/planar/low_slices.py:294` | root pads, records' lower levels | Must cut an addition at its group's lower levels (the pit) | Docstring read; behaviour not verified |
| 11 | Pads of record, pad exits | `S/model/level_pads.py`; `S/airport/pad_exits.py` | pads fixed in stage 1, pads seated later | An addition must be a pad of record | Grep; not verified |
| 12 | Road and lot clip | `S/classify/roles.py:990`, :1351-1381; `S/classify/outline_cells.py`; `S/planar/ribbons.py:37-38` | pad cells | Leftover classes absorbed or listed | Read in part |
| 13 | Last-stage group pads | `S/classify/group_pad_mint.py`; `S/pipeline/group_pad_stage.py` | records, every other pad (`has_pad`) | Yields to additions; shares its level rule | Docstring read |
| 14 | Jetway strip | `S/constraints/jetway_strip.py:153` | pad faces, skips additions | None | Grep |
| 15 | Sunk ground | `S/classify/pad_sunk.py:179-263`; `S/planar/landing.py:363`; `S/geom/sunk_cluster.py` | clusters | None | Grep |
| 16 | Apron shelf | `S/planar/apron_shelf.py:94-104` | small clusters' outlines | None | Grep |
| 17 | Slope witnesses | `S/geom/slope_pad.py:111`; `S/geom/pad_base_slope.py:133` | clusters | None | Grep |
| 18 | Underside maps and levels | `S/airport/unit_underside.py:79`, :397, :411; `S/airport/underside_levels.py:108`; `S/airport/underside_composite.py:136` | cluster id to unit | None (ids unchanged) | Grep |
| 19 | Sunken ramps | `S/airport/sunken_ramp.py:303-326` | clusters | None | Grep |
| 20 | Plan JSON | `S/pipeline/publication.py:399`, :439 | clusters | None | Grep |
| 21 | Object-stage bodies | `S/airport/footprint_unit.py:359`; `S/airport/footprint_seats.py:104` | groups cut at connectors only | None | Grep |
| 22 | Instruments | `tools/harness/roadsin.py`; `tools/harness/roadstep.py --pad-air`; `tools/harness/record_card.py`; `tools/outline_census.py` | outlines from clusters | Read outlines per record from the view | Read in part |

Heightfield emittability: an addition is an ordinary pad face in the planar map, as in lpads2 (emitted in both A/B arms). No new region class is added.

## 4. Question 3: the one recommended design

**Group-keyed outline pads.** Start from `lpads2` a9fcfdd9e. Roots, stage 1 and the airside stand-off stay exactly as they are.

- **G1. Key by group.** The outline a pad reads is the outline of the view group its parts belong to, never a re-cut id. Additions are minted once per group record of class `building` (excepted classes take none, as today), from the view's own outline, less every root of every cluster. The piece id stays `<cluster id>/+<k>`, on the group's cluster with the largest root, else its largest cluster. Cluster keys, ids, rings and roots do not change.
- **G2. One level rule.** A piece of a group's outline pad stands at `z0 + y`, where `y` is the record's underside level over that piece and the record's root level where the piece has no contact cells. This is the rule the last-stage group pad has. Every pad piece a group owns rides the group's one zero. "Nearest witnessed pad" no longer applies to additions.
- **G3. The pit.** The slicer cuts a group's lower underside levels out of its additions as it does out of a root. Trace first (census row 10); change only if the trace shows it does not.
- **G4. One mint for groups with no root.** Where a group has an addition, the last-stage `gpad` mint yields (it already counts `has_pad`). Delete the `gpad` mint after the round is adjudicated, if no group still needs it.
- **G5. Leftovers inside an outline.** After the mint, a groundside road, lot or gap cell that lies more than half inside a padded outline is absorbed into that group's pad. The 4.0 m airside band, the gap between two groups' pads, apron-origin pieces and excepted groups are listed by class with their area and are not counted as roads inside.
- **G6. Instruments.** The roads-inside count, the level check and the outline dump read outlines per record from the view.
- **Not in this design:** any change to roots, the frontage hold, the stand-off, the deck cut itself, or the outline rule.

### 4.1 Bars (12-07d template; airside legal, groundside plausible; approved is not frozen)

A/B = the same tree with `[outline_groups] pad_outline` off and on, at KATL, LGAV, OMDB, then KPHX and HECA.

| Row | Bar |
|---|---|
| 1. Scorecard (`tools/harness/record_card.py`) | No group worse than off by more than the visibility bar (0.05 m pavement and airside contacts, 0.5 m ground). Named witnesses improve: see sites |
| 2. Airside (`tools/airside_value_delta.py`, solve-owned frame) | Movers at most 0.5 m; no new airside violation (a runway, taxi or apron family row over 0.05 m where off has none); thresholds on pins. Report the count over 0.01 m; 0 is expected because roots are untouched, but it is not the bar |
| 3. Seat agreement | Patch seat against object-stage seat per group within 0.05 m (airside contact) or 0.5 m (other); diff the plans |
| 4. Groundside, reported in its own table, not gated | Roads inside padded outlines by class (0 outside the listed classes is the aim); road-to-pad steps over 0.5 m; lot steps over 1 m, each new one with both levels; pad-to-airside steps on new pads only, against off; roads over 12 % |
| 5. Object count (12-07b) | Every placed row written once |
| Coverage (new) | Every building-class record with an outline has it minted or listed with a reason. Minted plus listed area = total outline area (LGAV today: 444,104 of 1,197,000 m2 reaches a cluster) |
| Level (new) | Every pad piece of a group within 0.05 m of `z0 + y` of its level |
| R8 counter | `outline_pads_fronting` = 0 |

### 4.2 Sites (`drawn_gate.py --site`, at integration, one build per touched airport)

| Site | Witness |
|---|---|
| KATL `hangar=33.64497,-84.41686` | g4226: addition within 0.05 m of the group level (was -0.25); node stays within 0.5 m of off |
| KATL `garage=33.6444,-84.4471` | reported only: no outline contains the point (respec P5) |
| KATL `strip=33.64117,-84.42188` | no strip mover over 0.5 m (lpads2: worst 0.35 m after the jetway fix) |
| KATL `b95=33.6556,-84.4218` | g696 seat: lpads2 moved it 296.99 to 296.13. With G2 the addition takes the root's level; report the seat and the scorecard row, bar row 1 |
| KATL `lot=33.6528,-84.4245` | reported: carlot:137 against building138, both levels |
| KATL g124446 (88,670 m2, the largest deck-hit building group; near 33.6403,-84.4177) | gains its outline pad (G1); scorecard row not worse (off: bury -5.90) |
| LGAV `station=37.9368,23.9458` | g4576 has an outline pad; post bottoms worst +14.35 m falls to 0.5 m or less, or each remaining post is listed with the underside level under it for the owner |
| LGAV `lot13e=37.9565,23.9572` | reported only; waits on Q1 |
| OMDB `concD=25.257131,55.340404` | A/B rows only. The site's own defect is a root effect of the base lane (respec P4) and is not this round's |

### 4.3 Lane split (two Opus lanes, effort high, files do not overlap; both branch from `lpads2` a9fcfdd9e)

| Lane | Work | Files | Evidence |
|---|---|---|---|
| A: key and mint | G1, G6; coverage row; trace census rows 1-5, 22 first | `S/airport/placement_family.py` (outline lookup only), `S/geom/outline_pads.py`, `S/model/outline_pad.py`, `S/classify/evidence.py` (the call), `S/constraints/cluster_pad.py` (the census's call), `tools/harness/roadsin.py`, `tools/outline_census.py`, `tests/auto_patch_v2/test_outline_pads.py` | LGAV replay (station, coverage), then KATL (g124446, R8 = 0, airside row) |
| B: level, pit, leftovers | G2, G3, G4, G5; trace census rows 6, 7, 10, 11, 13 first and report the trace before editing | `S/constraints/group_pads.py`, `S/constraints/group_seat.py`, `S/planar/low_slices.py`, `S/classify/group_pad_mint.py`, `S/classify/outline_cells.py`, `S/classify/roles.py`, `S/model/level_pads.py` only if row 11 needs it; a new test file | KATL replay (g381, g102550, g4226, b95, roads-inside table). B's KATL sites are in groups the deck cut does not touch, so B does not wait for A |

- Integration replays LGAV once more on A + B: the station needs both (the pad from A, its levels from B).
- Captures: `F/l2415fix/KATL.pkl`, `F/lb12r2/cap/LGAV.pkl`, `F/lb12r2/cap/OMDB.pkl`, remapped for the 12-14 pack rename with `F/lpads2/scratch/tools/remap_keepalive.py` (it should be promoted to `tools/` on this, its third use).
- Entry: `tools/v2_solve_replay.py --replay CAP --from classify --emit DIR --rebake-plan --verify`. Lanes stop at replay evidence (17r). Never raise the lane cap. Delete scratch builds at report. No airport-specific code.
- Tests: T1 a group whose deck is cut still mints its outline pad once; T2 roots equal with the arm on and off; T3 a rootless group's addition stands at the record's root level; T4 two disjoint pieces of one group share one zero; T5 a lower underside level under an addition is cut as a slice; T6 a gap cell inside an outline is absorbed and an apron-origin piece is listed.

### 4.4 Build-time impact

- Mint: one polygon difference per group in place of one per cluster. Neutral or lower.
- Solve: stage 1 unchanged. Stage 2 gains pad faces where the deck-hit groups get their pads: up to 717,164 m2 of outline at LGAV, less its roots; 112,466 m2 at KATL. No new unknown class.
- Expected under 1 % of the airport stage; not measured. Read `<ICAO>.report.json` stage clocks at the integration build. HECA last (airport stage about 1,881 s; the 5 % cap of 12-12a (d) applies).

## 5. What would prove this wrong

- If lane B's trace shows the slicer cannot cut an addition without a block (a rootless group has none), G3 needs the landing registration the respec named in B3 (`S/planar/platform.py:394`). That is a third file for lane B, not a new mechanism.
- If the LGAV station's posts still float after G1-G3, the underside map under the station is the cause (LGAV records: lower levels 3 accepted + 2 unwitnessed). That is a level-witness question for the owner, not a pad question.

## 6. Owner questions

- **Q1 (Athens, the raised car park about 2.2 km north of the main terminal, the one with the retaining wall on its north-west side and the road ramping down).** The car park's surface is flat painted ground. By your rule flat ground does not draw a group line, so the car park lies outside the building group's line and gets no pad; the spot you named is 15 m outside it. Should paved ground that lies between a group's buildings and its own retaining wall count as inside the group? Recommended: yes, where the buildings and the wall enclose it; otherwise it stays a lot that welds to the pads.
- **Q2 (anywhere a forecourt pad reaches an apron, for example beside the Delta hangars at Atlanta).** Under a building's walls the apron meets the pad directly, as today. Where the pad is open forecourt, we stop it 4 m short of the apron and let the ground slope across those 4 m. Is that acceptable, or do you want the forecourt paved up to the apron edge and graded to meet it? Recommended: accept the 4 m band for this round and look at it in the sim.
- The respec's Q1-Q4 are still unanswered. Q2 above replaces its Q4. Its Q2 (ground sheets in member rings) and Q3 (walls on mapped apron at Dubai Concourse D) concern roots and are not needed for this round.

## 7. Debt found, not in this round

- The deck cut (#2383) and the connector cut still re-link a hit group by the pre-outline touch relation. Under 13a and 14d the view already decides what a deck joins. Removing the re-cut would make one cluster per group true, but it changes roots (LGAV fragments include a 592,819 m2 unwalled cluster), so it moves stage 1 and needs its own measured round.
- The scratchpad shared by this session held a stale `grp.py` that shadows the standard library; a probe placed beside it fails at import.

## 8. Not verified

- Whether the slicer, pads of record, pad exits and the group seat handle an addition (census rows 6, 7, 10, 11): docstrings and grep only.
- Census rows marked "Grep".
- Whether round 1's 0.18 m run produced a new airside violation.
- Why g381 and g102550 read +2.73 and +0.68: inferred from the two level derivations, not traced.
- The class of each remaining roads-inside row beyond the refs in `F/lpads2/results/KATL_on4/roadsin.json`.
- What the underside map reads under the LGAV station; the LGAV record shows root level +5.95 m against a door line at -0.02 m, so the forecourt level there needs a replay to judge.
- OMDB, KPHX and HECA: lpads2 did not run them; nothing here is measured there.
- Build-time numbers.
- The KATL probe ran on `F/l2415fix/KATL.pkl` and the LGAV probe on `F/lb12r2/cap/LGAV.pkl`, both remapped, on the lpads2 tree; no solve was run.
