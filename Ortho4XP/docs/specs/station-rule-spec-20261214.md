# Spec: a deck rides its station; a span is its own link (RULINGS 2026-12-14d)

Fable review (TWO-ROUND-CAP-REVIEW of lgroups round 4, 6a3e33588, reverted in cdc908839), committed by the master.
Base: lgroups cdc908839. Law: RULINGS 2026-12-13a (3), 13d, 13f, 14c, 14d. Paths are under `Ortho4XP/src/auto_patch_v2/`.
Effort: high. One Opus lane. Scratch reads by the scout: `/private/tmp/claude-501/s/311984910179/scratchpad/scout14d/`
(sc_full.py, sc_full2.py, sc_fin.py).

## 1. What happened (measured)
- **Round 3** (`airport/outline_decks.py:93-117`, `join`): a deck component that meets two or more groups keeps its own label. At LGAV that component is the terminal's forecourt road deck with its ramps, the footbridge and some trench pieces. In arm5 it is g9248: Platform1 7, Platform4 98, Train2 22, Train4 3, Trench_07 4 and Trench_08 5 parts; z0 77.414.
- **g4576 +8.51:** the top posts (authored y about 8.2) are Train_trans and Train1 pieces standing on the forecourt deck. They are loose raw groups (79, 206 and 910 cells) that the stray rule (`airport/outline_groups.py:296-313`) left outside the deck's group.
- **g9248 +4.72:** the forecourt on its own zero stands 4.7 m over our ground at its north end. In ctl, with the forecourt in the terminal's group, the same row read 0.572.
- **Round 4** labelled per body against ANY group. Lamp groups of 13-90 cells counted as stations and tore bodies off their structures. It also changed only `ras.node`, so the cell masks kept the old label.
- **Correction to round 4's stated cause:** group 86 is the landside group holding the rail station, not the terminal. Train4 riding 86 is right under 14d.
- At OMDB, HECA and KPHX, no deck component meets two groups (U5).

## 2. Definitions
All are on the link grid (`law/structures.toml:1840`, 1.0 m). "Meets" means the same cell or one of its eight neighbours, as `join` does today.
- **STATION:** a raw non-deck group (label < `first`, read BEFORE the stray rule) with area >= `link_core_min_m2` (1000, :1844) and inner radius >= `link_core_min_radius_m` (10, :1845). This is the link law's building test (`airport/outline_links.py:127-136`). No new key and no name list.
- **CONTACT STRETCH** of a deck body at a station: the interval its station-meeting cells cover along the body's principal axis. The axis is the SVD of the cell centres, as in `airport/deck_profile.py:334-347`. This reuses the rail system's definition (`deck_profile._nodes` 423-482, `_station_span` 628-636), not the call.
- **SPAN body:** a deck body that meets two or more stations and has, between the stretches of two DIFFERENT stations, a free interval >= `link_min_gap_m` (30, :1842) that is also longer than its longest stretch at any one station.
- **PIECE:** the bodies of the component left after its spans are removed, joined where cells meet.
- **PLATFORM:** a piece that rides a station.

## 3. The rule
Scope: ONLY the `join` branch where a deck component meets two or more final groups (`outline_decks.py:115-116`). A component meeting one group or none stays byte-identical to round 3.
1. Find the stations the component meets. If there are none, keep round 3 (own label).
2. Find its span bodies. Each span keeps a label of its own.
3. Each piece rides the ONE thing it meets most, counted in the piece's own meeting cells: a station or a span. Ties go to the station before the span, then the larger area, then the lower label.
4. A piece riding a station takes that station's FINAL label by mapping. Two stations are never drawn into one raster component.
5. **ABSORB** (13a, 13f): a raw non-deck group that is not a station and meets a platform takes that platform's station label. This overrides the stray rule for that group. Groups meeting only a span are untouched.

## 4. Body or piece
The membership atom stays the BODY. A deck COMPONENT is split into spans and pieces; a body is never cut. A single mesh that reaches two stations is a span whole. Most deck bodies meet no station (LGAV: 116 of 119 forecourt bodies), so they follow their piece.

