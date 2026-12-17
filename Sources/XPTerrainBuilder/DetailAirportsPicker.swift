import SwiftUI
import SceneryKit
import SceneryMapKit

/// Detail's "Only these" airports (#2397): the selected tiles' airports,
/// largest first, from the engine (`detail_airports`), each a checkbox;
/// the checked ones are the tiles' `detail_airports`. Shown beside the
/// Detail picker while it shows Only these. Qt:
/// `O4_Qt_Airport_Detail.AirportDetailRow.airports_button`.
struct DetailAirportsPicker: View {
    @EnvironmentObject var buildModel: BuildModel
    let current: String

    @StateObject private var rows = ViewState<O4DetailAirports?>(nil)

    /// Asked again when the selection, the value or the engine changes.
    private var askKey: String {
        let tiles = buildModel.selected.sorted().map(\.key).joined(separator: " ")
        return "\(tiles)|\(current)|\(buildModel.engineCapabilities.flags.count)"
    }

    var body: some View {
        Group {
            if let list = rows.value, !list.airports.isEmpty {
                LabeledContent("Airports") {
                    Menu(list.summary.isEmpty ? "Choose…" : list.summary) {
                        ForEach(list.airports) { airport in
                            Toggle(airport.label, isOn: Binding(
                                get: { airport.checked },
                                set: { _ in
                                    buildModel.setDetailAirports(list.value(toggling: airport.code))
                                }))
                            // The last one checked stays: none is Detail
                            // None (that choice says it).
                            .disabled(airport.checked && list.checkedCodes.count == 1)
                        }
                    }
                    .fixedSize()
                }
            }
        }
        .task(id: askKey) {
            rows.value = await buildModel.detailAirports(value: current)
        }
    }
}
