import SwiftUI
import SceneryKit
import SceneryMapKit

/// XPTerrainBuilder's layers on SceneryMapKit's world map (`MapHostLayers`):
/// the World states and built-tile squares, other installed ortho packs'
/// outlines, the custom-patch band, the selection, settings dots and run
/// badges under the graticule; the tile labels over it; the landmark
/// marks over the pins. Built by `MapCanvasView` each time it renders, from
/// the models it observes — the map library never sees them.
@MainActor
struct BuildMapLayers: MapHostLayers {
    let overlays: MapOverlays
    let buildModel: BuildModel
    let buildActivity: BuildActivityModel
    let mode: AppMode
    let filter: MapFilter
    let textScale: Double

    /// The hit id of a built tile's Favorite star (#2033).
    static let favoriteHit = "favorite"

    /// `filter` leaves this tile's World state, or built tile, on.
    func showsTile(_ coord: BuildModel.TileCoord) -> Bool {
        var state = buildModel.worldTiles[coord]?.state
        let info = buildModel.built[coord]
        if info != nil, state == .nothing { state = nil }
        return filter.showsTile(state: state, pinned: buildModel.isFavorite(coord))
    }

    // MARK: - MapHostLayers

    var pins: MapPins {
        var pins = overlays.pins
        // The Filter menu (#2097): a toggle re-plans the marks.
        pins.revision = filter.stored.hashValue
        return pins
    }

    func pinStyle(for pin: MapPin) -> MapPinStyle? {
        let custom = pin.state == MapOverlays.customPinState
        guard filter.showsAirport(icaoCoded: pin.icaoCoded, custom: custom) else { return nil }
        return custom ? .prominent : .background
    }

    func draw(_ layer: MapLayer, in context: GraphicsContext, camera: MapCamera, size: CGSize) {
        switch layer {
        case .underGrid:
            // No per-tile coverage tints: the map's whole vocabulary is
            // green = tiles we built, gray outlines = other installed ortho
            // packages.
            drawBuildOverlays(context: context, size: size, cam: camera)
            drawOtherPacks(context: context, size: size, cam: camera)
        case .overGrid:
            // Tile labels (#817): coordinate top-left on every tile,
            // installed imagery bottom-left, each on a pill.
            drawTileLabels(context: context, size: size, cam: camera,
                           built: buildModel.built.filter { showsTile($0.key) },
                           orthoTiles: filter.showsOtherOrtho ? overlays.orthoTileKeys : nil,
                           orthoImagery: overlays.orthoImagery)
        case .overPins:
            drawMarkers(context: context, size: size, cam: camera)
        }
    }

    /// A built tile's Favorite star in the Build view (#2033).
    func hitTest(_ point: CGPoint, camera: MapCamera, size: CGSize) -> MapHit? {
        let coord = camera.coordinate(of: point, in: size)
        let tile = BuildModel.TileCoord(lat: Int(floor(coord.lat)), lon: Int(floor(coord.lon)))
        guard mode == .build, showsTile(tile), buildModel.built[tile] != nil,
              !buildActivity.isBuilding(tile),
              FavoriteStar.hit(point, in: camera.tileRect(lat: tile.lat, lon: tile.lon, in: size))
        else { return nil }
        return .item(Self.favoriteHit)
    }

    var keyItems: [MapKeyItem] {
        MapKey.items(mode: mode, buildModel: buildModel, showBuildKinds: filter.showsAnyTile)
    }

    // MARK: - Layers

