// film IN.mov OUT.png FROM_Y : the middle column of every thirtieth of a second, side by side, and when it changed below FROM_Y (a part of the height).
import AVFoundation
import CoreGraphics
import ImageIO
import UniformTypeIdentifiers

let a = CommandLine.arguments
let asset = AVURLAsset(url: URL(fileURLWithPath: a[1])), from = Double(a[3])!
let pick = AVAssetImageGenerator(asset: asset)
pick.requestedTimeToleranceBefore = .zero
pick.requestedTimeToleranceAfter = .zero
let seconds = CMTimeGetSeconds(asset.duration), step = 1.0 / 30, count = Int(seconds / step), high = 852
print("film of \(String(format: "%.1f", seconds)) s")
let space = CGColorSpaceCreateDeviceRGB(), kind = CGImageAlphaInfo.premultipliedLast.rawValue
let strip = CGContext(data: nil, width: max(count, 1), height: high, bitsPerComponent: 8, bytesPerRow: 0, space: space, bitmapInfo: kind)!
var last: [UInt8]? = nil, moves: [(Double, Double)] = []
for i in 0..<count {
    let at = Double(i) * step
    guard let frame = try? pick.copyCGImage(at: CMTime(seconds: at, preferredTimescale: 600), actualTime: nil),
        let column = frame.cropping(to: CGRect(x: frame.width / 2, y: 0, width: 1, height: frame.height)) else { continue }
    strip.draw(column, in: CGRect(x: i, y: 0, width: 1, height: high))
    var points = [UInt8](repeating: 0, count: high * 4)
    points.withUnsafeMutableBytes { room in
        CGContext(data: room.baseAddress, width: 1, height: high, bitsPerComponent: 8, bytesPerRow: 4, space: space, bitmapInfo: kind)!.draw(column, in: CGRect(x: 0, y: 0, width: 1, height: high))
    }
    let part = Array(points[(Int(Double(high) * from) * 4)...])
    if let before = last {
        let apart = zip(before, part).reduce(0.0) { $0 + abs(Double($1.0) - Double($1.1)) } / Double(part.count)
        if apart > 1.5 { if let end = moves.last, at - end.1 < 0.15 { moves[moves.count - 1].1 = at } else { moves.append((at, at)) } }
    }
    last = part
}
print("changes below \(Int(Double(high) * from)): \(moves.map { "\(String(format: "%.2f", $0.0))-\(String(format: "%.2f", $0.1))" })")
let file = CGImageDestinationCreateWithURL(URL(fileURLWithPath: a[2]) as CFURL, UTType.png.identifier as CFString, 1, nil)!
CGImageDestinationAddImage(file, strip.makeImage()!, nil)
CGImageDestinationFinalize(file)
