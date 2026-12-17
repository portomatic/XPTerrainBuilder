import SwiftUI
import SceneryKit
import SceneryMapKit

/// The Build and Fly views' world map: SceneryMapKit's `MapCanvas` (night
/// chart, live imagery, graticule, airport pins) with this app's layers
/// (`BuildMapLayers`: X-Plane's 1° tiles, built-tile squares, other
/// installed ortho packages, selection, run badges), the patch editor,
/// flight and Fly overlays over it, and its chrome (zoom controls, ZL
/// badge, cursor readout, key).
struct MapCanvasView: View {
    @EnvironmentObject var controller: AnalysisController
    @EnvironmentObject var buildModel: BuildModel
    @EnvironmentObject var buildActivity: BuildActivityModel
    /// Live provider imagery — observed so newly fetched tiles redraw the map.
    @EnvironmentObject var imagery: ImageryModel
    @ObservedObject var camera: ViewState<MapCamera>
    @ObservedObject var canvasSize: ViewState<CGSize>
    /// Build or Fly (observed: the Favorite stars are the Build map's, #2033).
    @ObservedObject var modes: AppModeModel

    private var overlays: MapOverlays { controller.mapOverlays }
    @AppStorage(MapFilter.storageKey) private var mapFilterStored = ""
    /// The Filter menu's items turned off (#2097).
    var mapFilter: MapFilter { MapFilter(stored: mapFilterStored) }

    @State private var cursorText: String?
    @State private var cursorElevation: String?
    /// The pack outline under the cursor (#1316).
    @State private var cursorPack: String?
    /// #2226: the hover text over a tile the World pack refused.
    @State private var cursorRefused = ""
    /// The photo provider of the World tile under the cursor (#2018).
    @State private var cursorPhoto: String?
    @State private var elevationQuery: Task<Void, Never>?
    /// View ▸ text size (#827): the map's tile and airport labels follow it.
    @Environment(\.textScale) var textScale

    // Night-chart palette (the icon's world).
    // The base map's and the airports' are SceneryMapKit's (`MapPalette`).
    static let magenta = MapPalette.magenta
    static let regionOutline = Color(white: 0.62).opacity(0.85)
    static let tintLandmark = Color(red: 0.30, green: 0.55, blue: 0.90) // landmark diamonds
    static let selection = Color.white

    // Build mode: our built tiles are green (their imagery shows in the
    // bottom-left tile label); the selection ring is the system accent
    // colour (TileSelectionRing); done/error/stopped badges are
    // green/red/orange; other installed ortho packages keep their gray
    // outline.
    static let buildSelection = Color(red: 1.0, green: 0.84, blue: 0.04) // #FFD60A
    /// A built tile is drawn by its World state (#2031, `MapKey.builtLook`):
    /// where it lives ("Requires <drive>", #1987) is a label, not a colour.
    /// A tile whose airport pack changed since the build (#1958): purple,
    /// dashed, with "Stale: ICAO" bottom-right (Qt: STALE_COLOR).
    static let staleTile = Color(red: 0.75, green: 0.35, blue: 0.95) // #BF5AF2
    /// The stale tile's dash, in points (Qt: O4_Qt_Map.STALE_DASH).
    static let staleDash: [CGFloat] = [6, 4]
    static let badgeDone = Color(red: 0.18, green: 0.62, blue: 0.36)     // #2E9E5B
    static let badgeError = Color(red: 0.90, green: 0.22, blue: 0.17)    // #E5372B
    static let badgeStopped = Color(red: 0.95, green: 0.58, blue: 0.10)  // #F29419
    /// The customized-settings dot (#1350); Qt SETTINGS_BADGE_COLOR.
    static let settingsBadge = Color(red: 0.04, green: 0.52, blue: 1.0)  // #0A84FF
    /// The custom-patch band (#1229); Qt CUSTOM_PATCH_COLOR.
    static let customPatchBand = Color(red: 1.0, green: 0.62, blue: 0.04)  // #FF9F0A