    /// Other installed ortho/mesh packages (SpainUHD, meshes, foreign
    /// zOrtho tiles): gray boundary outlines showing their coverage and
    /// overlap. Our own tiles are skipped — they are already the colored
    /// squares (`SceneryRegion.isThirdParty`: our packs by name, the
    /// engine scan's build dirs, links into the working dir).
    private func drawOtherPacks(context: GraphicsContext, size: CGSize, cam: MapCamera) {
        let (minLon, maxLon, minLat, maxLat) = cam.viewport(in: size).bounds
        if filter.showsOtherOrtho {
            let basePath = buildModel.tileBaseFolder?.path
            let builtDirs = Set(buildModel.built.values.map(\.buildDir))
            var regionPath = Path()
            for region in overlays.regions
            where region.isThirdParty(builtDirs: builtDirs, basePath: basePath) {
                for edge in region.edges {
                    guard max(edge.a.lon, edge.b.lon) > minLon,
                          min(edge.a.lon, edge.b.lon) < maxLon,
                          max(edge.a.lat, edge.b.lat) > minLat,
                          min(edge.a.lat, edge.b.lat) < maxLat else { continue }
                    regionPath.move(to: cam.point(lon: edge.a.lon, lat: edge.a.lat, in: size))
                    regionPath.addLine(to: cam.point(lon: edge.b.lon, lat: edge.b.lat, in: size))
                }
            }
            context.stroke(regionPath, with: .color(MapCanvasView.regionOutline), lineWidth: 1.5)
        }
    }

    /// Landmark pack marks: kind-colored diamonds at the pack's tile
    /// centroid (tile-resolution until DSF placements are parsed). Only
    /// once zoomed past world view — they'd be noise at 1:world.
    private func drawMarkers(context: GraphicsContext, size: CGSize, cam: MapCamera) {
        let (minLon, maxLon, minLat, maxLat) = cam.viewport(in: size).bounds
        let showLabels = cam.scale > 26
        if cam.scale > 8 {
            for marker in overlays.markers {
                guard marker.lon > minLon - 1, marker.lon < maxLon + 1,
                      marker.lat > minLat - 1, marker.lat < maxLat + 1 else { continue }
                let p = cam.point(lon: marker.lon, lat: marker.lat, in: size)
                let r: CGFloat = cam.scale > 26 ? 5 : 3.5
                var diamond = Path()
                diamond.move(to: CGPoint(x: p.x, y: p.y - r))
                diamond.addLine(to: CGPoint(x: p.x + r, y: p.y))
                diamond.addLine(to: CGPoint(x: p.x, y: p.y + r))
                diamond.addLine(to: CGPoint(x: p.x - r, y: p.y))
                diamond.closeSubpath()
                let color = MapCanvasView.tintLandmark.opacity(marker.status == .uninstalled ? 0.35 : 0.95)
                context.stroke(diamond, with: .color(color), lineWidth: max(1.4, r * 0.4))
                if showLabels {
                    context.draw(
                        Text(marker.packName.count > 22
                             ? marker.packName.prefix(21) + "…"
                             : marker.packName)
                            .font(.system(size: 9, design: .monospaced))
                            .foregroundStyle(color),
                        at: CGPoint(x: p.x, y: p.y - r - 8)
                    )
                }
            }
        }
    }

