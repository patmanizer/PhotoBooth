"""Photo capture and image processing."""

import io
import math
import os
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Sequence

import gphoto2 as gp
import rawpy
from PIL import Image, ImageDraw, ImageFilter, ImageOps

from .background_removal import (
    get_background_removal_model_name,
    get_background_removal_session,
    remove_background,
)
from .camera import autofocus, configure_camera, get_camera_model
from .config import (
    CAPTURE_FOLDER,
    CLOUDFLARE_API_SECRET,
    COLLAGE_BACKGROUND_FOLDER,
    LANDSCAPE_BACKDROP_FOLDER,
    MAIN_FOREGROUND_FOLDER,
    OUTPUT_FOLDER,
    PORTRAIT_BACKDROP_FOLDER,
    RAW_FOLDER,
    SAVE_RAW_FILES,
    VIRTUAL_BACKDROP_ENABLED,
)
from .dropbox_upload import upload_output_photo as upload_output_photo_to_dropbox
from .cloudflare_upload import mark_photo_ready, register_photo
from .foregrounds import fit_foreground
from .logging_utils import log

_BACKDROP_EXTENSIONS = {
    ".jpg",
    ".jpeg",
    ".png",
    ".webp",
    ".bmp",
    ".tif",
    ".tiff",
}
_COLLAGE_BACKGROUND_EXTENSIONS = {
    ".jpg",
    ".jpeg",
    ".png",
    ".webp",
    ".bmp",
    ".tif",
    ".tiff",
}
_backdrop_indices: dict[Path, int] = {}

# Dropbox uploads run independently so the permanent QR URL can be shown
# as soon as the final image has been saved and registered with Cloudflare.
_dropbox_upload_executor = ThreadPoolExecutor(
    max_workers=2,
    thread_name_prefix="photobooth-dropbox",
)


def _upload_and_publish_photo(photo_id: str, output_path: Path) -> None:
    """Upload a finished image to Dropbox and publish its shared URL."""
    try:
        log(f"Dropbox upload started for: {output_path}")
        shared_url = upload_output_photo_to_dropbox(output_path)
        if not shared_url:
            log(
                f"Dropbox upload did not return a shared URL for {output_path}; "
                "the Cloudflare page will remain in its uploading state."
            )
            return

        mark_photo_ready(photo_id, shared_url)
        log(f"Cloudflare photo URL is ready: {photo_id}")
    except Exception as exc:
        log(f"Background Dropbox/Cloudflare upload failed for {photo_id}: {exc}")


@dataclass(frozen=True)
class CapturedPhoto:
    """Camera image data and settings waiting for post-capture processing."""

    image_data: bytes
    original_extension: str
    foreground_path: Path | None
    backdrop_folder: Path
    crop_to_portrait: bool
    apply_individual_foreground: bool
    backdrop_path: Path | None = None


def next_backdrop_path(backdrop_folder: Path) -> Path:
    """Return the next supported backdrop in alphabetical cycle order."""

    if not backdrop_folder.is_dir():
        raise FileNotFoundError(
            f"Backdrop folder not found: {backdrop_folder}"
        )

    backdrops = sorted(
        (
            path
            for path in backdrop_folder.iterdir()
            if path.is_file()
            and path.suffix.lower() in _BACKDROP_EXTENSIONS
        ),
        key=lambda path: path.name.lower(),
    )
    if not backdrops:
        raise FileNotFoundError(
            f"No supported backdrop images found in {backdrop_folder}"
        )

    backdrop_index = _backdrop_indices.get(backdrop_folder, 0)
    backdrop_path = backdrops[backdrop_index % len(backdrops)]
    _backdrop_indices[backdrop_folder] = backdrop_index + 1
    log(f"Selected {backdrop_folder.name} backdrop: {backdrop_path}")

    return backdrop_path


def _next_collage_background_path():
    """Return the next collage background in alphabetical cycle order."""

    if not COLLAGE_BACKGROUND_FOLDER.is_dir():
        raise FileNotFoundError(
            f"Collage background folder not found: {COLLAGE_BACKGROUND_FOLDER}"
        )

    backgrounds = sorted(
        (
            path
            for path in COLLAGE_BACKGROUND_FOLDER.iterdir()
            if path.is_file()
            and path.suffix.lower() in _COLLAGE_BACKGROUND_EXTENSIONS
        ),
        key=lambda path: path.name.lower(),
    )
    if not backgrounds:
        raise FileNotFoundError(
            "No supported collage background images found in "
            f"{COLLAGE_BACKGROUND_FOLDER}"
        )

    background_index = _backdrop_indices.get(COLLAGE_BACKGROUND_FOLDER, 0)
    background_path = backgrounds[background_index % len(backgrounds)]
    _backdrop_indices[COLLAGE_BACKGROUND_FOLDER] = background_index + 1
    log(f"Selected collage background: {background_path}")

    return background_path


