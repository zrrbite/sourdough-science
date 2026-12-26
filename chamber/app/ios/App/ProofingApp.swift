import ProofingKit
import SwiftUI

@main struct ProofingApp: App {
    @StateObject private var box = ProofingBox(link: NetworkProofing())
    @Environment(\.scenePhase) private var phase

    var body: some Scene {
        WindowGroup {
            ProofingView(box: box)
                .preferredColorScheme(.dark)
                .task(id: phase) { if phase == .active { await box.follow() } }
        }
    }
}
