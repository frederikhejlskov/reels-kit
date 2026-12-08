// cutout [--test-half] [--prores] <in .mp4|.mov|.png> <out .mov|.png>
// Apple Vision foreground instances and person segmentation. Video out: HEVC with alpha (or ProRes
// 4444 with --prores, used for both editors), person opaque, background clear, same size and
// frame times, no audio. Picture out: PNG with alpha. Exit 3 when no frame
// holds a person. --test-half (tests only) keeps the left half below the
// top quarter and clears the rest, with no Vision call.
import AVFoundation
import CoreImage
import Foundation
import Vision
import VideoToolbox

func fail(_ m: String, _ code: Int32 = 1) -> Never {
  FileHandle.standardError.write("cutout: \(m)\n".data(using: .utf8)!)
  exit(code)
}

var args = Array(CommandLine.arguments.dropFirst())
let alphaPipe = args.first == "--alpha-pipe"
if alphaPipe { args.removeFirst() }
let testHalf = args.first == "--test-half"
if testHalf { args.removeFirst() }
let prores = args.first == "--prores"
if prores { args.removeFirst() }
guard args.count == 2 else { fail("usage: cutout [--test-half] [--prores] in out", 2) }
let inURL = URL(fileURLWithPath: args[0]), outURL = URL(fileURLWithPath: args[1])

// Vision's soft mask leaves the body 232-241 of 255, so text behind shows
// through skin. Stretch: below LOW clear, above HIGH opaque.
let LOW: CGFloat = 0.1, HIGH: CGFloat = 0.85
let req = VNGeneratePersonSegmentationRequest()
req.qualityLevel = .accurate   // .fast cuts faces; .balanced softens hair
req.outputPixelFormat = kCVPixelFormatType_OneComponent8
let ctx = CIContext(options: [.workingColorSpace: NSNull()])  // no colour change

func hasPerson(_ m: CVPixelBuffer) -> Bool {
  CVPixelBufferLockBaseAddress(m, .readOnly); defer { CVPixelBufferUnlockBaseAddress(m, .readOnly) }
  let w = CVPixelBufferGetWidth(m), h = CVPixelBufferGetHeight(m), row = CVPixelBufferGetBytesPerRow(m)
  guard let base = CVPixelBufferGetBaseAddress(m)?.assumingMemoryBound(to: UInt8.self) else { return false }
  var count = 0
  for y in stride(from: 0, to: h, by: 2) {
    let p = base + y * row
    if CVPixelBufferGetPixelFormatType(m) == kCVPixelFormatType_OneComponent32Float {
      let f = UnsafeRawPointer(p).assumingMemoryBound(to: Float32.self)
      for x in stride(from: 0, to: w, by: 2) where f[x] > 0.8 { count += 1 }
    } else {
      for x in stride(from: 0, to: w, by: 2) where p[x] > 200 { count += 1 }
    }
  }
  return count * 4 > w * h / 200  // over half a percent of the frame
}

