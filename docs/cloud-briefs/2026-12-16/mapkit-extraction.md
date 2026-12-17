# Cloud lane mapkit — extract SceneryMapKit for XPAirportBuilder (owner-approved 2026-12-16)

Owner (Noah), 2026-12-16: "Share as much as possible with XPTerrainBuilder so improvements in either go into both apps"; card
"Library in XPTerrainBuilder"; master's card "Full extraction now, cloud lane". The master's answer (handoff
`~/Dropbox/X-Plane/Scenery Dev/HANDOFF-xpab-library.md`, 2026-12-16 23:58Z) fixes the scope below. Effort high (new library boundary).

Base: origin/claude/beta12-int (6e143307). Branch to push: claude/project-thread-iyoqvw. Report in the PR body of a DRAFT PR to
claude/beta12-int (never main); never merge, comment on issues, or contact the owner. Read CLAUDE.md, Ortho4XP/CLAUDE.md,
tools/INDEX.md. `tools/blast.py <file>` before editing any file in Sources/ or Ortho4XP/src. Never raise the lane cap; delete your
scratch builds when you report.

CLOUD LIMITS: no Swift toolchain in the container (swift is not installed and download.swift.org is blocked). The draft PR's CI
(`Build & test (macOS)`, macos-15, Xcode 26: swift build, swift test, release build) is the Swift compile check: open the draft PR
early and iterate on its CI. Python/Qt tests run locally (Ortho4XP/venv or a venv you make; Qt offscreen). The before/after
screenshot bar is the Mac master's at merge: state exactly what it must compare.

## Consumer: XPAirportBuilder

shizumaat/XPAirportBuilder (SwiftUI Mac + Qt Win/Linux + JSON-lines Python engine) is redesigned around one airport: a world map
with imagery providers as reference, this app's multi-field airport search, and an inspector with an activity area and console.
It depends on this repo by SwiftPM git URL (products `SceneryKit`, `SceneryMapKit`) and imports the Python/Qt twins from a
checkout ($XPTB_ROOT, beside it, or ~/XPTerrainBuilder). It supplies its own layers: airport pins in four states (custom /
disabled / msfs / default), a pack-layout overlay (pavement rings, lines as lat/lon), its own key items. It already loads
Ortho4XP/src/auto_patch/gateway_api.py by file path.

## Items

1. **Package.swift.** `SceneryKit` becomes a public library product. New target + library product `SceneryMapKit` depending on
   SceneryKit (and nothing app-side). Existing targets and tests keep building.
2. **Make public, no behaviour change** (SceneryKit): AirportSearch, GlobalAirportIndex, GatewayAirports, ImagerySources,
   InstallationScanner and the readers they need. `public` on the types/members a host uses; nothing else.
3. **Move into SceneryMapKit** (from Sources/XPTerrainBuilder): MapModel (camera), MapCanvasView, MapCanvasLabels and the
   label/overzoom helpers, AirportSearchResults + the toolbar search field, MapKey, ImagerySourcesCache / the imagery picker,
   ActivityRow / ActivitySections / ActivityProgressBar, BuildConsoleView (+ the minimal model value types they draw). A file that
   cannot move without the app model stays and says why in the PR body.
4. **One host protocol**, e.g. `MapHostLayers` { draw(in:camera:), hitTest(_:camera:) -> MapHit?, keyItems: [MapKeyItem],
   pinStyle(for:) } (refine names; keep it one protocol). XPTerrainBuilder's 1° grid, built-tile squares, other ortho packs,
   patches, selection and Fly overlays move into an app-side conformer. MapCanvasView refers to BuildModel ~11 times today: every
   reference goes through the protocol or a small value type; the library never imports the app model.
5. **Imagery keys: one store** — the engine's existing account/credential store behind `O4_Imagery_Sources` (SESSIONS / api_key).
   Expose read/write through the Python module (a small public function pair if none exists) so XPAirportBuilder's engine uses it;
   no shared defaults domain, no second file.
6. **gateway_api.py** stays where it is, stdlib-only (+ optional requests in `_http_fetch`), no package-relative imports, public names
   (airport, recommended_id, scenery, pack_files, GatewayError, TIMEOUT_S) stable. Add a test pinning those names and the
   no-relative-import rule.
7. **Qt/Python twins**: O4_Qt_Map*, O4_Map_*, O4_Airport_Search, O4_Imagery_Sources and the Qt activity/console widgets importable
   by another app with the same host-layer split (a host-layers object the map calls for drawing, hit test, key items, pin
   style). Layout and look of XPTerrainBuilder's Qt window unchanged; `tests/test_qt_layout_parity.py` green.
8. **docs**: a short `docs/SceneryMapKit.md` — products, the host protocol, how a host app depends on it (SwiftPM and Python), the
   imagery-key store, and the "no app model in the library" rule; row in tools/INDEX.md only if a tool is added.

## Rules and bars

- Wire names in o4_engine/events.py unchanged. Ratchets (`tools/ratchets.py dupes --near`, `unused`, `layers`) may fall, never
  rise. Registry gates and stage_code closures green. No new public symbol without a line in the PR body saying why.
- XPTerrainBuilder looks and behaves exactly as before. Cloud: CI green (macOS Swift build + tests, Python shards incl. Qt
  offscreen). Mac (master, at merge): before/after screenshots of the Build and Fly views, light and dark; list them in the PR body.
- Report in the PR body: per item what moved and why, the host protocol's final shape, net lines ±, new public symbols, what the
  Mac must check, and a Process line on friction.
