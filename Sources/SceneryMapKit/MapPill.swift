import SwiftUI
import SceneryKit

/// A short map label on a translucent pill, readable over any imagery and
/// over the base map (the tile labels, #817).
public enum MapPill {
    /// `text` on a pill whose top-left (or bottom-left) corner is `point`
    /// — its top-right with `anchorRight` — at the tile-label size scaled
    /// by `textScale`.
    public static func draw(_ text: String, in context: GraphicsContext, at point: CGPoint,
                            anchorTop: Bool, anchorRight: Bool = false,
                            textScale: Double = TextScale.defaultValue) {
        let resolved = context.resolve(
            Text(text)
                .font(.system(size: TextScale.scaled(MapLabelLayout.tileLabelFont, textScale),
                              weight: .medium, design: .monospaced))
                .foregroundStyle(.white.opacity(0.92)))
        let textSize = resolved.measure(in: CGSize(width: 400, height: 40))
        let pill = CGRect(x: anchorRight ? point.x - textSize.width - 8 : point.x,
                          y: anchorTop ? point.y : point.y - textSize.height - 4,
                          width: textSize.width + 8, height: textSize.height + 4)
        context.fill(Path(roundedRect: pill, cornerRadius: pill.height / 2),
                     with: .color(.black.opacity(0.55)))
        context.draw(resolved, at: CGPoint(x: pill.minX + 4, y: pill.minY + 2), anchor: .topLeading)
    }
}