func personInstances(_ observation: VNInstanceMaskObservation, _ person: CVPixelBuffer) -> IndexSet? {
  let instances = observation.instanceMask
  guard CVPixelBufferGetPixelFormatType(instances) == kCVPixelFormatType_OneComponent8,
        CVPixelBufferGetPixelFormatType(person) == kCVPixelFormatType_OneComponent8 else {
    return nil
  }
  guard CVPixelBufferLockBaseAddress(instances, .readOnly) == kCVReturnSuccess else { return nil }
  defer { CVPixelBufferUnlockBaseAddress(instances, .readOnly) }
  guard CVPixelBufferLockBaseAddress(person, .readOnly) == kCVReturnSuccess else { return nil }
  defer { CVPixelBufferUnlockBaseAddress(person, .readOnly) }
  guard let ib = CVPixelBufferGetBaseAddress(instances)?.assumingMemoryBound(to: UInt8.self),
        let pb = CVPixelBufferGetBaseAddress(person)?.assumingMemoryBound(to: UInt8.self) else { return nil }
  let iw = CVPixelBufferGetWidth(instances), ih = CVPixelBufferGetHeight(instances)
  let pw = CVPixelBufferGetWidth(person), ph = CVPixelBufferGetHeight(person)
  let ir = CVPixelBufferGetBytesPerRow(instances), pr = CVPixelBufferGetBytesPerRow(person)
  var total = [Int](repeating: 0, count: 256), covered = total
  for y in 0..<ih {
    let py = min((2 * y + 1) * ph / (2 * ih), ph - 1)
    for x in 0..<iw {
      let id = Int(ib[y * ir + x])
      if id == 0 { continue }
      let px = min((2 * x + 1) * pw / (2 * iw), pw - 1)
      total[id] += 1
      if CGFloat(pb[py * pr + px]) / 255 > LOW { covered[id] += 1 }
    }
  }
  // Count person values above LOW: dark bodies can have weak mask values.
  // Keep an instance when at least half its pixels count as person, excluding
  // separate foreground objects such as a laptop beside a hand.
  var kept = IndexSet()
  for id in observation.allInstances where id < total.count && total[id] > 0 {
    if covered[id] * 2 >= total[id] { kept.insert(id) }
  }
  return kept
}

// Returns the cut-out picture and whether a person was found.
func cut(_ img: CIImage, _ px: CVPixelBuffer) -> (CIImage, Bool) {
  if testHalf {
    let e = img.extent
    return (img.cropped(to: CGRect(x: e.minX, y: e.minY, width: e.width / 2, height: e.height * 0.75))
      .composited(over: CIImage(color: .clear).cropped(to: e)), true)
  }
  let handler = VNImageRequestHandler(cvPixelBuffer: px, options: [:])
  let foreground = VNGenerateForegroundInstanceMaskRequest()
  do { try handler.perform([req]) } catch { fail("vision: \(error)") }
  guard let person = req.results?.first?.pixelBuffer else { fail("no mask") }
  var m = person, usePerson = true
  if (try? handler.perform([foreground])) != nil,
     let observation = foreground.results?.first,
     let kept = personInstances(observation, person), !kept.isEmpty,
     let lift = try? observation.generateScaledMaskForImage(forInstances: kept, from: handler) {
    m = lift
    usePerson = false
  }
  let e = img.extent, gain = 1 / (HIGH - LOW)
  var mask = CIImage(cvPixelBuffer: m)
    .transformed(by: CGAffineTransform(scaleX: e.width / CGFloat(CVPixelBufferGetWidth(m)),
                                       y: e.height / CGFloat(CVPixelBufferGetHeight(m))))
  if usePerson {
    mask = mask.applyingFilter("CIColorMatrix", parameters: [
      "inputRVector": CIVector(x: gain, y: 0, z: 0, w: 0),
      "inputGVector": CIVector(x: 0, y: gain, z: 0, w: 0),
      "inputBVector": CIVector(x: 0, y: 0, z: gain, w: 0),
      "inputBiasVector": CIVector(x: -LOW * gain, y: -LOW * gain, z: -LOW * gain, w: 0)])
    .applyingFilter("CIColorClamp")
  }
  let clear = CIImage(color: .clear).cropped(to: e)
  let out = img.applyingFilter("CIBlendWithMask", parameters: [
    kCIInputBackgroundImageKey: clear, kCIInputMaskImageKey: mask])
  return (out, hasPerson(m))
}

