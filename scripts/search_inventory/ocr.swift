import Vision
import AppKit
// usage: ocr <png>... ; writes <png minus .png>.ocr.txt, lines top-to-bottom
for path in CommandLine.arguments.dropFirst() {
    guard let img = NSImage(contentsOfFile: path),
          let cg = img.cgImage(forProposedRect: nil, context: nil, hints: nil) else { print("bad", path); continue }
    let req = VNRecognizeTextRequest()
    req.recognitionLevel = .accurate
    req.recognitionLanguages = ["ar-SA"]
    req.usesLanguageCorrection = true
    try VNImageRequestHandler(cgImage: cg).perform([req])
    let obs = (req.results ?? []).sorted { a, b in
        let dy = a.boundingBox.midY - b.boundingBox.midY
        if abs(dy) > 0.01 { return dy > 0 }
        return a.boundingBox.minX > b.boundingBox.minX   // RTL
    }
    let text = obs.compactMap { $0.topCandidates(1).first?.string }.joined(separator: "\n")
    try text.write(toFile: path.replacingOccurrences(of: ".png", with: ".ocr.txt"), atomically: true, encoding: .utf8)
    print("ok", path, obs.count)
}