    private func drawBuildOverlays(context: GraphicsContext, size: CGSize, cam: MapCamera) {
        let viewport = cam.viewport(in: size)
        func visible(_ coord: BuildModel.TileCoord) -> Bool {
            viewport.contains(tileLat: coord.lat, lon: coord.lon)
        }
        func rect(_ coord: BuildModel.TileCoord) -> CGRect {
            cam.tileRect(lat: coord.lat, lon: coord.lon, in: size)
        }

        // What the World pack draws on each tile (#2024), under the
        // built-tile borders; a tile being built shows its progress only.
        // A stale built tile draws "Pack changed" in its place (#2031).
        MapWorldStates.draw(in: context, world: buildModel.worldTiles, visible: visible,
                            rect: rect, skip: { buildActivity.isBuilding($0)
                                || (buildModel.staleTiles[$0] != nil && buildModel.built[$0] != nil)
                                || !showsTile($0) })

        // Built tiles: drawn by their World state (no fill — it obscures
        // the imagery preview); installed adds the double (inset)
        // border. The imagery
        // label is drawn with the tile labels (MapCanvasLabels, #817).
        // A tile being built draws as building only (#1736): its progress
        // badge, never the border of the DSF an earlier build left.
        for (coord, info) in buildModel.built
        where visible(coord) && !buildActivity.isBuilding(coord) && showsTile(coord) {
            let r = rect(coord)
            // Its World band alone when the World pack lists it, else
            // "Full" (dotted when another tool built it); purple and dashed
            // when its airport pack changed since the build (#1958, #2031,
            // MapKey.builtLook). The Build History date filter dims built
            // tiles outside its period (#1226).
            let look = MapKey.builtLook(info, buildModel.worldTiles[coord],
                                        stale: buildModel.staleTiles[coord] != nil)
            let inWorld = look == nil
            let base = look.flatMap { MapKey.color($0.item) } ?? .clear
            let dim = buildModel.builtInHistoryRange(coord) ? 1.0 : 0.3
            // The shared fading band inside the edge (TileBand).
            if let look {
                TileBandDrawing.draw(in: context, rect: r, color: base, opacity: dim,
                                     dash: look.item == "stale" ? MapCanvasView.staleDash
                                         : look.dotted ? MapWorldStates.otherToolDash : [])
            }
            if buildModel.installed.contains(coord), !inWorld {
                let d = TileBand.innerInset(px: r.width)
                context.stroke(Path(r.insetBy(dx: d, dy: d)),
                               with: .color(base.opacity(0.9 * dim)), lineWidth: 1.5)
            }
            // Mixed imagery sources: warning triangle in the bottom-right
            // corner (the Favorite star holds the top-right, #2033) so
            // affected tiles stand out at a glance (details + cleanup in
            // the selection pane's Imagery row).
            if buildModel.conflictTiles.contains(coord), r.width > 14 {
                let s = min(max(r.width * 0.16, 11), 20)
                context.draw(
                    Text(Image(systemName: "exclamationmark.triangle.fill"))
                        .font(.system(size: s))
                        .foregroundStyle(.yellow),
                    at: CGPoint(x: r.maxX - s * 0.7, y: r.maxY - s * 0.7))
            }
            // The Favorite star, top-right (#2033; Qt:
            // O4_Qt_Map_Favorite.draw_star): filled on a favorite (isFavorite),
            // outlined on the others; a click flips it (tileSelect).
            if mode == .build {
                FavoriteStar.draw(in: context, rect: r, pinned: buildModel.isFavorite(coord))
            }
        }

        // Custom patch (#1229): a 4 pt orange band just inside the tile's
        // edge — the auto patch does not run for an airport of this tile
        // (Qt: O4_Qt_Map._draw_custom_patch_band).
        for coord in buildModel.customPatchTiles.keys where visible(coord) {
            let r = rect(coord)
            guard r.width > 8 else { continue }
            context.stroke(Path(r.insetBy(dx: 2, dy: 2)),
                           with: .color(MapCanvasView.customPatchBand.opacity(0.85)), lineWidth: 4)
        }

        // Selection: the shared focus ring (TileSelectionRing, #1537) —
        // solid with a glow on the active tile, dashed on the others.
        for coord in buildModel.selected where visible(coord) {
            TileSelectionRing.draw(in: context, rect: rect(coord),
                                   active: coord == buildModel.activeTile)
        }

        // Customized settings (#1350): a blue dot in the top-left corner
        // of a built or selected tile, sized in screen points (8-14) like
        // the warning triangle (Qt: O4_Qt_Map._draw_settings_badge).
        for coord in buildModel.customizedTiles
        where visible(coord) && (buildModel.built[coord] != nil || buildModel.selected.contains(coord)) {
            let r = rect(coord)
            guard r.width > 14 else { continue }
            let d = min(max(r.width * 0.11, 8), 14)
            let dot = Path(ellipseIn: CGRect(x: r.minX + d / 2, y: r.minY + d / 2,
                                             width: d, height: d))
            context.fill(dot, with: .color(MapCanvasView.settingsBadge))
            context.stroke(dot, with: .color(.white), lineWidth: 1.5)
        }

        // Progress badges: rings at tile centers during a run.
        for (coord, progress) in buildActivity.badges where visible(coord) {
            drawBadge(context: context, rect: rect(coord), progress: progress)
        }

        // A built tile the World pack refused (#2226): the orange "!", over
        // the done badge or alone after the run (Qt:
        // O4_Qt_Map._draw_not_installed_badge).
        for failure in buildModel.worldTilesWaiting?.failed ?? [] {
            let coord = BuildModel.TileCoord(lat: Int(failure.tile.prefix(3)) ?? 0,
                                             lon: Int(failure.tile.dropFirst(3)) ?? 0)
            guard visible(coord), buildModel.built[coord] != nil, showsTile(coord) else { continue }
            let r = rect(coord)
            let state = buildActivity.badges[coord]?.state
            guard r.width > 14, state == nil || state == .done else { continue }
            let radius = min(max(min(r.width, r.height) * 0.18, 9), 22)
            context.fill(Path(ellipseIn: CGRect(x: r.midX - radius, y: r.midY - radius,
                                                width: radius * 2, height: radius * 2)),
                         with: .color(MapCanvasView.badgeStopped))
            context.draw(Text("!").font(.system(size: radius, weight: .bold))
                            .foregroundStyle(.white), at: CGPoint(x: r.midX, y: r.midY))
        }
    }