let ext = outURL.pathExtension.lowercased()
if ext == "png" {
  guard let img = CIImage(contentsOf: inURL) else { fail("cannot read \(inURL.path)") }
  let width = Int(img.extent.width), height = Int(img.extent.height)
  var picture: CVPixelBuffer?
  guard CVPixelBufferCreate(nil, width, height, kCVPixelFormatType_32BGRA,
                            [kCVPixelBufferIOSurfacePropertiesKey: [:]] as CFDictionary,
                            &picture) == kCVReturnSuccess, let px = picture else { fail("no buffer") }
  let normalized = img.transformed(by: CGAffineTransform(translationX: -img.extent.minX,
                                                        y: -img.extent.minY))
  ctx.render(normalized, to: px, bounds: CGRect(x: 0, y: 0, width: width, height: height), colorSpace: nil)
  let (out, found) = cut(img, px)
  guard found else { print("NO PERSON"); exit(3) }
  // Bitmap row zero is the top of the saved picture.
  var pixels = [UInt8](repeating: 0, count: width * height * 4)
  let image = out.transformed(by: CGAffineTransform(translationX: -out.extent.minX,
    y: -out.extent.minY))
  ctx.render(image, toBitmap: &pixels, rowBytes: width * 4,
             bounds: CGRect(x: 0, y: 0, width: width, height: height),
             format: .RGBA8, colorSpace: img.colorSpace ?? CGColorSpace(name: CGColorSpace.sRGB)!)
  // A row needs at least 0.5% opaque pixels to ignore stray specks.
  guard let top = (0..<height).first(where: { y in
    var count = 0
    for x in 0..<width where pixels[(y * width + x) * 4 + 3] > 128 {
      count += 1
    }
    return count * 200 >= width
  }) else { fail("person mask has no opaque row") }
  do {
    try ctx.writePNGRepresentation(of: out, to: outURL, format: .RGBA8,
                                   colorSpace: img.colorSpace ?? CGColorSpace(name: CGColorSpace.sRGB)!)
  } catch { fail("write: \(error)") }
  print("made \(outURL.path)")
  print(String(format: "top %.3f", Double(top) / Double(height)))
  exit(0)
}
guard ext == "mov" else { fail("out must be .mov or .png", 2) }

let asset = AVURLAsset(url: inURL)
let sem = DispatchSemaphore(value: 0)
var track: AVAssetTrack?
Task { track = try? await asset.loadTracks(withMediaType: .video).first; sem.signal() }
sem.wait()
guard let vt = track else { fail("no video track") }
let w = Int(vt.naturalSize.width), h = Int(vt.naturalSize.height)
let timeScale = vt.naturalTimeScale
guard timeScale > 0 else { fail("invalid video time scale") }
guard let reader = try? AVAssetReader(asset: asset) else { fail("cannot read") }
let rout = AVAssetReaderTrackOutput(track: vt, outputSettings: [
  kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_32BGRA])
rout.alwaysCopiesSampleData = false
reader.add(rout)
let part = outURL.deletingLastPathComponent()
  .appendingPathComponent(".\(outURL.lastPathComponent).partial.mov")
try? FileManager.default.removeItem(at: part)
guard let writer = try? AVAssetWriter(outputURL: part, fileType: .mov) else { fail("cannot write") }
writer.movieTimeScale = timeScale
var settings: [String: Any] = [
  AVVideoWidthKey: w, AVVideoHeightKey: h,
  AVVideoColorPropertiesKey: [AVVideoColorPrimariesKey: AVVideoColorPrimaries_ITU_R_709_2,
    AVVideoTransferFunctionKey: AVVideoTransferFunction_ITU_R_709_2,
    AVVideoYCbCrMatrixKey: AVVideoYCbCrMatrix_ITU_R_709_2]]
if prores {
  settings[AVVideoCodecKey] = AVVideoCodecType.proRes4444
} else {
  settings[AVVideoCodecKey] = AVVideoCodecType.hevcWithAlpha
  settings[AVVideoCompressionPropertiesKey] = [
    kVTCompressionPropertyKey_TargetQualityForAlpha as String: 0.9,
    kVTCompressionPropertyKey_AlphaChannelMode as String: kVTAlphaChannelMode_StraightAlpha,
    AVVideoAverageBitRateKey: 20_000_000]
}
let win = AVAssetWriterInput(mediaType: .video, outputSettings: settings)
win.mediaTimeScale = timeScale
win.expectsMediaDataInRealTime = false
let adaptor = AVAssetWriterInputPixelBufferAdaptor(assetWriterInput: win,
  sourcePixelBufferAttributes: [kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_32BGRA,
    kCVPixelBufferWidthKey as String: w, kCVPixelBufferHeightKey as String: h])
