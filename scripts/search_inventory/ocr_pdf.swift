// OCR every page of a PDF with Apple Vision (Arabic) and write JSON: {"pages": ["text of page 1", ...]}.
// usage: ocr_pdf <in.pdf> <out.json> [dpi]
// Writes to <out.json>.part first, so an interrupted run leaves no half file.
import Foundation
import PDFKit
import Vision

let args = CommandLine.arguments
guard args.count >= 3, let doc = PDFDocument(url: URL(fileURLWithPath: args[1])) else {
    FileHandle.standardError.write("usage: ocr_pdf in.pdf out.json [dpi]\n".data(using: .utf8)!); exit(2)
}
let dpi = args.count > 3 ? Double(args[3])! : 300
let scale = dpi / 72

func render(_ page: PDFPage) -> CGImage? {
    let box = page.bounds(for: .mediaBox)
    let w = Int(box.width * scale), h = Int(box.height * scale)
    guard let ctx = CGContext(data: nil, width: w, height: h, bitsPerComponent: 8, bytesPerRow: 0,
                              space: CGColorSpaceCreateDeviceRGB(),
                              bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue) else { return nil }
    ctx.setFillColor(CGColor(red: 1, green: 1, blue: 1, alpha: 1))
    ctx.fill(CGRect(x: 0, y: 0, width: w, height: h))
    ctx.scaleBy(x: scale, y: scale)
    ctx.translateBy(x: -box.minX, y: -box.minY)
    page.draw(with: .mediaBox, to: ctx)
    return ctx.makeImage()
}

func ocr(_ img: CGImage) throws -> String {
    let req = VNRecognizeTextRequest()
    req.recognitionLevel = .accurate
    req.recognitionLanguages = ["ar-SA"]
    req.usesLanguageCorrection = true
    try VNImageRequestHandler(cgImage: img).perform([req])
    let obs = (req.results ?? []).sorted { a, b in
        let dy = a.boundingBox.midY - b.boundingBox.midY
        if abs(dy) > 0.01 { return dy > 0 }
        return a.boundingBox.minX > b.boundingBox.minX  // right to left
    }
    return obs.compactMap { $0.topCandidates(1).first?.string }.joined(separator: "\n")
}

var pages: [String] = []
for i in 0..<doc.pageCount {
    autoreleasepool {
        if let p = doc.page(at: i), let img = render(p), let t = try? ocr(img) { pages.append(t) } else { pages.append("") }
    }
}
let data = try JSONSerialization.data(withJSONObject: ["pages": pages], options: [])
let out = URL(fileURLWithPath: args[2])
try data.write(to: URL(fileURLWithPath: args[2] + ".part"))
_ = try? FileManager.default.removeItem(at: out)
try FileManager.default.moveItem(at: URL(fileURLWithPath: args[2] + ".part"), to: out)
print("ok", args[1], pages.count)
