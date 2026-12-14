# Cloud lane lcriticshared — the shared airport critic takes in XPAirportBuilder's critic proposal (owner 2026-12-14)

Owner, 2026-12-14T22:34Z (XPAirportBuilder project thread): "Pickup the handoff to continue that work, and coordinate with
XPTerrainBuilder on the shared AI Critic". The proposal is XPAirportBuilder `docs/CRITIC_PROPOSAL.md` (2026-12-11, owner: "one
overall critic, improved over time and shared by every project and lane"). The XPTerrainBuilder master confirmed (2026-12-14) it has
no critic work in flight, so this lane builds on `claude/lcriticskill` (d2fdf88) and changes only `skills/xplane-airport-critic/`
and its `tools/INDEX.md` row. Nothing in `Ortho4XP/` or `Sources/`; the in-repo `tools/harness/critic.py` is untouched.

Base: origin/claude/lcriticskill. Branch: claude/lcriticshared. Report in the PR body (PR to claude/lcriticskill, never to main).

## Items (proposal section in brackets)

1. WED input [1]: `prepare --wed FILE.wed.xml` reads the visible `WED_AirportChain`s (beziers sampled every 1 m, marking names to
   apt.dat codes, `X (Black)` = +50, hidden ancestors skipped, the `--icao` airport when the file holds several) and writes them as
   120 features over the first pack's apt.dat (`OUT/wed_apt/`, the pack's own 120s dropped, codes cut from its 110 nodes). DSFs still
   come from the pack. `scripts/wed.py`.
2. Taxi-line profile [2]: `--focus taxi_lines` runs the markings checks only, renders `plan_photo` + `plan_lines` (lines thin over a
   lightly dimmed photo, no pavement fill) and adds `references/taxi_lines.md` (draw what is painted; the nine taxi-line types, graded
   under `markings`). `--sites EARLIER/sites.json` reuses an earlier round's boxes by lat/lon; every prepare writes `sites.json`.
3. Two reviewers [3]: `critic.py agree --out OUT A.json B.json` keeps a finding when another reviewer gives the same category at a box
   touching it ON THE GROUND (boxes mapped to e/n, so plan and 3-D views compare), lower severity, mean confidence; majority verdicts,
   'unsure' on a tie. `scripts/rounds.py`.
4. Score against a reference [4]: `ingest --reference HAND.wed.xml` (needs `--wed`) adds the critic's precision and recall to
   report.md/json, the taxi_critic test (agrees at > 3 m of paint > 1 m apart inside the box + 3 m; a site differs at > 10 m).
5. Source dates [5]: `--dates DATES.json` (XPAirportBuilder `layout.source_dates`) dates each site in review.md; `photo_outdated`
   (real_world) is a NOTE: listed in its own report section, never scored. The skill still never touches the network.
6. Fixes [6]: (a) hold distance from an INFERRED RDC / code number is a minor 0.4-confidence question, graded only with `--rdc
   RWY=GROUP` (`*=CD`, `09/27=B2`, ICAO `1`-`4`); (b) a regulation written into `category` is moved to `regulation` with a warning
   when `type` names the category, instead of refusing the file; extra keys (`why`) are kept; (c) "views are 2R wide": documented
   (r is half the view width) in review.md, SKILL.md and rubric.md, behaviour unchanged; (d) a linked tile folder loads its DSF
   (`os.walk(followlinks=True)`; measured 0 -> 3 objects in the smoke twin) and a linked DSF resolves art against its real pack.
   Found on the way: light dots were drawn on every segment, so a 1 m-noded light string read as solid green; now every 15 m.
7. Personas [persona section]: `scripts/personas.py` (list / brief / merge / calibrate against a reference) with the seven persona
   checklists in `references/personas.json`, ported from XPAirportBuilder `layout.critic_personas`.

NOT DONE (needs the Mac or a decision): views at persona eye heights (1.4 / 2.5 / 5 m along the taxi route) and from the tower cab;
calibration on real data (KMSO hand edit for precision/recall; ramp/passenger against the owner's approved and rejected builds, the list
the master owes).

## Bars

- `critic.py smoke` green: the original 14 measured checks, then `smoke_rounds.py` (WED input with a hidden chain and lights, the
  focus, a linked review-copy pack, fixed sites, dates, agree incl. the category repair and a 1-1 verdict split, an unscored note, the
  reference score, `--rdc`). Red on base for the linked pack (0 objects).
- `ruff check` / `ruff format --check` clean on the skill (the base was clean).
- No airport-specific code.

## What the Mac must run

On KMSO (`XP3DModelBuilder/work/kmso/r14gen/live.xml` vs `r15hand/hand.xml`, the pack and `field_v2.png` tiles):
`critic.py prepare --pack PACK --wed live.xml --focus taxi_lines --ortho TILES --out OUT`, two reviewers, `agree`, then
`ingest --reference hand.xml`. Baseline to beat from the proposal: taxi_critic 79 % precision, 25/29 differing sites flagged.
