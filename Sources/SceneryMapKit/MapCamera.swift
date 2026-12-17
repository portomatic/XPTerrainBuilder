import Foundation
import CoreGraphics
import SceneryKit

/// Equirectangular camera: world position of the view center plus zoom.
/// Web-Mercator camera. Conformal: shapes keep their true local
/// proportions everywhere — a 1°×1° scenery tile is square at the equator
/// and progressively TALLER than wide toward the poles (~2.4:1 at 65°N),
/// matching reality and the mercator imagery sources (whose tiles project
/// to exact screen rects, no warping).
public struct MapCamera: Equatable, Sendable {
    public var centerLon: Double = -40
    public var centerLat: Double = 30
    /// Pixels per degree of LONGITUDE. Mercator Y is measured in the same
    /// unit (degrees at the equator), so zoom thresholds keep their
    /// meaning and the world spans 360 × 2·yLimit "degrees".
    public var scale: Double = 3.4

    public init(centerLon: Double = -40, centerLat: Double = 30, scale: Double = 3.4) {
        self.centerLon = centerLon
        self.centerLat = centerLat
        self.scale = scale
    }

    /// Mercator Y in equator-degree units.
    public static func mercatorY(lat: Double) -> Double {
        let phi = min(max(lat, -latLimit), latLimit) * .pi / 180
        return log(tan(.pi / 4 + phi / 2)) * 180 / .pi
    }

    public static func latitude(mercatorY y: Double) -> Double {
        (2 * atan(exp(y * .pi / 180)) - .pi / 2) * 180 / .pi
    }

    public func point(lon: Double, lat: Double, in size: CGSize) -> CGPoint {
        CGPoint(x: size.width / 2 + (lon - centerLon) * scale,
                y: size.height / 2
                    - (Self.mercatorY(lat: lat) - Self.mercatorY(lat: centerLat)) * scale)
    }

    public func coordinate(of point: CGPoint, in size: CGSize) -> (lon: Double, lat: Double) {
        (centerLon + (Double(point.x) - Double(size.width) / 2) / scale,
         Self.latitude(mercatorY: Self.mercatorY(lat: centerLat)
                       - (Double(point.y) - Double(size.height) / 2) / scale))
    }

    /// The map's latitude reach matches web-mercator imagery coverage, so
    /// tiles always fill the viewport — no imagery-less polar bands.
    public static let latLimit = 85.05
    /// ±latLimit in mercator-Y units (the web-mercator square: ≈ ±180).
    public static let yLimit = MapCamera.mercatorY(lat: latLimit)

    /// Keep the viewport inside the (mercator-bounded) world: minimum zoom
    /// is "the map fills the window", and the center can't pan past edges.
    public mutating func clamp(in size: CGSize) {
        if size.width > 0, size.height > 0 {
            let minScale = max(Double(size.width) / 360,
                               Double(size.height) / (2 * Self.yLimit))
            scale = max(scale, minScale)
        }
        // Deep-inspection zoom, independent of the imagery source (#1315):
        // past its ceiling the map overzooms its finest tiles, so nodes can
        // be edited at fine scale.
        scale = min(scale, MapOverzoom.scale(forZL: MapOverzoom.maxViewZL))
        if size.width > 0 {
            let halfW = Double(size.width) / 2 / scale
            centerLon = min(max(centerLon, -180 + halfW), 180 - halfW)
        }
        if size.height > 0 {
            let halfH = Double(size.height) / 2 / scale
            let y = min(max(Self.mercatorY(lat: centerLat), -Self.yLimit + halfH),
                        Self.yLimit - halfH)
            centerLat = Self.latitude(mercatorY: y)
        }
    }

    /// World-filling fit for a fresh window.
    public static func fitted(to size: CGSize) -> MapCamera {
        var cam = MapCamera(centerLon: -40, centerLat: 30,
                            scale: max(Double(size.width) / 360,
                                       Double(size.height) / (2 * yLimit)))
        cam.clamp(in: size)
        return cam
    }

    /// The visible lon/lat box for a canvas of `size`.
    public func viewport(in size: CGSize) -> MapViewport {
        let halfW = Double(size.width) / 2 / scale
        let halfH = Double(size.height) / 2 / scale
        let yCenter = Self.mercatorY(lat: centerLat)
        return MapViewport(minLon: centerLon - halfW, maxLon: centerLon + halfW,
                           minLat: Self.latitude(mercatorY: yCenter - halfH),
                           maxLat: Self.latitude(mercatorY: yCenter + halfH))
    }

    /// The screen rect of the 1° tile whose south-west corner is (lat, lon).
    public func tileRect(lat: Int, lon: Int, in size: CGSize) -> CGRect {
        let topLeft = point(lon: Double(lon), lat: Double(lat + 1), in: size)
        let bottomRight = point(lon: Double(lon + 1), lat: Double(lat), in: size)
        return CGRect(x: topLeft.x, y: topLeft.y,
                      width: bottomRight.x - topLeft.x, height: bottomRight.y - topLeft.y)
    }

    /// Zoom by `factor` keeping the geographic point under `anchor` fixed
    /// on screen (scroll and pinch).
    public mutating func zoom(by factor: Double, anchoredAt anchor: CGPoint, in size: CGSize) {
        let coord = coordinate(of: anchor, in: size)
        scale *= factor
        clamp(in: size)
        centerLon = coord.lon - (Double(anchor.x) - Double(size.width) / 2) / scale
        centerLat = Self.latitude(
            mercatorY: Self.mercatorY(lat: coord.lat)
                + (Double(anchor.y) - Double(size.height) / 2) / scale)
        clamp(in: size)
    }

    /// Zoom by `factor` about the view centre (the − / + buttons).
    public mutating func zoom(by factor: Double, in size: CGSize) {
        scale *= factor
        clamp(in: size)
    }
}

/// A lon/lat box: the part of the world a canvas shows.
public struct MapViewport: Equatable, Sendable {
    public var minLon: Double, maxLon: Double, minLat: Double, maxLat: Double

    public init(minLon: Double, maxLon: Double, minLat: Double, maxLat: Double) {
        self.minLon = minLon
        self.maxLon = maxLon
        self.minLat = minLat
        self.maxLat = maxLat
    }

    /// Whether the 1° tile at (lat, lon) shows at all.
    public func contains(tileLat lat: Int, lon: Int) -> Bool {
        Double(lon + 1) > minLon && Double(lon) < maxLon
            && Double(lat + 1) > minLat && Double(lat) < maxLat
    }
}
