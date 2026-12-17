import SwiftUI
import AppKit

/// The genuine AppKit search control, wrapped: correct placeholder
/// metrics, magnifier, clear button, ESC handling — for free.
public struct ToolbarSearchField: NSViewRepresentable {
    /// Posted by the host's Edit ▸ Find menu (⌘F) to focus the field.
    public static let focusNotification = Notification.Name("XPSDFocusSearch")

    @ObservedObject public var text: ViewState<String>
    public let placeholder: String
    public let onSubmit: () -> Void
    /// The field was emptied (Esc, its clear button, or deleting the text).
    public var onClear: () -> Void = {}

    public init(text: ViewState<String>, placeholder: String,
                onSubmit: @escaping () -> Void, onClear: @escaping () -> Void = {}) {
        self.text = text
        self.placeholder = placeholder
        self.onSubmit = onSubmit
        self.onClear = onClear
    }

    public func makeNSView(context: Context) -> NSSearchField {
        let field = Self.makeField(placeholder: placeholder)
        // Action fires on Return (and on clear), not per keystroke.
        field.sendsWholeSearchString = true
        field.target = context.coordinator
        field.action = #selector(Coordinator.submitted(_:))
        field.delegate = context.coordinator
        context.coordinator.observeFocusRequests(for: field)
        return field
    }

    /// The bare control. Long text scrolls horizontally inside the field
    /// instead of being clipped at its right edge (#1224).
    public static func makeField(placeholder: String) -> NSSearchField {
        let field = NSSearchField()
        field.placeholderString = placeholder
        field.controlSize = .regular
        field.usesSingleLineMode = true
        field.lineBreakMode = .byClipping
        field.cell?.isScrollable = true
        field.cell?.wraps = false
        return field
    }

    public func updateNSView(_ field: NSSearchField, context: Context) {
        if field.stringValue != text.value {
            field.stringValue = text.value
        }
        if field.placeholderString != placeholder {
            field.placeholderString = placeholder
        }
    }

    public func makeCoordinator() -> Coordinator {
        Coordinator(self)
    }

    public final class Coordinator: NSObject, NSSearchFieldDelegate {
        let parent: ToolbarSearchField
        private var focusObserver: NSObjectProtocol?

        init(_ parent: ToolbarSearchField) {
            self.parent = parent
        }

        deinit {
            if let focusObserver {
                NotificationCenter.default.removeObserver(focusObserver)
            }
        }

        func observeFocusRequests(for field: NSSearchField) {
            focusObserver = NotificationCenter.default.addObserver(
                forName: ToolbarSearchField.focusNotification, object: nil, queue: .main
            ) { [weak field] _ in
                guard let field, field.window?.isKeyWindow == true else { return }
                field.window?.makeFirstResponder(field)
            }
        }

        public func controlTextDidChange(_ notification: Notification) {
            guard let field = notification.object as? NSSearchField else { return }
            parent.text.value = field.stringValue
            if field.stringValue.isEmpty { parent.onClear() }
        }

        @objc func submitted(_ sender: NSSearchField) {
            parent.text.value = sender.stringValue
            if !sender.stringValue.isEmpty {
                parent.onSubmit()
            } else {
                parent.onClear()
            }
        }
    }
}
