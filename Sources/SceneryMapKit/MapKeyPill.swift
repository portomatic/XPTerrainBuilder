import SwiftUI
import SceneryKit

/// One item of the map's key: a swatch in the item's one colour and
/// stroke, a short word, the full sentence on hover.
public struct MapKeyItem: Identifiable {
    public let id: String
    public let color: Color
    public let style: StrokeStyle
    public let short: String
    public let full: String

    public init(id: String, color: Color, style: StrokeStyle, short: String, full: String) {
        self.id = id
        self.color = color
        self.style = style
        self.short = short
        self.full = full
    }
}

/// The map's ONE key (owner 2026-11-12T22:05Z, #2031; Qt `O4_Qt_Map_Key`):
/// a pill at the map's bottom-right, its items in a row, truncated with
/// "…" when the row runs out of room. Draws nothing for no items.
public struct MapKeyPill: View {
    public let items: [MapKeyItem]
    /// The map's width: the pill is at most `maxWidthFraction` of it.
    public let mapWidth: CGFloat
    public let maxWidthFraction: CGFloat

    public init(items: [MapKeyItem], mapWidth: CGFloat,
                maxWidthFraction: CGFloat = CGFloat(MapKeyText.maxWidthFraction)) {
        self.items = items
        self.mapWidth = mapWidth
        self.maxWidthFraction = maxWidthFraction
    }

    public var body: some View {
        if !items.isEmpty {
            HStack(spacing: 10) {
                ForEach(items) { item in
                    HStack(spacing: 4) {
                        Rectangle()
                            .strokeBorder(item.color, style: item.style)
                            .frame(width: 12, height: 9)
                        Text(item.short)
                            .lineLimit(1)
                            .truncationMode(.tail)
                    }
                    .help(item.full)
                }
            }
            .font(.caption)
            .foregroundStyle(.secondary)
            .padding(.horizontal, 9)
            .padding(.vertical, 4)
            .background(.ultraThinMaterial, in: Capsule())
            .frame(maxWidth: max(120, mapWidth * maxWidthFraction), alignment: .trailing)
            .fixedSize(horizontal: false, vertical: true)
        }
    }
}
