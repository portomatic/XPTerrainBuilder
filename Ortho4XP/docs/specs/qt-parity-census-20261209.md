# Qt ↔ Mac parity census (2026-12-09)

Lane `lqtn0` (Beta 12 native Qt, phase 0). Base: `origin/main` 34e776966
(1.0.618, the Qt hotfix release). Owner 2026-12-08T21:02Z: "we need to do a
better job keeping the Qt app in sync with the swift app where I do most of
my development and testing." Law: #1244 / RULINGS 2026-10-22f (the Mac app
decides WHAT is shown: items, order, words) and RULINGS 2026-12-08t (the
platform decides HOW; System/Light/Dark Appearance; Windows/Linux Settings
under File ▸ Settings… Ctrl+, with no gear; About XPTerrainBuilder; Exit /
Quit, access keys and dialog button order per platform). Spec:
`docs/specs/qt-native-platform-20261208.md`.

Window by window and control by control: the Mac's `Sources/XPTerrainBuilder`
(`File.swift:LINE`) against the Qt window's `Ortho4XP/src/O4_Qt_*.py`
(`O4_Qt_Name.py:LINE`), read statically at 34e776966. Line numbers drift;
the **Check** column does not: it carries exact substrings of the cited files.

**Status**: `same`; `different` (words, order, behaviour, icon meaning, size
rule — not the native look); `missing-qt` (the Mac has it, Qt does not);
`missing-mac` (Qt has it, the Mac does not); `exception` (an owner-recorded
exception, cited).

**This table is a test.** `tests/test_qt_parity_census.py` parses it and
fails when (a) a `swift:"…"` marker is no longer in its cited Swift file or a
`qt:"…"` marker in its cited Qt file (the row is stale: re-read and update
it), (b) an `absent:"…"` label of a `missing-qt` row shows up in any
`O4_Qt_*.py` (or of a `missing-mac` row in any Swift file: the gap closed,
update the row), (c) the summary below does not count the rows, or a status
is not one of the five. A Qt change that ports a Mac control updates its row
in the same PR; a Mac change that adds one adds a `missing-qt` row (#1244).
Behaviour rows without a stable marker have an empty Check.

## Summary

| Section | same | different | missing-qt | missing-mac | exception | rows |
|---|---|---|---|---|---|---|
| 1. Main window | 48 | 22 | 4 | 5 | 0 | 79 |
| 2. Build side panel | 74 | 21 | 7 | 5 | 0 | 107 |
| 3. Settings | 92 | 24 | 5 | 1 | 2 | 124 |
| 4. Menus | 102 | 23 | 6 | 15 | 1 | 147 |
| total | 316 | 90 | 22 | 26 | 3 | 457 |
## What matters most (owner-visible, by window)

- **Main window.** Fixed in lane `lqtn1`: the first-visit hint (magnifier,
  text, up-right arrow, "at the top right"), and the tile menu's tooltips
  (every mode, the Mac's words). The window opens 1180×780 with no
  minimum (Mac 1280×860, min 900×620). Imagery Preview lists source codes
  without the Mac's region headers and shows a visible "Imagery Preview"
  word. No "Build engine not configured" subtitle. Polar tiles get no label.
  The console has no Find and uses text buttons (History, Clear) where the
  Mac uses icons; the Qt status bar (Console ▾, zoom, N selected, notes) has
  no Mac counterpart.
- **Side panel.** Missing in Qt: the pane header with the engine status, the
  engine-incomplete bar (Details / Repair), the multi-select count with
  **Clear Selection**, and the **"Build with a different imagery source?"**
  confirmation before a build. Build and Stop sit in the Mac's bottom bar;
  in Qt, Build closes the Build box and Stop sits under Activity, with no
  "Stopping…" state. Qt alone shows Airport terrain, Better elevation data,
  Size on disk and Settings-from-an-older-version lines. The Advanced
  switches have no tooltips in Qt.
- **Settings** (matched in the 1.0.618 hotfix — verified: sidebar, sections,
  search placeholder, Application rows): still missing in Qt are X-Plane
  Folder Choose…, Build Engine Choose Custom… / Use Bundled, the second
  sentence of the Build Engine footer and the Clear button on path rows.
  The Appearance exception is retired by RULINGS 2026-12-08t: Qt has the
  System / Light / Dark row (lane `lqtn1`, Phase 1).
- **Confirmations.** Fixed in lane `lqtn1`: the seven Qt boxes that asked
  Yes / No (or OK) name the action as the Mac does (Downgrade, Convert…,
  Apply, Delete, Restore, Update Imagery, Clear / Make low-res; also Apply
  to All), through `O4_Qt_Ask.confirm`. Fixed in lane `lqtn2`: the Qt labels
  that were lower case where the Mac's are title case (Check Now, Restore
  Originals…, Publish Patch…, Sign In to GitHub…, Export / Import Library
  Bundle…), and every OK / Cancel / Close is a QDialogButtonBox role, so the
  style orders it (spec 4.3). Platform words (fixed,
  `lqtn1`): the Convert confirmations say "this PC" / "this computer"
  on Windows / Linux.
- **Menus.** Fixed in lane `lqtn1`: Help ▸ "About XPTerrainBuilder"; File ▸
  "Exit" Alt+F4 on Windows, "Quit" Ctrl+Q on Linux (08t). Fixed in lane
  `lqtn2`: Edit ▸ Find / Ctrl+F to the search field, F1 shows the tips,
  File in the Mac's order (flight plan, Save, packages), an access key on
  every menu and item, and Help ▸ About as the Mac's panel (icon, name,
  version, the build triple as the Mac words it). Platform forms are rows
  of `tests/test_qt_platform_forms.py` PLATFORM_FORMS (spec section 5).
  Still: Qt alone has a Tools menu, View ▸ Refresh tiles / Toggle console /
  Filter and Help ▸ Run setup assistant….
- **Fly.** Three pickers (Sim priority, Drape px, Photo source) and Plan source
  show their label only as a tooltip in Qt; Divert selects a row first in Qt
  where the Mac diverts on click.
- **First run.** The Mac asks for the data folder first (Choose a Data
  Folder sheet); Qt never does. The Mac onboards in the window; Qt runs a
  three-step wizard with an imagery step the Mac lacks.

## The 1.0.618 hotfix follow-ups

1. **Side column opens at 404 px on Windows, not 320.** The column's
   minimum follows the widest content minimum of BOTH panes (the hidden Fly
   pane included; `O4_Qt_Reflow._MinimumWidthHolder`), and `closeEvent`
   saved the column's current width whatever made it, so a width the floor
   forced came back as the user's at the next start. Fixed here: only a
   width the user chose (a drag, or `set_side_column_width`) is saved
   (`test_qt_side_column_saves_only_a_chosen_width`). The CI runner opens
   at 320 (floor 280); `qt_screens.py` now writes each pane's widest rows to
   `<tag>-facts.txt`, so the owner's Windows floor can be read from a run
   with the owner's text size if 404 persists.
2. **Search placeholder wider than the field's maximum (clipped).** The
   field was `placeholder + 72` px measured once at build time and clamped
   to 380 px; at a larger Windows text size the placeholder passed the cap.
   Fixed here: `O4_Qt_Toolbar._search_field_width` measures the style's
   line-edit frame and both side buttons, with no cap, and re-fits on every
   font or style change (`test_qt_search_placeholder_never_clips_in_a_large_font`).
   Note: the toolbar carries a stylesheet (`QToolBar { padding … }`), and a
   stylesheet stops View ▸ Bigger Text from reaching the toolbar's fields —
   matching the Mac (its toolbar does not scale either). Lane `lqtn2`
   deleted that stylesheet (spec 4.2): the style draws the toolbar and its
   gaps are the platform's (`O4_Qt_Theme.space`).

## 1. Main window: toolbar, map, tile menu, console, status bar

