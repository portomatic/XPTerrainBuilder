import SwiftUI
import SceneryKit
import SceneryMapKit

/// Settings' "Inset providers" (`airport_elevation_providers`, #2395):
/// "Auto (best available)" plus one checkbox per airport inset provider
/// covering the selected tiles, from the engine (`inset_providers`). All
/// checked writes `auto`; unchecking one writes the explicit list. Qt:
/// `O4_Qt_Inset_Providers.InsetProvidersPicker`. An engine without the
/// command leaves the row's text field (`fallback`).
struct InsetProvidersPicker<Fallback: View>: View {
    @EnvironmentObject var buildModel: BuildModel
    let label: String
    let current: String
    let commit: (String) -> Void
    @ViewBuilder let fallback: () -> Fallback

    @StateObject private var rows = ViewState<O4InsetProviders?>(nil)

    /// Asked again when the selection, the value or the engine changes.
    private var askKey: String {
        let tiles = buildModel.selected.sorted().map(\.key).joined(separator: " ")
        return "\(tiles)|\(current)|\(buildModel.engineCapabilities.flags.count)"
    }

    var body: some View {
        Group {
            if let list = rows.value, !list.providers.isEmpty {
                LabeledContent(label) {
                    Menu(list.summary) {
                        Button {
                            commit("auto")
                        } label: {
                            if list.auto {
                                Label(O4InsetProviders.autoTitle, systemImage: "checkmark")
                            } else {
                                Text(O4InsetProviders.autoTitle)
                            }
                        }
                        Divider()
                        ForEach(list.providers) { provider in
                            Toggle(provider.label, isOn: Binding(
                                get: { provider.checked },
                                set: { _ in commit(list.value(toggling: provider.code)) }))
                            // The last one checked stays: none is no inset
                            // provider (High-resolution airport elevation
                            // Off says that).
                            .disabled(provider.checked && list.checkedCount == 1)
                        }
                    }
                    .fixedSize()
                }
            } else {
                fallback()
            }
        }
        .task(id: askKey) {
            rows.value = await buildModel.insetProviders(value: current)
        }
    }
}
