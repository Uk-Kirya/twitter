"""Проверка содержимого растровых вложений до записи в базу."""

from io import BytesIO

from fastapi import HTTPException
from PIL import Image

MAX_FILE_SIZE = 5 * 1024 * 1024
MAX_PIXELS = 16_000_000
IMAGE_TYPES = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp", "GIF": "image/gif"}


def validate_image(data: bytes) -> str:
    """Определить MIME по байтам и проверить, что изображение декодируется."""
    if len(data) > MAX_FILE_SIZE:
        raise HTTPException(413, "Размер изображения превышает 5 МиБ.")
    try:
        with Image.open(BytesIO(data), formats=list(IMAGE_TYPES)) as image:
            if image.width * image.height > MAX_PIXELS:
                raise HTTPException(413, "Изображение больше 16 мегапикселей.")
            mime = IMAGE_TYPES[image.format or ""]
            image.verify()
        with Image.open(BytesIO(data), formats=list(IMAGE_TYPES)) as image:
            image.load()
        return mime
    except Image.DecompressionBombError as exc:
        raise HTTPException(413, "Изображение слишком большое.") from exc
    except (OSError, ValueError, SyntaxError, EOFError) as exc:
        raise HTTPException(415, "Ожидается изображение JPEG, PNG, GIF или WebP.") from exc
