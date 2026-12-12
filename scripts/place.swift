// Retain image_gen's paint on the original photo. Positions use percentages from the top left.
import Foundation
import CoreGraphics
import ImageIO
import Vision
import CoreVideo

func stop(_ message: String) -> Never {
    FileHandle.standardError.write(Data((message + "\n").utf8))
    exit(1)
}

let usage = "swift place.swift photo generated out.png [--ink [--white] | --box x,y,w,h] [--behind] [--only area] [--keep area]"
var args = CommandLine.arguments
func flag(_ name: String) -> Bool {
    guard let index = args.dropFirst(4).firstIndex(of: name) else { return false }
    args.remove(at: index)
    return true
}
let behind = flag("--behind"), extract = flag("--ink"), white = flag("--white")
if white && !extract { stop(usage) }
guard args.count >= 4, args.count.isMultiple(of: 2) else { stop(usage) }
let output = URL(fileURLWithPath: args[3])
guard output.pathExtension.lowercased() == "png",
      !FileManager.default.fileExists(atPath: output.path) else { stop("请指定新的 PNG 文件，原文件不会被覆盖。") }

func load(_ path: String) -> CGImage {
    guard let src = CGImageSourceCreateWithURL(URL(fileURLWithPath: path) as CFURL, nil),
          let props = CGImageSourceCopyPropertiesAtIndex(src, 0, nil) as? [CFString: Any],
          let w = props[kCGImagePropertyPixelWidth] as? Int,
          let h = props[kCGImagePropertyPixelHeight] as? Int else { stop("无法打开图片 \(path)") }
    let orientation = props[kCGImagePropertyOrientation] as? Int ?? 1
    if orientation == 1, let raw = CGImageSourceCreateImageAtIndex(src, 0, nil) { return raw }
    let opts: [CFString: Any] = [
        kCGImageSourceCreateThumbnailFromImageAlways: true,
        kCGImageSourceCreateThumbnailWithTransform: true,
        kCGImageSourceThumbnailMaxPixelSize: max(w, h)
    ]
    guard let upright = CGImageSourceCreateThumbnailAtIndex(src, 0, opts as CFDictionary)
        else { stop("无法读取照片方向 \(path)") }
    return upright
}

func canvas(_ w: Int, _ h: Int, _ space: CGColorSpace) -> CGContext {
    let info = CGBitmapInfo.byteOrder32Big.rawValue | CGImageAlphaInfo.premultipliedLast.rawValue
    guard let ctx = CGContext(data: nil, width: w, height: h, bitsPerComponent: 8,
                              bytesPerRow: 4*w, space: space, bitmapInfo: info)
        else { stop("无法创建图层。请检查图片大小和颜色空间。") }
    return ctx
}

// The alpha scan detects flat backgrounds and trims transparent padding for a single sticker.
func visibleBounds(_ ctx: CGContext, threshold: UInt8, checkBackground: Bool = false) -> CGRect {
    let w = ctx.width, h = ctx.height
    let pixels = ctx.data!.assumingMemoryBound(to: UInt8.self)
    var left = w, right = -1, top = h, bottom = -1, clear = 0
    for y in 0..<h {
        let row = pixels + y * ctx.bytesPerRow
        for x in 0..<w {
            let a = row[4*x+3]
            if a == 0 { clear += 1 }
            if a <= threshold {
                // Exclude stray near-transparent color left in an otherwise clear layer.
                if !checkBackground && a > 0 {
                    for k in 0..<4 { row[4*x+k] = 0 }
                }
                continue
            }
            left = min(left, x)
            right = max(right, x)
            top = min(top, y)
            bottom = max(bottom, y)
        }
    }
    if checkBackground && clear < max(1, w*h/100) { stop("素材缺少透明背景。请用生图工具重新生成透明层。") }
    guard right >= left else { stop("没有可见素材。请检查透明层、保护区或落点。") }
    return CGRect(x: left, y: top, width: right-left+1, height: bottom-top+1)
}

let photo = load(args[1])
let w = photo.width, h = photo.height
let whole = CGRect(x: 0, y: 0, width: w, height: h)
let sx = CGFloat(w) / 100, sy = CGFloat(h) / 100
let space = photo.colorSpace.flatMap { $0.model == .rgb ? $0 : nil } ?? CGColorSpace(name: CGColorSpace.sRGB)!
let layer = canvas(w, h, space)
let merged = canvas(w, h, space)
merged.draw(photo, in: whole)
let allowed = CGMutablePath()
var box: CGRect?

