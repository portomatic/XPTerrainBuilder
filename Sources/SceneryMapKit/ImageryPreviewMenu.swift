import SwiftUI
import SceneryKit

/// The map's imagery picker (toolbar): the engine's one source list
/// (#1345, `ImageryMenu` — the Qt window's `O4_Qt_Imagery_Menu`) in its
/// sections; sources the map can't draw, or that didn't answer at launch,
/// show greyed with the reason. Independent of the provider a build uses.
public struct ImageryPreviewMenu: View {
    @Binding public var selection: String
    public let sources: [O4ImagerySource]
    public let statuses: [String: O4ImageryStatus]
    /// The active source's name (`ImageryModel.activeLabel`).
    public let activeLabel: String?

    public init(selection: Binding<String>, sources: [O4ImagerySource],
                statuses: [String: O4ImageryStatus], activeLabel: String?) {
        _selection = selection
        self.sources = sources
        self.statuses = statuses
        self.activeLabel = activeLabel
    }

    public var body: some View {
        Menu {
            Picker("Imagery Preview", selection: $selection) {
                ForEach(ImageryMenu.sections(ImageryMenu.entries(
                    sources, statuses: statuses, forMap: true))) { section in
                    Section(section.title) {
                        ForEach(section.entries) { entry in
                            Text(entry.label).tag(entry.code)
                                .disabled(!entry.enabled)
                                .help(entry.tooltip)
                        }
                    }
                }
            }
            .pickerStyle(.inline)
        } label: {
            Label(activeLabel ?? "Imagery", systemImage: "globe.americas.fill")
                .labelStyle(.titleAndIcon)
        }
        .help("Choose which imagery source the map previews — independent of the provider used for building")
    }
}
