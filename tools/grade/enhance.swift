// enhance <frame> <colour table in> <colour table out>
// Apple's auto enhance for the frame, applied to the colour table picture.
import CoreImage
import Foundation

let a = CommandLine.arguments
guard a.count == 4,
      let frame = CIImage(contentsOf: URL(fileURLWithPath: a[1])),
      var table = CIImage(contentsOf: URL(fileURLWithPath: a[2])) else {
  FileHandle.standardError.write("enhance: could not read the pictures\n".data(using: .utf8)!)
  exit(1)
}
for f in frame.autoAdjustmentFilters(options: [.redEye: false]) {
  f.setValue(table, forKey: kCIInputImageKey)
  if let out = f.outputImage { table = out }
}
do {
  try CIContext().writePNGRepresentation(
    of: table, to: URL(fileURLWithPath: a[3]), format: .RGBA8,
    colorSpace: CGColorSpace(name: CGColorSpace.sRGB)!)
} catch {
  FileHandle.standardError.write("enhance: \(error)\n".data(using: .utf8)!)
  exit(1)
}