| Window | Control | Swift | Qt | Status | Difference | Check |
|---|---|---|---|---|---|---|
| Main window | Window size (default / minimum) | XPTerrainBuilderApp.swift:46, MapMainView.swift:49 | O4_Qt_GUI.py:895 | different | Mac defaults to 1280×860 with a 900×620 minimum. Qt opens at 1180×780 and sets no window minimum. | swift:".defaultSize(width: 1280, height: 860)" qt:"self.resize(1180, 780)" |
| Main window | Side column width (min / default / max) | MapMainView.swift:418 | O4_Qt_GUI.py:222-224, 1905-1911 | different | Mac is 240 / 300 / 520. Qt is 280 / 320 / 520. **Follow-up (lane lqtn0): Qt now saves only a width the user chose (drag or `set_side_column_width`), never one its content floor forced; `qt_screens.py` facts name each pane's widest rows so the Windows floor can be read.** Why Qt opens at 404 px instead of 320 on Windows: `_stored_side_column_width` returns `max(self.side_panel.minimumWidth(), …)` (O4_Qt_GUI.py:1910). `_MinimumWidthHolder.needed()` (O4_Qt_Reflow.py:172-179) raises that minimum to the widest `minimumSizeHint()` of every pane scroll, plus `PM_ScrollBarExtent` and 2× the frame. The list of pane scrolls includes the hidden Fly pane's scroll (O4_Qt_GUI.py:2209-2216). The holder also raises the maximum to match (Reflow:184-185). On Windows the windows11 style, Segoe UI and the wider scroll bar make that sum about 404, so the 320 default never applies. `closeEvent` then saves `side_panel.width()` to the prefs (O4_Qt_GUI.py:6474), so 404 sticks. The width is applied in `showEvent` (6318) after the floor is already raised. Finding which pane sets the 404 needs a run on Windows. There is no harness entry for this; the closest check is test_qt_window_layout TestPanelFitsItsViewport. | swift:".inspectorColumnWidth(min: 240, ideal: 300, max: 520)" qt:"return max(self.side_panel.minimumWidth()," |
| Main window | Title / subtitle | MapMainView.swift:50-51, 166-181 | O4_Qt_GUI.py:894, 5287-5289 | different | Mac: title "XPTerrainBuilder", subtitle "N tiles built — N installed — N selected". Qt: "XPTerrainBuilder <version>", and during a build "XPTerrainBuilder — building <tile> · <step> · N%". | swift:".navigationSubtitle(subtitle)" qt:"XPTerrainBuilder — building %s · %s · %d%%" |
| Main window | Subtitle "Build engine not configured — see Settings" | MapMainView.swift:168 | — | missing-qt | Qt never shows this message. | swift:"Build engine not configured — see Settings" absent:"Build engine not configured" |
| Toolbar | Mode switch Build · Fly (gated TOOLBAR) | MapMainView.swift:192, AppMode.swift:78 | O4_Qt_GUI.py:1228 | same | | swift:"ModeSwitch(model:" qt:"self.mode_switch = QTMODES.ModeSwitch(" |
| Toolbar | Mode switch tooltip | AppMode.swift:85 | O4_Qt_Modes.py:61 | different | Mac has one tooltip, "Build tiles, or fly with the scenery made for your flight". Qt has one per segment, "Show the Build pane" / "Show the Fly pane". | swift:"Build tiles, or fly with the scenery made for your flight" qt:"Show the %s pane" |
| Toolbar | Imagery Preview button label | ImageryPreviewMenu.swift:39-41 | O4_Qt_GUI.py:1231-1232 | different | Mac: a menu button showing a globe icon and the active source's name, with no visible "Imagery Preview" word. Qt: a text label " Imagery Preview " beside a combo box. | swift:"globe.americas.fill" qt:" Imagery Preview " |
| Toolbar | Imagery Preview section headers | ImageryPreviewMenu.swift:28 | O4_Qt_Imagery_Menu.py:87-89 | different | Mac groups sources under region / "combined" headers. Qt is a flat list with no headers ("sections stay contiguous; no separator items"). | swift:"Section(section.title)" qt:"no separator items, so every item is a source" |
| Toolbar | Imagery Preview item text | ImageryPreviewMenu.swift:30 | O4_Qt_Imagery_Menu.py:79-80 | different | Mac items show the source name (`entry.label`). Qt enabled items show the code; only disabled ones show the label. | swift:"Text(entry.label).tag(entry.code)" qt:"def _set_item(combo, index, entry):" |
| Toolbar | Imagery Preview tooltip | ImageryPreviewMenu.swift:43 | O4_Qt_GUI.py:1241 | same | | swift:"Choose which imagery source the map previews" qt:"Choose which imagery source the map previews" |
| Toolbar | Filter button (filled glyph while filtering; gated TOOLBAR) | MapFilter.swift:122 | O4_Qt_Toolbar.py:169 | same | | swift:"line.3.horizontal.decrease.circle.fill" qt:"class FilterButton(GlyphButton)" |
| Toolbar | Filter tooltip | MapFilter.swift:105 | O4_Map_Filter.py:55 | same | | swift:"Choose which airports, ortho tiles and airport patch the map shows" qt:"Choose which airports, ortho tiles and airport patch the map shows" |
| Toolbar | Filter ▸ Airports: ICAO, Small, Custom Scenery, Global | MapFilter.swift:47 | O4_Map_Filter.py:46-47 | same | | swift:"Custom Scenery" qt:"Custom Scenery" |
| Toolbar | Filter ▸ Ortho Tiles: Favorites, Full, Drape, Turned off | MapFilter.swift:48 | O4_Map_Filter.py:48-49 | same | | swift:"Turned off" qt:"Turned off" |
| Toolbar | Filter ▸ Patch: Airport patch | MapFilter.swift:49 | O4_Map_Filter.py:50 | same | | swift:"Airport patch" qt:"Airport patch" |
| Toolbar | Filter section headers | MapFilter.swift:114 | O4_Qt_Map_Filter.py:33-37 | same | Headers cannot be picked in either app (Qt draws them as disabled bold items with separators). | swift:"Section(section.header)" qt:"title.setEnabled(False)" |
| Toolbar | Filter click behaviour | MapFilter.swift:116 | O4_Qt_Map_Filter.py:61-67 | different | Mac: a Toggle in an NSMenu, so each click closes the menu. Qt: the menu stays open so several items can be toggled. | swift:"Toggle(item.label, isOn: binding(item))" qt:"def mouseReleaseEvent" |
| Toolbar | Search placeholder | MapMainView.swift:232 | O4_Qt_GUI.py:1262 | same | Same words: "Airport, tile like +48-006, or lat, lon". | swift:"Airport, tile like +48-006, or lat, lon" qt:"Airport, tile like +48-006, or lat, lon" |
| Toolbar | Search field width rule | MapMainView.swift:235 | O4_Qt_Toolbar.py:252 | different | Mac: fixed 220 pt (NSSearchField clips a long placeholder). Qt: the whole placeholder, measured from the style (frame, magnifier, clear button), never under 220 px, re-measured on every font or style change. **Follow-up fixed in lane lqtn0:** 1.0.618 clamped the field to 380 px from a +72 px guess measured once, so a large Windows text size clipped the placeholder. | swift:".frame(width: 220)" qt:"def _search_field_width(edit: QLineEdit)" |
| Toolbar | Search tooltip | MapMainView.swift:236 | O4_Qt_GUI.py:1265 | same | | swift:"Several airport codes (KCLT, KASE OTHH) select all their" qt:"Several airport codes (KCLT, KASE OTHH) select all their" |
| Toolbar | Search magnifier / clear button / Esc clears reticle | MapMainView.swift:234, 612 | O4_Qt_Toolbar.py:244-245, O4_Qt_GUI.py:1275-1277 | same | | swift:"onClear: { searchReticle.value = nil }" qt:"escape.activated.connect(self._search_escape)" |
| Toolbar | Search results list | AirportSearchResults.swift:50 | O4_Qt_GUI.py:2595-2599 | different | Mac: a 340 pt panel over the map's top-right, height fits the rows. Qt: a popup under the field, as wide as the field and fixed at 180 px tall. | swift:".frame(width: 340, alignment: .leading)" qt:"self.search_popup.resize(self.search_edit.width(), 180)" |
| Toolbar | Search "No airport matches “…”" row | AirportSearchResults.swift:28 | O4_Qt_GUI.py:2587 | same | | swift:"AirportSearch.noMatchText(query)" qt:"SEARCH.no_match_text(text)" |
| Toolbar | Unknown airport codes alert | MapMainView.swift:573 | O4_Qt_GUI.py:2706 | same | | swift:"content.alert(AirportBatch.unknownCodesTitle" qt:"APTBATCH.UNKNOWN_CODES_TITLE, message" |
| Toolbar | Side panel toggle (gated TOOLBAR) | MapMainView.swift:249 | O4_Qt_GUI.py:1286 | same | | swift:"sidebar.trailing" qt:"QTTOOLBAR.sidebar_icon()" |
| Toolbar | Side panel tooltip Hide / Show | MapMainView.swift:251 | O4_Qt_GUI.py:1289, 2854-2855 | same | | swift:"Hide the side panel" qt:"Hide the side panel" |
| Map | First-visit hint text and pointer | MapHintOverlay.swift:27-31 | O4_Qt_Map_Hint.py:89-97 | same | Fixed in lane lqtn1 (Beta 12 Qt Phase 1): a magnifier, the text, then an up-right arrow whose tooltip says the search field is at the top right (the Qt toolbar ends in it, as the Mac's does). | swift:"The search field is at the top right of the window" qt:"SEARCH_WHERE = "The search field is at the top right of the window"" |
| Map | Hint close button | MapHintOverlay.swift:32-39 | O4_Qt_Map_Hint.py:43-46 | same | | swift:"Hide this tip (Help ▸ " qt:"Hide this tip (Help ▸ " |
| Map | Zoom out (gated MAP_CONTROLS) | MapCanvasView.swift:845-850 | O4_Qt_Map_Controls.py:65 | same | | swift:"zoom(by: 1 / 1.5," qt:"self.zoom_out_btn = self._button(" |
| Map | Zoom in (gated MAP_CONTROLS) | MapCanvasView.swift:853-858 | O4_Qt_Map_Controls.py:66 | same | | swift:"zoom(by: 1.5," qt:"self.zoom_in_btn = self._button(" |
| Map | Center on aircraft (gated MAP_CONTROLS) | MapCenterOnAircraft.swift:20-26, MapCanvasView.swift:861 | O4_Qt_Map_Controls.py:67-70, 109-113 | same | | swift:"CenterOnAircraftButton(model:" qt:"self.center_btn.setIcon(_location_icon())" |
| Map | Tile coordinate label | MapCanvasLabels.swift:97-104 | O4_Qt_Map_Labels.py:148-155 | different | Mac labels tiles from latitude −90 to 89. Qt only labels −85 to 84, so polar tiles get no label. | swift:"-90), latHi = min(Int(floor(bounds.maxLat)), 89)" qt:"min(int(math.floor(lat_hi)), 84) + 1" |
| Map | "Stale: ICAO" label (bottom-right) | MapCanvasLabels.swift:110 | O4_Qt_Map_Labels.py:160 | same | | swift:"pill(stale.label, context: context," qt:"_pill(painter, QTLEGEND.stale_label(verdict)," |
| Map | "Requires <drive>" label (top-right) | MapCanvasLabels.swift:117 | O4_Qt_Map_Labels.py:168 | same | | swift:"pill(O4TileVolumeText.requiresLabel(volume), context: context," qt:"_pill(painter, TVOL.requires_label(volume)," |
| Map | Imagery label (bottom-left) | MapCanvasLabels.swift:129 | O4_Qt_Map_Labels.py:178 | same | | swift:"imagery = MapLabelLayout.imageryLabel(provider: known ? info.provider : pack?.provider," qt:"text = LABELS.imagery_label(" |
| Map | Favorite star on built tiles (gated IMAGERY_ON_DEMAND) | FavoriteStar.swift:22, BuildMapLayers.swift:183 | O4_Qt_Map_Favorite.py:41 | same | | swift:"let size = min(max(rect.width * 0.16, 11), 20)" qt:"size = min(max(px * 0.16, 11.0), 20.0) / max(scale, 1e-12)" |
| Map | Selection ring (solid with glow on the active tile, dashed on others) | TileSelectionRing.swift:11-22 | O4_Qt_Selection_Ring.py:19-42 | same | | swift:"style: StrokeStyle(lineWidth: 2, dash: [5, 4])" qt:"pen.setDashPattern([5 / 2, 4 / 2])" |
| Map | World-state borders (full / mesh / drape / placeholder / off / other tool) | MapWorldStates.swift:21-26 | O4_Qt_Map_World.py:28-39 | same | | swift:"static let offDash: [CGFloat] = [6, 4]" qt:"OFF_DASH = (6, 4)" |
| Map | Mesh sharpness bar | MapWorldStates.swift:65 | O4_Qt_Map_World.py:97 | same | | swift:"if tile.state == .meshLowRes, r.width > 24 {" qt:"if row.state == WS.MESH_LOWRES and r.width() * scale > 24:" |
| Map | Search reticle | SearchReticleOverlay.swift:25 | O4_Qt_Reticle.py:21 | same | | swift:"static let radius: CGFloat = 14" qt:"RADIUS = 14.0" |
| Map | Not-installed tile hover text | MapCanvasView.swift:152 | O4_Qt_Map.py:1391 | same | | swift:".help(cursorRefused)" qt:"text = text or self._not_installed_text(event.pos())" |
| Map | Cursor readout (lat, lon · elevation · photo · pack) | MapCanvasView.swift:153, 771-783 | O4_Qt_GUI.py:1858-1860, O4_Qt_Cursor_Readout.py:39-45 | different | Mac: a pill over the map's bottom-left, shown only while the pointer is over the map. Qt: a label in the status bar, showing "—" when idle. The elevation text also differs in origin: Mac shows the engine's `readout`; Qt formats it itself (`elevation_text`). | swift:".overlay(alignment: .bottomLeading) { cursorReadout }" qt:"self.coords_label = QLabel(" |
| Map | Scan progress chip (bottom-right) | MapCanvasView.swift:158, 750-762 | O4_Qt_Map.py:455-489 | different | Mac: a 90 pt bar and a "done/total" count. Qt: the phase text and a 120 px bar, with no count. | swift:"ScanProgressChip()" qt:"self._scan_status_bar.setFixedSize(120, 8)" |
| Map | Scan chip tooltip | MapCanvasView.swift:761 | — | missing-qt | Qt has no tooltip on the scan chip. | swift:"Scanning Custom Scenery — the map fills in as packages are found" absent:"Scanning Custom Scenery" |
| Map | Zoom-level badge | MapCanvasView.swift:821-826 | O4_Qt_Map.py:1397-1417 | different | Mac shows an eye-warning icon when overzoomed and names the source by its label. Qt has no icon (colour only) and names the source by its code. | swift:"eye.trianglebadge.exclamationmark" qt:"text = OVERZOOM.badge_text(view_zl, self._display_code," |
| Map | Zoom-level badge tooltip | MapCanvasView.swift:834-836 | — | missing-qt | The Qt badge is painted and has no hover text. | swift:"The imagery zoom level matching the current view" absent:"The imagery zoom level matching the current view" |
| Map | Map key (words, order, hover text) | MapKey.swift:31, MapKeyPill.swift:46 | O4_Qt_Map_Key.py:88, 124 | same | | swift:"short: MapKeyText.short[item] ?? item" qt:"words = [_short(item) for item in items]" |
| Map | Map key width cap | MapKeyPill.swift:33 | O4_Qt_Map_Key.py:92 | different | Both cap the key at 0.7 of the map width. Mac never goes below 120 pt; Qt instead caps at the map width minus its margins and has no floor. | swift:"MapKeyText.maxWidthFraction" qt:"KEYTEXT.MAX_WIDTH_FRACTION" |
| Tile menu | Slice (Edit mode, first) | TileContextMenu.swift:25, 55 | O4_Qt_Patch_Editor.py:139 | same | | swift:"static let sliceTitle = " qt:"action = QAction(SLICE_TITLE, menu)" |
| Tile menu | Duplicate shape | TileContextMenu.swift:27, 64 | O4_Qt_Patch_Editor.py:147 | same | | swift:"static let duplicateShapeTitle = " qt:"duplicate = QAction(DUPLICATE_SHAPE_TITLE, menu)" |
| Tile menu | Copy coordinates | PatchCopy.swift:35 | O4_Qt_Patch_Reference.py:22 | same | | swift:"Copy coordinates" qt:"Copy coordinates" |
| Tile menu | Copy shape reference | PatchCopy.swift:36 | O4_Qt_Patch_Editor.py:222 | same | | swift:"static let shapeReferenceTitle = " qt:"REFERENCE.COPY_SHAPE_REFERENCE" |
| Tile menu | Set elevation… | PatchEditActions.swift:142 | O4_Qt_Patch_Editor.py:166 | same | | swift:"items.append((PatchSetElevationSheet.title," qt:"items.append((ELEVDIALOG.TITLE, self.panel.open_set_elevation))" |
| Tile menu | Set object elevation… | PatchEditActions.swift:146 | O4_Qt_Patch_Editor.py:169 | same | | swift:"items.append((PatchObjectInspector.setElevationTitle," qt:"items.append((SEAT.SET_ELEVATION_TITLE, self.open_object_elevation))" |
| Tile menu | Insert shape | TileContextMenu.swift:30, PatchEditActions.swift:148 | O4_Qt_Patch_Editor.py:171 | same | | swift:"static let insertShapeTitle = " qt:"items.append((INSERT_SHAPE_TITLE," |
| Tile menu | Insert tunnel ramp | PatchEditActions.swift:151 | O4_Qt_Patch_Editor.py:172 | different | Mac offers it only when `canInsertTunnelRamp` holds. Qt offers it whenever "Insert shape" is offered (`inserter.available()`). | swift:"if canInsertTunnelRamp {" qt:"items.append((INSERT_RAMP_TITLE," |
| Tile menu | Show in Finder / Explorer / File Manager | TileContextMenu.swift:22, 88 | O4_Qt_Tile_Menu.py:42, O4_Reveal.py:21-28 | same | The word changes per platform. | swift:"static let revealTitle = " qt:"action = menu.addAction(REVEAL.menu_label())" |
| Tile menu | Reveal item tooltip | TileContextMenu.swift:92-93 | O4_Qt_Tile_Menu.py:36-49 | same | Fixed in lane lqtn1 (Beta 12 Qt Phase 1): "Tile +48-006 has no folder yet: build it first.", or the folder path when there is one; the menu shows item tooltips in every mode (`setToolTipsVisible` on the tile menu itself). | swift:"has no folder yet: build it first." qt:"Tile %s has no folder yet: build it first." |
| Tile menu | Use XPTerrainBuilder here (check mark) | TileContextMenu.swift:96 | O4_Qt_Tile_Menu.py:60 | same | | swift:"NSMenuItem(title: O4WorldStateText.useHere" qt:"use = menu.addAction(WORLD_TEXT.USE_HERE)" |
| Tile menu | Export Package… (last; gated TILE_PACKAGE) | TileContextMenu.swift:103 | O4_Qt_Tile_Menu.py:66 | same | | swift:"NSMenuItem(title: Self.exportPackageTitle" qt:"menu.addAction(QTPKG.EXPORT_TITLE)" |
| Console | Title "Build Console" | BuildConsoleView.swift:39 | O4_Qt_Build_History.py:294 | same | | swift:"Build Console" qt:"Build Console" |
| Console | Filter chip "Showing …" / "Saved log of …" (gated CONSOLE_HEADER) | BuildConsoleView.swift:70, 77 | O4_Qt_Build_History.py:401, 420 | same | | swift:"Saved log of " qt:"Saved log of " |
| Console | Chip ✕ tooltip | BuildConsoleView.swift:94 | O4_Qt_Build_History.py:301 | same | | swift:"Show every tile's lines" qt:"Show every tile's lines" |
| Console | Saved logs menu and tooltip (gated CONSOLE_HEADER) | BuildConsoleView.swift:106, 125-127 | O4_Qt_Build_History.py:309, 444-446 | same | | swift:"Show one of the selected tile's last" qt:"Show one of the selected tile's last" |
| Console | Saved logs enabled rule | BuildConsoleView.swift:124 | O4_Qt_Build_History.py:443 | different | Mac disables the menu whenever the tile has no saved logs. Qt keeps it enabled while a saved log is shown, even with none listed. | swift:".disabled(records.isEmpty)" qt:"bool(records) or bool(self._chosen)" |
| Console | Saved logs ▸ Live console | BuildConsoleView.swift:108 | O4_Qt_Build_History.py:452 | same | | swift:"Live console" qt:"Live console" |
| Console | Build history toggle | BuildConsoleView.swift:44-50 | O4_Qt_Build_History.py:315-319 | different | Mac: an icon button (clock.arrow.circlepath). Qt: a checkable text button "History". The tooltips match. | swift:"clock.arrow.circlepath" qt:"self.history_btn.setCheckable(True)" |
| Console | Clear | BuildConsoleView.swift:51-58 | O4_Qt_Build_History.py:321-324 | different | Mac: an icon button (xmark.circle). Qt: a text button "Clear". The tooltips match. | swift:"xmark.circle" qt:"self.console_clear_btn = QPushButton(" |
| Console | Build History panel (320 wide) | BuildConsoleView.swift:27-28 | O4_Qt_Build_History.py:232, 333 | same | | swift:"BuildHistoryView()" qt:"self.history = BuildHistoryPanel(title=title)" |
| Console | Console text (11 pt monospaced, follows text size) | ConsoleTextView.swift:24 | O4_Qt_GUI.py:1819-1825 | same | | swift:"textView.font = .monospacedSystemFont(ofSize: 11, weight: .regular)" qt:"QTTEXT.size_text(self.console, points=11)" |
| Console | Find in console | BuildConsoleView.swift:151 | — | missing-qt | Mac has the native find bar (⌘F). The Qt QPlainTextEdit has no find. | |
| Console | Map / console split minimums | MapMainView.swift:545 | O4_Qt_GUI.py:1842-1844 | different | Mac: map at least 300, console at least 180. Qt sets no minimum heights; it only stops the console collapsing, and its default height is 6 lines (O4_Qt_GUI.py:6283). | swift:"firstMin: 300, secondMin: 180" qt:"self.splitter.setCollapsible(1, False)" |
| Console | Show/hide console from the View menu | — | O4_Qt_GUI.py:1974 | missing-mac | The Mac console is always shown. | qt:"Toggle console" absent:"Toggle console" |
| Status bar | Status bar under map and console | — (BuildConsoleView.swift:16 "No bottom status bar") | O4_Qt_GUI.py:1849-1868, O4_Qt_Status_Line.py:23 | missing-mac | The Mac app has no status bar by design. | |
| Status bar | "Console ▾/▴" button | — | O4_Qt_GUI.py:1865 | missing-mac | | qt:"Console ▾" absent:"Console ▾" |
| Status bar | Zoom label "z12 · <code>" | — | O4_Qt_GUI.py:6360-6362 | missing-mac | Repeats the map's zoom-level badge. | qt:"self.zoom_label.setText(" absent:"z%.0f" |
| Status bar | Selection count "N selected" | MapMainView.swift:178 | O4_Qt_GUI.py:3550 | different | Mac puts it in the window subtitle; Qt puts it in the status bar. | swift:"selected.count.formatted()) selected" qt:"%d selected" |
| Status bar | Short-lived messages (8 s) | — | O4_Qt_GUI.py:6365-6366, O4_Qt_Status_Line.py:20 | missing-mac | Notes such as "Use here" results and the imagery note go to the Qt status bar; the Mac app has no such line. | |
| Status bar | Slow-step alert | BuildPane.swift:89, SlowStepBanner.swift:14 | O4_Qt_Slow_Step.py:47-49 | different | Mac: an inline orange banner at the top of the Build pane. Qt: a separate non-modal message window. | swift:"SlowStepBanner(step: step)" qt:"box.setWindowModality(Qt.NonModal)" |

## 2. Build side panel: selection, tile, pack rows, airports, build box, run list, history

| Window | Control | Swift | Qt | Status | Difference | Check |
|---|---|---|---|---|---|---|
| Build side panel | Header: "Build" title + engine subtitle ("Engine ready" / "No engine configured") | BuildPane.swift:71 | — | missing-qt | Qt panel has no header or engine-status line | swift:"Engine ready" absent:"Engine ready" |
| Build side panel | No-engine empty state + "Open Settings…" | BuildPane.swift:216 | — | missing-qt | | swift:"No build engine available." absent:"No build engine available" |
| Selection box | Box title "Selection" | BuildPane.swift:93 | O4_Qt_GUI.py:1337 | same | | swift:"{ selectionBox }" qt:"self.info_group = QGroupBox" |
| Selection box | Tile title "Tile …" + "(not built)" / "(scanning…)" | BuildPane.swift:241 | O4_Qt_GUI.py:3745 | same | | swift:"titleSuffix(active, info))" qt:"<b>Tile %s</b>" |
| Selection box | Favorite star at the title's right (gated IMAGERY_ON_DEMAND tile_star) | BuildPane.swift:247 | O4_Qt_GUI.py:1361 | same | | swift:"FavoriteStarButton(pinned:" qt:"QTONDEMAND.FavoriteStar()" |
| Tile section | World row: status, waiting note, detail | TileWorldRow.swift:40 | O4_Qt_Tile_World_Row.py:61 | same | | swift:"O4WorldStateText.paneStatus(world)" qt:"self.status_label = QLabel" |
| Tile section | World row "Reload scenery" | TileWorldRow.swift:49 | O4_Qt_Tile_World_Row.py:69 | same | | swift:"O4OnDemandText.reloadSceneryTitle" qt:"ONDEMAND_TEXT.RELOAD_SCENERY_TITLE" |
| Tile section | World row "Rebuild Tile" | TileWorldRow.swift:62 | O4_Qt_Tile_World_Row.py:80 | same | | swift:"Button(O4WorldStateText.rebuildButton)" qt:"QPushButton(TEXT.REBUILD_BUTTON)" |
| Tile section | World row "Export Package…" | TileWorldRow.swift:63 | O4_Qt_Tile_World_Row.py:83 | same | | swift:"Button(O4TilePackageCopy.exportTitle)" qt:"QPushButton(EXPORT_BUTTON)" |
| Tile section | World row "Remove from World Pack…" + confirm "Remove" | TileWorldRow.swift:64 | O4_Qt_Tile_World_Row.py:86 | same | | swift:"O4WorldStateText.removeConfirm" qt:"TEXT.REMOVE_CONFIRM" |
| Tile section | "Elevation:" line | BuildPane.swift:265 | O4_Qt_GUI.py:1397 | same | | swift:"elevationText(info))" qt:"Elevation:" |
| Tile section | "Imagery:" line | BuildPane.swift:270 | O4_Qt_GUI.py:1398 | same | | swift:"imageryText(info))" qt:"Imagery:" |
| Tile section | Mixed-sources warning button on the Imagery line | BuildPane.swift:281 | O4_Qt_GUI.py:1386 | different | tooltip: Qt adds " — review and clean up." | swift:"Multiple imagery sources are installed in this tile" qt:"Multiple imagery sources are installed in this tile" |
| Tile section | Mixed-sources cleanup button | BuildPane.swift:674 | O4_Qt_GUI.py:3067 | different | label "Move Unused Images to Trash" vs "Move N Unused Images to Trash (size)"; Qt adds a "Keep" button; Mac shows "Moving…" while it works, Qt does not | swift:"Move Unused Images to Trash" qt:"Unused Image%s to Trash (%s)" |
| Tile section | Missing-textures row + "Rebuild Tile" | TileMissingTexturesRow.swift:34 | O4_Qt_Missing_Textures.py:44 | same | | swift:"Rebuild Tile" qt:"Rebuild Tile" |
| Tile section | Mesh-order row (Move Tile Above / Disable Scenery / Show Its Ground) | TileMeshOrderRow.swift:28 | O4_Qt_Mesh_Order.py:28 | same | | swift:"O4MeshOrderCopy.moveAboveButton" qt:"Move Tile Above" |
| Tile section | "Ground shaped:" | BuildPane.swift:295 | O4_Qt_GUI.py:1410 | same | | swift:"Ground shaped" qt:"Ground shaped:" |
| Tile section | "Imagery updated:" | BuildPane.swift:296 | O4_Qt_GUI.py:1412 | same | | swift:"Imagery updated" qt:"Imagery updated:" |
| Tile section | Freshness row "Imagery check:" | TileImageryFreshnessRow.swift:22 | O4_Qt_GUI.py:1418 | same | | swift:"Imagery check:" qt:"Imagery check:" |
| Tile section | "Update Imagery" confirmation | TileImageryFreshnessRow.swift:35 | O4_Qt_GUI.py:6396 | same | Fixed in lane lqtn1 (Beta 12 Qt Phase 1): button "Update Imagery" / Cancel (`O4_Qt_Ask.confirm`). | swift:"O4ImageryFreshnessText.confirmTitle" qt:"FRESH.UPDATE_CONFIRM_TEXT, QTFRESH.UPDATE_TITLE" |
| Tile section | "Built by:" | BuildPane.swift:307 | O4_Qt_GUI.py:1421 | same | | swift:"Built by" qt:"Built by:" |
| Tile section | Path row (gated TILE_PATH_ROW) | BuildPane.swift:309 | O4_Qt_GUI.py:1424 | same | | swift:"TilePathRow(info:" qt:"QTPATHROW.TilePathRow()" |
| Tile section | Path row reveal icon button | TilePathRow.swift:46 | O4_Qt_Tile_Path_Row.py:48 | same | | swift:"Show in Finder" qt:"REVEAL.menu_label()" |
| Tile section | Stale row "Airport packs: changed since the build" | TileStaleRow.swift:17 | O4_Qt_Tile_Stale_Row.py:45 | same | | swift:": changed since the build" qt:": changed since the build" |
| Tile section | Stale row "Rebuild Tile" | TileStaleRow.swift:31 | O4_Qt_Tile_Stale_Row.py:54 | same | | swift:"O4TileStaleText.rebuildButton" qt:"QPushButton(REBUILD_BUTTON)" |
| Tile section | "Airport elevation:" | BuildPane.swift:315 | O4_Qt_GUI.py:1436 | same | | swift:"Self.airportElevationTitle" qt:"TILE_AIRPORT_ELEVATION_TITLE" |
| Tile section | "Graded airports:" | BuildPane.swift:318 | O4_Qt_GUI.py:1439 | same | | swift:"Self.gradedAirportsTitle" qt:"TILE_AIRPORTS_TITLE" |
| Tile section | "Airport terrain:" line | — | O4_Qt_GUI.py:1441 | missing-mac | | qt:"Airport terrain:" absent:"Airport terrain" |
| Tile section | "ⓘ Better elevation data available…" link button | — | O4_Qt_GUI.py:1446 | missing-mac | | qt:"Better elevation data available…" absent:"Better elevation data" |
| Tile section | "Size on disk:" | — | O4_Qt_GUI.py:1460 | missing-mac | | qt:"Size on disk:" absent:"Size on disk" |
| Tile section | "⚠ Settings from an older version…" button | — | O4_Qt_GUI.py:1464 | missing-mac | Mac has only the one-time alert, no standing button | qt:"Settings from an older version…" absent:"Settings from an older version" |
| Tile section | Older-version alert (Update to Current Defaults / Keep As-Is) | BuildPane.swift:160 | O4_Qt_GUI.py:4385 | same | | swift:"Update to Current Defaults" qt:"Update to Current Defaults" |
| Tile section | "Other scenery:" rows | BuildPane.swift:323 | O4_Qt_GUI.py:1526 | different | order: Mac before Custom settings, Qt after Custom patch; Mac shows a separate "Modified:" row, Qt shows "Modified …" under the name; Qt adds "· disabled in X-Plane" | swift:"Other scenery" qt:"disabled in X-Plane" |
| Tile section | "Custom settings:" lines | BuildPane.swift:334 | O4_Qt_GUI.py:1497 | same | | swift:"Self.customSettingsTitle" qt:"ig.addRow(CUSTOM_SETTINGS" |
| Tile section | "Edit settings…" | BuildPane.swift:345 | O4_Qt_GUI.py:1490 | same | | swift:"Button(Self.editSettingsTitle)" qt:"QPushButton(EDIT_TILE_SETTINGS)" |
| Tile section | "Custom patch:" row | BuildPane.swift:360 | O4_Qt_GUI.py:1517 | same | | swift:"O4CustomPatchText.title" qt:"CUSTOM_PATCHES.CUSTOM_PATCH_TITLE" |
| Tile section | Custom patch use picker (As made / Our auto patch) | CustomPatchUsePicker.swift:35 | O4_Qt_Custom_Patch_Use.py:59 | same | | swift:"O4CustomPatchText.asMadeTitle" qt:"CUSTOM_PATCHES.use_title(mode)" |
| Pack rows | "Modified airports:" rows | BuildPane.swift:384 | O4_Qt_GUI.py:1536 | different | Mac: one row per airport ("LSZC Buochs" or pack name), label and buttons on one line; Qt: one row per pack, pack name on its own line, buttons under it (#2413) | swift:"Modified airports:" qt:"Modified airports:" |
| Pack rows | Waiting spinner while a pack command is pending | PackRowButtons.swift:72 | — | missing-qt | Qt starts the wait (O4_Qt_GUI.py:6077) but shows no spinner and leaves the buttons enabled | |
| Pack rows | Undo 3D trees (leaf), gated PACK_ROW_ACTIONS | PackRowButtons.swift:78 | O4_Qt_GUI.py:3987 | same | | swift:"buildModel.undoPackForests(packPath:" qt:"self._undo_pack_forests(p)" |
| Pack rows | Optimise / Undo Optimise (gauge), gated | PackRowButtons.swift:89 | O4_Qt_GUI.py:3997 | same | | swift:"buildModel.packOptimiseFromRow(" qt:"self._pack_optimise_from_row(p, u)" |
| Pack rows | Adjust… (sliders), gated | PackRowButtons.swift:107 | O4_Qt_GUI.py:4004 | different | Mac disables it while the row waits; Qt never disables it | swift:"buildModel.adjustPackFromRow(" qt:"self._adjust_pack_from_row(p)" |
| Pack rows | Revert to default (arrow.uturn), gated | PackRowButtons.swift:118 | O4_Qt_GUI.py:4009 | different | tooltip "restores <pack>'s original object files from the backups the reseater kept" vs "restores this package's original object files from the reseater's backups." | swift:"original object files from the backups the reseater kept" qt:"object files from the reseater's backups." |
| Pack rows | Read-only row: "read-only — not adjusted" + "Ask again" | PackRowButtons.swift:58 | O4_Qt_GUI.py:3972, O4_Qt_Pack_ReadOnly.py:40 | same | | swift:"O4PackReadOnlyCopy.askAgainButton" qt:"ASK_AGAIN_BUTTON" |
| Pack rows | Read-only prompt (Make writable / Not now) | PackReadOnlyPrompt.swift:16 | O4_Qt_Pack_ReadOnly.py:37 | same | | swift:"O4PackReadOnlyCopy.writableButton" qt:"WRITABLE_BUTTON = " |
| Pack rows | "Pack choices…" → "Checking packs…" | PackCommandWaits.swift:105 | O4_Qt_GUI.py:1548 | same | | swift:"Button(O4PackOverlapsCopy.reviewButton)" qt:"QPushButton(QTOVER.REVIEW_BUTTON)" |
| Pack rows | Pack-wait console lines | PackCommandWaits.swift:35 | O4_Qt_Pack_Waits.py:24 | same | | swift:"Checking packs…" qt:"Checking packs…" |
| Selection box | "Installed in X-Plane" checkbox | BuildPane.swift:412 | O4_Qt_GUI.py:1553 | different | tooltips: Mac "Links the tile into Custom Scenery so X-Plane loads it" / "Build the tile first"; Qt "Set your X-Plane folder…" / physical-folder text / none | swift:"Build the tile first" qt:"Set your X-Plane folder in Settings to install tiles." |
| Selection box | "N tiles selected · M installed" (multi-select) | BuildPane.swift:425 | — | missing-qt | | swift:"installedCount) installed" absent:"· 1 installed" |
| Selection box | "Clear Selection" | BuildPane.swift:444 | — | missing-qt | | swift:"Clear Selection" absent:"Clear Selection" |
| Selection box | Selection-wide mixed-sources warning | BuildPane.swift:433 | O4_Qt_GUI.py:1611 | different | Mac: ⚠ icon beside the count in the Selection box, tooltip "N selected tiles have multiple imagery sources"; Qt: link button "⚠ N selected tiles mix imagery sources…" in the Build box under Imagery | swift:"combinedConflictPopover(combined)" qt:"mix imagery sources…" |
| Selection box | Selection-wide cleanup button | BuildPane.swift:805 | O4_Qt_GUI.py:3067 | different | label "Move All Unused Images to Trash" vs "Move N Unused Images to Trash (size)" + "Keep" | swift:"Move All Unused Images to Trash" absent:"Move All Unused Images to Trash" |
| Selection box | Empty state (what a tile is, how to pick one, nothing built) | BuildPane.swift:452 | O4_Qt_GUI.py:3650 | same | | swift:"or click its square on the map" qt:"or click its square on the map" |
| Selection box | Scanning spinner + scan phase | BuildPane.swift:464 | O4_Qt_GUI.py:3344 | different | Mac: spinner row in the Selection box; Qt: scan status drawn on the map | swift:"buildModel.scanPhase" qt:"self.map.set_scan_status(" |
| Build box | Box title "Build" | BuildPane.swift:94 | O4_Qt_GUI.py:1571 | same | | swift:"{ buildBox }" qt:"build_group = QGroupBox" |
| Build box | Summary line | BuildPane.swift:527 | O4_Qt_GUI.py:1577 | different | Mac adds "· N already built (skipped)"; Qt adds "· airport lidar available/on all/on N" | swift:"already built (skipped)" qt:"airport lidar available" |
| Airports card | Heading "Airports" + plane | BuildAirportsCard.swift:102 | O4_Qt_Build_Airports.py:142 | same | | swift:"airplane" qt:"✈ Airports" |
| Airports card | Grade-airports switch | BuildAirportsCard.swift:45 | O4_Qt_Build_Airports.py:158 | different | tooltip: Qt puts the term before "For this build only…" | swift:"For this build only. The default is in Settings." qt:"+ PER_BUILD_TIP" |
| Airports card | ⓘ info buttons | BuildAirportsCard.swift:114 | O4_Qt_Build_Airports.py:217 | same | Fixed in lane lqtn2 (Beta 12 Qt Phases 2-3): "What does this do?" closed, "Hide the explanation" open, as the Mac's. | swift:"Hide the explanation" qt:"INFO_HELP = {False: "What does this do?", True: "Hide the explanation"}" |
| Airports card | Airport list disclosure + "N airports · adds X to this build" | BuildAirportsCard.swift:134 | O4_Qt_Build_Airports.py:101 | same | | swift:"to this build" qt:"to this build" |
| Airports card | Reading / error / "No airport … is graded." captions | BuildAirportsCard.swift:132 | O4_Qt_Build_Airports.py:409 | same | | swift:"No airport in the selected tiles is graded." qt:"No airport in the selected tiles is graded." |
| Airports card | Custom patch use list | BuildAirportsCard.swift:53 | O4_Qt_Build_Airports.py:181 | same | | swift:"customPatchUseList" qt:"self.custom_patch_use" |
| Airports card | Library match list (gated PATCH_LIBRARY) | BuildAirportsCard.swift:54 | O4_Qt_Build_Airports.py:184 | same | | swift:"LibraryMatchList(matches:" qt:"PATCHLIB.LibraryMatchList()" |
| Airports card | Fit-buildings switch + disabled reason | BuildAirportsCard.swift:58 | O4_Qt_Build_Airports.py:171 | same | | swift:"No custom airport with its own 3-D objects in these tiles." qt:"No custom airport with its own 3-D objects in these tiles." |
| Airports card | Fit confirmation (Continue / Cancel) | BuildAirportsCard.swift:84 | O4_Qt_Build_Airports.py:120 | same | | swift:"Button(Self.continueButton)" qt:"def confirm_fit" |
| Airports card | Pack list + backup note | BuildAirportsCard.swift:174 | O4_Qt_Build_Airports.py:53 | same | | swift:"caption(Self.backupNote)" qt:"BACKUP_NOTE" |
| Airports card | Per-airport fit switches ("ICAO · custom patch") | BuildAirportsCard.swift:204 | O4_Qt_Build_Airports.py:342 | same | | swift:"Self.customPatchTag)" qt:"box.setToolTip(FIT_AIRPORT_TIP)" |
| Gateway sheet | Title / body / rows / detail | GatewayAirportsSheet.swift:18 | O4_Qt_Gateway_Airports.py:84 | same | | swift:"O4GatewayAirportsCopy.title" qt:"QLabel(TITLE)" |
| Gateway sheet | Buttons Never for these airports / Not now / Install | GatewayAirportsSheet.swift:39 | O4_Qt_Gateway_Airports.py:104 | same | | swift:"O4GatewayAirportsCopy.neverButton" qt:"NEVER_BUTTON" |
| Boundary sheet | Title / body / rows / footnote | BoundaryAirportsSheet.swift:42 | O4_Qt_Boundary_Dialog.py:138 | same | | swift:"Airports on a tile edge" qt:"Airports on a tile edge" |
| Boundary sheet | "Remember my choice" | BoundaryAirportsSheet.swift:61 | O4_Qt_Boundary_Dialog.py:176 | same | | swift:"Remember my choice" qt:"Remember my choice" |
| Boundary sheet | Cancel build / Skip these airports' patches / Build adjacent tiles too (N) | BoundaryAirportsSheet.swift:71 | O4_Qt_Boundary_Dialog.py:180 | same | | swift:"Build adjacent tiles too" qt:"Build adjacent tiles too (%d)" |
| Build box | Imagery picker | BuildPane.swift:535 | O4_Qt_GUI.py:1597 | different | Mac's first item "Tile / global default"; Qt has none and shows a "--" placeholder when the tiles disagree | swift:"Tile / global default" absent:"Tile / global default" |
| Build box | "When it's done" (gated ON_DEMAND_HIDDEN) | BuildPane.swift:557 | O4_Qt_GUI.py:1625 | same | | swift:"When it's done" qt:"When it's done" |
| Build box | "Install in X-Plane automatically" (gated) | BuildPane.swift:560 | O4_Qt_GUI.py:1631 | different | Qt has a tooltip ("Links each tile… as soon as it finishes building…"); Mac has none | swift:"Install in X-Plane automatically" qt:"finishes building. Unchecked, tiles are installed by hand" |
| Build box | "Skip tiles already built" (gated) | BuildPane.swift:561 | O4_Qt_GUI.py:1641 | same | | swift:"Skip tiles already built" qt:"Skip tiles already built" |
| Build box | "Advanced" disclosure | BuildPane.swift:563 | O4_Qt_GUI.py:1643 | same | | swift:"showingAdvanced" qt:"▸ Advanced" |
| Build box | Advanced: terrain steps switch (gated BUILD_BOX) | BuildPane.swift:566 | O4_Qt_GUI.py:1677 | same | Fixed in lane lqtn2 (Beta 12 Qt Phases 2-3): the Mac's tooltip. | swift:"Downloads map data (roads, water, airports)" qt:"self.chk_vector.setToolTip(TERRAIN_STEPS_HELP)" |
| Build box | Advanced: imagery and scenery file switch (gated) | BuildPane.swift:568 | O4_Qt_GUI.py:1678 | same | Fixed in lane lqtn2 (Beta 12 Qt Phases 2-3): the Mac's tooltip. | swift:"Downloads imagery, converts textures and writes the final scenery file" qt:"Downloads imagery, converts textures and writes the " |
| Build box | Advanced: X-Plane objects line (gated OVERLAYS_LINE) | BuildPane.swift:571 | O4_Qt_GUI.py:1688 | same | Fixed in lane lqtn2 (Beta 12 Qt Phases 2-3): the Mac's tooltip. | swift:"into the yXPTerrainBuilder Overlays pack." qt:"(overlays) into the yXPTerrainBuilder Overlays pack." |
| Plan estimate | Total line (gated PLAN_PANEL) | PlanEstimatePanel.swift:16 | O4_Qt_Plan_Estimate.py:80 | same | | swift:"PlanEstimateText.total(estimate)" qt:"total_text(self._result)" |
| Plan estimate | "Estimating…" while pending | — | O4_Qt_Plan_Estimate.py:107 | missing-mac | Mac hides the panel until the estimate arrives | qt:"Estimating…" |
| Plan estimate | "Per tile" disclosure | PlanEstimatePanel.swift:20 | O4_Qt_Plan_Estimate.py:146 | same | | swift:"Per tile" qt:"Per tile" |
| Plan estimate | Warning / verdict lines | PlanEstimatePanel.swift:33 | O4_Qt_Plan_Estimate.py:91 | same | | swift:"exclamationmark.triangle.fill" qt:"self.verdict_label" |
| Plan estimate | "No estimate: …" | PlanEstimatePanel.swift:40 | O4_Qt_Plan_Estimate.py:113 | same | | swift:"No estimate: " qt:"No estimate: %s" |
| Build box | "▶ Build N tiles" / "＋ Queue N tiles" button | BuildPane.swift:1058 | O4_Qt_GUI.py:1692 | different | position: Mac in the bottom bar (right, prominent); Qt last in the Build box under the plan panel | swift:"▶ Build" qt:"▶ Build" |
| Build box | Why Build is off | BuildPane.swift:1069 | O4_Qt_GUI.py:1697 | different | Mac: tooltip only; Qt: orange text under the button + tooltip | swift:"buildModel.xplaneBlockReason ?? buildModel.planBlockReason" qt:"self.build_block_label = QLabel" |
| Build box | Build tooltips "Select tiles on the map first" / "Build the selected tiles with the steps above" | BuildPane.swift:1109 | O4_Qt_GUI.py:3706 | same | Fixed in lane lqtn2 (Beta 12 Qt Phases 2-3): the Mac's `buildButtonHelp` (empty selection, the block reason, already queued, else what Build does). | swift:"Build the selected tiles with the steps above" qt:"BUILD_HELP = "Build the selected tiles with the steps above"" |
| Build box | "Build with a different imagery source?" confirmation (keep / delete old imagery / original source / Cancel) | BuildPane.swift:1071 | — | missing-qt | | swift:"Build with a different imagery source?" absent:"Build with a different imagery source" |
| Build box | "■ Stop" / "Stopping…" | BuildPane.swift:1053 | O4_Qt_GUI.py:1729 | different | position: Mac bottom bar beside Build; Qt run footer under Activity; Qt has no "Stopping…" state | swift:"Stopping…" absent:"Stopping…" |
| Build side panel | Engine-incomplete bar (label + Details + Repair) | BuildPane.swift:1030 | — | missing-qt | | swift:"EngineSetup.incompleteTitle" absent:"The build engine is incomplete" |
| Build side panel | Last run summary | BuildPane.swift:1048 | O4_Qt_GUI.py:6686 | different | Mac bottom bar "N tiles built, M with warnings, K failed[, stopped]"; Qt run footer + status bar "Build finished in X." / "Build stopped…: N done, M failed." | swift:"buildModel.lastRunSummary" qt:"Build finished in %s." |
| Run list | One native list (gated RUN_LIST) | ActivitySections.swift:54 | O4_Qt_GUI.py:1711 | same | | swift:"List(selection:" qt:"self.activity_list = QTACT.ActivityList()" |
| Run list | "Activity" section (gated RUN_SECTIONS) | ActivitySections.swift:65 | O4_Qt_Activity_List.py:153 | same | | swift:"Self.rowIDs(live, in: .activity)" qt:"self.activity_item = self._section(" |
| Run list | "Building N tiles" title | ActivitySections.swift:102 | O4_Qt_GUI.py:4985 | different | Mac adds " — M done"; Qt has no done count | swift:"activity.doneTiles" qt:"<b>Building %d tile%s</b>" |
| Run list | Elapsed clock | ActivitySections.swift:105 | O4_Qt_GUI.py:5649 | different | label "Total 1:23" vs "Total elapsed …" (initial "Elapsed —") | swift:"ProgressRowText.clock(activity.elapsedSeconds)" qt:"Total elapsed %s" |
| Run list | Remaining estimate | ActivitySections.swift:108 | O4_Qt_GUI.py:5656 | different | "Remaining ≈ X" / "Remaining: estimating…" vs "Total remaining ≈ X" / "Total remaining: still estimating…" | swift:"Remaining: estimating…" qt:"Total remaining: still estimating…" |
| Run list | "Completed (N)" section (gated COMPLETED_TITLE) | ActivitySections.swift:79 | O4_Qt_Activity_List.py:48 | same | | swift:"Self.completedTitle(" qt:"completed_title(count)" |
| Run list | Row: title, progress bar, status, clock, step strip | ActivityRow.swift:40 | O4_Qt_GUI.py:5105 | same | | swift:"TileProgressRowLines(" qt:"tile_title" |
| Run list | Row step-strip tooltip | TileProgressRowLines.swift:142 | O4_Qt_Step_Strip.py:62 | same | | swift:"strip.text.replacingOccurrences" qt:"STRIP.strip_text(strip)" |
| Run list | Per-row stop (octagon) / resume (play) | ActivityRow.swift:65 | O4_Qt_GUI.py:5403 | same | | swift:"Stop this tile" qt:"Stop this tile" |
| Run list | Row memory-wait / stopped-detail line | ActivityRow.swift:85 | O4_Qt_GUI.py:548 | same | | swift:"Text(progress.memoryWait)" qt:"return memory_wait" |
| Run list | Imagery-cores rows + stop | ImageryCoresRow.swift:34 | O4_Qt_Core_Rows.py:75 | same | | swift:"O4OnDemandText.coresRowStopHelp" qt:"TEXT.CORES_ROW_STOP_HELP" |
| Build history | Title "Build History" | BuildHistoryView.swift:18 | O4_Qt_Build_History.py:213 | same | | swift:"Build History" qt:"<b>Build History</b>" |
| Build history | "Built" date filter (gated HISTORY_DATE_FILTER) | BuildHistoryView.swift:21 | O4_Qt_Build_History.py:216 | same | | swift:"historyRange" qt:"self.range_combo = QComboBox()" |
| Build history | Empty texts | BuildHistoryView.swift:36 | O4_Qt_Build_History.py:254 | same | | swift:"No tiles built in this period." qt:"No tiles built in this period." |
| Build history | Row outcome mark + tooltip | BuildHistoryView.swift:67 | O4_Qt_Build_History.py:251 | same | | swift:"row.outcomeText" qt:"item.setToolTip(outcome_text(" |

## 3. Settings, storage, packages, library, pack sheets

| Window | Control | Swift | Qt | Status | Difference | Check |
|---|---|---|---|---|---|---|
| Settings | Window size | `SettingsView.swift:60` | `O4_Qt_Settings.py:868` | different | Mac min 840x560 (ideal 880x620); Qt opens 880x620, min width content-derived capped 720, no min height | swift:"minWidth: 840, idealWidth: 880" qt:"self.resize(880, 620)" |
| Settings | Scope subtitle under title | `SettingsView.swift:61` | `O4_Qt_Settings.py:1202` | same |  | swift:".navigationSubtitle(buildModel.settingsScopeText)" qt:"self.context_label.setText(self._scope_text())" |
| Settings | Search field (placeholder, clear) | `SettingsView.swift:90` | `O4_Qt_Settings_Sidebar.py:28` | same |  | swift:"Search settings" qt:"Search settings" |
| Settings | Sidebar: General | `SettingsView.swift:40` | `O4_Qt_Settings_Sidebar.py:25` | same |  | swift:"gearshape" qt:"GENERAL_TITLE = " |
| Settings | Sidebar: Selected Overrides (only with overrides) | `SettingsView.swift:43` | `O4_Qt_Settings_Sidebar.py:26` | same |  | swift:"square.grid.3x3.topleft.filled" qt:"OVERRIDES_TITLE = " |
| Settings | Sidebar: Engine header + categories | `SettingsView.swift:47` | `O4_Qt_Settings_Sidebar.py:27` | same |  | swift:"ForEach(SettingsLayout.categories)" qt:"ENGINE_SECTION = " |
| Settings | Sidebar icons | `SettingsView.swift:48` | `O4_Qt_Settings_Sidebar.py:33` | exception | Qt draws no SF Symbol icons; recorded tests/test_qt_layout_parity.py:351 | swift:"Label(category.title, systemImage: category.icon)" qt:"class SettingsSidebar" |
| Settings | Sidebar width | `SettingsView.swift:56` | `O4_Qt_Settings_Sidebar.py:30` | different | Mac resizable 210-280; Qt fixed 230 | swift:"navigationSplitViewColumnWidth(min: 210, ideal: 230, max: 280)" qt:"WIDTH = 230" |
| Settings | Close button | — | `O4_Qt_Settings.py:1072` | exception | Qt Close button, Mac window has none; recorded tests/test_qt_layout_parity.py:352 | qt:"QDialogButtonBox(QDialogButtonBox.Close)" |
| Settings | General: preset cards "Start from" + Current | `SettingsPresets.swift:174` | `O4_Qt_Preset_Cards.py:51` | same |  | swift:"SettingsPresets.sectionTitle" qt:"PRESETS.SECTION_TITLE" |
| Settings | General: preset Use button + tooltip | `SettingsPresets.swift:201` | `O4_Qt_Preset_Cards.py:77` | same |  | swift:"buildModel.applyPreset(preset" qt:"Use the %s settings" |
| Settings | General: Airport Detail picker + summary | `SettingsDetailPickers.swift:15` | `O4_Qt_Airport_Detail.py:38` | same | Fixed in lane lqtn2 (Beta 12 Qt Phases 2-3): "Detail", no colon (the Mac's). | swift:"AirportDetail.title" qt:"QLabel(AIRPORT_DETAIL.TITLE)" |
| Settings | Application: Version row | `SettingsView.swift:222` | `O4_Qt_Settings_General.py:111` | same |  | swift:"Include this when reporting a problem." qt:"Include this when reporting a problem." |
| Settings | Application: X-Plane Folder row | `SettingsView.swift:227` | `O4_Qt_Settings_General.py:116` | different | Qt shows the path only; no Choose… button | swift:"showingXPlanePicker.value = true" qt:"X-Plane Folder" |
| Settings | Application: X-Plane Status row | `SettingsView.swift:236` | `O4_Qt_Settings_General.py:142` | same |  | swift:"Looks like an X-Plane installation" qt:"Looks like an X-Plane installation" |
| Settings | Application: Data Folder row + Choose… | `SettingsView.swift:244` | `O4_Qt_Settings_General.py:128` | same |  | swift:"showingDataPicker.value = true" qt:"choose_data_folder" |
| Settings | Application: restart note after Data Folder change | — | `O4_Qt_Settings_General.py:47` | missing-mac | Qt-only note under the row | qt:"XPTerrainBuilder uses this folder the next time it starts." absent:"uses this folder the next time it starts" |
| Settings | Application: Appearance picker (System/Light/Dark) | `SettingsView.swift:252` | `O4_Qt_Settings_General.py:131-139` | same | Fixed in lane lqtn1 (Beta 12 Qt Phase 1): the exception is retired (RULINGS 2026-12-08t); System / Light / Dark applied at once by `O4_Qt_Theme.set_appearance` and kept in the prefs. Mac segmented picker, Qt pop-up: the platform's form. | swift:"AppearanceSetting.allCases" qt:"self.appearance_combo = QComboBox()" |
| Settings | Build Engine: Engine row | `SettingsView.swift:266` | `O4_Qt_Settings_General.py:178` | different | unbundled: Mac shows custom engine path; Qt "This checkout: <path>" | swift:"Bundled with the app" qt:"Bundled with the app" |
| Settings | Build Engine: Choose Custom… / Use Bundled | `SettingsView.swift:272` | — | missing-qt | Qt cannot point at another engine | swift:"Choose Custom…" absent:"Choose Custom" |
| Settings | Build Engine: Status row | `SettingsView.swift:287` | `O4_Qt_Settings_General.py:180` | same |  | swift:"buildModel.engineError ??" qt:"Engine %s" |
| Settings | Build Engine: Runtime row | `SettingsView.swift:295` | `O4_Qt_Settings_General.py:182` | different | unfrozen: Mac venv status + Details; Qt "Python X.Y — <exe>" | swift:"Self-contained — no Python setup needed" qt:"Self-contained — no Python setup needed" |
| Settings | Build Engine: Setup…/Repair button (unfrozen engine) | `SettingsView.swift:388` | — | missing-qt | dev-engine only; Mac runs install_mac.sh | swift:"install_mac.sh" absent:"Setup…" |
| Settings | Build Engine: Imagery Providers row | `SettingsView.swift:302` | `O4_Qt_Settings_General.py:187` | same |  | swift:"Imagery Providers" qt:"Imagery Providers" |
| Settings | Build Engine: Config Schema row | `SettingsView.swift:308` | `O4_Qt_Settings_General.py:188` | different | Mac "Bundled snapshot" when the engine sent no version; Qt always "From engine X" | swift:"Bundled snapshot" qt:"Config Schema" |
| Settings | Build Engine: footer | `SettingsView.swift:316` | `O4_Qt_Settings_General.py:44` | different | Qt drops the 2nd sentence ("Point it at a checkout…") | swift:"Point it at a checkout of the engine instead to run a custom version." qt:"ENGINE_FOOTER = (" |
| Settings | Provider Accounts: header + footer | `SettingsView.swift:331` | `O4_Qt_Settings.py:677` | same |  | swift:"These data sources need a signed-in account." qt:"These data sources need a signed-in account." |
| Settings | Provider Accounts: row action button | `SettingsView.swift:449` | `O4_Qt_Settings.py:618` | same |  | swift:"account.isAPIKey { return established" qt:"Add API Key…" |
| Settings | Provider sign-in sheet | `SettingsView.swift:555` | `O4_Qt_Settings.py:451` | same |  | swift:"Username or email address" qt:"Username or email address" |
| Settings | General: Engine Defaults section | `SettingsView.swift:337` | `O4_Qt_Settings.py:85` | same |  | swift:"Engine Defaults" qt:"Engine Defaults" |
| Settings | Expert (n) disclosure + footer | `SettingsView.swift:726` | `O4_Qt_Settings_Expert.py:20` | same |  | swift:"Technical tuning. The recommended values suit most builds." qt:"Technical tuning. The recommended values suit most builds." |
| Settings | Category: Selected Overrides section + Reset All to Global | `SettingsView.swift:141` | `O4_Qt_Settings_Overrides.py:88` | same |  | swift:"Reset All to Global" qt:"self.reset_all_button = QPushButton(RESET_ALL_TEXT)" |
| Settings | Row revert button | `SettingsView.swift:765` | `O4_Qt_Settings_Overrides.py:36` | same |  | swift:"Revert to the global value" qt:"Revert to the global value" |
| Settings | Row conflict badge | `SettingsView.swift:873` | `O4_Qt_Settings.py:146` | same |  | swift:"SettingsSelection.conflictText" qt:"SEL.CONFLICT_TEXT" |
| Settings | Path setting row | `SettingsView.swift:912` | `O4_Qt_Settings.py:193` | different | Mac read-only path + Choose…/folder icon + Clear (x); Qt editable field + "…" button, no Clear | swift:"Choose a different one" qt:"browse = QPushButton(" |
| Settings | Imagery: zoom picker leads | `SettingsView.swift:677` | `O4_Qt_Settings.py:1035`, `O4_Qt_Airport_Detail.py:86` | same | Fixed in lane lqtn2 (Beta 12 Qt Phases 2-3): the picker label has no colon (the Mac's). | swift:"Section { ImageryZoomPicker() }" qt:"QLabel(GLOSSARY.TERMS["imagery_detail"])" |
| Settings | Search results / no results | `SettingsView.swift:173` | `O4_Qt_Settings.py:1014` | same |  | swift:"ContentUnavailableView.search" qt:"self.no_results" |
| Settings ▸ Storage | Rows order: folder, budget, convert, tiers, caches | `LibraryStorage.swift:19` | `O4_Qt_Library_Storage.py:340` | same |  | swift:"Section { DataFolderRow(model: storage) }" qt:"for row in (self.folder_row, self.budget_box, self.convert_box," |
| Settings ▸ Storage | Data Folder row | `LibraryStorage.swift:33` | `O4_Qt_Library_Storage.py:70` | same |  | swift:"O4StorageText.folderTitle" qt:"TEXT.FOLDER_TITLE" |
| Settings ▸ Storage | Disk budget: label, slider, field, ends, preview, bar | `LibraryStorage.swift:131` | `O4_Qt_Library_Storage.py:141` | same |  | swift:"Slider(value: $gigabytes" qt:"QSlider(Qt.Horizontal)" |
| Settings ▸ Storage | Disk budget: Use default / Confirm | `LibraryStorage.swift:97` | `O4_Qt_Library_Storage.py:170` | same |  | swift:"O4StorageText.budgetUseDefault" qt:"TEXT.BUDGET_USE_DEFAULT" |
| Settings ▸ Storage | Downgrade confirmation | `LibraryStorage.swift:112` | `O4_Qt_Library_Storage.py:240` | same | Fixed in lane lqtn1 (Beta 12 Qt Phase 1): buttons "Downgrade" (Cancel the default) / Cancel. | swift:"O4StorageText.downgradeOk" qt:"TEXT.DOWNGRADE_OK, destructive=True" |
| Settings ▸ Storage | Convert existing tiles: title, intro, choice radios | `ConvertTilesSection.swift:44` | `O4_Qt_Convert_Tiles.py:176` | same |  | swift:"O4WorldMigrateText.choices" qt:"QRadioButton(title)" |
| Settings ▸ Storage | Convert buttons (Measure, Convert…, Cancel / Free space…, Undo…) | `ConvertTilesSection.swift:70` | `O4_Qt_Convert_Tiles.py:202` | same |  | swift:"Button(O4WorldMigrateText.freeSpace)" qt:"row.addWidget(self.free_btn)" |
| Settings ▸ Storage | Convert / Undo / Free space confirmations | `ConvertTilesSection.swift:114` | `O4_Qt_Convert_Tiles.py:392-402` | same | Fixed in lane lqtn1 (Beta 12 Qt Phase 1): the action button is named Convert… / Undo… / Free space…, with Cancel. | swift:"secondaryButton: .cancel()" qt:"ASK.confirm(self, CONFIRM_TITLE, text, CONVERT)" |
| Settings ▸ Storage | Convert progress + status/measured lines | `ConvertTilesSection.swift:94` | `O4_Qt_Convert_Tiles.py:213` | same |  | swift:"run.measuredLine(now:" qt:"self.measured_label" |
| Settings ▸ Storage | Storage tiers: title, help, none, rows | `StorageTiersSection.swift:19` | `O4_Qt_Storage_Tiers.py:40` | same |  | swift:"O4StorageText.tiersHelp" qt:"TEXT.TIERS_HELP" |
| Settings ▸ Storage | Tier size field | `StorageTiersSection.swift:38` | `O4_Qt_Storage_Tiers.py:98` | different | Mac text field + "GB" label, commits on Return; Qt spin box with " GB" suffix, commits on editing finished | swift:".onSubmit { apply(tier) }" qt:"QDoubleSpinBox()" |
| Settings ▸ Storage | Caches line: title + total | `LibraryStorage.swift:234` | `O4_Qt_Library_Storage.py:290` | same |  | swift:"O4StorageText.cachesTitle" qt:"TEXT.CACHES_TITLE" |
| Settings ▸ Storage | Caches line: Clear… / Details… | `LibraryStorage.swift:242` | `O4_Qt_Library_Storage.py:300` | same |  | swift:"O4StorageText.cachesDetails" qt:"TEXT.CACHES_DETAILS" |
| Settings ▸ Storage | Caches line: refresh (arrow.clockwise) | `LibraryStorage.swift:246` | — | missing-qt | Qt has Refresh only inside Details | swift:"Measure the data folder again" absent:"Measure the data folder again" |
| Storage details | Window size + dismiss button | `LibraryStorage.swift:281` | `O4_Qt_Library_Storage.py:368` | different | Mac min 520x480, "Done"; Qt 560x520, platform Close | swift:".frame(minWidth: 520, minHeight: 480)" qt:"self.resize(560, 520)" |
| Storage details | Data Folder rows (Folder, Caches, Your tiles and patches, installed) | `StorageSettingsView.swift:275` | `O4_Qt_Settings_Storage.py:118` | same |  | swift:"Your tiles and patches" qt:"Your tiles and patches" |
| Storage details | Cloned-blocks note | `StorageSettingsView.swift:286` | — | missing-qt | shown when the disk cannot report shared blocks | swift:"Sizes are allocated bytes" absent:"Sizes are allocated bytes" |
| Storage details | Refresh + status | `StorageSettingsView.swift:291` | `O4_Qt_Settings_Storage.py:124` | same |  | swift:"Refresh" qt:"self.refresh_btn = QPushButton(" |
| Storage details | Per-store rows (label, note, size, Last used, Clear…/Make all low-res again…) | `StorageSettingsView.swift:352` | `O4_Qt_Settings_Storage.py:235` | same |  | swift:"Last used" qt:"Last used" |
| Storage details | "Clear cache files not used for" + Clear… | `StorageSettingsView.swift:308` | `O4_Qt_Settings_Storage.py:135` | different | order: Mac inside Caches (before Kept); Qt at the bottom after Kept | swift:"selection: $olderThan" qt:"self.age_combo = QComboBox()" |
| Package | Install sheet heading | `TilePackageSheets.swift:349` | `O4_Qt_Tile_Package.py:101` | same |  | swift:"O4TilePackageCopy.installTitle).font(.headline)" qt:"self.setWindowTitle(INSTALL_TITLE)" |
| Package | Install sheet body | `TilePackageSheets.swift:350` | `O4_Qt_Tile_Package.py:103` | different | Qt omits the plan notes and the package link (plan.url) | swift:"request.plan.notes" qt:"QPlainTextEdit(" |
| Package | Install conflict pickers | `TilePackageSheets.swift:365` | `O4_Qt_Tile_Package.py:109` | different | Mac label "ICAO (tile T)"; Qt "ICAO (tile T): <installed>" above the combo | swift:"O4TilePackageCopy.keepMine" qt:"combo.addItem(KEEP_MINE" |
| Package | Install / Cancel | `TilePackageSheets.swift:376` | `O4_Qt_Tile_Package.py:118` | same |  | swift:"Button(O4TilePackageCopy.install)" qt:"buttons.addButton(INSTALL" |
| Package | Export sheet heading | `TilePackageSheets.swift:403` | `O4_Qt_Tile_Package.py:205` | same |  | swift:"else if let request = model.export" qt:"EXPORT_TITLE.rstrip(" |
| Package | Export: Airport picker | `TilePackageSheets.swift:406` | `O4_Qt_Tile_Package.py:217` | same |  | swift:"O4TilePackageCopy.airportLabel" qt:"form.addRow(AIRPORT_LABEL" |
| Package | Export: kind rows | `TilePackageSheets.swift:417` | `O4_Qt_Tile_Package.py:317` | different | Mac bold title / explanation / figures on 3 lines, why in orange; Qt one radio "title — explanation\nfigures" | swift:"kindRow(row, chosen:" qt:"WrappingRadioButton(" |
| Package | Export: "Estimating sizes…" progress | `TilePackageSheets.swift:420` | — | missing-qt | Qt estimates synchronously, no progress | swift:"Estimating sizes…" absent:"Estimating sizes" |
| Package | Export: estimate note | `TilePackageSheets.swift:422` | `O4_Qt_Tile_Package.py:222` | same |  | swift:"O4TilePackageCopy.estimateNote" qt:"QLabel(ESTIMATE_NOTE)" |
| Package | Export: "Your pack:" label | `TilePackageSheets.swift:450` | `O4_Qt_Tile_Package.py:284` | same |  | swift:"Your pack: " qt:"Your pack: " |
| Package | Export: Objects of my pack picker | `TilePackageSheets.swift:457` | `O4_Qt_Tile_Package.py:256` | different | Mac lists "XPTerrainBuilder's fixes are applied" only when applied; Qt always lists it | swift:"O4TilePackageCopy.objectsApplied" qt:"self.objects.addItem(OBJECTS_APPLIED" |
| Package | Export: Apply fixes… confirm | `TilePackageSheets.swift:183` | `O4_Qt_Tile_Package.py:297` | same | Fixed in lane lqtn1 (Beta 12 Qt Phase 1): buttons Apply / Cancel. | swift:"alert.informativeText = O4TilePackageCopy.applyConfirm" qt:"ASK.confirm(self, APPLY_FIXES, APPLY_CONFIRM, "Apply")" |
| Package | Export: Save into pack folder | `TilePackageSheets.swift:461` | `O4_Qt_Tile_Package.py:260` | different | Mac disables it for the Whole tile kind; Qt leaves it enabled (ignored on save) | swift:"Toggle(O4TilePackageCopy.intoPack" qt:"QCheckBox(INTO_PACK)" |
| Package | Export: Title / Made by / Notes / Link | `TilePackageSheets.swift:428` | `O4_Qt_Tile_Package.py:231` | same |  | swift:"Made by" qt:"Made by" |
| Package | Export: Cancel / Save… | `TilePackageSheets.swift:435` | `O4_Qt_Tile_Package.py:237` | same |  | swift:"Save…" qt:"Save…" |
| Package | Install + Export sheet width | `TilePackageSheets.swift:381` | `O4_Qt_Tile_Package.py:163` | different | Mac both fixed 520 pt (install :381, export :441); Qt export 84 average chars and resizable, install unsized | swift:".frame(width: 520)" qt:"EXPORT_WIDTH_CHARS = 84" |
| Package | Export run: progress + Cancel | `TilePackageSheets.swift:506` | `O4_Qt_Tile_Package_Run.py:65` | different | Mac progress in the sheet, Cancel only with packageProgress capability; Qt modal progress dialog always cancelable | swift:"O4TilePackageCopy.exporting).font(.headline)" qt:"QProgressDialog(" |
| Package | Export run: saved result | `TilePackageSheets.swift:532` | `O4_Qt_Tile_Package_Run.py:116` | different | Mac shows the folder path line and Done; Qt box without folder, OK; size Mac ByteCountFormatter vs Qt "%.1f MB" | swift:"O4TilePackageCopy.revealInFinder" qt:"REVEAL.menu_label()" |
| Package | Export run: failed result | `TilePackageSheets.swift:542` | `O4_Qt_Tile_Package_Run.py:105` | same |  | swift:"O4TilePackageCopy.failedTitle" qt:"QMessageBox.warning(window, FAILED_TITLE, why)" |
| Library (parked) | Tiles table placement | `LibraryView.swift:7` | `O4_Qt_Library.py:2` | same |  | swift:"PARKED" qt:"PARKED" |
| Library (parked) | Search field | `LibraryView.swift:249` | `O4_Qt_Library.py:172` | same | Fixed in lane lqtn2 (Beta 12 Qt Phases 2-3): the Mac's placeholder (no "…"). | swift:"Search tiles, airports, imagery" qt:"setPlaceholderText("Search tiles, airports, imagery")" |
| Library (parked) | Total label | `LibraryView.swift:251` | `O4_Qt_Library.py:174` | same |  | swift:"model.tilesBytes" qt:"self.tiles_total_label" |
| Library (parked) | Refresh | `LibraryView.swift:256` | `O4_Qt_Library.py:177` | different | Mac icon arrow.clockwise; Qt text "Refresh". The tooltip is the Mac's (lane lqtn2 (Beta 12 Qt Phases 2-3)). | swift:"Read the tiles folder again" qt:"Read the tiles folder again" |
| Library (parked) | Columns (Tile…Built by, World) | `LibraryView.swift:347` | `O4_Qt_Library.py:63` | same |  | swift:"O4WorldStateText.columnTitle" qt:"WORLD_TEXT.COLUMN_TITLE" |
| Library (parked) | Install / Uninstall / Rebuild / Delete… | `LibraryView.swift:381` | `O4_Qt_Library.py:205` | same |  | swift:"Delete…" qt:"Delete…" |
| Library (parked) | Restore Originals… | `LibraryView.swift:383` | `O4_Qt_Library.py:209` | same | Fixed in lane lqtn2 (Beta 12 Qt Phases 2-3): the Mac's title case. | swift:"Restore Originals…" qt:"Restore Originals…" |
| Library (parked) | Export Library Bundle… | `LibraryView.swift:386` | `O4_Qt_Library.py:214` | same | Fixed in lane lqtn2 (Beta 12 Qt Phases 2-3): the Mac's title case. | swift:"Export Library Bundle…" qt:"Export Library Bundle…" |
| Library (parked) | Import Library Bundle… | `LibraryView.swift:391` | `O4_Qt_Library.py:219` | same | Fixed in lane lqtn2 (Beta 12 Qt Phases 2-3): the Mac's title case. | swift:"Import Library Bundle…" qt:"Import Library Bundle…" |
| Library (parked) | Publish Patch… | `LibraryView.swift:394` | `O4_Qt_Library.py:224` | same | Fixed in lane lqtn2 (Beta 12 Qt Phases 2-3): the Mac's title case. | swift:"publishing = selectedRows.first" qt:"Publish Patch…" |
| Library (parked) | Favorite (pin) button | `LibraryView.swift:401` | `O4_Qt_Library.py:227` | same |  | swift:"O4OnDemandText.pinHelp" qt:"ONDEMAND_TEXT.PIN_HELP" |
| Library (parked) | Tile context menu | `LibraryView.swift:350` | `O4_Qt_Library.py:194` | same |  | swift:".contextMenu(forSelectionType:" qt:"_tile_menu" |
| Library (parked) | Delete confirmation | `LibraryView.swift:283` | `O4_Qt_Library.py:425` | same | Fixed in lane lqtn1 (Beta 12 Qt Phase 1): title "Delete N tile(s)?" with Delete (Cancel the default). | swift:"tile(s)?" qt:"Delete %d tile(s)?" |
| Library (parked) | Restore confirmation | `LibraryView.swift:288` | `O4_Qt_Library.py:440` | same | Fixed in lane lqtn1 (Beta 12 Qt Phase 1): "Restore originals?" with Restore; the body ends in ".". | swift:"Restore originals?" qt:"Put back the original object files of %s." |
| Patch library | Box title | `PatchLibraryView.swift:74` | `O4_Qt_Patch_Library.py:158` | same |  | swift:"PatchLibraryText.title).bold()" qt:"class PatchLibraryBox(QGroupBox)" |
| Patch library | Show filter | `PatchLibraryView.swift:79` | `O4_Qt_Patch_Library.py:180` | same | Fixed in lane lqtn2 (Beta 12 Qt Phases 2-3): labelled "Show" as the Mac's picker. | swift:"Picker("Show", selection: $filter)" qt:"FILTER_LABEL = "Show"" |
| Patch library | Check Now | `PatchLibraryView.swift:86` | `O4_Qt_Patch_Library.py:187` | same | Fixed in lane lqtn2 (Beta 12 Qt Phases 2-3): the Mac's title case. | swift:"Check Now" qt:"Check Now" |
| Patch library | Row verified / non-commercial marks | `PatchLibraryView.swift:106` | `O4_Qt_Patch_Library.py:226` | different | Mac seal icon (tooltip) + "non-commercial" text; Qt inline text " · verified developer" | swift:"Published by the pack's own developer" qt:" · verified developer" |
| Patch library | Row Build / Update / Use / Ignore | `PatchLibraryView.swift:123` | `O4_Qt_Patch_Library.py:240` | same |  | swift:"ignorePatchLibraryRow(row)" qt:"ignore = QPushButton(" |
| Patch library | Airports card "Library patches" list | `PatchLibraryView.swift:140` | `O4_Qt_Patch_Library.py:299` | same |  | swift:"struct LibraryMatchList" qt:"self.title = QLabel(" |
| Patch library | Publish sheet title | `PatchLibraryView.swift:194` | `O4_Qt_Patch_Library.py:376` | same | Fixed in lane lqtn2 (Beta 12 Qt Phases 2-3): the Mac's title case. | swift:"Publish Patch — " qt:"Publish Patch — " |
| Patch library | Publish: Airport / Pack pickers | `PatchLibraryView.swift:200` | `O4_Qt_Patch_Library.py:57` | same |  | swift:"Paid pack" qt:"Paid pack" |
| Patch library | Publish: licence toggle | `PatchLibraryView.swift:207` | `O4_Qt_Patch_Library.py:388` | same |  | swift:"PatchLibraryText.licence" qt:"QCheckBox(LICENCE_TEXT)" |
| Patch library | Publish: Sign In to GitHub… | `PatchLibraryView.swift:222` | `O4_Qt_Patch_Library.py:409` | same | Fixed in lane lqtn2 (Beta 12 Qt Phases 2-3): the Mac's title case; the sheet's buttons are QDialogButtonBox roles (the style orders them, spec 4.3). | swift:"Sign In to GitHub…" qt:"Sign In to GitHub…" |
| Patch library | Publish: Preview / Close / Publish | `PatchLibraryView.swift:226` | `O4_Qt_Patch_Library.py:411` | same | The buttons are QDialogButtonBox roles in lane lqtn2 (the style orders them, spec 4.3). | swift:"runPublish" qt:"self.publish_btn = buttons.addButton(" |
| MSFS convert | Convert MSFS airport dialog | — | `O4_Qt_MSFS_Convert.py:53` | same | neither app shows it: Qt Tools-menu entry commented out (O4_Qt_GUI.py:1995) |  |
| Pack adjust | Title + body | `PackAdjustSheet.swift:29` | `O4_Qt_Pack_Adjust.py:184` | same |  | swift:"adjust.titleText).font(.headline)" qt:"EDIT_BODY if self.edit else BODY" |
| Pack adjust | Choice toggles + detail; automatic ✓ rows | `PackAdjustSheet.swift:40` | `O4_Qt_Pack_Adjust.py:196` | same |  | swift:"ForEach(adjust.automatic)" qt:"✓ " |
| Pack adjust | Terrain objects list | `PackAdjustSheet.swift:107` | `O4_Qt_Pack_Adjust.py:244` | same |  | swift:"O4PackAdjustCopy.terrainObjectsHeading" qt:"QLabel(TERRAIN_OBJECTS_HEADING)" |
| Pack adjust | Optimise steps (editing) | `PackAdjustSheet.swift:46` | `O4_Qt_Pack_Adjust.py:210` | same |  | swift:"O4PackAdjustCopy.optimiseHeading" qt:"QLabel(OPTIMISE_HEADING)" |
| Pack adjust | Detail note | `PackAdjustSheet.swift:53` | `O4_Qt_Pack_Adjust.py:216` | same |  | swift:"Text(O4PackAdjustCopy.detail)" qt:"note = QLabel(DETAIL)" |
| Pack adjust | Never / Not now or Cancel / Apply or Apply and rebuild tile | `PackAdjustSheet.swift:65` | `O4_Qt_Pack_Adjust.py:295` | same |  | swift:"O4PackAdjustCopy.applyRebuildButton" qt:"APPLY_REBUILD_BUTTON if self.rebuilds()" |
| Pack adjust | Width | `PackAdjustSheet.swift:78` | `O4_Qt_Pack_Adjust.py:167` | different | Mac fixed 460 pt; Qt no fixed width | swift:".frame(width: 460)" qt:"class _PackAdjustBox(ChoiceDialog)" |
| Pack optimise | Title, body, step toggles + detail | `PackOptimiseSheet.swift:22` | `O4_Qt_Pack_Optimise.py:142` | same |  | swift:"Toggle(step.title" qt:"QCheckBox(STEP_TITLES[" |
| Pack optimise | Optimise / Never for this pack / Not now | `PackOptimiseSheet.swift:39` | `O4_Qt_Pack_Optimise.py:82` | same |  | swift:"O4PackOptimiseCopy.neverButton" qt:"NEVER_BUTTON" |
| Pack optimise | Width | `PackOptimiseSheet.swift:51` | `O4_Qt_Pack_Optimise.py:121` | different | Mac fixed 460 pt; Qt no fixed width | swift:".frame(width: 460)" qt:"class _PackOptimiseBox" |
| Pack overlaps | Title | `PackOverlapsSheet.swift:65` | `O4_Qt_Pack_Overlaps.py:187` | same |  | swift:"O4PackOverlapsCopy.title).font(.headline)" qt:"heading = QLabel(TITLE)" |
| Pack overlaps | No pairs + OK | `PackOverlapsSheet.swift:67` | `O4_Qt_Pack_Overlaps.py:195` | same |  | swift:"O4PackOverlapsCopy.noPairs" qt:"_wrapped(NO_PAIRS)" |
| Pack overlaps | Tile answer: body, radios, Use this for all tiles, note | `PackOverlapsSheet.swift:106` | `O4_Qt_Pack_Overlaps.py:244` | same |  | swift:"O4PackOverlapsCondensedCopy.allTilesNote" qt:"_wrapped(ALL_TILES_NOTE)" |
| Pack overlaps | Choose by airport… disclosure | `PackOverlapsSheet.swift:111` | `O4_Qt_Pack_Overlaps.py:205` | same |  | swift:"O4PackOverlapsCondensedCopy.byAirport" qt:"BY_AIRPORT)" |
| Pack overlaps | Notes order (body / undecided, same airport, drapes) | `PackOverlapsSheet.swift:123` | `O4_Qt_Pack_Overlaps.py:215` | different | order: Mac body-or-undecided, then same-airport, drapes; Qt body, same-airport, drapes, then undecided | swift:"O4PackOverlapsCondensedCopy.undecidedNote" qt:"self.undecided_note = _wrapped(UNDECIDED_NOTE)" |
| Pack overlaps | Pair list (scroll past 4, 360 high) | `PackOverlapsSheet.swift:58` | `O4_Qt_Pack_Overlaps.py:111` | same |  | swift:"static let listMaxHeight: CGFloat = 360" qt:"LIST_MAX_HEIGHT = 360" |
| Pack overlaps | Detail + restart note | `PackOverlapsSheet.swift:142` | `O4_Qt_Pack_Overlaps.py:222` | same |  | swift:"O4PackOverlapsCopy.restartNote" qt:"_wrapped(RESTART_NOTE)" |
| Pack overlaps | Not now / Apply | `PackOverlapsSheet.swift:151` | `O4_Qt_Pack_Overlaps.py:223` | same |  | swift:"O4PackOverlapsCopy.applyButton" qt:"self.apply = self._buttons.addButton(APPLY_BUTTON" |
| Pack overlaps | Width 520 | `PackOverlapsSheet.swift:59` | `O4_Qt_Pack_Overlaps.py:110` | same |  | swift:"static let boxWidth: CGFloat = 520" qt:"BOX_WIDTH = 520" |
| Pack outlines | Toolbar toggle | `PatchModeToolbar.swift:52` | `O4_Qt_Patch_Toolbar.py:62` | same |  | swift:"$outlines.enabled" qt:"self.outlines_box = QCheckBox(" |
| Pack outlines | Toggle tooltip | `PatchModeToolbar.swift:58` | `O4_Qt_Pack_Outlines.py:71` | same |  | swift:"Show the airport pack's own pavement, boundary and building outlines " qt:"Show the airport pack's own pavement, boundary and building outlines " |
| Pack outlines | Outline style, labels from ZL 18 | `PatchPackOutlines.swift:139` | `O4_Qt_Pack_Outlines.py:55` | same |  | swift:"static let labelMinZL = 18.0" qt:"LABEL_MIN_ZL = 18.0" |

## 4. Menus, About, Fly mode, flight plan, onboarding, dialogs and alerts, 3D preview, patch editor chrome

| Window | Control | Swift | Qt | Status | Difference | Check |
|---|---|---|---|---|---|---|
| Menu bar | About item | `XPTerrainBuilderApp.swift:78` | `O4_Qt_GUI.py:2023` | same | Fixed in lane lqtn1 (Beta 12 Qt Phase 1): Help ▸ "About XPTerrainBuilder" (RULINGS 2026-12-08t; the Mac's app menu item). | swift:"About XPTerrainBuilder" qt:"QAction("About %s" % APP_NAME, self)" |
| Menu bar | Settings… | `XPTerrainBuilderApp.swift:62` | `O4_Qt_GUI.py:1968` | exception | Platform form (RULINGS 2026-12-08t, owner Q4; `tests/test_qt_platform_forms.py` PLATFORM_FORMS "settings_entry"): Mac app menu Settings… ⌘, (Settings scene); Qt File ▸ Settings… Ctrl+, first item, PreferencesRole | swift:"Settings {" qt:"setMenuRole(QAction.MenuRole.PreferencesRole)" |
| Menu bar | Quit | — (system app menu, ⌘Q) | `O4_Qt_GUI.py:1972-1977`, `O4_Platform_Words.py` | same | Fixed in lane lqtn1 (Beta 12 Qt Phase 1): the platform form (RULINGS 2026-12-08t): File ▸ "Exit" Alt+F4 on Windows, File ▸ "Quit" Ctrl+Q on Linux; Mac app menu "Quit XPTerrainBuilder" ⌘Q. | qt:"quit_action = QAction(WORDS.quit_title(), self)" |
| Menu bar | File ▸ Select from flight plan… ⇧⌘O | `XPTerrainBuilderApp.swift:95` | `O4_Qt_GUI.py:1937` | same | | swift:"Button(FlightPlanCopy.menuTitle)" qt:"QAction(FLIGHTPLAN.MENU_TITLE, self)" |
| Menu bar | File ▸ Save (⌘S, patch) | `PatchSaveBar.swift:129` | `O4_Qt_Patch_Editor.py:115`, `O4_Qt_GUI.py:1982` | same | Fixed in lane lqtn2 (Beta 12 Qt Phases 2-3): the Mac's order (flight plan, Save, packages; saveItem before importExport); Qt keeps Settings… first and Exit / Quit last (08t), and has no Close (single window). | swift:"Button(O4Glossary.term(" qt:"save = QAction(GLOSSARY.TERMS" |
| Menu bar | File ▸ Export Package… | `TilePackageSheets.swift:561` | `O4_Qt_GUI.py:1946` | same | | swift:"Button(O4TilePackageCopy.exportTitle)" qt:"QAction(QTPKG.EXPORT_TITLE, self)" |
| Menu bar | File ▸ Install Package… | `TilePackageSheets.swift:565` | `O4_Qt_GUI.py:1950` | same | | swift:"Install Package…" qt:"Install Package…" |
| Menu bar | File ▸ Combine Packages… | `TilePackageSheets.swift:566` | `O4_Qt_GUI.py:1953` | same | | swift:"Button(O4TilePackageCopy.combineTitle)" qt:"QAction(QTPKG.COMBINE_TITLE, self)" |
| Menu bar | File ▸ New Window ⌘N / Close ⌘W | — (WindowGroup default) | — | different | Mac stock items; Qt File has neither (single window) | |
| Menu bar | Edit ▸ Undo / Redo | — (system Edit menu, patch UndoManager `PatchEditActions.swift:165`) | `O4_Qt_Patch_Editor.py:111` | same | Qt redo = Ctrl+Shift+Z + platform Redo | qt:"stack.createUndoAction(window, " |
| Menu bar | Edit ▸ Find ⌘F | `XPTerrainBuilderApp.swift:86` | `O4_Qt_GUI.py:2015` | same | Fixed in lane lqtn2 (Beta 12 Qt Phases 2-3): Edit ▸ Find, Ctrl+F (QKeySequence.Find) to the toolbar's search field, its text selected. | swift:"ToolbarSearchField.focusNotification" qt:"self.find_action.setShortcut(QKeySequence.Find)" |
| Menu bar | View ▸ 3D Preview ⌘3 | `XPTerrainBuilderApp.swift:117` | `O4_Qt_Patch_Editor.py:125` | same | (Qt it is View's first item; Mac after the system toolbar items) | swift:"openWindow(id: TerrainPreview.windowID" qt:"preview.setShortcut(QKeySequence(" |
| Menu bar | View ▸ Refresh tiles (F5) | — | `O4_Qt_GUI.py:1970` | missing-mac | | qt:"refresh_action.setShortcut(QKeySequence.Refresh)" absent:"Refresh tiles" |
| Menu bar | View ▸ Toggle console | — | `O4_Qt_GUI.py:1974` | missing-mac | | qt:"console_action.triggered.connect(self.toggle_console)" absent:"Toggle console" |
| Menu bar | View ▸ Bigger Text ⌘+ | `TextScaleFont.swift:93` | `O4_Qt_Text_Scale.py:116` | same | | swift:"Button(TextScale.biggerTitle)" qt:"TS.BIGGER_TITLE" |
| Menu bar | View ▸ Smaller Text ⌘− | `TextScaleFont.swift:96` | `O4_Qt_Text_Scale.py:119` | same | | swift:"Button(TextScale.smallerTitle)" qt:"TS.SMALLER_TITLE" |
| Menu bar | View ▸ Actual Size ⌘0 | `TextScaleFont.swift:99` | `O4_Qt_Text_Scale.py:122` | same | | swift:"Button(TextScale.actualTitle)" qt:"TS.ACTUAL_TITLE" |
| Menu bar | View ▸ Filter submenu | — | `O4_Qt_GUI.py:1984` | missing-mac | Qt repeats the toolbar Filter menu in View; Mac has it in the toolbar only | qt:"view_menu.addMenu(self.map_filter_menu)" |
| Menu bar | Tools menu (whole) | — | `O4_Qt_GUI.py:1986` | missing-mac | Mac has no Tools menu | qt:"tools_menu = self.menuBar()" |
| Menu bar | Tools ▸ Link overlays folder in X-Plane | — | `O4_Qt_GUI.py:1987` | missing-mac | | qt:"overlay_action.triggered.connect(self._toggle_overlay_link)" absent:"Link overlays folder in X-Plane" |
| Menu bar | Tools ▸ Allen Coral Atlas reef bathymetry… | — | `O4_Qt_GUI.py:1990` | missing-mac | dialog `O4_Qt_Coral_Atlas.py:44`; no Mac counterpart anywhere in Sources/ | qt:"coral_atlas_action.triggered.connect(self.open_coral_atlas_dialog)" absent:"Allen Coral Atlas reef bathymetry" |
| Menu bar | Help ▸ Show Tips | `XPTerrainBuilderApp.swift:111` | `O4_Qt_GUI.py:2000` | same | | swift:"Button(MapGuidance.showTipsTitle)" qt:"QAction(GUIDE.SHOW_TIPS_TITLE, self)" |
| Menu bar | Help ▸ Run setup assistant… | — | `O4_Qt_GUI.py:2003` | missing-mac | Mac has no re-runnable setup | qt:"wizard_action.triggered.connect(self.run_wizard)" absent:"Run setup assistant" |
| About | Window title / app name | `AboutPanel.swift:16` | `O4_Qt_About.py:47`, `O4_Qt_GUI.py:2094` | same | Fixed in lane lqtn2 (Beta 12 Qt Phases 2-3): the Mac's panel in a platform dialog (`O4_Qt_About.AboutDialog`): the app's icon (the window icon, `install_window_icon`), "XPTerrainBuilder", "Version <app>", then the credits small and secondary, centred; OK closes. | swift:"NSApp.orderFrontStandardAboutPanel" qt:"self.version_label = QLabel("Version %s" % version)" |
| About | Build triple (App / Engine / Commit) | `AboutPanel.swift:17` | `O4_Build_Info.py:52` | same | Fixed in lane lqtn2 (Beta 12 Qt Phases 2-3): the Mac's `displayLines` word for word, the commit shortened as `shortCommit` (7 hex, a -dirty kept). | swift:"AppVersion.triple(liveEngineVersion: live)" qt:"return "App version: %s\nEngine version: %s\nCommit: %s" % (" |
| About | Imagery fetcher credit (GPL) | `AboutPanel.swift:26` | `O4_Qt_GUI.py:2021` | same | | swift:"Imagery fetcher based on OrthoStudio XP by radioharris (GPL v3)." qt:"Imagery fetcher based on OrthoStudio XP by radioharris (GPL v3)." |
| About | FABDEM elevation credit | `AboutPanel.swift:31` | `O4_Qt_GUI.py:2024` | same | Qt splits the literal over two lines | swift:"Elevation: FABDEM, Hawker et al. (2022), University of Bristol" qt:"Elevation: FABDEM, Hawker et al. (2022), University of " |
| Fly pane | Header "Fly" | `FlyPane.swift:24` | `O4_Qt_Fly_Pane.py:147` | same | | swift:"Text(AppMode.fly.title)" qt:"GLOSSARY.TERMS[" |
| Fly pane | Intro placeholder (no flight) | `FlyPane.swift:33` | `O4_Qt_Fly_Pane.py:148` | same | gated FLY_PANE | swift:"AppModeText.flyPlaceholder" qt:"MODES.FLY_PLACEHOLDER" |
| Fly pane | Here block (aircraft tile lines + Reload scenery) | `FlyPane.swift:219` | `O4_Qt_Fly_Pane.py:371` | same | gated FLY_PANE | swift:"Button(O4OnDemandText.reloadSceneryTitle)" qt:"OTEXT.RELOAD_SCENERY_TITLE" |
| Fly pane | Plan source picker | `FlyPane.swift:39` | `O4_Qt_Fly_Pane.py:152` | different | Mac Picker shows its label "FlyText.planSourceLabel" beside the popup; Qt combo has the label only as a tooltip (items Choose / SimBrief / plans / None same order) | swift:"Picker(FlyText.planSourceLabel" qt:"setToolTip(TEXT.PLAN_SOURCE_LABEL)" |
| Fly pane | SimBrief field + Fetch | `FlyPane.swift:92` | `O4_Qt_Fly_Pane.py:260` | same | | swift:"TextField(FlyText.simbriefPlaceholder" qt:"setPlaceholderText(TEXT.SIMBRIEF_PLACEHOLDER)" |
| Fly pane | Open plan file… | `FlyPane.swift:48` | `O4_Qt_Fly_Pane.py:158` | same | | swift:"Button(FlyText.openPlan)" qt:"QPushButton(TEXT.OPEN_PLAN)" |
| Fly pane | Quick route From / To / Go | `FlyPane.swift:107` | `O4_Qt_Fly_Pane.py:275` | same | | swift:"TextField(FlyText.quickFrom" qt:"TEXT.QUICK_FROM" |
| Fly pane | Flight card lines + Prepare flight | `FlyPane.swift:125` | `O4_Qt_Fly_Pane.py:312` | same | | swift:"Button(FlyText.prepare)" qt:"QPushButton(TEXT.PREPARE)" |
| Fly pane | Adopted-airport choice rows (Keep / Upgrade / Change) | `FlyPane.swift:155` | `O4_Qt_Fly_Pane.py:343` | same | | swift:"Button(FlyText.choiceChangeButton)" qt:"QPushButton(TEXT.CHOICE_CHANGE_BUTTON)" |
| Fly pane | Message line (orange) | `FlyPane.swift:130` | `O4_Qt_Fly_Pane.py:166` | same | | swift:"Text(message)" qt:"self.message_label = THEME.tint(_caption(), "warning")" |
| Fly pane | Build alternate toggle | `FlyPane.swift:51` | `O4_Qt_Fly_Pane.py:169` | same | | swift:"Toggle(FlyText.buildAlternate" qt:"QCheckBox(TEXT.BUILD_ALTERNATE)" |
| Fly pane | Cruise speed | `FlyPane.swift:232` | `O4_Qt_Fly_Pane.py:175` | same | Mac TextField, Qt QSpinBox 40-700 (style) | swift:"LabeledContent(FlyText.cruiseLabel)" qt:"TEXT.CRUISE_LABEL" |
| Fly pane | Corridor width | `FlyPane.swift:242` | `O4_Qt_Fly_Pane.py:178` | same | Mac TextField, Qt QSpinBox 0-200 (style) | swift:"LabeledContent(FlyText.corridorLabel)" qt:"TEXT.CORRIDOR_LABEL" |
| Fly pane | Readiness checklist | `FlyPane.swift:55` | `O4_Qt_Fly_Pane.py:181` | same | | swift:"ReadinessChecklist(model:" qt:"self.readiness_list = _caption(TEXT.NO_STATUS" |
| Fly pane | Offline waiver line + button | `FlyPane.swift:291` | `O4_Qt_Fly_Pane.py:184` | same | | swift:"Button(FlyDivertText.waiveOffline)" qt:"DTEXT.WAIVE_OFFLINE" |
| Fly pane | Countdown + state line | `FlyPane.swift:57` | `O4_Qt_Fly_Pane.py:186` | same | | swift:"FlightCountdown(model:" qt:"self.countdown_label = _caption()" |
| Fly pane | World status line | `FlyPane.swift:58` | `O4_Qt_Fly_Pane.py:189` | same | | swift:"WorldStatusLine(model:" qt:"TEXT.world_line(None)" |
| Fly pane | Imagery follow line | `FlyPane.swift:59` | `O4_Qt_Fly_Pane.py:191` | same | | swift:"ImageryFollowLine(model: follow)" qt:"self.follow_line = follow_line" |
| Fly pane | Sim priority picker | `FlyPane.swift:60` | `O4_Qt_Fly_Pane.py:193` | different | Mac visible picker label; Qt tooltip only | swift:"Picker(FlyText.simPriorityLabel" qt:"setToolTip(TEXT.SIM_PRIORITY_LABEL)" |
| Fly pane | Drape px picker | `FlyPane.swift:63` | `O4_Qt_Fly_Pane.py:204` | different | Mac visible picker label; Qt tooltip only | swift:"Picker(FlyText.drapePxLabel" qt:"setToolTip(TEXT.DRAPE_PX_LABEL)" |
| Fly pane | Photo source picker | `FlyPane.swift:179` | `O4_Qt_Fly_Pane.py:215` | different | Mac visible picker label (Automatic + sectioned imagery list); Qt tooltip only | swift:"Picker(FlyText.photoSourceLabel" qt:"setToolTip(TEXT.PHOTO_SOURCE_LABEL)" |
| Fly pane | Live flight preview toggle | `FlyPane.swift:67` | `O4_Qt_Fly_Pane.py:220` | same | | swift:"Toggle(FlyText.livePreview" qt:"QCheckBox(TEXT.LIVE_PREVIEW)" |
| Fly pane | Sharp photo toggle | `FlyPane.swift:69` | `O4_Qt_Fly_Pane.py:229` | same | | swift:"Toggle(FlyText.sharpPhoto" qt:"QCheckBox(TEXT.SHARP_PHOTO)" |
| Fly pane | Reload offer + Reload scenery now | `FlyPane.swift:306` | `O4_Qt_Fly_Pane.py:238` | same | | swift:"Button(FlyDivertText.reloadNow)" qt:"DTEXT.RELOAD_NOW" |
| Fly pane | Last notice line | — (FlyModel.swift:105 stores it, never drawn) | `O4_Qt_Fly_Pane.py:240` | missing-mac | Qt shows the last FlightNotice "title — text" above Divert; FlyModel's comment promises "the pane's last notice line" but FlyPane draws none | qt:"self.notice_label = _caption(gray=True)" |
| Fly pane | Divert… | `FlyPane.swift:73` | `O4_Qt_Fly_Pane.py:243` | same | | swift:"Button(FlyText.divert)" qt:"QPushButton(TEXT.DIVERT)" |
| Fly pane | End flight | `FlyPane.swift:76` | `O4_Qt_Fly_Pane.py:246` | same | | swift:"Button(FlyText.endFlight)" qt:"QPushButton(TEXT.END_FLIGHT)" |
| Fly map | Layers: live preview < corridor < route < track < aircraft | `FlyMapOverlay.swift:62` | `O4_Qt_Fly_Layer.py:119` | same | gated FLY_MAP_LAYERS | swift:"drawPreview(cam" qt:"self.preview.paint(" |
| Divert sheet | Title | `FlyPane.swift:321` | `O4_Qt_Fly_Divert.py:53` | same | | swift:"Text(FlyDivertText.divertTitle)" qt:"DTEXT.DIVERT_TITLE" |
| Divert sheet | Divert to alternate | `FlyPane.swift:323` | `O4_Qt_Fly_Divert.py:54` | same | | swift:"Button(FlyDivertText.divertAlternate)" qt:"QPushButton(DTEXT.DIVERT_ALTERNATE)" |
| Divert sheet | Search field + results list | `FlyPane.swift:325` | `O4_Qt_Fly_Divert.py:59` | different | Mac: clicking a row diverts at once; Qt: a row is selected (first auto-selected) and needs activation or the Divert button | swift:"TextField(FlyDivertText.divertSearch" qt:"setPlaceholderText(DTEXT.DIVERT_SEARCH)" |
| Divert sheet | Divert (accept) button | — | `O4_Qt_Fly_Divert.py:66` | missing-mac | Mac sheet has only Cancel (FlyDivertText.divertButton is defined in SceneryKit but unused by the app) | qt:"buttons.addButton(DTEXT.DIVERT_BUTTON" |
| Divert sheet | Cancel | `FlyPane.swift:333` | `O4_Qt_Fly_Divert.py:65` | same | | swift:"dismiss() }" qt:"QDialogButtonBox(QDialogButtonBox.Cancel)" |
| Notifications | Flight notice as system notification | `FlightNotifier.swift:32` | `O4_Qt_Fly_Divert.py:107` | same | Mac UNUserNotification (sound on warning); Qt tray balloon only when a system tray exists (warning icon) | swift:"center.add(request)" qt:"tray.showMessage(" |
| Flight plan panel | Form: panel over map vs window | `FlightPlanPanel.swift:21` | `O4_Qt_Flight_Plan.py:99` | different | Mac non-modal panel at the map's top-left with a headline title; Qt separate non-modal dialog with the words as window title | swift:"FlightPlanCopy.menuTitle.replacingOccurrences" qt:"setWindowTitle(FP.MENU_TITLE" |
| Flight plan panel | Open flight plan file… | `FlightPlanPanel.swift:23` | `O4_Qt_Flight_Plan.py:116` | same | | swift:"Button(FlightPlanCopy.openButton)" qt:"QPushButton(FP.OPEN_BUTTON)" |
| Flight plan panel | SimBrief field + Fetch | `FlightPlanPanel.swift:28` | `O4_Qt_Flight_Plan.py:125` | same | | swift:"Button(FlightPlanCopy.simBriefButton)" qt:"QPushButton(FP.SIMBRIEF_BUTTON)" |
| Flight plan panel | SimBrief note | `FlightPlanPanel.swift:32` | `O4_Qt_Flight_Plan.py:130` | same | | swift:"Text(FlightPlanCopy.simBriefNote)" qt:"QLabel(FP.SIMBRIEF_NOTE)" |
| Flight plan panel | Fetching spinner | `FlightPlanPanel.swift:36` | — | missing-qt | Qt shows no progress while SimBrief fetches | swift:"ProgressView().controlSize(.small)" |
| Flight plan panel | Summary / error line | `FlightPlanPanel.swift:38` | `O4_Qt_Flight_Plan.py:219` | same | | swift:"foregroundStyle(.red)" qt:"THEME.tint(self.summary, "error")" |
| Flight plan panel | Radius row | `FlightPlanPanel.swift:45` | `O4_Qt_Flight_Plan.py:145` | different | Mac slider + live number + unit popup; Qt spin box + unit combo (label and "of route" same) | swift:"Slider(value: $model.radius" qt:"self.radius_spin = QSpinBox()" |
| Flight plan panel | Tile count | `FlightPlanPanel.swift:58` | `O4_Qt_Flight_Plan.py:160` | same | | swift:"RouteTiles.tilesText" qt:"self.count_label = QLabel(" |
| Flight plan panel | Cancel / Select | `FlightPlanPanel.swift:65` | `O4_Qt_Flight_Plan.py:164` | same | | swift:"model.select()" qt:"setText(" |
| First run: data folder | Data-folder sheet (icon, "Choose a Data Folder", explanation, path, Choose…, Continue) | `DataFolderSheet.swift:23` | — (Qt picks the root only in Settings ▸ General, `O4_Qt_Settings_General.py:147`) | missing-qt | Mac asks on first launch before anything else; Qt never asks (wizard has no data-folder step; default root used) | swift:"XPTerrainBuilder stores downloaded imagery" absent:"XPTerrainBuilder stores downloaded imagery" |
| First run: X-Plane | Form: in-window onboarding vs wizard | `MapMainView.swift:484` | `O4_Qt_Wizard.py:104` | different | Mac: main window shows icon, "XPTerrainBuilder", "Select your X-Plane folder to get started." until a valid folder; Qt: modal 3-step wizard "Welcome to XPTerrainBuilder" (first run + Help menu) | swift:"Select your X-Plane folder to get started." qt:"Welcome to XPTerrainBuilder" |
| First run: X-Plane | Step rail (Welcome / X-Plane / Imagery) + Skip setup | — | `O4_Qt_Wizard.py:134` | missing-mac | | qt:"Skip setup" absent:"Skip setup" |
| First run: X-Plane | Welcome page ("Let's get you building scenery") | — | `O4_Qt_Wizard.py:166` | missing-mac | | qt:"get you building scenery" absent:"get you building scenery" |
| First run: X-Plane | Why X-Plane is required (body) | `MapMainView.swift:487` | `O4_Qt_Wizard.py:189` | different | Mac "…so a build cannot start."; Qt "…so a build refuses." with heading "Where is X-Plane installed?" | swift:"drape over the raw terrain, so a build cannot start." qt:"airport would drape over the raw terrain, so a build refuses." |
| First run: X-Plane | Found install | `MapMainView.swift:494` | `O4_Qt_Wizard.py:217` | different | Mac one button per install "Found X-Plane at <path> — Use it"; Qt prefills the first found into a text field tagged "detected" | swift:"Found X-Plane at" qt:"self.detect_tag.setText(" |
| First run: X-Plane | Choose folder | `MapMainView.swift:498` | `O4_Qt_Wizard.py:197` | different | Mac "Choose X-Plane Folder…" (or "Choose another…" when found); Qt "Browse…" beside an editable path field | swift:"Choose X-Plane Folder…" qt:"Browse…" |
| First run: X-Plane | Rejection reason | `MapMainView.swift:504` | `O4_Qt_Wizard.py:202` | same | Mac red text; Qt rich-text label | swift:"Text(rejectedFolder.value)" qt:"self.unlock_label = QLabel(" |
| First run: X-Plane | Imagery + detail level pickers | — | `O4_Qt_Wizard.py:233` | missing-mac | Qt "Default imagery" page asks source and ZL; Mac onboarding has only preset cards | qt:"self.imagery_combo = QComboBox()" absent:"Default imagery" |
| First run: X-Plane | Preset cards | `MapMainView.swift:511` | `O4_Qt_Wizard.py:248` | same | | swift:"PresetCardsView(followsSelection: false)" qt:"self.preset_cards = PresetCards()" |
| First run: X-Plane | System summary (chip · RAM · usable VRAM) | `MapMainView.swift:514` | — | missing-qt | | swift:"Text(Self.systemInfo.summary)" absent:"usable VRAM" |
| First run: X-Plane | Back / Continue / Finish | — | `O4_Qt_Wizard.py:154` | missing-mac | wizard navigation (no Mac wizard) | qt:"self.back_btn = QPushButton(" |
| World onboarding | Title "Let XPTerrainBuilder manage your ortho tiles?" | `WorldOnboardSheet.swift:88` | `O4_Qt_World_Onboard.py:52` | same | Qt copies SceneryKit's words as its own constants (`:33`) | swift:"Text(O4WorldOnboardText.title)" qt:"self.setWindowTitle(TITLE)" |
| World onboarding | Intro, four advantages, note | `WorldOnboardSheet.swift:89` | `O4_Qt_World_Onboard.py:57` | same | Mac checkmark.circle labels; Qt "✓ " prefix (style) | swift:"O4WorldOnboardText.advantageLines" qt:"for line in ADVANTAGES.split(" |
| World onboarding | Convert section after Move… | `WorldOnboardSheet.swift:100` | `O4_Qt_World_Onboard.py:87` | same | | swift:"ConvertTilesSection(run: run, measureOnAppear: true)" qt:"QTCONVERT.ConvertTilesSection(self.scenery_dir)" |
| World onboarding | Not now / Move… → Done | `WorldOnboardSheet.swift:109` | `O4_Qt_World_Onboard.py:72` | same | | swift:"Button(O4WorldOnboardText.notNow)" qt:"QPushButton(NOT_NOW)" |
| World onboarding | Foreign World folder notice | `WorldOnboardSheet.swift:70` | `O4_Qt_World_Onboard.py:118` | different | Mac sheet, button "Done"; Qt information box titled with the onboarding TITLE, button "OK" | swift:"Button(O4WorldOnboardText.done)" qt:"QMessageBox.StandardButton.Ok, parent" |
| Link-fix alert | Title + engine text | `LinkFixAlert.swift:14` | `O4_Qt_Link_Fix.py:93` | same | | swift:"content.alert(fix?.title" qt:"box.setWindowTitle(title)" |
| Link-fix alert | Remove the link and build on this … drive / Cancel | `LinkFixAlert.swift:18` | `O4_Qt_Link_Fix.py:97` | same | "this Mac's" vs "this %s" (platform word) | swift:"Button(O4TileFailureCopy.removeLinkButton)" qt:"box.addButton(QTFAIL.REMOVE_LINK_BUTTON" |
| Run issues | Title with icon | `RunIssuesSheet.swift:24` | `O4_Qt_Tile_Failures.py:287` | different | Mac sheet headline with triangle/info icon; Qt non-modal box: same title as window title and capitalised + "." as text | swift:"Label(issues.title" qt:"box.setWindowTitle(title)" |
| Run issues | Per-tile entries (SEVERITY, what, why, remedy) | `RunIssuesSheet.swift:58` | `O4_Qt_Tile_Failures.py:81` | same | shared severity_label (#853) | swift:"entry.severityLabel.uppercased()" qt:"def severity_label(" |
| Run issues | "Fixed and re-queued." line | `RunIssuesSheet.swift:71` | `O4_Qt_Tile_Failures.py:142` | same | | swift:"O4TileFailureCopy.requeuedLine" qt:"REQUEUED_LINE if" |
| Run issues | Report this problem / Save report file | `RunIssuesSheet.swift:79` | `O4_Qt_Tile_Failures.py:293` | different | Mac a pair under EACH tile with a problem; Qt one pair for the run, then a "Tile:" picker when several (`:229`) | swift:"Button(O4TileFailureCopy.reportButton)" qt:"(REPORT_BUTTON, _report)" |
| Run issues | Remove the link… / Cancel (per tile) | `RunIssuesSheet.swift:75` | `O4_Qt_Tile_Failures.py:309` | different | Mac per tile inside the list; Qt one Remove button for all removable tiles, replacing OK by Cancel | swift:"linkButtons(tile, link: link)" qt:"REMOVE_LINK_BUTTON, QMessageBox.AcceptRole" |
| Run issues | Technical details | `RunIssuesSheet.swift:85` | `O4_Qt_Tile_Failures.py:291` | different | Mac disclosure "Technical details" (detail + "Log: <path>"); Qt stock "Show Details…" (detail only, no log path) | swift:"DisclosureGroup(" qt:"box.setDetailedText(detail)" |
| Run issues | Report preview + Open issue + Back | `RunIssuesSheet.swift:115` | `O4_Qt_Tile_Failures.py:245` | different | Mac inline in the sheet with "Back"; Qt a second box titled "Report this problem", report under Show Details…, Cancel instead of Back | swift:"O4TileFailureCopy.reportPreviewTitle" qt:"preview.setText(REPORT_PREVIEW_TITLE)" |
| Run issues | Result notes ("The report is on the clipboard." / "Report saved to …" / could-not-make) | `RunIssuesSheet.swift:130` | — | missing-qt | Qt gives no confirmation after copy/open or save | swift:"The report is on the clipboard." absent:"The report is on the clipboard." |
| Run issues | Build failed tiles again | `RunIssuesSheet.swift:37` | `O4_Qt_Tile_Failures.py:304` | same | | swift:"Build failed tiles again" qt:"BUILD_AGAIN_BUTTON, QMessageBox.ActionRole" |
| Run issues | OK | `RunIssuesSheet.swift:43` | `O4_Qt_Tile_Failures.py:315` | same | | swift:"keyboardShortcut(.defaultAction)" qt:"box.addButton(QMessageBox.Ok)" |
| 3D preview | Window title "3D Preview · ICAO" | `TerrainPreviewWindow.swift:41` | `O4_Qt_Preview3D_Window.py:273` | same | | swift:"3D Preview · " qt:"3D Preview · " |
| 3D preview | No-patch text | `TerrainPreviewWindow.swift:47` | `O4_Qt_Preview3D_Model.py:38` | same | | swift:"Zoom the map in on a built airport to preview its patch in 3D." qt:"Zoom the map in on a built airport to preview its patch in 3D." |
| 3D preview | Preview / Last build segmented | `TerrainPreviewWindow.swift:63` | `O4_Qt_Preview3D_Window.py:207` | same | same help text | swift:"pickerStyle(.segmented)" qt:"b.setText(mode)" |
| 3D preview | Imagery / Buildings / Wireframe | `TerrainPreviewWindow.swift:74` | `O4_Qt_Preview3D_Window.py:213` | same | | swift:"Toggle(" qt:"QCheckBox(" |
| 3D preview | Vertical × value + slider | `TerrainPreviewWindow.swift:83` | `O4_Qt_Preview3D_Window.py:226` | same | | swift:"Vertical ×" qt:"Vertical ×" |
| 3D preview | Legend (terrain, airport ground shape, pack buildings, selected node) | `TerrainPreviewWindow.swift:100` | `O4_Qt_Preview3D_Window.py:43` | same | | swift:"airport ground shape" qt:"airport ground shape" |
| 3D preview | Status chip (counts, buildings, last build) | `TerrainPreviewWindow.swift:135` | `O4_Qt_Preview3D_Window.py:266` | same | | swift:"Reading the last build" qt:"Reading the last build" |
| 3D preview | Keyboard glyph with controls help | `TerrainPreviewWindow.swift:178` | `O4_Qt_Preview3D_Window.py:154` | different | Qt has no glyph: the controls help is appended to Reset view's tooltip; wording differs ("scroll or pinch" / "⌥-drag" vs "scroll" / "Alt-drag") | swift:"Image(systemName: " qt:"RESET_HELP + " |
| 3D preview | Reset view | `TerrainPreviewWindow.swift:182` | `O4_Qt_Preview3D_Window.py:153` | same | Mac SF arrow icon + "Reset view"; Qt "↺ Reset view" (style) | swift:"Reset view" qt:"Reset view" |
| Map patch toolbar | "3D" button position | `TerrainPreviewWindow.swift:204` | `O4_Qt_Patch_Toolbar.py:83` | different | order: Mac standalone "3D" LEFT of the toolbar (MapCanvasView.swift:122); Qt "3D" is the LAST item inside the toolbar | swift:"Text(" qt:"self.preview_button.setText(" |
| Map patch toolbar | View / Edit segmented | `PatchModeToolbar.swift:12` | `O4_Qt_Patch_Toolbar.py:44` | same | | swift:"View the airport ground shape, or edit its nodes." qt:"View the airport ground shape, or edit its nodes." |
| Map patch toolbar | Undo / Redo | `PatchModeToolbar.swift:20` | `O4_Qt_Patch_Toolbar.py:53` | same | Mac SF arrow.uturn icons; Qt ↶ ↷ glyphs; Qt has no dividers between groups (style) | swift:"arrow.uturn.backward" qt:"self.undo_button.setText(" |
| Map patch toolbar | Pack outlines | `PatchModeToolbar.swift:52` | `O4_Qt_Patch_Toolbar.py:62` | same | | swift:"Pack outlines" qt:"Pack outlines" |
| Map patch toolbar | Terrain + opacity slider | `PatchTerrainRelief.swift:139` | `O4_Qt_Patch_Toolbar.py:69` | same | | swift:"Terrain opacity" qt:"Terrain opacity" |
| Ground shape box | Title "<ground shape> · ICAO" + status lines | `PatchInspector.swift:20` | `O4_Qt_Patch_Panel.py:360` | same | status lines (Loading / Checking / No ground shape / Build this tile first) identical | swift:"scaledFont(.callout, weight: .semibold)" qt:"self.setTitle(" |
| Ground shape box | Source / Shapes rows, mesh + stale notes | `PatchInspector.swift:60` | `O4_Qt_Patch_Panel.py:159` | same | | swift:"sourceLine(doc)" qt:"self.source_row, self.source_value = _row(" |
| Save bar | Rebuild tile + out-of-date note | `PatchSaveBar.swift:24` | `O4_Qt_Patch_Panel.py:302` | same | | swift:"Rebuild tile" qt:"Rebuild tile" |
| Save bar | ● N unsaved edits / Revert (Undo) / Save | `PatchSaveBar.swift:43` | `O4_Qt_Patch_Panel.py:332` | same | | swift:"Saving…" qt:"self.save_button = QPushButton(GLOSSARY.TERMS" |
| Save bar | Inline revert confirmation (Cancel / Discard edits) | `PatchSaveBar.swift:63` | `O4_Qt_Patch_Panel.py:540` | same | | swift:"Discard edits" qt:"Discard edits" |
| Unsaved-edits prompt | Save / Don't Save / Keep Editing (or Cancel on quit) | `PatchSaveBar.swift:88` | `O4_Qt_Patch_Controller.py:60` | different | Mac in-map card (no alert) with headline "Unsaved edits to ICAO"; Qt modal QMessageBox | swift:"Keep Editing" qt:"Keep Editing" |
| Set elevation | Sheet: N shapes, summary, Elevation + m/ft, shared toggle, Cancel / Apply | `PatchSetElevationSheet.swift:46` | `O4_Qt_Patch_Elevation_Dialog.py:67` | same | Qt window title "Set elevation"; unit combo vs segmented (style) | swift:"Also set shared nodes (they move the neighbouring shapes)" qt:"Also set shared nodes (they move the neighbouring shapes)" |
| Allen Coral Atlas | Dialog | — | `O4_Qt_Coral_Atlas.py:44` | missing-mac | Qt-only Tools dialog | qt:"Allen Coral Atlas reef bathymetry" absent:"Coral Atlas" |
| Choice dialogs | Non-modal per-pack question base (Optimise, Adjust, Gateway, Overlaps) | — (sheets: PackOptimiseSheet, PackAdjustSheet, GatewayAirportsSheet, PackOverlapsSheet) | `O4_Qt_Choice_Dialog.py:18` | same | base class only, no own UI; contents are gated by their own manifests | qt:"class ChoiceDialog(QDialog)" |
| Alert | Fit custom airport buildings (airport row / global switch): Continue / Cancel (default) | `BuildAirportsCard.swift:81` | `O4_Qt_Build_Airports.py:122-130` | same | | swift:"O4Glossary.term(" qt:""Continue", destructive=True)" |
| Alert | Convert existing tiles: "Move these tiles into the World pack?" / "Put every converted tile back?" / "Remove the dynamic tiles from this Mac?" | `ConvertTilesSection.swift:107` | `O4_Qt_Convert_Tiles.py:392-402` | same | Fixed in lane lqtn1 (Beta 12 Qt Phase 1): primary button named (Convert… / Undo… / Free space…) + Cancel; the copy says "this PC" on Windows and "this computer" on Linux (`O4_Platform_Words.this_machine`), "this Mac" on the Mac. | swift:"primaryButton: .default(Text(words(action).button))" qt:"ASK.confirm(self, FREE_TITLE, FREE_TEXT, FREE_SPACE)" |
| Alert | "Tile built with an older version": Update to Current Defaults / Keep As-Is | `BuildPane.swift:160` | `O4_Qt_GUI.py:4385` | same | | swift:"Tile built with an older version" qt:"Tile built with an older version" |
| Alert | Custom patch notice: Use our auto patch / Keep as made | `BuildPane.swift:175` | `O4_Qt_GUI.py:4220` | same | | swift:"Button(O4CustomPatchText.useAutoPatchTitle)" qt:"CUSTOM_PATCHES.USE_AUTO_PATCH_TITLE" |
| Alert | "Build with a different imagery source?" (keep old / delete old / each with its original source / Cancel) | `BuildPane.swift:1071` | — | missing-qt | Qt starts the build without asking | swift:"Build with a different imagery source?" absent:"Build with a different imagery source?" |
| Alert | Multiple imagery sources installed: trash unused images | `BuildPane.swift:674` | `O4_Qt_GUI.py:3069` | different | Mac button "Move Unused Images to Trash" in the audit popover acts at once; Qt confirmation box "Move N Unused Image(s) to Trash (size)" / "Keep" | swift:"Move Unused Images to Trash" qt:"QMessageBox.DestructiveRole" |
| Alert | Storage budget downgrade | `LibraryStorage.swift:110` | `O4_Qt_Library_Storage.py:240-246` | same | Fixed in lane lqtn1 (Beta 12 Qt Phase 1): "Downgrade" / Cancel (Cancel the default, the Mac's destructive role). | swift:"Button(O4StorageText.downgradeOk" qt:"self.confirm(TEXT.DOWNGRADE_TITLE" |
| Alert | Link fix (see Link-fix rows) | `LinkFixAlert.swift:14` | `O4_Qt_Link_Fix.py:91` | same | | swift:"content.alert(fix?.title" qt:"box = QMessageBox(parent)" |
| Alert | Library: delete tiles | `LibraryView.swift:283` | `O4_Qt_Library.py:425` | same | Fixed in lane lqtn1 (Beta 12 Qt Phase 1): title "Delete N tile(s)?", "Delete" / Cancel. | swift:"tile(s)?" qt:"self.confirm(" |
| Alert | Library: restore originals | `LibraryView.swift:288` | `O4_Qt_Library.py:440` | same | Fixed in lane lqtn1 (Beta 12 Qt Phase 1): title "Restore originals?", "Restore" / Cancel, body ends in ".". | swift:"Restore originals?" qt:"Put back the original object files of %s." |
| Alert | Pack missing art (omit / leave) | `MapMainView.swift:111` | `O4_Qt_Pack_Art.py:71` | same | | swift:"O4PackMissingArtCopy.primaryButton" qt:"PRIMARY_BUTTON, QMessageBox.AcceptRole" |
| Alert | Pack old forests: Update / Never for this pack / Not now | `MapMainView.swift:137` | `O4_Qt_Pack_Forests.py:76` | same | | swift:"O4PackOldForestsCopy.neverButton" qt:"NEVER_BUTTON, QMessageBox.DestructiveRole" |
| Alert | "Error" (controller error, OK) | `MapMainView.swift:155` | — | missing-qt | generic analysis-controller error alert; Qt has no matching path (errors go to console/status) | |
| Alert | Unknown airport codes (OK) | `MapMainView.swift:573` | `O4_Qt_GUI.py:2706` | same | | swift:"AirportBatch.unknownCodesTitle" qt:"APTBATCH.UNKNOWN_CODES_TITLE" |
| Alert | Pack read-only: Make writable / Not now | `PackReadOnlyPrompt.swift:12` | `O4_Qt_Pack_ReadOnly.py:68` | same | | swift:"O4PackReadOnlyCopy.writableButton" qt:"WRITABLE_BUTTON, QMessageBox.AcceptRole" |
| Alert | Pack optimise (no steps): Optimise / Never for this pack / Not now | `PackOptimiseSheet.swift:74` | `O4_Qt_Pack_Optimise.py:156` | same | Qt ChoiceDialog | swift:"O4PackOptimiseCopy.optimiseButton" qt:"OPTIMISE_BUTTON" |
| Alert | Patch drop: Install / Cancel | `PatchDropInstall.swift:104` | `O4_Qt_Patch_Drop.py:73` | same | | swift:"Button(O4PatchDropCopy.install)" qt:"box.addButton(INSTALL, QMessageBox.AcceptRole)" |
| Alert | Patch drop refusal (OK) | `PatchDropInstall.swift:113` | `O4_Qt_Patch_Drop.py:66` | same | | swift:"model.refusal ?? " qt:"QMessageBox.warning(window, TITLE, str(error))" |
| Alert | Patch drop: "Tile … is building" refusal | `PatchDrop.swift:40` (SceneryKit) | `O4_Qt_Patch_Drop.py:70` | same |  | swift:"is building; install the" qt:"is building; install the" |
| Alert | Settings ▸ Storage clear cache / make low-res | `StorageSettingsView.swift:248` | `O4_Qt_Settings_Storage.py:270` | same | Fixed in lane lqtn1 (Beta 12 Qt Phase 1): "Clear" or "Make low-res" / Cancel (Cancel the default). | swift:"O4OnDemandText.makeLowResTitle" qt:"ASK.confirm(self, title, message, action, destructive=True)" |
| Alert | Settings selection edit on disagreeing tiles | `SettingsView.swift:62` | `O4_Qt_Settings_Selection.py:71` | same | Fixed in lane lqtn1 (Beta 12 Qt Phase 1): the named button ("Apply to All") + Cancel as the default. | swift:"Button(pending.confirmButton)" qt:"SEL.CONFIRM_BUTTON" |
| Alert | "Update this tile's imagery?" | `TileImageryFreshnessRow.swift:35` | `O4_Qt_GUI.py:6395` | same | Fixed in lane lqtn1 (Beta 12 Qt Phase 1): "Update Imagery" / Cancel. | swift:"O4ImageryFreshnessText.confirmTitle" qt:"FRESH.UPDATE_CONFIRM_TITLE" |
| Alert | World tile remove | `TileWorldRow.swift:75` | `O4_Qt_Tile_World_Row.py:155` | same | | swift:"O4WorldStateText.removeConfirm" qt:"TEXT.REMOVE_CONFIRM" |
| Alert | Package message | `TilePackageSheets.swift:331` | `O4_Qt_Tile_Package.py:138` | different | Mac one title "Package"; Qt titled by action ("Install package?" / Export / Combine titles) | swift:"model.message ?? " qt:"QMessageBox.warning(window, INSTALL_TITLE, str(error))" |
| Alert | "Build in progress" on quit | — | `O4_Qt_GUI.py:6448` | missing-mac | Qt asks "A build is running. Stop it and quit?"; Mac quits (only unsaved patch edits ask) | qt:"A build is running. Stop it and quit?" absent:"Stop it and quit" |

## Method and limits

Four read-only scouts (one per section) read both sources at 34e776966 and
verified every Check marker with `grep -F` in its cited file and every
`absent:` label against all files of the other app; rows were merged and
de-duplicated here (run-issues and preset-card rows kept once). Not run:
nothing was built; behaviour is read from code. The Mac's system menu items
(New Window, Close, Quit, Undo / Redo) come from SwiftUI and have no source
line. Library and Patch library rows are parked in both apps. RULINGS
2026-12-08t was read from commit 57f1b4b94 (a branch; not yet on main).
