import Foundation
import SwiftUI
import SceneryKit
import SceneryMapKit

/// Everything the map needs, precomputed ONCE per installation scan.
/// Rebuilding this per frame (or string-parsing tile keys in the draw loop)
/// is what makes dragging jerky — the draw path only does numeric compares.
struct MapOverlays: Sendable {
    struct Airport: Identifiable, Sendable {
        var id: String { icao + packName }
        let icao: String
        let info: AirportInfo
        let packName: String
        let status: PackStatus
        /// The engine index's size class (0 = largest) and longest runway
        /// — the map's label rank (#817). A custom airport reads them from
        /// the index by code; one the index lacks stays "small".
        var sizeClass: Int = AirportRank.unknownSizeClass
        var runwayMeters: Int = 0
        /// The index files it as an ICAO airport (the Filter menu's kind,
        /// #2097); one the index lacks is Small.
        var icaoCoded = false

        /// Its SceneryMapKit pin: a pack's airport is "custom" (magenta,
        /// prominent), X-Plane's own "default" (gray).
        func pin(state: String) -> MapPin {
            MapPin(code: icao, latitude: info.latitude, longitude: info.longitude,
                   sizeClass: sizeClass, runwayMeters: runwayMeters,
                   icaoCoded: icaoCoded, state: state)
        }
    }

    /// The pin states this app draws (`BuildMapLayers.pinStyle`).
    static let customPinState = "custom"
    static let defaultPinState = "default"

    struct TintTile: Sendable {
        let lat: Int
        let lon: Int
        let kind: PackKind
    }

    /// Pack with its geographic coverage, for viewport tests.
    ///
    /// The bounding box is only a cheap PRE-filter — coverage is decided by
    /// the actual 1° tiles and airport positions. The hull alone lies for
    /// packs with scattered tiles: c_CAN CYHZ ships Halifax's +44-064 AND a
    /// stray sign-flipped +44+044, so its hull spans the Atlantic and half
    /// of Europe, putting a Canadian airport "in view" over Marseille.
    struct PackBounds: Sendable {
        let pack: SceneryPack
        let minLat: Double, maxLat: Double, minLon: Double, maxLon: Double
        /// 1° tile keys: (lat + 90) * 360 + (lon + 180).
        let tileKeys: Set<Int32>
        let airportPoints: [GeoPoint]

        /// Above this many viewport tiles the walk stops paying for itself
        /// and the hull is accurate enough (a near-world view shows nearly
        /// everything anyway).
        static let maxTileWalk = 1024

        func intersects(minLon vMinLon: Double, maxLon vMaxLon: Double,
                        minLat vMinLat: Double, maxLat vMaxLat: Double) -> Bool {
            guard maxLon > vMinLon && minLon < vMaxLon
                    && maxLat > vMinLat && minLat < vMaxLat else { return false }

            let lonLo = Int(floor(max(vMinLon, -180))), lonHi = Int(floor(min(vMaxLon, 179.999)))
            let latLo = Int(floor(max(vMinLat, -90))), latHi = Int(floor(min(vMaxLat, 89.999)))
            guard lonHi >= lonLo, latHi >= latLo else { return false }
            if (lonHi - lonLo + 1) * (latHi - latLo + 1) > Self.maxTileWalk {
                return true
            }
            for point in airportPoints
            where point.lon >= vMinLon && point.lon <= vMaxLon
                && point.lat >= vMinLat && point.lat <= vMaxLat {
                return true
            }
            if !tileKeys.isEmpty {
                for lat in latLo...latHi {
                    for lon in lonLo...lonHi
                    where tileKeys.contains(Int32((lat + 90) * 360 + lon + 180)) {
                        return true
                    }
                }
            }
            return false
        }
    }

