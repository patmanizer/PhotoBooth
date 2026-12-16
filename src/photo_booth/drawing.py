"""OpenCV drawing utilities."""

import time
from functools import lru_cache

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .config import (
    FONT_PATH,
    GESTURE_ZONE_X,
    GESTURE_ZONE_Y,
    HAND_DRAWING_PATH,
)


HAND_CONNECTIONS = (
    (0, 1),
    (1, 2),
    (2, 3),
    (3, 4),
    (0, 5),
    (5, 6),
    (6, 7),
    (7, 8),
    (5, 9),
    (9, 10),
    (10, 11),
    (11, 12),
    (9, 13),
    (13, 14),
    (14, 15),
    (15, 16),
    (13, 17),
    (17, 18),
    (18, 19),
    (19, 20),
    (0, 17),
)


def _draw_centered_text(
    frame,
    text,
    center,
    font_size,
    color_bgr,
    max_width=None,
):
    """Draw centered text using the configured OpenType font."""

    font = ImageFont.truetype(FONT_PATH, font_size)
    if max_width is not None:
        text_width = font.getbbox(text)[2]
        if text_width > max_width:
            font_size = max(1, int(font_size * max_width / text_width))
            font = ImageFont.truetype(FONT_PATH, font_size)

    # Pillow draws in RGB while the OpenCV live-view frame is BGR.
    image = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
    ImageDraw.Draw(image).text(
        center,
        text,
        font=font,
        fill=tuple(reversed(color_bgr)),
        anchor="mm",
    )
    frame[:] = cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2BGR)


def crop_frame_to_portrait(frame):
    """Center-crop a camera frame to a 3:4 portrait aspect ratio."""

    height, width = frame.shape[:2]
    target_aspect_ratio = 3 / 4
    if width / height > target_aspect_ratio:
        # Trim the left and right edges while preserving the frame height.
        cropped_width = int(height * target_aspect_ratio)
        left = (width - cropped_width) // 2
        return frame[:, left:left + cropped_width]

    # For an already narrow frame, trim the top and bottom instead.
    cropped_height = int(width / target_aspect_ratio)
    top = (height - cropped_height) // 2
    return frame[top:top + cropped_height, :]


def draw_hand(frame, hand_landmarks):
    """Draw hand connections and landmark points."""

    height, width, _ = frame.shape

    # Draw connections.
    for start_index, end_index in HAND_CONNECTIONS:
        start = hand_landmarks[start_index]
        end = hand_landmarks[end_index]

        start_point = (
            int(start.x * width),
            int(start.y * height),
        )

        end_point = (
            int(end.x * width),
            int(end.y * height),
        )

        cv2.line(
            frame,
            start_point,
            end_point,
            (0, 255, 0),
            2,
        )

    # Draw landmarks.
    for landmark in hand_landmarks:
        point = (
            int(landmark.x * width),
            int(landmark.y * height),
        )

        cv2.circle(
            frame,
            point,
            4,
            (0, 255, 0),
            -1,
        )


def draw_gesture_zone(frame):
    """Draw the configured translucent hand guide and detection boundary."""

    height, width = frame.shape[:2]
    left = int(width * GESTURE_ZONE_X[0])
    right = int(width * GESTURE_ZONE_X[1])
    top = int(height * GESTURE_ZONE_Y[0])
    bottom = int(height * GESTURE_ZONE_Y[1])
    zone_width = right - left
    zone_height = bottom - top
    hand = cv2.flip(_load_hand_drawing(str(HAND_DRAWING_PATH)), 1)
    hand_height, hand_width = hand.shape[:2]
    scale = min(
        zone_width / hand_width,
        zone_height / hand_height,
    )
    hand_width = max(1, round(hand_width * scale))
    hand_height = max(1, round(hand_height * scale))
    hand = cv2.resize(
        hand,
        (hand_width, hand_height),
        interpolation=(
            cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC
        ),
    )
    image_left = left + (zone_width - hand_width) // 2
    image_top = top + (zone_height - hand_height) // 2
    region = frame[
        image_top:image_top + hand_height,
        image_left:image_left + hand_width,
    ]
    alpha = hand[:, :, 3:4].astype(np.float32) * (0.5 / 255)
    region[:] = (
        region * (1 - alpha) + hand[:, :, :3] * alpha
    ).astype(np.uint8)
    cv2.rectangle(
        frame,
        (left, top),
        (right - 1, bottom - 1),
        (210, 245, 170),
        1,
        cv2.LINE_AA,
    )