    /// How far the "Requires <drive>" pill drops below the tile's top
    /// edge when the mixed-imagery badge (at most 20 pt) holds that corner.
    static let conflictBadgeClearance: CGFloat = 24

    /// This app's layers for the map, from the models observed now.
    private var layers: BuildMapLayers {
        BuildMapLayers(overlays: overlays, buildModel: buildModel, buildActivity: buildActivity,
                       mode: modes.mode, filter: mapFilter, textScale: textScale)
    }

    var body: some View {
        MapCanvas(host: layers, camera: camera, canvasSize: canvasSize,
                  onTap: tileSelect, onRightClick: tileMenu, onViewport: viewportChanged) {
            PatchOverlay(model: buildModel.patchEdit, camera: camera)
            FlightRouteOverlay(model: buildModel.flightPlan, camera: camera)
            FlyMapOverlay(model: buildModel.fly, modes: buildModel.appMode, camera: camera)
        } accessory: {
            ScanProgressChip()
            zoomChip
        }
        .overlay(alignment: .topTrailing) { zoomControls }
        .overlay(alignment: .topLeading) {
            HStack(spacing: 0) {
                TerrainPreviewButton(model: buildModel.patchEdit)
                PatchModeToolbar(model: buildModel.patchEdit)
            }
        }
        .onContinuousHover { phase in
            switch phase {
            case .active(let location):
                // The hand over open map (#1325); in Edit mode the patch
                // layer sets it (a pointer over nodes and lines).
                if !editLayerOwnsCursor { PatchShapePick.pointer(over: nil).cursor.set() }
                let point = camera.value.coordinate(of: location, in: canvasSize.value)
                cursorText = PatchNodeInspector.latLon(lat: point.lat, lon: point.lon)
                cursorPack = buildModel.patchEdit.isShowing
                    ? buildModel.packOutlines.label(atLat: point.lat, lon: point.lon) : nil
                let photo = O4WorldStateText.photoText(buildModel.worldTiles[
                    BuildModel.TileCoord(lat: Int(floor(point.lat)), lon: Int(floor(point.lon)))])
                cursorPhoto = photo.isEmpty ? nil : photo
                let refused = buildModel.notInstalled(
                    BuildModel.TileCoord(lat: Int(floor(point.lat)), lon: Int(floor(point.lon))))
                cursorRefused = refused.map { $0.badge + "\n" + $0.why } ?? ""
                queryElevation(lat: point.lat, lon: point.lon)
            case .ended:
                NSCursor.arrow.set()
                cursorText = nil
                cursorPack = nil
                cursorPhoto = nil
                cursorRefused = ""
                elevationQuery?.cancel()
            }
        }
        .help(cursorRefused)
        .overlay(alignment: .bottomLeading) { cursorReadout }
        .onChange(of: mapFilterStored) {
            buildModel.patchEdit.layerHidden = !mapFilter.showsPatch // #2214
        }
    }

    /// The map's camera and size events: the controller's debounced
    /// viewport recompute fans out to the inspector and results, and the
    /// patch layer follows the camera.
    private func viewportChanged(_ event: MapViewportEvent, size: CGSize) {
        switch event {
        case .appeared:
            buildModel.patchEdit.layerHidden = !mapFilter.showsPatch
            controller.scheduleViewportUpdate()
            buildModel.patchEdit.viewportChanged(camera: camera.value, size: size,
                                                 overlays: overlays)
        case .resized:
            controller.scheduleViewportUpdate()
        case .moved:
            controller.scheduleViewportUpdate()
            buildModel.patchEdit.viewportChanged(camera: camera.value, size: size,
                                                 overlays: overlays)
        }
    }