    /// An installed ortho/mesh package (SpainUHD, UHD Mesh, foreign zOrtho
    /// tiles…) drawn as a gray boundary outline so its coverage — a whole
    /// country or a single tile — and overlap with our own built tiles is
    /// visible. The app's own installed tile links are filtered out at draw
    /// time via resolvedPath (they are already the colored build squares).
    struct SceneryRegion: Sendable {
        let packName: String
        /// The pack folder as it sits in Custom Scenery — for packs
        /// symlinked from another volume this is the LINK path, which is
        /// how the engine scan spells its build dirs.
        let packPath: String
        let contentRootPath: String
        /// Symlink target when the pack folder is a link (nil = real dir).
        let resolvedPath: String?
        /// (lat + 90) * 360 + (lon + 180), like PackBounds.tileKeys.
        let tileKeys: Set<Int32>
        /// An ortho pack (its tiles carry an imagery label, #817), not a mesh.
        let isOrtho: Bool
        /// Outer boundary: tile edges with no same-pack neighbour.
        let edges: [(a: GeoPoint, b: GeoPoint)]
        /// One of our own packs by name (`SceneryPack.isOurs`).
        var isOurs: Bool = false

        /// Another tool's scenery: not one of our packs, not a folder the
        /// engine scan built (`builtDirs`, either path spelling — the scan
        /// reports the LINK path for packs symlinked from other volumes),
        /// not a link into the tiles folder (`basePath`). The map's gray
        /// outlines and the tile pane's "Other scenery" read this one test.
        func isThirdParty(builtDirs: Set<String>, basePath: String?) -> Bool {
            if isOurs || builtDirs.contains(packPath)
                || builtDirs.contains(contentRootPath) { return false }
            if let basePath, let resolvedPath, resolvedPath.hasPrefix(basePath) { return false }
            return true
        }
    }

    static func makeRegion(pack: SceneryPack, tileKeys: Set<Int32>) -> SceneryRegion {
        func key(_ lat: Int, _ lon: Int) -> Int32 {
            let wrapped = lon >= 180 ? lon - 360 : (lon < -180 ? lon + 360 : lon)
            return Int32((lat + 90) * 360 + wrapped + 180)
        }
        var edges: [(a: GeoPoint, b: GeoPoint)] = []
        for k in tileKeys {
            let lat = Int(k) / 360 - 90
            let lon = Int(k) % 360 - 180
            let x = Double(lon), y = Double(lat)
            if !tileKeys.contains(key(lat + 1, lon)) { // north
                edges.append((GeoPoint(lon: x, lat: y + 1), GeoPoint(lon: x + 1, lat: y + 1)))
            }
            if !tileKeys.contains(key(lat - 1, lon)) { // south
                edges.append((GeoPoint(lon: x, lat: y), GeoPoint(lon: x + 1, lat: y)))
            }
            if !tileKeys.contains(key(lat, lon + 1)) { // east
                edges.append((GeoPoint(lon: x + 1, lat: y), GeoPoint(lon: x + 1, lat: y + 1)))
            }
            if !tileKeys.contains(key(lat, lon - 1)) { // west
                edges.append((GeoPoint(lon: x, lat: y), GeoPoint(lon: x, lat: y + 1)))
            }
        }
        return SceneryRegion(packName: pack.name,
                             packPath: pack.url.path,
                             contentRootPath: pack.contentRoot.path,
                             resolvedPath: pack.resolvedURL?.path,
                             tileKeys: tileKeys,
                             isOrtho: pack.kind == .ortho,
                             edges: edges,
                             isOurs: pack.isOurs)
    }

    /// Where a small-footprint pack lives, for a kind-colored map mark.
    /// Position is the centroid of its covered tiles — tile-resolution until
    /// DSF placement parsing lands (the LOAD_CENTER prerequisite) and can
    /// give exact object coordinates.
    struct Marker: Sendable {
        let lon: Double
        let lat: Double
        let packName: String
        let status: PackStatus
    }

    var tintTiles: [TintTile] = []
    var airports: [Airport] = []
    /// X-Plane's default (Global Airports) airports, drawn gray under the
    /// custom magenta marks and searchable by ICAO. Not built by
    /// `init(packs:)` — the ENGINE's index supplies them (the
    /// `airport_index` command, via BuildModel) and they are installed
    /// with `withDefaultAirports` by the scans' publish paths and by
    /// `AnalysisController.setGlobalAirports`.
    var defaultAirports: [Airport] = []
    var packBounds: [PackBounds] = []
    var markers: [Marker] = []
    var regions: [SceneryRegion] = []
    /// Every tile an installed ORTHO region covers — the tiles whose
    /// imagery label comes from `orthoImagery` when we did not build them
    /// (#817, #1227).
    var orthoTileKeys: Set<Int32> = []
    /// Imagery read from those packs' own file names (#1227), per tile;
    /// where packs overlap, the one X-Plane loads first (lowest ini index)
    /// wins, as it does in the sim. A tile missing here reads `imagery ?`.
    var orthoImagery: [Int32: PackImagery] = [:]
    /// Packs with no geographic footprint (libraries, plugin-only packs)
    /// plus Laminar packs (excluded from map DRAWING, but still part of the
    /// load order): they belong to every viewport — hiding them made the
    /// inspector count disagree with the catalog and buried their findings.
    var everywherePacks: [SceneryPack] = []
    /// `airports` and `defaultAirports` as the map's pins, made with them
    /// (never per frame: the default list is 35k rows).
    private(set) var pins = MapPins.empty

