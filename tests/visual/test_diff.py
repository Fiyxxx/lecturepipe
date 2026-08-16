import numpy as np
from PIL import Image

from lecturepipe.visual.diff import phash_diff, mask_roi


def _solid(color, size=(64, 64)):
    return Image.new("RGB", size, color)


def _noise(seed, size=(64, 64)):
    rng = np.random.default_rng(seed)
    arr = rng.integers(0, 256, size=(size[1], size[0], 3), dtype=np.uint8)
    return Image.fromarray(arr)


def test_phash_diff_identical_images_is_zero():
    img = _solid((10, 20, 30))
    assert phash_diff(img, img.copy()) == 0


def test_phash_diff_different_images_is_high():
    # Solid-color images collapse to near-identical low-frequency DCT content
    # (imagehash.phash ignores the DC term, and flat images have no AC energy),
    # so two solid colors are NOT a valid "very different images" fixture —
    # deterministic random noise gives real high-frequency separation instead.
    img_a = _noise(seed=1)
    img_b = _noise(seed=2)
    assert phash_diff(img_a, img_b) > 10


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
