import io
import uuid

from django.core.files.base import ContentFile
from PIL import Image, UnidentifiedImageError

MAX_IMAGE_SIDE = 1280
MAX_IMAGE_SIZE = 5 * 1024 * 1024
ALLOWED_FORMATS = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}


def process_uploaded_image(file_obj):
    if hasattr(file_obj, "seek"):
        file_obj.seek(0)
    if hasattr(file_obj, "size") and file_obj.size > MAX_IMAGE_SIZE:
        raise ValueError("Файл больше 5 МБ")
    try:
        image = Image.open(file_obj)
        image.load()
    except (UnidentifiedImageError, OSError):
        raise ValueError("Файл не является изображением")

    fmt = image.format
    if fmt not in ALLOWED_FORMATS:
        raise ValueError("Допустимы только JPEG, PNG или WebP")

    if max(image.size) > MAX_IMAGE_SIDE:
        image.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE), Image.Resampling.LANCZOS)

    if fmt == "JPEG" and image.mode in ("RGBA", "P", "LA"):
        image = image.convert("RGB")

    buffer = io.BytesIO()
    save_kwargs = {}
    if fmt == "JPEG":
        save_kwargs = {"quality": 85, "optimize": True}
    elif fmt == "WEBP":
        save_kwargs = {"quality": 85}
    image.save(buffer, format=fmt, **save_kwargs)
    buffer.seek(0)
    return buffer.getvalue(), ALLOWED_FORMATS[fmt]


def resize_image_field(image_field):
    if not image_field:
        return image_field
    if getattr(image_field, "_committed", True):
        return image_field
    data, ext = process_uploaded_image(image_field.file)
    base_name = image_field.name.rsplit(".", 1)[0]
    return ContentFile(data, name=f"{base_name}{ext}")


def save_image_file(uploaded_file):
    data, ext = process_uploaded_image(uploaded_file)
    name = f"{uuid.uuid4().hex}{ext}"
    return name, data