    private mutating func makePins() {
        pins = MapPins(background: defaultAirports.map { $0.pin(state: Self.defaultPinState) },
                       prominent: airports.map { $0.pin(state: Self.customPinState) })
    }

    static let empty = MapOverlays(packs: [])

    init(packs: [SceneryPack]) {
        var kinds: [Int: PackKind] = [:] // (lat+90)*1000 + lon+180
        var imageryPacks: [(iniIndex: Int?, imagery: PackImagery, tileKeys: Set<Int32>)] = []
        func rank(_ kind: PackKind) -> Int {
            switch kind { case .ortho: return 3; case .mesh: return 2; default: return 1 }
        }

        for pack in packs {
            // Laminar packs don't draw on the map (Global Airports would
            // paint 35k marks) but they do belong in every pack list.
            if pack.isLaminar {
                everywherePacks.append(pack)
                continue
            }
            var minLat = Double.infinity, maxLat = -Double.infinity
            var minLon = Double.infinity, maxLon = -Double.infinity
            var tileKeys = Set<Int32>()
            var airportPoints: [GeoPoint] = []

            for tileKey in pack.tiles {
                guard let tile = TileMath.parse(tileKey) else { continue }
                minLat = min(minLat, Double(tile.lat)); maxLat = max(maxLat, Double(tile.lat + 1))
                minLon = min(minLon, Double(tile.lon)); maxLon = max(maxLon, Double(tile.lon + 1))
                tileKeys.insert(Int32((tile.lat + 90) * 360 + tile.lon + 180))
                if pack.kind == .ortho || pack.kind == .mesh || pack.kind == .landmark {
                    let hash = (tile.lat + 90) * 1000 + tile.lon + 180
                    if rank(pack.kind) > rank(kinds[hash] ?? .other) {
                        kinds[hash] = pack.kind
                    }
                }
            }
            for (icao, info) in pack.airports where info.latitude != 0 || info.longitude != 0 {
                // Only an ENABLED pack draws a custom mark (owner
                // 2026-09-17, "revert to gray mark for disabled
                // airports"; the rule is SceneryPack.drawsAirportMarks).
                // A disabled pack's ICAO therefore stays OUT of `airports`
                // and so survives withDefaultAirports' subtraction below,
                // keeping its ordinary gray Global mark — which is what
                // the build now grades it from (RULINGS 2026-09-17b).
                // The pack's BOUNDS still count it: coverage, viewport
                // membership and the pack list are unchanged.
                if pack.drawsAirportMarks {
                    airports.append(Airport(icao: icao, info: info,
                                            packName: pack.name, status: pack.status))
                }
                minLat = min(minLat, info.latitude); maxLat = max(maxLat, info.latitude)
                minLon = min(minLon, info.longitude); maxLon = max(maxLon, info.longitude)
                airportPoints.append(GeoPoint(lon: info.longitude, lat: info.latitude))
            }
            if minLat.isFinite {
                packBounds.append(PackBounds(pack: pack, minLat: minLat, maxLat: maxLat,
                                             minLon: minLon, maxLon: maxLon,
                                             tileKeys: tileKeys, airportPoints: airportPoints))
                if pack.isInstalled, pack.kind == .ortho || pack.kind == .mesh,
                   !tileKeys.isEmpty {
                    regions.append(Self.makeRegion(pack: pack, tileKeys: tileKeys))
                    if pack.kind == .ortho, let imagery = pack.imagery {
                        imageryPacks.append((pack.iniIndex, imagery, tileKeys))
                    }
                }
                // Landmark-style packs with a footprint of a tile or two get
                // a point mark; airports already have their own marks, and
                // wide overlays are communicated by the tile tint.
                if pack.kind == .landmark, pack.airports.isEmpty, (1...2).contains(pack.tiles.count) {
                    markers.append(Marker(lon: (minLon + maxLon) / 2, lat: (minLat + maxLat) / 2,
                                          packName: pack.name, status: pack.status))
                }
            } else if pack.isLibrary || pack.hasPlugins {
                // Libraries and plugin carriers load wherever other scenery
                // (or the sim) references them — every viewport.
                everywherePacks.append(pack)
            }
            // Anything else with no footprint (WED project folders, empty
            // dirs, broken symlinks) is NOT scenery: it belongs in the
            // INST-02 finding, not in every viewport's package list.
        }

        orthoTileKeys = regions.filter(\.isOrtho)
            .reduce(into: Set<Int32>()) { $0.formUnion($1.tileKeys) }
        for entry in imageryPacks.sorted(by: { ($0.iniIndex ?? .max) < ($1.iniIndex ?? .max) }) {
            for key in entry.tileKeys where orthoImagery[key] == nil {
                orthoImagery[key] = entry.imagery
            }
        }
        tintTiles = kinds.map { hash, kind in
            TintTile(lat: hash / 1000 - 90, lon: hash % 1000 - 180, kind: kind)
        }
        makePins()
    }