@lru_cache(maxsize=4)
def _load_hand_drawing(path):
    """Load a hand guide image with transparency preserved."""

    image = cv2.imread(path, cv2.IMREAD_UNCHANGED)
    if image is None:
        raise FileNotFoundError(f"Could not load hand drawing: {path}")
    if image.ndim != 3 or image.shape[2] not in (3, 4):
        raise ValueError(
            f"Hand drawing must be an RGB or RGBA image: {path}"
        )
    if image.shape[2] == 3:
        image = np.dstack((image, np.full(image.shape[:2], 255, np.uint8)))
    return image


def draw_gesture_progress(
    frame,
    hand_landmarks,
    progress,
    finger_count,
):
    """Draw a circular gesture-hold progress indicator."""

    height, width, _ = frame.shape

    palm_landmarks = [
        hand_landmarks[index]
        for index in (0, 5, 9, 13, 17)
    ]

    palm_points = [
        (
            int(landmark.x * width),
            int(landmark.y * height),
        )
        for landmark in palm_landmarks
    ]

    center = (
        sum(point[0] for point in palm_points) // len(palm_points),
        sum(point[1] for point in palm_points) // len(palm_points),
    )

    radius = max(
        32,
        int(
            max(
                (
                    (point[0] - center[0]) ** 2
                    + (point[1] - center[1]) ** 2
                ) ** 0.5
                for point in palm_points
            ) * 1.25
        ),
    )

    thickness = max(6, radius // 5)

    cv2.circle(
        frame,
        center,
        radius,
        (0, 255, 255),
        thickness,
        cv2.LINE_AA,
    )

    if int(360 * progress) > 0:
        cv2.ellipse(
            frame,
            center,
            (radius, radius),
            0,
            -90,
            -90 + int(360 * progress),
            (0, 255, 0),
            thickness,
            cv2.LINE_AA,
        )

    if finger_count is not None:
        _draw_centered_text(
            frame,
            str(finger_count),
            center,
            max(32, int(radius * 1.5)),
            (255, 255, 255),
        )


def draw_capture_countdown(frame, prompt, countdown, scale=1):
    """Display the photo prompt or countdown with a cinematic overlay."""

    height, width = frame.shape[:2]
    white = (255, 255, 255)
    center_x = width // 2

    if countdown is None:
        # Dim the preview behind the prompt, but leave the numeric countdown bright.
        darkened_frame = frame.copy()
        cv2.rectangle(
            darkened_frame,
            (0, 0),
            (width, height),
            (0, 0, 0),
            -1,
        )
        cv2.addWeighted(darkened_frame, 0.58, frame, 0.42, 0, frame)
        _draw_centered_text(
            frame,
            prompt,
            (center_x, height // 2),
            72 * scale,
            white,
            max_width=int(width * 0.82),
        )

        return

    _draw_centered_text(
        frame,
        str(countdown),
        (center_x, height // 2),
        300 * scale,
        white,
        max_width=int(width * 0.65),
    )


def draw_steady_message(frame, scale=1):
    """Show a steadying message while the camera takes a photo."""

    height, width = frame.shape[:2]
    frame[:] = (12, 12, 12)

    _draw_centered_text(
        frame,
        "STEADY!",
        (width // 2, height // 2),
        180 * scale,
        (255, 255, 255),
        max_width=int(width * 0.82),
    )


def draw_processing_message(frame, prompt: str, scale=1):
    """Show a processing prompt and animated spinner."""

    height, width = frame.shape[:2]
    frame[:] = (12, 12, 12)

    _draw_centered_text(
        frame,
        prompt,
        (width // 2, height * 2 // 5),
        96 * scale,
        (255, 255, 255),
        max_width=int(width * 0.82),
    )
    spinner_center = (width // 2, height * 2 // 3)
    spinner_radius = max(8 * scale, min(36 * scale, height // 18))
    spinner_start_angle = int(time.monotonic() * 240) % 360
    cv2.ellipse(
        frame,
        spinner_center,
        (spinner_radius, spinner_radius),
        0,
        spinner_start_angle,
        spinner_start_angle + 270,
        (255, 255, 255),
        max(2 * scale, spinner_radius // 5),
        cv2.LINE_AA,
    )
