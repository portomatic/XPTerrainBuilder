import SwiftUI
import SceneryKit
import SceneryMapKit

/// The map's tile labels (issue #817): tile coordinate top-left and
/// installed imagery bottom-left on every tile big enough to carry them,
/// each on a SceneryMapKit `MapPill`. The airport marks and labels are the
/// map library's (`MapAirportPlan`, the rule the Qt map shares).
extension BuildMapLayers {
    /// Tile coordinate (top-left) on every visible tile, installed imagery
    /// (bottom-left) on built tiles and on tiles another installed ortho
    /// pack covers (read from that pack's file names, #1227; `imagery ?`
    /// when they name no source).
    func drawTileLabels(context: GraphicsContext, size: CGSize, cam: MapCamera,
                        built: [BuildModel.TileCoord: O4TileInfo]?, orthoTiles: Set<Int32>?,
                        orthoImagery: [Int32: PackImagery]) {
        guard cam.scale >= MapLabelLayout.tileLabelMinScale else { return }
        let bounds = cam.viewport(in: size)
        let latLo = max(Int(floor(bounds.minLat)), -90), latHi = min(Int(floor(bounds.maxLat)), 89)
        let lonLo = max(Int(floor(bounds.minLon)), -180), lonHi = min(Int(floor(bounds.maxLon)), 179)
        guard latLo <= latHi, lonLo <= lonHi else { return }
        for lat in latLo...latHi {
            for lon in lonLo...lonHi {
                let rect = cam.tileRect(lat: lat, lon: lon, in: size)
                pill(TileMath.key(lat: lat, lon: lon), context: context,
                     at: CGPoint(x: rect.minX + 4, y: rect.minY + 4), anchorTop: true)
                let coord = BuildModel.TileCoord(lat: lat, lon: lon)
                // On another drive (#1987): "Requires <drive>" top-right,
                // below the mixed-imagery badge when that holds the corner.
                // Its airport pack changed (#1958): "Stale: ICAO" bottom-right.
                if built?[coord] != nil, let stale = buildModel.staleTiles[coord] {
                    pill(stale.label, context: context,
                         at: CGPoint(x: rect.maxX - 4, y: rect.maxY - 4),
                         anchorTop: false, anchorRight: true)
                }
                if let volume = built?[coord]?.volume {
                    let drop: CGFloat = buildModel.conflictTiles.contains(coord)
                        ? MapCanvasView.conflictBadgeClearance : 0
                    pill(O4TileVolumeText.requiresLabel(volume), context: context,
                         at: CGPoint(x: rect.maxX - 4, y: rect.minY + 4 + drop),
                         anchorTop: true, anchorRight: true)
                }
                let key = Int32((lat + 90) * 360 + lon + 180)
                let imagery: String?
                if let info = built?[coord] {
                    // A tile built in the working dir whose cfg names no
                    // provider (an Ortho4XP-built tile, whose config is ignored, or none written) falls
                    // back to the installed pack's own file names (#1227).
                    let known = !info.provider.trimmingCharacters(in: .whitespaces).isEmpty
                    let pack = known ? nil : orthoImagery[key]
                    imagery = MapLabelLayout.imageryLabel(provider: known ? info.provider : pack?.provider,
                                                          zl: known ? info.zl : (pack?.zl ?? info.zl),
                                                          hasZones: info.hasZones)
                } else if orthoTiles?.contains(key) == true {
                    let pack = orthoImagery[key]
                    imagery = MapLabelLayout.imageryLabel(provider: pack?.provider, zl: pack?.zl,
                                                          hasZones: false)
                } else {
                    imagery = nil
                }
                if let imagery {
                    pill(imagery, context: context,
                         at: CGPoint(x: rect.minX + 4, y: rect.maxY - 4), anchorTop: false)
                }
            }
        }
    }

    private func pill(_ text: String, context: GraphicsContext, at point: CGPoint,
                      anchorTop: Bool, anchorRight: Bool = false) {
        MapPill.draw(text, in: context, at: point, anchorTop: anchorTop,
                     anchorRight: anchorRight, textScale: textScale)
    }
}
