import CoreGraphics
import ImageIO
import UIKit

struct PrintJob {
    let rasterFrames: [Data]
    let sourceFrameCount: Int
    let framesToPrint: Int
    let outputWidth: Int
    let outputHeight: Int
}

enum GIFRasterizerError: LocalizedError {
    case invalidImage
    case imageTooLarge
    case couldNotRenderFrame(Int)

    var errorDescription: String? {
        switch self {
        case .invalidImage:
            return "The selected file is not a readable image."
        case .imageTooLarge:
            return "The image is too large for the ESC/POS raster command."
        case .couldNotRenderFrame(let index):
            return "Could not render GIF frame \(index)."
        }
    }
}

enum GIFRasterizer {
    static let maxWidth = 576

    static func previewImage(from data: Data) -> UIImage? {
        guard
            let source = CGImageSourceCreateWithData(data as CFData, nil),
            let frame = CGImageSourceCreateImageAtIndex(source, 0, nil)
        else {
            return nil
        }

        return UIImage(cgImage: frame)
    }

    static func preparePrintJob(
        data: Data,
        mode: FrameMode,
        maxWidth: Int = GIFRasterizer.maxWidth,
        threshold: UInt8 = 128
    ) throws -> PrintJob {
        guard let source = CGImageSourceCreateWithData(data as CFData, nil) else {
            throw GIFRasterizerError.invalidImage
        }

        let frameCount = max(1, CGImageSourceGetCount(source))
        let shouldPrintAllFrames = mode == .allFrames || (mode == .automatic && frameCount > 1)
        let frameIndexes = shouldPrintAllFrames ? Array(0..<frameCount) : [0]

        var rasters: [Data] = []
        var outputHeight = 0

        for index in frameIndexes {
            guard let frame = CGImageSourceCreateImageAtIndex(source, index, nil) else {
                throw GIFRasterizerError.couldNotRenderFrame(index)
            }

            let scaled = renderOnWhite(frame, targetWidth: maxWidth)
            outputHeight = Int(scaled.size.height)
            rasters.append(try rasterCommand(from: scaled, threshold: threshold))
        }

        return PrintJob(
            rasterFrames: rasters,
            sourceFrameCount: frameCount,
            framesToPrint: rasters.count,
            outputWidth: maxWidth,
            outputHeight: outputHeight
        )
    }

    private static func renderOnWhite(_ image: CGImage, targetWidth: Int) -> UIImage {
        let sourceWidth = CGFloat(image.width)
        let sourceHeight = CGFloat(image.height)
        let targetHeight = max(1, Int(round(sourceHeight * (CGFloat(targetWidth) / sourceWidth))))
        let size = CGSize(width: targetWidth, height: targetHeight)
        let format = UIGraphicsImageRendererFormat()
        format.scale = 1
        format.opaque = true

        return UIGraphicsImageRenderer(size: size, format: format).image { context in
            UIColor.white.setFill()
            context.fill(CGRect(origin: .zero, size: size))
            UIImage(cgImage: image).draw(in: CGRect(origin: .zero, size: size))
        }
    }

    private static func rasterCommand(from image: UIImage, threshold: UInt8) throws -> Data {
        guard let cgImage = image.cgImage else {
            throw GIFRasterizerError.invalidImage
        }

        let width = cgImage.width
        let height = cgImage.height
        let widthBytes = (width + 7) / 8

        guard widthBytes <= 65_535, height <= 65_535 else {
            throw GIFRasterizerError.imageTooLarge
        }

        var pixels = [UInt8](repeating: 255, count: width * height * 4)
        guard let context = CGContext(
            data: &pixels,
            width: width,
            height: height,
            bitsPerComponent: 8,
            bytesPerRow: width * 4,
            space: CGColorSpaceCreateDeviceRGB(),
            bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue
        ) else {
            throw GIFRasterizerError.invalidImage
        }

        UIGraphicsPushContext(context)
        UIColor.white.setFill()
        UIRectFill(CGRect(x: 0, y: 0, width: width, height: height))
        UIImage(cgImage: cgImage).draw(in: CGRect(x: 0, y: 0, width: width, height: height))
        UIGraphicsPopContext()

        var raster = Data()
        raster.reserveCapacity(8 + (widthBytes * height))
        raster.append(contentsOf: [0x1d, 0x76, 0x30, 0x00])
        raster.append(UInt8(widthBytes & 0xff))
        raster.append(UInt8((widthBytes >> 8) & 0xff))
        raster.append(UInt8(height & 0xff))
        raster.append(UInt8((height >> 8) & 0xff))

        for y in 0..<height {
            for byteIndex in 0..<widthBytes {
                var value: UInt8 = 0
                for bit in 0..<8 {
                    value <<= 1
                    let x = byteIndex * 8 + bit
                    if x < width {
                        let offset = ((y * width) + x) * 4
                        let red = UInt16(pixels[offset])
                        let green = UInt16(pixels[offset + 1])
                        let blue = UInt16(pixels[offset + 2])
                        let luminance = UInt8((red * 30 + green * 59 + blue * 11) / 100)
                        if luminance < threshold {
                            value |= 1
                        }
                    }
                }
                raster.append(value)
            }
        }

        return raster
    }
}
