"""Shared application configuration."""

import os
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = PACKAGE_DIR.parents[1]

MODEL_PATH = PROJECT_ROOT / "resources" / "models" / "hand_landmarker.task"
MODNET_HEF_PATH = PROJECT_ROOT / "resources" / "models" / "modnet_photographic_portrait_matting.hef"
FONT_PATH = PROJECT_ROOT / "resources" / "font" / "SimpleHandmade.otf"
CAPTURE_FOLDER = PROJECT_ROOT / "captured_images"
OUTPUT_FOLDER = PROJECT_ROOT / "output"
RAW_FOLDER = PROJECT_ROOT / "raw"
SAVE_RAW_FILES = True
VIRTUAL_BACKDROP_ENABLED = True
DROPBOX_AUTHORIZATION_CODE = os.environ.get(
    "PHOTOBOOTH_DROPBOX_AUTHORIZATION_CODE",
    "",
)
DROPBOX_REDIRECT_URI = os.environ.get("DROPBOX_REDIRECT_URI", "")
DROPBOX_REFRESH_TOKEN = os.environ.get("DROPBOX_REFRESH_TOKEN", "")
DROPBOX_APP_KEY = os.environ.get("DROPBOX_APP_KEY", "")
DROPBOX_APP_SECRET = os.environ.get("DROPBOX_APP_SECRET", "")
DROPBOX_UPLOAD_PATH = os.environ.get("DROPBOX_UPLOAD_PATH", "/PhotoBooth/output")
CLOUDFLARE_WORKER_URL = os.environ.get(
    "PHOTOBOOTH_CLOUDFLARE_WORKER_URL",
    "https://photobooth.patrickrowenamendoza.workers.dev",
).rstrip("/")
CLOUDFLARE_API_SECRET = os.environ.get("PHOTOBOOTH_CLOUDFLARE_API_SECRET", "")
DROPBOX_QR_DISPLAY_SECONDS = 20.0
PORTRAIT_BACKDROP_FOLDER = PROJECT_ROOT / "resources" / "portrait_backdrop"
LANDSCAPE_BACKDROP_FOLDER = PROJECT_ROOT / "resources" / "landscape_backdrop"
INDIVIDUAL_FOREGROUND_FOLDER = PROJECT_ROOT / "resources" / "individual_foreground"
COLLAGE_BACKGROUND_FOLDER = PROJECT_ROOT / "resources" / "collage_background"
MAIN_FOREGROUND_FOLDER = PROJECT_ROOT / "resources" / "main_foreground"
HAND_DRAWING_PATH = Path(
    os.environ.get(
        "PHOTOBOOTH_HAND_DRAWING_PATH",
        str(PROJECT_ROOT / "resources" / "hand_drawing" / "hand.png"),
    )
).expanduser().resolve()

# Camera settings
CAMERA_ISO = "200"
CAMERA_APERTURE = "f/5.6"
CAMERA_SHUTTER_SPEED = "0.0062s"
CAMERA_FLASH_MODE = "iTTL"
CAMERA_METERING_MODE = "Center Weighted Average"
CAMERA_PROFILES = {
    "D7000": {
        "iso": CAMERA_ISO,
        "aperture": CAMERA_APERTURE,
        "shutter_speed": CAMERA_SHUTTER_SPEED,
        "metering_mode": CAMERA_METERING_MODE,
        "flash_mode": CAMERA_FLASH_MODE,
        "exposure_program": None,
    },
    "Z50": {
        "iso": CAMERA_ISO,
        "aperture": CAMERA_APERTURE,
        "shutter_speed": CAMERA_SHUTTER_SPEED,
        "metering_mode": CAMERA_METERING_MODE,
        "flash_mode": CAMERA_FLASH_MODE,
        "exposure_program": "M",
    },
}

# Gesture settings
GESTURE_HOLD_TIME = 2.0
GESTURE_ZONE_X = (0.095, 0.215)
GESTURE_ZONE_Y = (0.298, 0.601)

# Capture countdown settings
PHOTO_PROMPTS = (
    "Strike your best red-carpet pose!",
    "Give us your movie-star smile!",
    "Show off your most dramatic look!",
    "Pose like the star of the show!",
    "Share a little Hollywood glamour!",
    "Give the camera your award-winning smile!",
    "Strike a pose worthy of a movie poster!",
    "Show us your leading-role energy!",
    "Turn up the glamour and own the spotlight!",
    "Give us a look that says, 'I'm famous!'",
    "Pose like the paparazzi are watching!",
    "Make this your close-up moment!",
    "Show off your signature star pose!",
    "Bring the drama, darling!",
    "Smile like you just won an Oscar!",
    "Give us a little sparkle and confidence!",
    "Pose like you're walking the red carpet!",
    "Show us your best Hollywood expression!",
    "Take center stage and shine!",
    "Make this shot unforgettable!",
)
PROCESSING_PROMPTS = (
    "Hold up! Your awesomeness is loading!",
    "Warning! Too many good looks detected. Processing!",
    "Hang tight! We're making you look… well, still awesome!",
    "Processing your face… Please remain fabulous!",
    "Almost there! Our computer is thinking really hard!",
    "Stay cool! Your pixels are having a meeting!",
    "Please wait… Your smile is taking the scenic route!",
    "Just a sec! Even your good looks need processing!",
    "Whoa! That's a lot of good looks to process!",
    "Keep calm! Your face is loading in HD!",
    "Please wait… Your smile is under quality inspection!",
    "Hold on! We're counting all those beautiful pixels!",
    "Loading your best side… Please stand by!",
    "Almost done! Our computer needs a coffee break!",
    "Warning! Smile overload! System needs a moment!",
    "Be patient! Great photos don't rush themselves!",
    "Hold your horses! Your fabulousness is being processed!",
    "Even awesome takes a second! Hang tight!",
    "Turning your photo into a masterpiece!",
    "Beep boop! Calculating your level of fabulousness…",
    "Our pixels are working overtime!",
    "Don't blink! Your awesomeness is loading!",
    "Drumroll, please! Your masterpiece is almost ready!",
)
PROMPT_DISPLAY_SECONDS = 2.0
COUNTDOWN_SECONDS = 5

# MediaPipe confidence settings
MAX_HANDS = 2
MIN_HAND_DETECTION_CONFIDENCE = 0.6
MIN_HAND_PRESENCE_CONFIDENCE = 0.6
MIN_TRACKING_CONFIDENCE = 0.6