from PIL import Image

from lecturepipe.visual.diff import phash_diff, mask_roi


def _solid(color, size=(64, 64)):
    return Image.new("RGB", size, color)


def test_phash_diff_identical_images_is_zero():
    img = _solid((10, 20, 30))
    assert phash_diff(img, img.copy()) == 0


def test_phash_diff_different_images_is_high():
    black = _solid((0, 0, 0))
    white = _solid((255, 255, 255))
    assert phash_diff(black, white) > 0


def test_mask_roi_none_returns_same_content():
    img = _solid((5, 5, 5))
    masked = mask_roi(img, None)
    assert list(masked.getdata()) == list(img.getdata())


def test_mask_roi_blacks_out_region_so_diff_ignores_it():
    base = _solid((0, 0, 0))
    with_cursor = base.copy()
    for x in range(40, 64):
        for y in range(40, 64):
            with_cursor.putpixel((x, y), (255, 255, 255))
    roi = (40, 40, 24, 24)
    assert phash_diff(mask_roi(base, roi), mask_roi(with_cursor, roi)) == 0
