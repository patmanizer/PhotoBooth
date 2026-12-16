"""OpenCV drawing utilities."""

import time

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .config import FONT_PATH, GESTURE_ZONE_X, GESTURE_ZONE_Y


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
    """Draw a translucent hand guide in the gesture-trigger area."""

    height, width = frame.shape[:2]
    left = int(width * GESTURE_ZONE_X[0])
    right = int(width * GESTURE_ZONE_X[1])
    top = int(height * GESTURE_ZONE_Y[0])
    bottom = int(height * GESTURE_ZONE_Y[1])
    zone_width = right - left
    zone_height = bottom - top
    hand_shape = np.array(
        [
            # Wrist - left side
            (0.39, 0.98),
            (0.39, 0.84),

            # Left palm and thumb
            (0.34, 0.77),
            (0.22, 0.65),
            (0.10, 0.54),
            (0.06, 0.48),
            (0.05, 0.43),
            (0.08, 0.39),
            (0.13, 0.38),
            (0.19, 0.42),
            (0.36, 0.54),

            # Index finger - slightly shorter than middle
            (0.35, 0.32),
            (0.34, 0.16),
            (0.35, 0.10),
            (0.38, 0.07),
            (0.43, 0.07),
            (0.46, 0.10),
            (0.47, 0.16),
            (0.49, 0.53),

            # Gap between index and middle
            (0.51, 0.53),

            # Middle finger - longest
            (0.51, 0.14),
            (0.52, 0.07),
            (0.55, 0.03),
            (0.60, 0.03),
            (0.63, 0.07),
            (0.64, 0.14),
            (0.65, 0.53),

            # Gap between middle and ring
            (0.68, 0.53),

            # Ring finger - approximately same length as index
            (0.68, 0.20),
            (0.69, 0.13),
            (0.72, 0.09),
            (0.76, 0.09),
            (0.79, 0.12),
            (0.80, 0.19),
            (0.79, 0.55),

            # Gap between ring and pinky
            (0.82, 0.55),

            # Pinky - shortest finger
            (0.82, 0.34),
            (0.83, 0.28),
            (0.86, 0.25),
            (0.90, 0.26),
            (0.92, 0.30),
            (0.92, 0.36),
            (0.89, 0.60),

            # Right palm
            (0.86, 0.68),
            (0.81, 0.74),
            (0.77, 0.81),

            # Wrist - right side
            (0.77, 0.98),
        ],
        dtype=np.float32,
    )
    hand_shape[:, 0] = 1.0 - hand_shape[:, 0]
    supersampling = 4
    points = np.column_stack(
        (
            hand_shape[:, 0] * zone_width * supersampling,
            hand_shape[:, 1] * zone_height * supersampling,
        )
    ).astype(np.int32)

    high_res_size = (
        zone_width * supersampling,
        zone_height * supersampling,
    )
    fill_mask = np.zeros(
        (high_res_size[1], high_res_size[0]),
        dtype=np.uint8,
    )
    outline_mask = np.zeros_like(fill_mask)
    cv2.fillPoly(fill_mask, [points], 255, cv2.LINE_AA)
    cv2.polylines(
        outline_mask,
        [points],
        True,
        255,
        supersampling,
        cv2.LINE_AA,
    )
    fill_mask = cv2.resize(
        fill_mask,
        (zone_width, zone_height),
        interpolation=cv2.INTER_AREA,
    )[:, :, np.newaxis]
    outline_mask = cv2.resize(
        outline_mask,
        (zone_width, zone_height),
        interpolation=cv2.INTER_AREA,
    )[:, :, np.newaxis]

    region = frame[top:bottom, left:right]
    fill_alpha = fill_mask.astype(np.float32) * (0.14 / 255)
    outline_alpha = outline_mask.astype(np.float32) * (0.55 / 255)
    fill_color = np.array((180, 220, 100), dtype=np.float32)
    outline_color = np.array((210, 245, 170), dtype=np.float32)
    region[:] = (
        region * (1 - fill_alpha) + fill_color * fill_alpha
    ).astype(np.uint8)
    region[:] = (
        region * (1 - outline_alpha) + outline_color * outline_alpha
    ).astype(np.uint8)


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
