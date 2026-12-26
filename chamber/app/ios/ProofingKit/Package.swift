// swift-tools-version:5.9
import PackageDescription

// The whole app but its entry point: it builds on the Mac too, so it is
// tested, and its screen drawn, without a phone.
let package = Package(
    name: "ProofingKit",
    platforms: [.iOS("18.0"), .macOS(.v14)],
    products: [.library(name: "ProofingKit", targets: ["ProofingKit"])],
    targets: [
        .target(name: "ProofingKit"),
        .testTarget(name: "ProofingKitTests", dependencies: ["ProofingKit"]),
    ]
)
