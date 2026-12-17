import SwiftUI
import SceneryKit

/// The host's text size (#827) as a SwiftUI environment value: macOS has no
/// Dynamic Type, so the scale (SceneryKit `TextScale`) is set once at the
/// window root and the map's labels and the console read it. A host that
/// sets nothing draws at Actual Size.
private struct TextScaleEnvironmentKey: EnvironmentKey {
    static let defaultValue = TextScale.defaultValue
}

extension EnvironmentValues {
    public var textScale: Double {
        get { self[TextScaleEnvironmentKey.self] }
        set { self[TextScaleEnvironmentKey.self] = newValue }
    }
}