    /// The right-click tile menu (#938).
    private func tileMenu(at location: CGPoint, size: CGSize) -> MapContextMenu? {
        let point = camera.value.coordinate(of: location, in: size)
        let coord = BuildModel.TileCoord(lat: Int(floor(point.lat)),
                                         lon: Int(floor(point.lon)))
        return TileContextMenu(coord: coord, folder: buildModel.tileRevealURL(coord),
                               copies: buildModel.patchEdit.copyItems(at: location, camera: camera.value,
                                                                      size: size),
                               patch: buildModel.patchEdit,
                               extra: buildModel.patchEdit.contextActions(lat: point.lat,
                                                                          lon: point.lon),
                               exportPackage: {
                                   let tiles = buildModel.selected.contains(coord)
                                       ? Array(buildModel.selected) : [coord]
                                   TilePackageModel.shared.startExport(tiles, build: buildModel)
                               },
                               useHere: buildModel.useHereItem(coord))
    }

    // MARK: - Gestures

    /// The patch editor's Edit layer is over the map and sets the cursor.
    private var editLayerOwnsCursor: Bool {
        let patch = buildModel.patchEdit
        return patch.mode == .edit && patch.isShowing && patch.geometry != nil && patch.document != nil
    }

    /// Build mode, Qt semantics: click = select that tile (and make it
    /// active), ⌘-click = toggle in a multi-selection, ⇧-click = contiguous
    /// rectangle from the active tile. In the Fly view a click may fill
    /// From / To instead (`FlyModel.mapClick`, #2026); a click on a built
    /// tile's Favorite star flips it (#2033, `BuildMapLayers.hitTest`).
    private func tileSelect(_ tap: MapTap) {
        let flags = tap.modifiers
        // The Fly view: a click fills From / To (#2026).
        if buildModel.appMode.mode == .fly,
           buildModel.fly.mapClick(lat: Int(floor(tap.latitude)), lon: Int(floor(tap.longitude)),
                                   command: flags.contains(.command),
                                   custom: overlays.airports.map {
                                       ($0.icao, $0.info.latitude, $0.info.longitude)
                                   }) {
            return
        }
        let tile = BuildModel.TileCoord(lat: Int(floor(tap.latitude)), lon: Int(floor(tap.longitude)))
        if tap.hit == .item(BuildMapLayers.favoriteHit) {
            Task { _ = await buildModel.setImageryPinned(tile, !buildModel.isFavorite(tile)) }
            return
        }
        buildModel.click(lat: tile.lat, lon: tile.lon,
                         command: flags.contains(.command),
                         shift: flags.contains(.shift))
    }

    // MARK: - Chrome

    /// Unobtrusive scan progress while the map populates live. Leaf view
    /// observing ProgressModel so its ticks never redraw the canvas.
    struct ScanProgressChip: View {
        @EnvironmentObject var progress: ProgressModel

        var body: some View {
            if let p = progress.scanProgress {
                HStack(spacing: 6) {
                    ProgressView(value: Double(p.done), total: Double(max(p.total, 1)))
                        .frame(width: 90)
                        .controlSize(.mini)
                    Text("\(p.done.formatted())/\(p.total.formatted())")
                        .font(.caption2.monospacedDigit())
                        .foregroundStyle(.white.opacity(0.8))
                }
                .padding(6)
                .background(.black.opacity(0.45), in: RoundedRectangle(cornerRadius: 6))
                .help("Scanning Custom Scenery — the map fills in as packages are found")
            }
        }
    }

    /// Bottom-left readout: the cursor position in the node format (#1308),
    /// the elevation, the photo provider of the World tile under it
    /// (#2018) and the pack outline under it (#1316; Qt's
    /// `O4_Qt_Cursor_Readout.readout_text`).
    @ViewBuilder
    private var cursorReadout: some View {
        if let cursorText {
            Text(([cursorText] + [cursorElevation, cursorPhoto,
                                  cursorPack.map { "pack: \($0)" }].compactMap { $0 })
                .joined(separator: " · "))
                .font(.caption.monospacedDigit())
                .foregroundStyle(.secondary)
                .textSelection(.enabled)
                .padding(.horizontal, 9)
                .padding(.vertical, 4)
                .background(.ultraThinMaterial, in: Capsule())
                .padding(8)
        }
    }

