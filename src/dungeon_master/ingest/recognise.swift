// Local text recognition for ingest-recognise (ADR-0008), with Apple's Vision framework.
//
//   swift recognise.swift <image> [<language> ...]
//
// Prints one line per recognised line of text: x, y, width, height and the text,
// separated by tabs. Positions are fractions of the image, from its top left.
// The order is Vision's; ingest-recognise puts the lines into reading order.

import AppKit
import Foundation
import Vision

let arguments = CommandLine.arguments
guard arguments.count >= 2 else {
    FileHandle.standardError.write("usage: recognise.swift <image> [<language> ...]\n".data(using: .utf8)!)
    exit(2)
}
guard let image = NSImage(contentsOfFile: arguments[1]),
      let cgImage = image.cgImage(forProposedRect: nil, context: nil, hints: nil) else {
    FileHandle.standardError.write("Cannot read the image \(arguments[1]).\n".data(using: .utf8)!)
    exit(2)
}

let request = VNRecognizeTextRequest()
request.recognitionLevel = .accurate
request.usesLanguageCorrection = true
let languages = Array(arguments.dropFirst(2))
if languages.isEmpty {
    request.automaticallyDetectsLanguage = true
} else {
    request.recognitionLanguages = languages
}

do {
    try VNImageRequestHandler(cgImage: cgImage).perform([request])
} catch {
    FileHandle.standardError.write("Text recognition failed: \(error)\n".data(using: .utf8)!)
    exit(1)
}

for observation in request.results ?? [] {
    guard let best = observation.topCandidates(1).first else { continue }
    let box = observation.boundingBox  // Vision measures from the bottom left.
    let text = best.string.replacingOccurrences(of: "\t", with: " ")
    print(String(format: "%.4f\t%.4f\t%.4f\t%.4f\t%@", box.minX, 1 - box.maxY, box.width, box.height, text))
}
