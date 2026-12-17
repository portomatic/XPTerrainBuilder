import SwiftUI
import AppKit
import SceneryKit
import SceneryMapKit

/// Bottom pane in Build mode: the engine's console output, streamed live.
/// Same slot the results pane occupies in Manage mode.
struct BuildConsoleView: View {
    @EnvironmentObject var buildModel: BuildModel
    @ObservedObject private var consoleState: BuildConsoleModel

    init(console: BuildConsoleModel) {
        _consoleState = ObservedObject(wrappedValue: console)
    }

    var body: some View {
        // No bottom status bar: the run clock and remaining estimate live
        // in the Activity box (owner 2026-07-23 — duplicating them here
        // invited drift between the two displays, and the console rows
        // are worth more).
        VStack(spacing: 0) {
            header
            Divider()
            HStack(spacing: 0) {
                ConsoleTextView(console: buildModel.console)
                if consoleState.showHistory {
                    Divider()
                    BuildHistoryView()
                        .frame(width: 320)
                }
            }
        }
    }

    /// Title, the selection filter chip, the Saved logs menu, the Build
    /// History toggle and Clear (#1226). Mirrored by the Qt drawer's
    /// header (`O4_Qt_Build_History.ConsoleDrawer`).
    private var header: some View {
        HStack(spacing: 8) {
            Text("Build Console")
                .scaledFont(.headline)
            filterChip
            Spacer()
            savedLogsMenu
            Button {
                consoleState.showHistory.toggle()
            } label: {
                Image(systemName: "clock.arrow.circlepath")
            }
            .buttonStyle(.borderless)
            .help(consoleState.showHistory ? "Hide build history" : "Show build history")
            Button {
                buildModel.console.clear()
                buildModel.syncConsoleView()
            } label: {
                Image(systemName: "xmark.circle")
            }
            .buttonStyle(.borderless)
            .help("Clear the console (saved logs are kept)")
        }
        .padding(.horizontal, 12)
        .padding(.vertical, 6)
    }

    /// "Showing +47-123, +47-122 ✕": the console follows the map
    /// selection; ✕ shows everything until the selection changes.
    @ViewBuilder
    private var filterChip: some View {
        let tiles = buildModel.consoleFilterTiles
        if let chosen = consoleState.chosenLog {
            chip("Saved log of \(chosen.tile)") {
                consoleState.chosenLog = nil
                buildModel.syncConsoleView()
            }
        } else if !tiles.isEmpty {
            let names = tiles.prefix(4).map(\.key).joined(separator: ", ")
                + (tiles.count > 4 ? " …" : "")
            chip("Showing \(names)") {
                consoleState.filterDismissed = true
                buildModel.syncConsoleView()
            }
        }
    }

    private func chip(_ text: String, clear: @escaping () -> Void) -> some View {
        HStack(spacing: 4) {
            Text(text)
                .scaledFont(.caption)
                .lineLimit(1)
            Button(action: clear) {
                Image(systemName: "xmark")
                    .scaledFont(.caption2)
            }
            .buttonStyle(.borderless)
            .help("Show every tile's lines")
        }
        .padding(.horizontal, 8)
        .padding(.vertical, 2)
        .background(.quaternary, in: Capsule())
    }

    /// The active tile's kept builds (newest 3); picking one shows that
    /// build's saved log alone.
    private var savedLogsMenu: some View {
        let coord = buildModel.activeTile
        let records = coord.map { buildModel.savedLogs(for: $0) } ?? []
        return Menu("Saved logs") {
            if consoleState.chosenLog != nil {
                Button("Live console") {
                    consoleState.chosenLog = nil
                    buildModel.syncConsoleView()
                }
                Divider()
            }
            ForEach(records, id: \.log) { record in
                Button(Self.savedLogTitle(record)) {
                    guard let coord else { return }
                    consoleState.chosenLog = (coord.key, record.log)
                    buildModel.syncConsoleView()
                }
            }
        }
        .menuStyle(.borderlessButton)
        .fixedSize()
        .disabled(records.isEmpty)
        .help(records.isEmpty
              ? "The selected tile has no saved build log"
              : "Show one of the selected tile's last \(records.count) build logs")
    }

    static func savedLogTitle(_ record: TileBuildRecord) -> String {
        let when = Date(timeIntervalSince1970: record.end)
            .formatted(date: .abbreviated, time: .shortened)
        return "\(when) — \(record.outcomeText)"
    }
}
