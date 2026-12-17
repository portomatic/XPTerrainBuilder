// swift-tools-version: 5.10
import PackageDescription

let package = Package(
    name: "XPTerrainBuilder",
    platforms: [.macOS(.v14)],
    // Libraries another app depends on by git URL (docs/SceneryMapKit.md):
    // SceneryKit (engine client, readers) and SceneryMapKit (the world map,
    // airport search, imagery picker, activity/console widgets). The app
    // target is the only consumer here; SceneryMapKit never imports it.
    products: [
        .library(name: "SceneryKit", targets: ["SceneryKit"]),
        .library(name: "SceneryMapKit", targets: ["SceneryMapKit"]),
        .executable(name: "XPTerrainBuilder", targets: ["XPTerrainBuilder"]),
    ],
    targets: [
        .target(
            name: "SceneryKit",
            resources: [
                .copy("Resources/o4_driver.py"),
                .copy("Resources/o4_schema_dump.py"),
                .copy("Resources/o4_schema_snapshot.json"),
            ]
        ),
        // The map and its widgets, drawn from value types and one host
        // protocol (`MapHostLayers`); the land polygons ship with it.
        .target(
            name: "SceneryMapKit",
            dependencies: ["SceneryKit"],
            resources: [.copy("Resources/land.json"), .copy("Resources/land50.json")]
        ),
        .executableTarget(
            name: "XPTerrainBuilder",
            dependencies: ["SceneryKit", "SceneryMapKit"],
            // Resources/VERSION is the app's tracked version (scripts/make_app.sh
            // bumps it and stamps the same string into Info.plist); shipping it
            // as a resource means `swift run` reports the same version as the
            // packaged app.
            resources: [.copy("Resources/VERSION")]
        ),
        .testTarget(
            name: "SceneryKitTests",
            dependencies: ["SceneryKit"],
            resources: [.copy("Fixtures")]
        ),
        // The map library as another app sees it: public API only.
        .testTarget(
            name: "SceneryMapKitTests",
            dependencies: ["SceneryMapKit", "SceneryKit"]
        ),
        // App-model tests (the map controller's publish paths): @testable
        // import of the executable target.
        .testTarget(
            name: "XPTerrainBuilderTests",
            dependencies: ["XPTerrainBuilder", "SceneryKit", "SceneryMapKit"]
        ),
    ]
)