    /// Same overlays carrying the default-airport marks, minus every ICAO a
    /// custom pack already draws — a gray disc under a magenta one is just
    /// noise. Runs on the scan worker: 35k rows is nothing there, and never
    /// per frame.
    ///
    /// The default marks come out sorted largest class first (#817): the
    /// canvas walks them in that order and stops at the first class its
    /// zoom does not mark. Custom marks take their size from the index.
    func withDefaultAirports(_ index: [GlobalAirport]) -> MapOverlays {
        let custom = Set(airports.map(\.icao))
        var updated = self
        var sizes: [String: (Int, Int, Bool)] = [:]
        for airport in index where sizes[airport.icao] == nil {
            sizes[airport.icao] = (airport.sizeClass ?? AirportRank.unknownSizeClass,
                                   airport.runwayMeters ?? 0,
                                   airport.category == GlobalAirport.icaoCategory)
        }
        updated.airports = airports.map { airport in
            var sized = airport
            if let (sizeClass, runway, icaoCoded) = sizes[airport.icao] {
                sized.sizeClass = sizeClass
                sized.runwayMeters = runway
                sized.icaoCoded = icaoCoded
            }
            return sized
        }
        updated.defaultAirports = index.compactMap { airport in
            guard !custom.contains(airport.icao) else { return nil }
            return Airport(icao: airport.icao,
                           info: AirportInfo(name: airport.icao,
                                             latitude: airport.latitude,
                                             longitude: airport.longitude),
                           packName: "Global Airports",
                           status: .enabled,
                           sizeClass: airport.sizeClass ?? AirportRank.unknownSizeClass,
                           runwayMeters: airport.runwayMeters ?? 0,
                           icaoCoded: airport.category == GlobalAirport.icaoCategory)
        }
        .sorted { ($0.sizeClass, -$0.runwayMeters) < ($1.sizeClass, -$1.runwayMeters) }
        updated.makePins()
        return updated
    }

    /// Same overlays with marks moved from tile centroids to the exact
    /// positions the scan pinned (see PackMarker); packs the scan could not
    /// pin keep their centroid.
    func applyingExactMarkers(_ exact: [PackMarker]) -> MapOverlays {
        guard !exact.isEmpty else { return self }
        let byName = Dictionary(exact.map { ($0.packName, $0.point) },
                                uniquingKeysWith: { first, _ in first })
        var updated = self
        updated.markers = markers.map { marker in
            guard let point = byName[marker.packName] else { return marker }
            return Marker(lon: point.lon, lat: point.lat,
                          packName: marker.packName, status: marker.status)
        }
        return updated
    }

    /// Packs whose coverage intersects the given viewport.
    func packs(inViewport bounds: (minLon: Double, maxLon: Double,
                                   minLat: Double, maxLat: Double)) -> [SceneryPack] {
        packBounds
            .filter { $0.intersects(minLon: bounds.minLon, maxLon: bounds.maxLon,
                                    minLat: bounds.minLat, maxLat: bounds.maxLat) }
            .map { $0.pack }
            + everywherePacks
    }
}
