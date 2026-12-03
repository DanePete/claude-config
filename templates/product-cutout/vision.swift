// Apple Vision subject detection (same engine as Photos "Lift Subject").
// Usage: vision IN_FILE OUT_DIR
// Writes OUT_DIR/<name>_<i>.png: one full-resolution greyscale mask per instance.
import CoreImage
import Foundation
import Vision

let args = CommandLine.arguments
let inURL = URL(fileURLWithPath: args[1])
let outDir = URL(fileURLWithPath: args[2], isDirectory: true)
try FileManager.default.createDirectory(at: outDir, withIntermediateDirectories: true)
let stem = inURL.deletingPathExtension().lastPathComponent

let handler = VNImageRequestHandler(url: inURL)
let request = VNGenerateForegroundInstanceMaskRequest()
try handler.perform([request])
guard let obs = request.results?.first else { exit(0) }

let ctx = CIContext()
for i in obs.allInstances {
    let buf = try obs.generateScaledMaskForImage(forInstances: IndexSet(integer: i), from: handler)
    let url = outDir.appendingPathComponent("\(stem)_\(i).png")
    try ctx.writePNGRepresentation(of: CIImage(cvPixelBuffer: buf), to: url, format: .L8,
                                   colorSpace: CGColorSpace(name: CGColorSpace.linearGray)!)
    print(url.path)
}
