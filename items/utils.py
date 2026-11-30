import io
from PIL import Image
from django.core.files.uploadedfile import InMemoryUploadedFile


def strip_exif_and_resize(image_file, max_size=(1080, 1080)):
    """
    Removes GPS and camera EXIF metadata from uploaded photos
    to prevent privacy leaks (as required by security criteria).
    Also resizes the image to a sensible max resolution.
    Returns the original file unchanged if processing fails.
    """
    if not image_file:
        return image_file

    try:
        # Ensure file pointer is at start
        if hasattr(image_file, 'seek'):
            image_file.seek(0)

        # Open image with Pillow
        img = Image.open(image_file)
        img.load()  # Force load pixel data before closing file

        # Convert RGBA/P to RGB for clean JPEG saving
        if img.mode in ("RGBA", "P", "LA"):
            img = img.convert("RGB")
        elif img.mode != "RGB":
            img = img.convert("RGB")

        # Resize thumbnail maintaining aspect ratio
        img.thumbnail(max_size, Image.Resampling.LANCZOS)

        # Save to buffer without EXIF metadata
        output = io.BytesIO()
        img.save(output, format='JPEG', quality=85)
        output.seek(0)
        size = output.getbuffer().nbytes

        # Clean filename
        raw_name = getattr(image_file, 'name', 'photo.jpg') or 'photo.jpg'
        base_name = raw_name.rsplit('/', 1)[-1].rsplit('.', 1)[0]
        new_filename = f"{base_name}_clean.jpg"

        return InMemoryUploadedFile(
            file=output,
            field_name='ImageField',
            name=new_filename,
            content_type='image/jpeg',
            size=size,
            charset=None
        )
    except Exception as e:
        print(f"[Warning] Image processing failed: {e}")
        # Return original file untouched so upload still works
        if hasattr(image_file, 'seek'):
            image_file.seek(0)
        return image_file
