import io
from dataclasses import dataclass

from PIL import Image


MAX_WIDTH = 576


@dataclass
class PreparedPrintJob:
    original_format: str
    original_width: int
    original_height: int
    output_width: int
    output_height: int
    animated: bool
    total_source_frames: int
    frames_to_print: int
    raster_frames: list[bytes]


def _flatten_frame(frame: Image.Image) -> Image.Image:
    if frame.mode in ("RGBA", "LA") or "transparency" in frame.info:
        rgba = frame.convert("RGBA")
        white = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        white.alpha_composite(rgba)
        return white.convert("L")
    return frame.convert("L")


def _scale_frame(image: Image.Image, max_width: int) -> Image.Image:
    if image.width == max_width:
        return image

    ratio = max_width / float(image.width)
    return image.resize((max_width, max(1, round(image.height * ratio))), Image.Resampling.NEAREST)


def _raster_bytes(image: Image.Image, threshold: int) -> bytes:
    width = image.width
    height = image.height
    width_bytes = (width + 7) // 8

    if width_bytes > 65535 or height > 65535:
        raise ValueError("Image too large for ESC/POS raster command")

    pixels = image.load()
    raster = bytearray()
    for y in range(height):
        for byte_index in range(width_bytes):
            value = 0
            for bit in range(8):
                x = byte_index * 8 + bit
                value <<= 1
                if x < width and pixels[x, y] < threshold:
                    value |= 1
            raster.append(value)

    return b"\x1d\x76\x30\x00" + width_bytes.to_bytes(2, "little") + height.to_bytes(2, "little") + raster


def prepare_print_job(image_bytes, image_mode="auto", max_width=MAX_WIDTH, threshold=128) -> PreparedPrintJob:
    source = Image.open(io.BytesIO(image_bytes))
    source.load()

    original_format = source.format or "Unknown"
    original_width = source.width
    original_height = source.height
    animated = bool(getattr(source, "is_animated", False))
    total_source_frames = int(getattr(source, "n_frames", 1))

    if image_mode not in {"auto", "all-frames", "first-frame"}:
        raise ValueError(f"Unsupported image mode: {image_mode}")

    print_all_frames = image_mode == "all-frames" or (image_mode == "auto" and animated)
    frame_indexes = list(range(total_source_frames)) if print_all_frames else [0]

    raster_frames = []
    output_width = max_width
    output_height = 0

    for index in frame_indexes:
        source.seek(index)
        frame = _flatten_frame(source.copy())
        frame = _scale_frame(frame, max_width=max_width)
        output_width = frame.width
        output_height = frame.height
        raster_frames.append(_raster_bytes(frame, threshold=threshold))

    return PreparedPrintJob(
        original_format=original_format,
        original_width=original_width,
        original_height=original_height,
        output_width=output_width,
        output_height=output_height,
        animated=animated,
        total_source_frames=total_source_frames,
        frames_to_print=len(raster_frames),
        raster_frames=raster_frames,
    )
