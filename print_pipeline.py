import io
import math
from dataclasses import dataclass

from PIL import Image


MAX_WIDTH = 576
DOTS_PER_INCH = 203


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


def _scale_frame(image: Image.Image, max_width: int, resample=Image.Resampling.LANCZOS) -> Image.Image:
    if image.width == max_width:
        return image

    ratio = max_width / float(image.width)
    return image.resize((max_width, max(1, round(image.height * ratio))), resample)


def _pad_frame(image: Image.Image, top_dots: int = 0, bottom_dots: int = 0) -> Image.Image:
    top_dots = max(0, int(top_dots))
    bottom_dots = max(0, int(bottom_dots))
    if top_dots == 0 and bottom_dots == 0:
        return image

    padded = Image.new("L", (image.width, image.height + top_dots + bottom_dots), 255)
    padded.paste(image, (0, top_dots))
    return padded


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


def _frame_number(value, name: str) -> int:
    number = float(value)
    if not math.isfinite(number) or not number.is_integer():
        raise ValueError(f"{name} must be a whole number")
    return int(number)


def prepare_print_job(
    image_bytes,
    image_mode="auto",
    max_width=MAX_WIDTH,
    threshold=128,
    rotate_180=False,
    top_padding_dots=0,
    bottom_padding_dots=0,
    start_frame=None,
    end_frame=None,
) -> PreparedPrintJob:
    source = Image.open(io.BytesIO(image_bytes))
    source.load()

    original_format = source.format or "Unknown"
    original_width = source.width
    original_height = source.height
    animated = bool(getattr(source, "is_animated", False))
    total_source_frames = int(getattr(source, "n_frames", 1))

    if image_mode not in {"auto", "all-frames", "first-frame", "custom"}:
        raise ValueError(f"Unsupported image mode: {image_mode}")

    if image_mode == "custom":
        if start_frame is None or end_frame is None:
            raise ValueError("Custom frame range requires a start and end frame")
        start_frame = _frame_number(start_frame, "Start frame")
        end_frame = _frame_number(end_frame, "End frame")
        if start_frame < 1 or end_frame < 1:
            raise ValueError("Custom frame range must start at frame 1 or later")
        if start_frame > end_frame:
            raise ValueError("Custom start frame must be less than or equal to end frame")
        if end_frame > total_source_frames:
            raise ValueError(f"Custom end frame exceeds source frame count ({total_source_frames})")
        frame_indexes = list(range(start_frame - 1, end_frame))
    else:
        print_all_frames = image_mode == "all-frames" or (image_mode == "auto" and animated)
        frame_indexes = list(range(total_source_frames)) if print_all_frames else [0]

    raster_frames = []
    output_width = max_width
    output_height = 0

    for index in frame_indexes:
        source.seek(index)
        frame = _flatten_frame(source.copy())
        if rotate_180:
            frame = frame.rotate(180)
        frame = _scale_frame(frame, max_width=max_width)
        frame = _pad_frame(frame, top_dots=top_padding_dots, bottom_dots=bottom_padding_dots)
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
