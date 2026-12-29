import os
from django.core.exceptions import ValidationError
from PIL import Image, UnidentifiedImageError

ALLOWED_IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp'}
ALLOWED_IMAGE_FORMATS = {'JPEG', 'PNG', 'WEBP'}
MAX_IMAGE_SIZE_MB = 5
MAX_IMAGE_SIZE_BYTES = MAX_IMAGE_SIZE_MB * 1024 * 1024
MAX_IMAGE_DIMENSION = 6000


def validate_donation_image(uploaded_file):
    """Validate uploaded donation image for extension, file size, and actual content."""
    if not uploaded_file:
        return

    # 1. File size check
    if uploaded_file.size > MAX_IMAGE_SIZE_BYTES:
        raise ValidationError(
            f'Image file size must be {MAX_IMAGE_SIZE_MB} MB or smaller. '
            f'Your file is {uploaded_file.size / (1024 * 1024):.1f} MB.'
        )

    # 2. File extension check
    ext = os.path.splitext(uploaded_file.name)[1].lower()
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        raise ValidationError(
            'Unsupported image format. Please upload a JPG, JPEG, PNG, or WEBP image.'
        )

    # 3. Actual image content verification using Pillow
    try:
        current_pos = uploaded_file.tell()
    except (AttributeError, OSError):
        current_pos = 0

    try:
        uploaded_file.seek(0)
        with Image.open(uploaded_file) as img:
            img_format = (img.format or '').upper()
            width, height = img.size
            img.verify()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise ValidationError(
            'The uploaded file is not a valid image. Please choose a real JPG, PNG, or WEBP photo.'
        )
    finally:
        try:
            uploaded_file.seek(current_pos)
        except (AttributeError, OSError):
            pass

    if img_format not in ALLOWED_IMAGE_FORMATS:
        raise ValidationError(
            'Invalid image content type. Only JPG, PNG, and WEBP images are allowed.'
        )

    if width > MAX_IMAGE_DIMENSION or height > MAX_IMAGE_DIMENSION:
        raise ValidationError(
            f'Image dimensions are too large (max {MAX_IMAGE_DIMENSION}x{MAX_IMAGE_DIMENSION} pixels).'
        )

    if width < 50 or height < 50:
        raise ValidationError(
            'Image is too small. Please upload a clear photo at least 50x50 pixels.'
        )