func rectangle(_ v: [CGFloat]) -> CGRect {
    guard v.count == 4, v[2] > 0, v[3] > 0, v[0]+v[2] <= 100.000001, v[1]+v[3] <= 100.000001
        else { stop("矩形使用 x,y,宽,高 的百分数，且必须位于画面内。") }
    return CGRect(x: v[0]*sx, y: (100-v[1]-v[3])*sy, width: v[2]*sx, height: v[3]*sy)
}

for i in stride(from: 4, to: args.count, by: 2) {
    let v = args[i+1].split(separator: ",", omittingEmptySubsequences: false).map { token -> CGFloat in
        guard let n = Double(token), n.isFinite, 0...100 ~= n else { stop("坐标必须是 0 到 100 的数值。") }
        return CGFloat(n)
    }
    switch args[i] {
    case "--box":
        guard box == nil else { stop("每层只能指定一个落点。") }
        box = rectangle(v)
    case "--keep", "--only":
        let path = CGMutablePath()
        if v.count == 4 { path.addRect(rectangle(v)) }
        else {
            guard v.count >= 6, v.count.isMultiple(of: 2) else { stop(usage) }
            path.move(to: CGPoint(x: v[0]*sx, y: (100-v[1])*sy))
            for k in stride(from: 2, to: v.count, by: 2) {
                path.addLine(to: CGPoint(x: v[k]*sx, y: (100-v[k+1])*sy))
            }
            path.closeSubpath()
        }
        if args[i] == "--only" { allowed.addPath(path) }
        else {
            // Intersect successive clips so overlapping protected areas stay untouched.
            path.addRect(whole)
            layer.addPath(path)
            layer.clip(using: .evenOdd)
        }
    default: stop(usage)
    }
}
if !allowed.isEmpty { layer.addPath(allowed); layer.clip() }

// For registered edits with vivid pigment on a quieter background. This cannot
// recover similar-colored art or repair pose/camera changes. Inspect before use.
func retainPaint(_ input: CGImage) {
    guard box == nil, !allowed.isEmpty else { stop("--ink 需要 --only 标明涂鸦范围，不能同时使用 --box。") }
    let ratio = CGFloat(input.width) / CGFloat(input.height) * CGFloat(h) / CGFloat(w)
    guard abs(ratio-1) <= 0.012 else { stop("原图和成图构图不一致，请用原比例重新生成。") }
    layer.draw(input, in: whole)
    let src = merged.data!.assumingMemoryBound(to: UInt8.self)
    let dst = layer.data!.assumingMemoryBound(to: UInt8.self)
    var mask = [UInt8](repeating: 0, count: w*h)
    for j in 0..<(w*h) {
        let p = j*4
        if dst[p+3] < 128 { continue }
        let lo = Int(min(dst[p], dst[p+1], dst[p+2]))
        let hi = Int(max(dst[p], dst[p+1], dst[p+2]))
        let oldLo = Int(min(src[p], src[p+1], src[p+2]))
        let oldHi = Int(max(src[p], src[p+1], src[p+2]))
        let chroma = hi-lo
        let gain = chroma - (oldHi-oldLo)
        let color = min((chroma-31)*8, (gain-11)*10, (hi-70)*6)
        let chalk = white ? min((lo-132)*5, (lo-oldLo-35)*5) : 0
        mask[j] = UInt8(clamping: max(color, chalk))
    }
    // Preserve antialiased edges of the generated strokes, inside the allowed area.
    for y in 0..<h {
        for x in 0..<w {
            let j = y*w+x, p = 4*j
            if dst[p+3] == 0 { continue }
            var weight = Int(mask[j])
            if weight < 255 && x > 0 && x < w-1 && y > 0 && y < h-1 {
                let neighbor = max(mask[j-1], mask[j+1], mask[j-w], mask[j+w])
                weight = max(weight, Int(neighbor)*2/3)
            }
            if weight < 255 {
                for k in 0..<4 { dst[p+k] = UInt8(Int(dst[p+k])*weight/255) }
            }
        }
    }
}