    private func drawBadge(context: GraphicsContext, rect: CGRect, progress: TileProgress) {
        let radius = min(max(min(rect.width, rect.height) * 0.18, 9), 22)
        let center = CGPoint(x: rect.midX, y: rect.midY)
        func circle(_ r: CGFloat) -> Path {
            Path(ellipseIn: CGRect(x: center.x - r, y: center.y - r, width: r * 2, height: r * 2))
        }
        switch progress.state {
        case .queued:
            context.stroke(circle(radius),
                           with: .color(.white.opacity(0.9)),
                           style: StrokeStyle(lineWidth: 2, dash: [3, 3]))
        case .active, .indeterminate:
            context.stroke(circle(radius), with: .color(.white.opacity(0.25)), lineWidth: 3)
            var arc = Path()
            let sweep = progress.state == .indeterminate ? 0.25 : max(progress.percent / 100, 0.02)
            arc.addArc(center: center, radius: radius,
                       startAngle: .degrees(-90), endAngle: .degrees(-90 + 360 * sweep),
                       clockwise: false)
            context.stroke(arc, with: .color(MapCanvasView.buildSelection), lineWidth: 3)
            if progress.state == .active {
                context.draw(
                    Text("\(Int(progress.percent))")
                        .font(.system(size: 9, weight: .semibold, design: .monospaced))
                        .foregroundStyle(.white),
                    at: center)
            }
        case .done:
            context.fill(circle(radius), with: .color(MapCanvasView.badgeDone))
            context.draw(Text("✓").font(.system(size: radius, weight: .bold))
                            .foregroundStyle(.white), at: center)
        case .error:
            context.fill(circle(radius), with: .color(MapCanvasView.badgeError))
            context.draw(Text("!").font(.system(size: radius, weight: .bold))
                            .foregroundStyle(.white), at: center)
        case .stopped:
            context.fill(circle(radius), with: .color(MapCanvasView.badgeStopped))
            context.draw(Text("■").font(.system(size: radius, weight: .bold))
                            .foregroundStyle(.white), at: center)
        }
        if rect.width > 90, !progress.label.isEmpty, progress.state != .done {
            let label = progress.state == .active
                ? "\(progress.label) · \(Int(progress.percent))%" : progress.label
            context.draw(
                Text(label)
                    .font(.system(size: 9, design: .monospaced))
                    .foregroundStyle(.white.opacity(0.85)),
                at: CGPoint(x: center.x, y: center.y + radius + 10))
        }
    }
}

extension MapViewport {
    var bounds: (Double, Double, Double, Double) { (minLon, maxLon, minLat, maxLat) }
}
