"""Cached white-fur colour treatment; never changes sprite alpha or geometry."""
from PySide6.QtGui import QImage, QPixmap


def green_white_fur(frame):
    image = frame.toImage().convertToFormat(QImage.Format.Format_RGBA8888)
    pixels = image.bits()
    for offset in range(0, image.sizeInBytes(), 4):
        if not pixels[offset + 3]:
            continue
        r, g, b = pixels[offset:offset + 3]
        low, high = min(r, g, b), max(r, g, b)
        # Exclude charcoal, pink ears/nose, eyes, and already-coloured props.
        if low <= 110 or high - low >= 75:
            continue
        strength = min(1.0, (low - 110) / 70) * min(1.0, (75 - high + low) / 30)
        pixels[offset] = round(r * (1 - .12 * strength))
        pixels[offset + 2] = round(b * (1 - .30 * strength))
    return QPixmap.fromImage(image)


def neutral_sick_muzzle(frame):
    """Reuse droopy poses for loneliness without their baked-in green muzzle."""
    image = frame.toImage().convertToFormat(QImage.Format.Format_RGBA8888)
    pixels = image.bits()
    for offset in range(0, image.sizeInBytes(), 4):
        if not pixels[offset + 3]:
            continue
        r, g, b = pixels[offset:offset + 3]
        if r > 140 and g > 150 and g >= r - 10 and r - b > 12:
            pixels[offset] = min(255, g + 5)
            pixels[offset + 2] = max(0, g - 5)
    return QPixmap.fromImage(image)
