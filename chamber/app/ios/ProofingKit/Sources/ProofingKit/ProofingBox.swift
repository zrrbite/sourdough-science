import Foundation

/// The proofing box's temperature, as ../server/proofing_box.py tells it.
public struct ProofingReading: Decodable, Equatable, Sendable {
    public struct Point: Equatable, Identifiable, Sendable {
        public let at: Date
        public let celsius: Double
        /// Counts the gaps before it: a line isn't drawn over one.
        public let run: Int
        public var id: Date { at }
    }

    public enum State: Sendable { case cold, right, warm }

    /// nil when the sensor hasn't been heard for a while.
    public let celsius: Double?
    /// When it was last heard.
    public let readAt: Date?
    public let range: ClosedRange<Double>
    /// A mean a minute, oldest first, up to half a day of them.
    public let points: [Point]

    public var state: State? {
        celsius.map { $0 < range.lowerBound ? .cold : $0 > range.upperBound ? .warm : .right }
    }

    /// The last so many hours of them, up to the newest.
    func points(hours: Int) -> [Point] {
        guard let last = points.last else { return [] }
        return points.filter { last.at.timeIntervalSince($0.at) <= Double(hours) * 3600 }
    }

    private enum Key: String, CodingKey { case now, celsius, readAt, low, high, minutes }

    /// The other machine's clock may be off from the phone's, so its times
    /// are taken by their age.
    static let clock = CodingUserInfoKey(rawValue: "now")!

    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: Key.self)
        let here = decoder.userInfo[Self.clock] as? Date ?? .now
        let there = try c.decode(Double.self, forKey: .now)
        func date(_ s: Double) -> Date { here.addingTimeInterval(s - there) }
        celsius = try c.decodeIfPresent(Double.self, forKey: .celsius)
        readAt = try c.decodeIfPresent(Double.self, forKey: .readAt).map(date)
        let low = try c.decode(Double.self, forKey: .low)
        range = try low...max(low, c.decode(Double.self, forKey: .high))
        var (run, last) = (0, -Double.infinity)
        var points: [Point] = []
        for minute in try c.decode([[Double]].self, forKey: .minutes) where minute.count == 2 {
            if minute[0] - last > 180, !points.isEmpty { run += 1 }
            last = minute[0]
            points.append(Point(at: date(last), celsius: minute[1], run: run))
        }
        self.points = points
    }
}

/// The way to it; a stand-in in the tests. Throws when it can't be reached.
@MainActor public protocol ProofingLink: AnyObject {
    func reading() async throws -> ProofingReading
}

/// Found on the home network, on the Mac or the Pi: whichever has the dock.
@MainActor public final class NetworkProofing: ProofingLink {
    private let page = NetworkPage(type: "_proofing-box._tcp.", key: "page")

    public init() {}

    public func reading() async throws -> ProofingReading {
        try await JSONDecoder().decode(ProofingReading.self, from: page.get("temperature.json"))
    }
}

@MainActor public final class ProofingBox: ObservableObject {
    /// The newest; kept while the box is out of reach, for its graph.
    @Published public private(set) var reading: ProofingReading?
    @Published public private(set) var isFound = false

    private var seen: Date?
    /// Out of reach for less than this is a gap in the Wi-Fi.
    static let keptS = 15.0

    private let link: ProofingLink

    public init(link: ProofingLink) { self.link = link }

    /// Asks again and again, until the task is cancelled.
    public func follow() async {
        while !Task.isCancelled {
            await refresh()
            try? await Task.sleep(for: .seconds(isFound ? 5 : 2))
        }
    }

    public func refresh(now: @autoclosure () -> Date = .now) async {
        do {
            reading = try await link.reading()
            isFound = true
            seen = now()
        } catch {
            if seen.map({ now().timeIntervalSince($0) > Self.keptS }) ?? true { isFound = false }
        }
    }
}
