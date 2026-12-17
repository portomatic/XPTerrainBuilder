import SwiftUI
import SceneryKit

/// The airport layer for one camera (#817): what is marked and what is
/// labelled where. Built once per camera/viewport/pin change and reused by
/// every redraw that changes none of them (imagery fading in, progress).
public struct MapAirportPlan {
    /// One mark path per style, background styles first, in the order met.
    public var marks: [(style: MapPinStyle, path: Path)] = []
    public var radius: CGFloat = 2.2
    public var labels: [(code: String, box: MapLabelLayout.Box, style: MapPinStyle)] = []
    /// Every drawn mark's centre, for the tap's hit test.
    public var centres: [(code: String, point: CGPoint)] = []

    public init() {}

    /// Lays out `pins` for `cam`; `style` nil leaves a pin out (a host's
    /// filter).
    public static func make(pins: MapPins, cam: MapCamera, size: CGSize,
                            viewport: MapViewport,
                            textScale: Double = TextScale.defaultValue,
                            style: (MapPin) -> MapPinStyle?) -> MapAirportPlan {
        var plan = MapAirportPlan()
        plan.radius = CGFloat(MapLabelLayout.markRadius(scale: cam.scale))
        func inView(_ pin: MapPin) -> Bool {
            // One-degree margin: a mark just off-screen owns a label that
            // reaches into it.
            pin.longitude > viewport.minLon - 1 && pin.longitude < viewport.maxLon + 1
                && pin.latitude > viewport.minLat - 1 && pin.latitude < viewport.maxLat + 1
        }
        var candidates: [MapLabelLayout.Candidate] = []
        var styles: [MapPinStyle] = []
        // `background` is sorted largest class first, so the walk stops at
        // the first class this zoom does not mark — a wide view never
        // touches the tens of thousands of small fields.
        for pin in pins.background {
            guard MapLabelLayout.markVisible(sizeClass: pin.sizeClass, custom: false,
                                             scale: cam.scale) else { break }
            guard inView(pin), let pinStyle = style(pin) else { continue }
            let p = cam.point(lon: pin.longitude, lat: pin.latitude, in: size)
            candidates.append(.init(code: pin.code, x: p.x, y: p.y, sizeClass: pin.sizeClass,
                                    runwayMeters: pin.runwayMeters, custom: false))
            styles.append(pinStyle)
        }
        for pin in pins.prominent where inView(pin) {
            guard let pinStyle = style(pin) else { continue }
            let p = cam.point(lon: pin.longitude, lat: pin.latitude, in: size)
            candidates.append(.init(code: pin.code, x: p.x, y: p.y, sizeClass: pin.sizeClass,
                                    runwayMeters: pin.runwayMeters, custom: true))
            styles.append(pinStyle)
        }
        let placed = MapLabelLayout.place(candidates, scale: cam.scale,
                                          markRadius: Double(plan.radius),
                                          textScale: textScale)
        let r = plan.radius
        // Background marks first, then the prominent ones on top.
        for wantCustom in [false, true] {
            for index in placed.marks where candidates[index].custom == wantCustom {
                let c = candidates[index]
                let rect = CGRect(x: c.x - r, y: c.y - r, width: r * 2, height: r * 2)
                if let at = plan.marks.firstIndex(where: { $0.style == styles[index] }) {
                    plan.marks[at].path.addEllipse(in: rect)
                } else {
                    plan.marks.append((styles[index], Path(ellipseIn: rect)))
                }
                plan.centres.append((c.code, CGPoint(x: c.x, y: c.y)))
            }
        }
        plan.labels = placed.labels.map {
            (candidates[$0.index].code, $0.box, styles[$0.index])
        }
        return plan
    }

    /// Marks, then the labels on their pills.
    public func draw(in context: GraphicsContext) {
        let width = max(1.4, radius * 0.4)
        for mark in marks {
            context.stroke(mark.path, with: .color(mark.style.mark), lineWidth: width)
        }
        for label in labels {
            let box = CGRect(x: label.box.x, y: label.box.y,
                             width: label.box.width, height: label.box.height)
            context.fill(Path(roundedRect: box, cornerRadius: box.height / 2),
                         with: .color(.black.opacity(0.5)))
            context.draw(
                Text(label.code)
                    .font(.system(size: label.box.fontSize, weight: .semibold, design: .monospaced))
                    .foregroundStyle(label.style.label),
                at: CGPoint(x: box.midX, y: box.midY))
        }
    }

    /// The code of the drawn mark nearest `point`, within its radius plus
    /// a few points of slack; the last drawn (topmost) wins a tie.
    public func airport(at point: CGPoint, slack: CGFloat = 3) -> String? {
        let reach = radius + slack
        var best: (code: String, distance: CGFloat)?
        for centre in centres {
            let d = hypot(centre.point.x - point.x, centre.point.y - point.y)
            if d <= reach, d <= (best?.distance ?? .infinity) { best = (centre.code, d) }
        }
        return best?.code
    }
}

/// Holds the last `MapAirportPlan` and the camera/viewport it was built
/// for. Not published: the canvas reads it while drawing, never observes it.
final class MapAirportPlanCache: ObservableObject {
    struct Key: Equatable {
        let camera: MapCamera
        let size: CGSize
        let background: Int
        let prominent: Int
        let textScale: Double
        let revision: Int
    }

    private var key: Key?
    /// The plan last drawn (the tap's pin hit test reads it).
    private(set) var lastPlan = MapAirportPlan()

    func plan(for key: Key, make: () -> MapAirportPlan) -> MapAirportPlan {
        if key != self.key {
            lastPlan = make()
            self.key = key
        }
        return lastPlan
    }
}