    /// Asks the engine once the cursor rests (150 ms), again while it
    /// reports a source still loading; never on every move.
    private func queryElevation(lat: Double, lon: Double) {
        elevationQuery?.cancel()
        cursorElevation = nil
        guard let client = buildModel.patchEditorClient() else { return }
        let coord = BuildModel.TileCoord(lat: Int(floor(lat)), lon: Int(floor(lon)))
        let buildDir = buildModel.tileFolder(coord)?.path
        elevationQuery = Task { @MainActor in
            var delay: UInt64 = 150_000_000
            for _ in 0..<20 {
                try? await Task.sleep(nanoseconds: delay)
                if Task.isCancelled { return }
                guard let reply = try? await client.cursorElevation(lat: lat, lon: lon, buildDir: buildDir),
                      !Task.isCancelled else { return }
                cursorElevation = reply.readout
                if !reply.isPending { return }
                delay = 400_000_000
            }
        }
    }

    /// Bottom-right badge: the tile zoom level the current view equates to,
    /// so what's on screen correlates with the Build ZL setting. Flags when
    /// the view has out-zoomed the imagery source's ceiling, with the
    /// overzoom factor (#1315; `MapOverzoom.badgeText`, the Qt badge's text).
    private var zoomChip: some View {
        let viewZL = max(2, Int(ceil(log2(camera.value.scale * 360 / 256) - 1e-6)))
        // The ceiling actually drawn at the view centre: past tiles the
        // server answered "no imagery here" it is lower than declared (#1540).
        let cam = camera.value
        let sourceMax = imagery.hasActiveSource
            ? imagery.drawnMaxZL(lat: cam.centerLat, lon: cam.centerLon) ?? imagery.activeMaxZL
            : nil
        let atLimit = sourceMax.map { viewZL > $0 } ?? false
        return HStack(spacing: 5) {
            if atLimit {
                Image(systemName: "eye.trianglebadge.exclamationmark")
            }
            Text(MapOverzoom.badgeText(viewZL: viewZL, source: imagery.activeLabel,
                                       maxZL: sourceMax))
                .fontWeight(.semibold)
        }
        .font(.caption.monospacedDigit())
        .foregroundStyle(atLimit ? Color.orange : Color.secondary)
        .padding(.horizontal, 9)
        .padding(.vertical, 4)
        .background(.ultraThinMaterial, in: Capsule())
        .help(atLimit
              ? "The view is zoomed past the imagery source's finest zoom level — its finest tiles are scaled up (overzoom), so they look soft. Builds at higher ZLs would upscale the same data."
              : "The imagery zoom level matching the current view — compare with the Detail setting (ZL) in the Build pane.")
    }

    /// Horizontal segmented-style zoom control: − and + in separate
    /// sections (Photos/Preview convention: minus left, plus right), each
    /// with a full-size HIG hit target instead of a bare glyph, then
    /// "Center on aircraft" (#2016).
    private var zoomControls: some View {
        HStack(spacing: 0) {
            Button { camera.value.zoom(by: 1 / 1.5, in: canvasSize.value) } label: {
                Image(systemName: "minus")
                    .frame(width: 30, height: 24)
                    .contentShape(Rectangle())
            }
            .help("Zoom out")
            Divider()
                .frame(height: 16)
            Button { camera.value.zoom(by: 1.5, in: canvasSize.value) } label: {
                Image(systemName: "plus")
                    .frame(width: 30, height: 24)
                    .contentShape(Rectangle())
            }
            .help("Zoom in (drag the map to pan)")
            Divider()
                .frame(height: 16)
            CenterOnAircraftButton(model: buildModel.fly, camera: camera, canvasSize: canvasSize)
        }
        .buttonStyle(.borderless)
        .background(.black.opacity(0.45), in: RoundedRectangle(cornerRadius: 6))
        .padding(8)
    }
}

// The menu is built and shown on the main thread (the map's right-click).
extension TileContextMenu: @preconcurrency MapContextMenu {}
