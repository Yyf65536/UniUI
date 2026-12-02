// Method-blind local OCR for both reference and candidate screenshots.
// Same parameters on both sides; never read DSL, prompts, scores or custom words.
import Foundation
import Vision
import ImageIO
import CryptoKit

enum EvaluationError: Error { case usage, exists, image, languages }
func pixelBox(_ value: CGRect, _ width: Int, _ height: Int) -> [Double] {
    [Double(value.minX) * Double(width), Double(1-value.maxY) * Double(height),
     Double(value.width) * Double(width), Double(value.height) * Double(height)]
}
do {
    guard CommandLine.arguments.count == 3 else { throw EvaluationError.usage }
    let input = URL(fileURLWithPath: CommandLine.arguments[1])
    let output = URL(fileURLWithPath: CommandLine.arguments[2])
    guard !FileManager.default.fileExists(atPath: output.path) else { throw EvaluationError.exists }
    let bytes = try Data(contentsOf: input)
    guard let source = CGImageSourceCreateWithData(bytes as CFData, nil),
          let image = CGImageSourceCreateImageAtIndex(source, 0, nil) else { throw EvaluationError.image }
    let request = VNRecognizeTextRequest()
    request.revision = VNRecognizeTextRequestRevision3
    request.recognitionLevel = .accurate
    request.usesLanguageCorrection = false
    request.customWords = []
    request.minimumTextHeight = 0
    request.automaticallyDetectsLanguage = false
    let languages = try request.supportedRecognitionLanguages()
    guard languages.contains("zh-Hans"), languages.contains("en-US") else { throw EvaluationError.languages }
    request.recognitionLanguages = ["zh-Hans", "en-US"]
    let began = Date()
    try VNImageRequestHandler(cgImage: image, orientation: .up, options: [:]).perform([request])
    var rows: [[String: Any]] = []
    for (index, observation) in (request.results ?? []).enumerated() {
        guard let text = observation.topCandidates(1).first else { continue }
        rows.append(["id": "e\(index+1)", "text": text.string,
                     "confidence": Double(text.confidence),
                     "box": pixelBox(observation.boundingBox, image.width, image.height)])
    }
    let result: [String: Any] = [
        "schema": "apple-vision-blind-ui-eval-v1", "image": input.path,
        "image_sha256": SHA256.hash(data: bytes).map { String(format: "%02x", $0) }.joined(),
        "canvas": [image.width, image.height], "observations": rows,
        "os": ProcessInfo.processInfo.operatingSystemVersionString,
        "revision": request.revision, "languages": request.recognitionLanguages,
        "recognition_level": "accurate", "language_correction": false,
        "custom_words": [], "minimum_text_height": 0, "auto_language": false,
        "elapsed_seconds": Date().timeIntervalSince(began),
        "limitations": "Exploratory symmetric OCR, not human ground truth; boxes and line segmentation approximate."
    ]
    try JSONSerialization.data(withJSONObject: result, options: [.prettyPrinted,.sortedKeys])
        .write(to: output, options: .atomic)
} catch {
    FileHandle.standardError.write(Data("Evaluation OCR failed: \(error)\n".utf8))
    exit(1)
}
