import Foundation
import SceneryKit
import SceneryMapKit

/// The map's per-tile badges from the engine's last answers (#2301): stale
/// airport packs (`tile_staleness`, minutes of work on a large install),
/// custom patches (`custom_patches`) and customized settings
/// (`tile_customizations`). Kept beside the tile scan and keyed by the
/// same folders, so a launch draws them with last session's tiles; each
/// engine answer replaces its set and is kept again.
enum TileBadgeCache {
    struct PatchRow: Codable, Equatable {
        let lat: Int
        let lon: Int
        let files: [String]
    }

    struct Contents: Codable, Equatable {
        var stale: [O4StaleTile] = []
        var customPatch: [PatchRow] = []
        /// [lat, lon] pairs, as `TileScanCache` keeps them.
        var customized: [[Int]] = []
    }

    private struct Snapshot: Codable {
        let version: Int
        let workingDir: String
        let customSceneryDir: String
        let contents: Contents
    }

    static let version = 1
    static let defaultURL = LaunchCacheFile.url("tile-badges.json")

    static func load(workingDir: String, customSceneryDir: String,
                     url: URL = defaultURL) -> Contents? {
        guard let snap = LaunchCacheFile.read(Snapshot.self, from: url),
              snap.version == version, snap.workingDir == workingDir,
              snap.customSceneryDir == customSceneryDir
        else { return nil }
        return snap.contents
    }

    static func save(_ contents: Contents, workingDir: String, customSceneryDir: String,
                     url: URL = defaultURL) {
        LaunchCacheFile.write(
            Snapshot(version: version, workingDir: workingDir,
                     customSceneryDir: customSceneryDir, contents: contents),
            to: url)
    }
}
