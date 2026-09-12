from pathlib import Path

from PIL import Image

from print_pipeline import prepare_print_job


def _single_frame_gif_bytes(width=12, height=10):
    image = Image.new("L", (width, height), 255)
    for y in range(2, 8):
        for x in range(3, 9):
            image.putpixel((x, y), 0)

    path = Path("/tmp/receipt-printer-single-frame-test.gif")
    image.save(path, format="GIF")
    return path.read_bytes()


def _animated_gif_bytes(width=12, height=10, frames=4):
    images = []
    for index in range(frames):
        image = Image.new("L", (width, height), 255)
        for y in range(2, 8):
            x = 1 + index
            image.putpixel((x, y), 0)
            image.putpixel((x + 1, y), 0)
        images.append(image)

    path = Path("/tmp/receipt-printer-animated-frame-test.gif")
    images[0].save(path, save_all=True, append_images=images[1:], duration=80, loop=0, format="GIF")
    return path.read_bytes()


def _raster_rows(raster):
    width_bytes = int.from_bytes(raster[4:6], "little")
    height = int.from_bytes(raster[6:8], "little")
    data = raster[8:]
    return [data[start : start + width_bytes] for start in range(0, height * width_bytes, width_bytes)]


def _assert_white_padding(raster, top_dots, bottom_dots):
    rows = _raster_rows(raster)
    assert len(rows) >= top_dots + bottom_dots
    assert all(not any(row) for row in rows[:top_dots])
    assert all(not any(row) for row in rows[-bottom_dots:])


def test_padding_applies_to_every_animated_frame():
    top_dots = 3
    bottom_dots = 4
    job = prepare_print_job(
        _animated_gif_bytes(),
        image_mode="all-frames",
        max_width=12,
        top_padding_dots=top_dots,
        bottom_padding_dots=bottom_dots,
    )

    assert job.frames_to_print == 4
    for raster in job.raster_frames:
        _assert_white_padding(raster, top_dots, bottom_dots)


def test_padding_applies_to_custom_frame_range():
    top_dots = 2
    bottom_dots = 5
    job = prepare_print_job(
        _animated_gif_bytes(frames=5),
        image_mode="custom",
        max_width=12,
        start_frame=2,
        end_frame=4,
        top_padding_dots=top_dots,
        bottom_padding_dots=bottom_dots,
    )

    assert job.frames_to_print == 3
    for raster in job.raster_frames:
        _assert_white_padding(raster, top_dots, bottom_dots)


def test_padding_applies_to_first_frame_mode():
    top_dots = 1
    bottom_dots = 6
    job = prepare_print_job(
        _single_frame_gif_bytes(),
        image_mode="first-frame",
        max_width=12,
        top_padding_dots=top_dots,
        bottom_padding_dots=bottom_dots,
    )

    assert job.frames_to_print == 1
    _assert_white_padding(job.raster_frames[0], top_dots, bottom_dots)


if __name__ == "__main__":
    test_padding_applies_to_every_animated_frame()
    test_padding_applies_to_custom_frame_range()
    test_padding_applies_to_first_frame_mode()
    print("print pipeline tests passed")
