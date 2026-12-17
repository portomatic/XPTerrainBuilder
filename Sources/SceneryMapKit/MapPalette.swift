import SwiftUI

/// The map's night-chart palette (the XPTerrainBuilder icon's world): the
/// base map, the graticule and the airport marks. A host's own layers pick
/// their own colours.
public enum MapPalette {
    public static let ocean = Color(red: 0.043, green: 0.051, blue: 0.071)
    public static let land = Color(red: 0.118, green: 0.133, blue: 0.161)
    public static let coast = Color(red: 0.30, green: 0.36, blue: 0.44)
    public static let grid = Color(red: 0.55, green: 0.63, blue: 0.75).opacity(0.18)
    public static let gridMajor = Color(red: 0.55, green: 0.63, blue: 0.75).opacity(0.34)
    public static let magenta = Color(red: 0.78, green: 0.25, blue: 0.47)
    public static let magentaLabel = Color(red: 0.95, green: 0.55, blue: 0.72)
    public static let defaultAirport = Color.gray.opacity(0.75)
    public static let defaultAirportLabel = Color(white: 0.88)
}
