import SwiftUI
import SceneryKit

/// One airport mark the map draws and labels (#817). The host says what
/// the pin is (`state`, its own word: XPTerrainBuilder's "custom" and
/// "default", another app's "disabled" or "msfs") and how it looks
/// (`MapHostLayers.pinStyle(for:)`); the map places marks and labels by
/// size without overlap (SceneryKit `MapLabelLayout`, shared with Qt).
public struct MapPin: Sendable, Identifiable {
    public var id: String { code + "|" + state }
    public let code: String
    public let latitude: Double
    public let longitude: Double
    /// The engine index's size class (0 = largest); unknown = small.
    public var sizeClass: Int
    /// The longest runway, the label rank's tie-break.
    public var runwayMeters: Int
    /// The index files it as an ICAO airport (a host's filter reads it).
    public var icaoCoded: Bool
    /// The host's word for the pin's state.
    public var state: String

    public init(code: String, latitude: Double, longitude: Double,
                sizeClass: Int = AirportRank.unknownSizeClass, runwayMeters: Int = 0,
                icaoCoded: Bool = false, state: String) {
        self.code = code
        self.latitude = latitude
        self.longitude = longitude
        self.sizeClass = sizeClass
        self.runwayMeters = runwayMeters
        self.icaoCoded = icaoCoded
        self.state = state
    }
}

/// The pins a host hands the map: `background` (the default airports,
/// sorted largest class first: the map walks them in that order and stops
/// at the first class its zoom does not mark) and `prominent` (the host's
/// own airports: marked at every zoom, drawn over the background).
/// `revision` changes whenever what `pinStyle(for:)` answers changes (a
/// filter toggle), so the cached layout is redone.
public struct MapPins: Sendable {
    public var background: [MapPin]
    public var prominent: [MapPin]
    public var revision: Int

    public init(background: [MapPin] = [], prominent: [MapPin] = [], revision: Int = 0) {
        self.background = background
        self.prominent = prominent
        self.revision = revision
    }

    public static let empty = MapPins()
}

/// How one pin looks: its mark's stroke and its label's text colour.
public struct MapPinStyle: Hashable, Sendable {
    public var mark: Color
    public var label: Color

    public init(mark: Color, label: Color) {
        self.mark = mark
        self.label = label
    }

    /// X-Plane's default airports: gray (XPTerrainBuilder's look).
    public static let background = MapPinStyle(mark: MapPalette.defaultAirport,
                                               label: MapPalette.defaultAirportLabel)
    /// The host's own airports: magenta.
    public static let prominent = MapPinStyle(mark: MapPalette.magenta.opacity(0.95),
                                              label: MapPalette.magentaLabel)
}
