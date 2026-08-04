import Foundation

struct DemoGif: Identifiable {
    let id = UUID()
    let fileName: String
    let displayName: String

    var url: URL? {
        let parts = fileName.split(separator: ".", maxSplits: 1).map(String.init)
        guard parts.count == 2 else { return nil }
        return Bundle.main.url(forResource: parts[0], withExtension: parts[1])
    }

    static let all = [
        DemoGif(
            fileName: "greyhound-animation-21-frames-v4.gif",
            displayName: "Greyhound, 21 frames"
        ),
        DemoGif(
            fileName: "golden-eagle-20-frames-371px.gif",
            displayName: "Golden eagle, 20 frames"
        )
    ]
}
