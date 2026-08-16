import imagehash
from PIL import Image, ImageDraw


def phash_diff(img_a: Image.Image, img_b: Image.Image) -> int:
    return imagehash.phash(img_a) - imagehash.phash(img_b)


def mask_roi(img: Image.Image, roi: tuple[int, int, int, int] | None) -> Image.Image:
    if roi is None:
        return img
    x, y, w, h = roi
    masked = img.copy()
    draw = ImageDraw.Draw(masked)
    draw.rectangle([x, y, x + w, y + h], fill=(0, 0, 0))
    return masked
