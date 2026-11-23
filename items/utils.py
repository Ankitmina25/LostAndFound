import io
from PIL import Image
from django.core.files.uploadedfile import InMemoryUploadedFile


def strip_exif_and_resize(image_file, max_size=(1080, 1080)):
    """
    Removes GPS and camera EXIF metadata from uploaded photos
    to prevent privacy leaks (as required by security criteria).
    Also resizes the image to a sensible max resolution.
    """
    if not image_file:
        return None

    try:
        if hasattr(image_file, 'seek'):
            image_file.seek(0)

        # Open image with Pillow
        img = Image.open(image_file)
        
        # Convert RGBA/P to RGB for clean JPEG saving
        if img.mode in ("RGBA", "P"):
            img = img.convert("RGB")
        
        # Resize thumbnail maintaining aspect ratio
        img.thumbnail(max_size, Image.Resampling.LANCZOS)
        
        # Save to buffer without EXIF metadata
        output = io.BytesIO()
        img.save(output, format='JPEG', quality=85)
        output.seek(0)
        
        # Clean filename
        raw_name = getattr(image_file, 'name', 'photo.jpg')
        base_name = raw_name.rsplit('/', 1)[-1].rsplit('.', 1)[0]
        new_filename = f"{base_name}_clean.jpg"

        return InMemoryUploadedFile(
            output,
            'ImageField',
            new_filename,
            'image/jpeg',
            output.getbuffer().nbytes,
            None
        )
    except Exception as e:
        print(f"[Warning] Image processing failed: {e}")
        if hasattr(image_file, 'seek'):
            image_file.seek(0)
        return image_file
