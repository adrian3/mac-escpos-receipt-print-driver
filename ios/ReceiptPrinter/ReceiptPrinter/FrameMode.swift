import Foundation

enum FrameMode: String, CaseIterable, Identifiable {
    case automatic
    case allFrames
    case firstFrame

    var id: String { rawValue }

    var title: String {
        switch self {
        case .automatic:
            return "Auto"
        case .allFrames:
            return "All"
        case .firstFrame:
            return "First"
        }
    }
}
