import Foundation
import SceneryKit

/// The engine's imagery source list (`imagery_sources`, #1345) kept from
/// the last session (#2301): the map's live imagery draws from its disk
/// tiles the moment the window opens instead of after the engine boots;
/// the engine's own answer replaces it seconds later. NOT keyed by the
/// engine version: every new app carries a new engine, so a version key
/// missed on the first launch of each build (measured 2026-12-07: three of
/// four launches drew no imagery until 4-10 s after the window opened).
/// A source a newer engine dropped draws for those seconds only.
public enum ImagerySourcesCache {
    private struct Snapshot: Codable {
        let version: Int
        let engineVersion: String
        let sources: [O4ImagerySource]
    }

    public static let version = 1
    public static let defaultURL = LaunchCacheFile.url("imagery-sources.json")

    /// The list the last engine gave, whichever version it was, or nil.
    public static func load(url: URL = defaultURL) -> [O4ImagerySource]? {
        guard let snap = LaunchCacheFile.read(Snapshot.self, from: url),
              snap.version == version, !snap.sources.isEmpty
        else { return nil }
        return snap.sources
    }

    public static func save(_ sources: [O4ImagerySource], engineVersion: String,
                     url: URL = defaultURL) {
        guard !sources.isEmpty else { return }
        LaunchCacheFile.write(
            Snapshot(version: version, engineVersion: engineVersion, sources: sources),
            to: url)
    }
}
