import SwiftUI
import SceneryKit

/// The map's live imagery layer (the selected provider's web-mercator
/// tiles, `ImageryModel`), over the vector land.
@MainActor
enum MapImageryLayer {
    /// Web-mercator provider tiles on the (also web-mercator) canvas:
    /// every 256px tile projects to exactly one screen rect.
    static func draw(_ imagery: ImageryModel, context: GraphicsContext, size: CGSize, cam: MapCamera,
                     minLon: Double, maxLon: Double,
                     minLat: Double, maxLat: Double) {
        guard imagery.hasActiveSource else { return }

        // Tile zoom so one 256px tile is roughly screen resolution
        // (256·2^z/360 px per degree against the camera's scale).
        let idealZ = Int(ceil(log2(cam.scale * 360 / 256)))
        // One zoom below the source's floor the tiles come from the floor
        // (#2017, MapOverzoom.fetchZoom): never its off-season capture.
        let z = MapOverzoom.fetchZoom(viewZ: max(idealZ, 2),
                                      maxZ: min(imagery.activeMaxZL, 21),
                                      minZ: imagery.activeMinZL)
        let n = 1 << z

        let xMin = Int(floor(WebMercator.tileX(lon: minLon, z: z)))
        let xMax = Int(floor(WebMercator.tileX(lon: maxLon, z: z)))
        let yMin = max(Int(floor(WebMercator.tileY(lat: maxLat, z: z))), 0)
        let yMax = min(Int(floor(WebMercator.tileY(lat: minLat, z: z))), n - 1)
        guard xMax >= xMin, yMax >= yMin,
              (xMax - xMin + 1) * (yMax - yMin + 1) <= 400 else { return }

        /// Screen rect of a mercator tile (single rect, no warp) — used for
        /// low-res stand-ins.
        func tileRect(_ tz: Int, _ tx: Int, _ ty: Int) -> CGRect {
            let left = cam.point(lon: WebMercator.lon(tileX: Double(tx), z: tz),
                                 lat: 0, in: size).x
            let right = cam.point(lon: WebMercator.lon(tileX: Double(tx + 1), z: tz),
                                  lat: 0, in: size).x
            let top = cam.point(lon: 0, lat: WebMercator.lat(tileY: Double(ty), z: tz),
                                in: size).y
            let bottom = cam.point(lon: 0, lat: WebMercator.lat(tileY: Double(ty + 1), z: tz),
                                   in: size).y
            return CGRect(x: left, y: top, width: right - left, height: bottom - top)
        }

        /// One tile. The canvas is mercator like the imagery, so a tile
        /// maps to exactly one screen rect — no strip warping. Past the
        /// source's ceiling `cg` is the tile's ancestor (#1315): drawn over
        /// its own rect and clipped to the tile, which shows exactly the
        /// ancestor's sub-square, scaled up.
        func drawTile(_ cg: CGImage, x: Int, wrapped: Int, y: Int, alpha: CGFloat,
                      ancestor anc: MapOverzoom.Ancestor) {
            let dest = tileRect(z, x, y)
            guard dest.width > 0.1, dest.height > 0.1 else { return }
            var layer = context
            layer.opacity = alpha
            guard anc.z < z else {
                layer.draw(Image(decorative: cg, scale: 1), in: dest)
                return
            }
            let shift = (x - wrapped) / (1 << (z - anc.z))
            layer.clip(to: Path(dest))
            layer.draw(Image(decorative: cg, scale: 1), in: tileRect(anc.z, anc.x + shift, anc.y))
        }

        // Outgoing source, drawn from cache beneath the incoming one while
        // a switch cross-fades (no fetches for the old source).
        if imagery.crossfading {
            for y in yMin...yMax {
                for x in xMin...xMax {
                    let wrapped = ((x % n) + n) % n
                    if let hit = imagery.cachedDisplayImage(previous: true, z: z,
                                                            x: wrapped, y: y) {
                        drawTile(hit.image, x: x, wrapped: wrapped, y: y, alpha: 1,
                                 ancestor: hit.ancestor)
                    }
                }
            }
        }

        for y in yMin...yMax {
            for x in xMin...xMax {
                let wrapped = ((x % n) + n) % n
                if let (cg, alpha, anc) = imagery.displayImage(z: z, x: wrapped, y: y) {
                    // Blur-up stand-in beneath a tile still fading in.
                    if alpha < 1 {
                        drawAncestor(x: x, wrapped: wrapped, y: y, z: z,
                                     n: n, tileRect: tileRect)
                    }
                    drawTile(cg, x: x, wrapped: wrapped, y: y, alpha: alpha, ancestor: anc)
                } else {
                    // Not loaded yet: show the nearest cached lower zoom,
                    // upscaled — soft blur instead of a hard empty square.
                    drawAncestor(x: x, wrapped: wrapped, y: y, z: z,
                                 n: n, tileRect: tileRect)
                }
            }
        }

        func drawAncestor(x: Int, wrapped: Int, y: Int, z: Int, n: Int,
                          tileRect: (Int, Int, Int) -> CGRect) {
            var az = z, ax = wrapped, ay = y
            for _ in 0..<5 {
                guard az > 2 else { return }
                az -= 1; ax /= 2; ay /= 2
                if let cg = imagery.cachedImage(previous: false, z: az, x: ax, y: ay) {
                    let shift = (x - wrapped) / max(1 << (z - az), 1)
                    let parentRect = tileRect(az, ax + shift, ay)
                    let childRect = tileRect(z, x, y)
                    var layer = context
                    layer.clip(to: Path(childRect))
                    layer.draw(Image(decorative: cg, scale: 1), in: parentRect)
                    return
                }
            }
        }
    }
}
