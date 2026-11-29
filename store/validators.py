"""Security validators for uploaded files and phone numbers."""

import os
from django.conf import settings
from django.core.exceptions import ValidationError


ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
ALLOWED_RECEIPT_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".pdf"}


def validate_image_upload(file_obj):
    """Validate uploaded product or banner images (type, size, and Pillow check)."""
    if not file_obj:
        return
    max_size = getattr(settings, "MAX_UPLOAD_SIZE_BYTES", 5 * 1024 * 1024)
    if file_obj.size > max_size:
        raise ValidationError("Image file size must be 5 MB or less.")

    ext = os.path.splitext(file_obj.name)[1].lower()
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        raise ValidationError("Only JPG, JPEG, PNG, and WEBP images are allowed.")

    # Verify the file is actually a valid image
    try:
        from PIL import Image
        file_obj.seek(0)
        img = Image.open(file_obj)
        img.verify()
        file_obj.seek(0)
    except Exception as exc:
        raise ValidationError("Uploaded file is not a valid image.") from exc


def validate_receipt_upload(file_obj):
    """Validate uploaded manual payment receipt (image or PDF, max 5 MB)."""
    if not file_obj:
        return
    max_size = getattr(settings, "MAX_UPLOAD_SIZE_BYTES", 5 * 1024 * 1024)
    if file_obj.size > max_size:
        raise ValidationError("Receipt file size must be 5 MB or less.")

    ext = os.path.splitext(file_obj.name)[1].lower()
    if ext not in ALLOWED_RECEIPT_EXTENSIONS:
        raise ValidationError("Receipt must be a JPG, PNG, WEBP image or a PDF document.")

    if ext in ALLOWED_IMAGE_EXTENSIONS:
        try:
            from PIL import Image
            file_obj.seek(0)
            img = Image.open(file_obj)
            img.verify()
            file_obj.seek(0)
        except Exception as exc:
            raise ValidationError("Uploaded receipt image appears invalid or corrupted.") from exc
