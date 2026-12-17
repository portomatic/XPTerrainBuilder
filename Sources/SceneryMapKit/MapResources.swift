import Foundation

extension Bundle {
    /// SceneryMapKit's resource bundle (the land polygons). As with
    /// `Bundle.sceneryKit`, SwiftPM's `Bundle.module` alone misses the
    /// bundle a packaged app installs in Contents/Resources, so that place
    /// is checked first; `.module` serves `swift run` and `swift test`.
    /// The bundle is named after the package that declares the target
    /// (this one: "XPTerrainBuilder"), whichever app links it.
    static let sceneryMapKit: Bundle = {
        if let url = Bundle.main.resourceURL?
            .appendingPathComponent("XPTerrainBuilder_SceneryMapKit.bundle"),
            let bundle = Bundle(url: url) {
            return bundle
        }
        return .module
    }()
}