## 5. Where
- **`airport/outline_decks.py`:** new `ride(nd, deck, ras, final, first, grid, rules) -> (Raster, final)` for the two-or-more branch; `join` is otherwise unchanged. Helpers: `_cells_of` (from `git show 6a3e33588`), stations, spans, pieces. `rules` comes from `outline_links.link_rules(law)` (`outline_links.py:53-65`).
- **`ride` returns a RE-LABELLED raster:** new raw labels appended to `area`, and `node`, `lab` and `query` all rewritten, because `labels()` reads all three (`outline_groups.py:524, 525, 610`). An uncovered deck cell takes its nearest covered cell's label, as `split_links` does (`outline_groups.py:667-747`).
- **`airport/outline_groups.py`:** `_drawn` (316-329) takes the rules and calls `ride`; `derive` (332-347) and `labels` (523) pass them. No other file, no new module, no new stage-code key.
- **Tests** in `Ortho4XP/tests/auto_patch_v2/test_outline_groups.py`:
  - T1: a deck along A that grazes B forms one group with A, and B stays separate.
  - T2: a span between A and B (10 m at each, 40 m free) is its own group, its piers ride it, and A and B stay separate.
  - T3: absorb beats stray.
  - T4: 20-cell groups are never stations.
  - T5: one or no group gives the same result as round 3.
  - T6: the `labels()` masks follow `ride`.

## 6. Order and bar
1. Code and tests. Run `tools/blast.py` first; ratchets `dupes --near`, `unused`, `layers`.
2. **LABELS-ONLY diagnostic** before any replay, at LGAV, OMDB, HECA and KPHX (patterns: scratchpad/stdiag.py, lab3.py). Stop and report the raw numbers, with no tuning, unless all of these hold:
   - S1: the largest LGAV Platform1 body is in Terminal_main*'s group.
   - S2: the only span is the long Train2 body, and its piers are in its group.
   - S3: terminal, Sofitel and rail station (Train3/5/6) are three groups.
   - S4: the bodies at the g4576 post positions are in the terminal's group.
   - S5: zero branch components at OMDB, HECA and KPHX (otherwise replay that airport and judge it).
3. **Replays:** LGAV, then OMDB; HECA and KPHX only if S5 fails. KATL has no flag decks. Stop at replay evidence (17r).
4. **Bar** (master-confirmed 2026-12-14):
   - **LGAV** against scratch/LGAV_arm5 and ctl:
     - O5 rows g4576 +8.51 and g9248 +4.72 gone.
     - g7643 +1.69 accepted and NOT in this lane's bar: it is a stray-rule row 19 m from any deck (see 7).
     - Flawed groups not above 16, and no arm5 one-height group flawed. The one-height COUNT may fall by one per several-row group merged into its station; list each by arm5 gid.
     - MOVED not above 32.
     - Airside not above 0.16 m.
     - Report the footbridge group's z0 against 77.414 and its O1/O5 rows.
   - **OMDB:** groups 5914 / 7371 / 1987 as in arm5; apron site 0 vertices over 0.5 m.
   - **HECA, KPHX, KATL:** identical.
5. **Report:** net lines, new public symbols (`ride`), and a Process line. Never raise the lane cap; delete your scratch builds when you report.

## 7. Limits and unverified
- **U1:** the LGAV estimates are 1 m reads, not the engine's 0.25 m raster; step 2 replaces them.
- **U2:** the forecourt returning g9248 to about 0.57 is inferred.
- **U4:** span seating (feet versus `deck_profile.warp_decks` 736-789) is unverified. Report any span whose lowest authored y is above 1 m.
- **U5:** no branch at OMDB, HECA or KPHX is inferred.
- **Follow-up (not this lane):** g7643's tiny TowerTerm_Aera-Cargo1 piece is sent by `_strays` to its file's largest group, the hotel, 350 m away. "Nearest group" instead of "largest" is a separate strays change with its own replays.
- **Fallback (master's call only):** if S1, S3 and S4 pass but span seating misbehaves (U4), drop rule 2 so that the whole component rides its largest station.