guard writer.canAdd(win) else { fail("writer refuses settings") }
writer.add(win)
guard reader.startReading(), writer.startWriting() else { fail("start: \(String(describing: writer.error ?? reader.error))") }
var started = false, frames = 0, found = 0
while let sb = rout.copyNextSampleBuffer() {
  autoreleasepool {
  guard let px = CMSampleBufferGetImageBuffer(sb) else { return }
  let pts = CMSampleBufferGetPresentationTimeStamp(sb)
  if !started { writer.startSession(atSourceTime: pts); started = true }
  let img: CIImage
  let person: Bool
  if alphaPipe {
    // Read one alpha plane per video frame. The input samples retain their PTS.
    let need = w * h
    var bytes = Data()
    while bytes.count < need {
      let chunk = FileHandle.standardInput.readData(ofLength: need - bytes.count)
      if chunk.isEmpty { fail("matte ended before the video") }
      bytes.append(chunk)
    }
    var plane: CVPixelBuffer?
    guard CVPixelBufferCreate(nil, w, h, kCVPixelFormatType_OneComponent8,
      [kCVPixelBufferIOSurfacePropertiesKey: [:]] as CFDictionary, &plane) == kCVReturnSuccess,
      let mask = plane else { fail("no mask buffer") }
    CVPixelBufferLockBaseAddress(mask, [])
    guard let base = CVPixelBufferGetBaseAddress(mask) else { fail("no mask pixels") }
    let stride = CVPixelBufferGetBytesPerRow(mask)
    bytes.withUnsafeBytes { raw in
      guard let source = raw.baseAddress else { return }
      for y in 0..<h { memcpy(base.advanced(by: y * stride), source.advanced(by: y * w), w) }
    }
    CVPixelBufferUnlockBaseAddress(mask, [])
    let original = CIImage(cvPixelBuffer: px)
    img = original.applyingFilter("CIBlendWithMask", parameters: [
      kCIInputBackgroundImageKey: CIImage(color: .clear).cropped(to: original.extent),
      kCIInputMaskImageKey: CIImage(cvPixelBuffer: mask)])
    person = true
  } else {
    (img, person) = cut(CIImage(cvPixelBuffer: px), px)
  }
  if person { found += 1 }
  while !win.isReadyForMoreMediaData { usleep(1000) }
  var ob: CVPixelBuffer?
  guard let pool = adaptor.pixelBufferPool else { fail("no pool: \(String(describing: writer.error))") }
  CVPixelBufferPoolCreatePixelBuffer(nil, pool, &ob)
  guard let o = ob else { fail("no buffer") }
  ctx.render(img.unpremultiplyingAlpha(), to: o, bounds: img.extent, colorSpace: nil)
  guard adaptor.append(o, withPresentationTime: pts) else { fail("append: \(String(describing: writer.error))") }
  frames += 1
  }
}
if alphaPipe && !FileHandle.standardInput.readData(ofLength: 1).isEmpty { fail("matte has extra frames") }
guard reader.status == .completed else {
  writer.cancelWriting()
  try? FileManager.default.removeItem(at: part)
  fail("read: \(String(describing: reader.error))")
}
win.markAsFinished()
writer.finishWriting { sem.signal() }
sem.wait()
guard writer.status == .completed else { try? FileManager.default.removeItem(at: part); fail("finish: \(String(describing: writer.error))") }
guard found > 0 else { try? FileManager.default.removeItem(at: part); print("NO PERSON"); exit(3) }
try? FileManager.default.removeItem(at: outURL)
do { try FileManager.default.moveItem(at: part, to: outURL) } catch { fail("rename: \(error)") }
print("made \(outURL.path): \(frames) frames, person in \(found)")