def main_foreground_for_backdrop(backdrop_path: Path) -> Path | None:
    """Return the matching PNG foreground for a backdrop, if available."""

    foreground_path = MAIN_FOREGROUND_FOLDER / f"{backdrop_path.stem}.png"
    if foreground_path.is_file():
        log(f"Selected main foreground: {foreground_path}")
        return foreground_path

    log(f"No matching main foreground found for backdrop: {backdrop_path}")
    return None


def _apply_main_foreground(image, foreground_path):
    """Overlay the selected main foreground over a finished output."""

    if foreground_path is None:
        return image

    with Image.open(foreground_path) as foreground_image:
        foreground = fit_foreground(foreground_image, image.size)

    return Image.alpha_composite(image.convert("RGBA"), foreground)


def _save_output_jpeg(image, output_path: Path) -> None:
    """Save a finished output photo as a high-quality JPEG."""

    image.convert("RGB").save(
        output_path,
        format="JPEG",
        quality=95,
        subsampling=0,
        optimize=True,
    )


def _get_background_removal_session():
    """Create the configured background removal session only when first needed."""

    return get_background_removal_session()


def _process_captured_image(
    image_data,
    original_extension,
    foreground_path: Path | None,
    backdrop_folder,
    crop_to_portrait,
    apply_individual_foreground,
    backdrop_path: Path | None = None,
):
    """Remove the background and composite subject and foreground."""

    # Convert Nikon RAW files to JPEG before image processing.
    if original_extension.lower() in (".nef", ".nrw"):
        raw_conversion_started_at = time.monotonic()
        with rawpy.imread(io.BytesIO(image_data)) as raw_image:
            full_resolution_image = raw_image.postprocess()

        jpeg_buffer = io.BytesIO()
        Image.fromarray(full_resolution_image).save(
            jpeg_buffer,
            format="JPEG",
            quality=95,
        )
        image_data_for_processing = jpeg_buffer.getvalue()
        raw_conversion_duration = time.monotonic() - raw_conversion_started_at
        log(f"RAW conversion finished in {raw_conversion_duration:.2f} seconds.")
    else:
        image_data_for_processing = image_data

    if VIRTUAL_BACKDROP_ENABLED:
        removal_started_at = time.monotonic()
        log(f"Background removal started with {get_background_removal_model_name()}.")
        removal_session = _get_background_removal_session()
        inference_started_at = time.monotonic()
        image_without_background = remove_background(
            image_data_for_processing,
            removal_session,
        )
        inference_duration = time.monotonic() - inference_started_at
        removal_duration = time.monotonic() - removal_started_at
        log(f"Background removal inference finished in {inference_duration:.2f} seconds.")
        log(f"Background removal finished in {removal_duration:.2f} seconds.")
        if backdrop_path is None:
            backdrop_path = next_backdrop_path(backdrop_folder)
    else:
        image_without_background = image_data_for_processing

    capture_timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    with Image.open(io.BytesIO(image_without_background)) as subject_image:
        subject = subject_image.convert("RGBA")

    if VIRTUAL_BACKDROP_ENABLED:
        backdrop_started_at = time.monotonic()
        log("Adding backdrop started.")
        with Image.open(backdrop_path) as backdrop_image:
            backdrop = ImageOps.fit(
                backdrop_image.convert("RGBA"),
                subject.size,
                method=Image.Resampling.LANCZOS,
            )
        composite = Image.alpha_composite(backdrop, subject)
        backdrop_duration = time.monotonic() - backdrop_started_at
        log(f"Adding backdrop finished in {backdrop_duration:.2f} seconds.")
    else:
        composite = subject

    # Crop before adding the foreground so the overlay fits the portrait canvas.
    if crop_to_portrait:
        portrait_width = max(1, composite.height * 3 // 4)
        composite = ImageOps.fit(
            composite,
            (portrait_width, composite.height),
            method=Image.Resampling.LANCZOS,
        )

    output_path = CAPTURE_FOLDER / f"{capture_timestamp}_photo.png"
    final_image = composite
    if apply_individual_foreground and foreground_path is not None:
        # Burst photos include the individual foreground before collage layout.
        with Image.open(foreground_path) as foreground_image:
            foreground = fit_foreground(foreground_image, composite.size)
        final_image = Image.alpha_composite(composite, foreground)

    final_image.save(output_path, compress_level=3)

    return output_path


def _create_capture_output(
    captures: Sequence[Path],
    main_foreground_path: Path | None,
) -> Path:
    """Save a single photo or a landscape collage of a capture sequence."""

    if not captures:
        raise ValueError("Cannot create photo output without captured images")

    output_started_at = time.monotonic()
    log("Final photo file creation started.")
    OUTPUT_FOLDER.mkdir(parents=True, exist_ok=True)
    output_timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    output_path = OUTPUT_FOLDER / f"{output_timestamp}_photo.jpg"

    if len(captures) == 1:
        # Apply the main foreground once over the complete single-photo output.
        with Image.open(captures[0]) as source:
            final_image = _apply_main_foreground(
                source.convert("RGBA"),
                main_foreground_path,
            )
            _save_output_jpeg(final_image, output_path)
        output_duration = time.monotonic() - output_started_at
        log(f"Final photo file creation finished in {output_duration:.2f} seconds.")
        return output_path

    # Use portrait captures as tilted prints on a landscape canvas.
    with Image.open(captures[0]) as first_image:
        first = first_image.convert("RGB")
    photo_height = first.height
    collage_size = (photo_height * 3 // 2, photo_height)
    background_path = _next_collage_background_path()
    main_foreground_path = main_foreground_for_backdrop(background_path)
    with Image.open(background_path) as background_image:
        collage = ImageOps.fit(
            background_image.convert("RGB"),
            collage_size,
            method=Image.Resampling.LANCZOS,
        )

    count = len(captures)
    # Three columns are used for bursts of three or more; extra shots wrap
    # into additional rows while the overall output remains landscape.
    columns = min(count, 3)
    rows = math.ceil(count / columns)
    card_width = int(collage_size[0] * (0.42 if columns == 2 else 0.26))
    photo_margin = max(12, card_width // 16)
    inner_width = card_width - photo_margin * 2
    inner_size = (
        inner_width,
        inner_width * 4 // 3,
    )
    card_height = inner_size[1] + photo_margin * 2
    centers = []
    for row in range(rows):
        row_count = min(columns, count - row * columns)
        for column in range(row_count):
            # Space each row evenly, centering a final incomplete row.
            horizontal_position = (
                0.5
                if row_count == 1
                else (
                    0.27 + 0.46 * column / (row_count - 1)
                    if count == 2
                    else 0.225 + 0.55 * column / (row_count - 1)
                )
            )
            centers.append(
                (
                    int(collage_size[0] * horizontal_position),
                    (
                        photo_height // 2
                        if rows == 1
                        else int(photo_height * (0.28 + 0.44 * row))
                    ),
                )
            )
    angles = (-5, 5) if count == 2 else (-5, 3, -4)

    for index, image_path in enumerate(captures):
        if index == 0:
            photo = first
        else:
            with Image.open(image_path) as source:
                photo = source.convert("RGB")

        fitted_photo = ImageOps.fit(
            photo,
            inner_size,
            method=Image.Resampling.LANCZOS,
        )
        # Add only a soft drop shadow behind each tilted photo, with no card.
        photo_layer = Image.new(
            "RGBA",
            (
                fitted_photo.width + photo_margin * 2,
                fitted_photo.height + photo_margin * 2,
            ),
            (0, 0, 0, 0),
        )
        shadow = Image.new("RGBA", photo_layer.size, (0, 0, 0, 0))
        ImageDraw.Draw(shadow).rectangle(
            (
                photo_margin,
                photo_margin,
                photo_margin + fitted_photo.width,
                photo_margin + fitted_photo.height,
            ),
            fill=(0, 0, 0, 100),
        )
        shadow = shadow.filter(
            ImageFilter.GaussianBlur(max(2, photo_height // 180))
        )
        photo_layer.alpha_composite(shadow)
        photo_layer.paste(
            fitted_photo.convert("RGBA"),
            (photo_margin, photo_margin),
        )
        rotated_photo = photo_layer.rotate(
            angles[index % len(angles)],
            resample=Image.Resampling.BICUBIC,
            expand=True,
        )
        position = (
            centers[index][0] - rotated_photo.width // 2,
            centers[index][1] - rotated_photo.height // 2,
        )
        collage.paste(rotated_photo, position, rotated_photo)

    # Apply the main foreground across the completed collage, not per photo.
    _save_output_jpeg(
        _apply_main_foreground(collage, main_foreground_path),
        output_path,
    )
    output_duration = time.monotonic() - output_started_at
    log(f"Final photo file creation finished in {output_duration:.2f} seconds.")
    return output_path


def save_capture_output(
    captures: Sequence[Path],
    main_foreground_path: Path | None,
) -> tuple[Path, str | None] | None:
    """Create the output after the captured images are processed."""

    if not captures:
        return None

    output_path = _create_capture_output(captures, main_foreground_path)
    log(f"Photo output saved to: {output_path}")

    # When Cloudflare is configured, register the permanent URL immediately.
    # Dropbox upload and the /api/ready update then happen in the background.
    if CLOUDFLARE_API_SECRET:
        photo_id = uuid.uuid4().hex[:16]
        try:
            permanent_url = register_photo(photo_id)
        except Exception as exc:
            log(
                f"Cloudflare registration failed; falling back to the "
                f"existing synchronous Dropbox flow: {exc}"
            )
        else:
            _dropbox_upload_executor.submit(
                _upload_and_publish_photo,
                photo_id,
                output_path,
            )
            log(f"Permanent PhotoBooth URL registered: {permanent_url}")
            return output_path, permanent_url

    # Preserve the original Dropbox-only behavior when Cloudflare is not
    # configured or when registration fails.
    log(f"Dropbox upload started for: {output_path}")
    dropbox_shared_url = upload_output_photo_to_dropbox(output_path)
    return output_path, dropbox_shared_url


def process_captured_photos(
    captured_photos: Sequence[CapturedPhoto],
) -> list[Path]:
    """Process every captured photo in sequence after the batch is captured."""

    processed_images: list[Path] = []
    processing_errors: list[Exception] = []
    shared_backdrop_path = None
    if (
        VIRTUAL_BACKDROP_ENABLED
        and len(captured_photos) > 1
        and all(photo.crop_to_portrait for photo in captured_photos)
        and all(
            photo.backdrop_folder == captured_photos[0].backdrop_folder
            for photo in captured_photos
        )
        and all(photo.backdrop_path is None for photo in captured_photos)
    ):
        shared_backdrop_path = next_backdrop_path(
            captured_photos[0].backdrop_folder
        )

    for captured_photo in captured_photos:
        try:
            output_path = _process_captured_image(
                captured_photo.image_data,
                captured_photo.original_extension,
                captured_photo.foreground_path,
                captured_photo.backdrop_folder,
                captured_photo.crop_to_portrait,
                captured_photo.apply_individual_foreground,
                captured_photo.backdrop_path or shared_backdrop_path,
            )
        except Exception as exc:
            log(f"Image processing error: {exc}")
            processing_errors.append(exc)
        else:
            log(f"Processed photo saved to: {output_path}")
            processed_images.append(output_path)

    if processing_errors:
        raise RuntimeError(
            f"Failed to process {len(processing_errors)} captured photo(s)"
        ) from processing_errors[0]

    return processed_images


def capture_photo(
    camera,
    foreground_path: Path | None,
    backdrop_folder,
    crop_to_portrait=False,
    apply_individual_foreground=True,
    backdrop_path: Path | None = None,
) -> CapturedPhoto | None:
    """Capture and download a photo without starting post-processing."""

    context = gp.Context()
    CAPTURE_FOLDER.mkdir(parents=True, exist_ok=True)

    try:
        # --------------------------------------------------
        # Reinitialize camera connection.
        # This preserves the existing autofocus workaround.
        # --------------------------------------------------
        log(f"Reinitializing {get_camera_model(camera)}...")

        camera.exit()
        time.sleep(0.5)

        camera.init()
        time.sleep(0.5)

        configure_camera(camera)

        # --------------------------------------------------
        # Autofocus.
        # --------------------------------------------------
        log("Autofocusing...")

        autofocus_success = autofocus(
            camera,
            context,
        )

        if autofocus_success:
            log("Autofocus command sent successfully.")
        else:
            log(
                "Autofocus command failed. "
                "Continuing with capture..."
            )

        time.sleep(0.3)

        # --------------------------------------------------
        # Capture the actual photo.
        # --------------------------------------------------
        log("Capturing photo...")

        file_path = camera.capture(
            gp.GP_CAPTURE_IMAGE
        )

        log(f"Image captured: {file_path.name}")

        # --------------------------------------------------
        # Download the full-resolution image.
        # --------------------------------------------------
        camera_file = camera.file_get(
            file_path.folder,
            file_path.name,
            gp.GP_FILE_TYPE_NORMAL,
        )

        image_data = memoryview(
            camera_file.get_data_and_size()
        ).tobytes()

        original_extension = (
            os.path.splitext(file_path.name)[1]
            or ".jpg"
        )

        if SAVE_RAW_FILES:
            RAW_FOLDER.mkdir(parents=True, exist_ok=True)
            raw_timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            raw_path = RAW_FOLDER / f"{raw_timestamp}_raw{original_extension}"
            raw_path.write_bytes(image_data)
            log(f"Raw photo saved to: {raw_path}")

        log("Photo captured; holding image for sequence processing...")
        return CapturedPhoto(
            image_data,
            original_extension,
            foreground_path,
            backdrop_folder,
            crop_to_portrait,
            apply_individual_foreground,
            backdrop_path,
        )

    except gp.GPhoto2Error as exc:
        log(f"Camera error capturing image: {exc}")
        return None

    except Exception as exc:
        log(f"Error capturing image: {exc}")
        return None