func place() {
    let input = load(args[2])
    layer.interpolationQuality = .high
    if extract { retainPaint(input); return }
    let temp = canvas(input.width, input.height, space)
    temp.draw(input, in: CGRect(x: 0, y: 0, width: input.width, height: input.height))
    let bounds = visibleBounds(temp, threshold: 8, checkBackground: true)
    if let box = box {
        guard let trimmed = input.cropping(to: bounds) else { stop("无法读取素材范围。") }
        let scale = min(box.width / bounds.width, box.height / bounds.height)
        let width = bounds.width * scale
        layer.draw(trimmed, in: CGRect(x: box.midX - width/2, y: box.minY,
                                       width: width, height: bounds.height*scale))
    } else {
        let ratio = CGFloat(input.width) / CGFloat(input.height) * CGFloat(h) / CGFloat(w)
        guard (0.9...1.11).contains(ratio) else { stop("整幅素材和原片比例相差过大。请重做同构图透明层或用 --box 放置单个素材。") }
        layer.draw(input, in: whole)
    }
}

// Read a local segmentation mask. Erase ink over the foreground, never edit the base.
@available(macOS 12.0, *)
func protectPeople() throws {
    let request = VNGeneratePersonSegmentationRequest()
    request.qualityLevel = .accurate
    request.outputPixelFormat = kCVPixelFormatType_OneComponent8
    try VNImageRequestHandler(cgImage: photo, orientation: .up).perform([request])
    guard let mask = request.results?.first?.pixelBuffer,
          CVPixelBufferLockBaseAddress(mask, .readOnly) == kCVReturnSuccess
        else { stop("无法读取人像蒙版，请用 --keep 标出轮廓。") }
    defer { CVPixelBufferUnlockBaseAddress(mask, .readOnly) }
    let mw = CVPixelBufferGetWidth(mask), mh = CVPixelBufferGetHeight(mask)
    let pitch = CVPixelBufferGetBytesPerRow(mask)
    let coverage = CVPixelBufferGetBaseAddress(mask)!.assumingMemoryBound(to: UInt8.self)
    let rgba = layer.data!.assumingMemoryBound(to: UInt8.self)
    var found = false
    for y in 0..<h {
        let maskRow = coverage + ((2*y+1)*mh/(2*h)) * pitch
        let row = rgba + y * layer.bytesPerRow
        for x in 0..<w {
            let probability = Int(maskRow[(2*x+1)*mw/(2*w)])
            if probability > 127 { found = true }
            if probability <= 4 || row[4*x+3] == 0 { continue }
            // Keep a narrow soft edge and err on the side of protecting the person.
            let inkWeight = max(0, 64 - probability)
            for k in 0..<4 { row[4*x+k] = UInt8(Int(row[4*x+k]) * inkWeight / 60) }
        }
    }
    if !found { stop("未找到清晰人像，请用 --keep 标出轮廓。") }
}

place()
if behind {
    if #available(macOS 12.0, *) {
        do { try protectPeople() }
        catch { stop("人像分割失败，请用 --keep 标出轮廓。\(error.localizedDescription)") }
    } else { stop("此系统不支持人像分割，请用 --keep 标出轮廓。") }
}
let occupied = visibleBounds(layer, threshold: 5)
guard let ink = layer.makeImage() else { stop("无法读取透明层。") }
merged.draw(ink, in: whole)
let bytes = NSMutableData()
guard let result = merged.makeImage(),
      let destination = CGImageDestinationCreateWithData(bytes, "public.png" as CFString, 1, nil)
    else { stop("无法创建 PNG。") }
CGImageDestinationAddImage(destination, result, nil)
guard CGImageDestinationFinalize(destination) else { stop("PNG 编码失败。") }
func publish(_ data: Data, to path: URL) throws {
    // Keep the final path clear if writing fails, for example on a full disk.
    let scratch = path.deletingLastPathComponent().appendingPathComponent(".\(UUID().uuidString).tmp")
    defer { try? FileManager.default.removeItem(at: scratch) }
    try data.write(to: scratch, options: .withoutOverwriting)
    try FileManager.default.moveItem(at: scratch, to: path)
}
do { try publish(bytes as Data, to: output) }
catch { stop("无法保存新文件 \(error.localizedDescription)") }
print("\(output.path)  \(w)×\(h)  素材范围（左上角像素）\(occupied)")
