"""Nikon camera profiles, configuration, and autofocus."""

import re
import time

import gphoto2 as gp

from .config import CAMERA_PROFILES
from .logging_utils import log


def get_camera_model(camera):
    """Return the connected camera model reported by libgphoto2."""

    return camera.get_abilities().model


def _camera_profile(camera):
    model = re.sub(r"[^a-z0-9]", "", get_camera_model(camera).lower())
    for profile_name, profile in CAMERA_PROFILES.items():
        if profile_name.lower() in model:
            return profile_name, profile
    log("No camera profile matched; using D7000 settings.")
    return "D7000", CAMERA_PROFILES["D7000"]


def configure_camera(camera):
    """Configure the connected Nikon using its model-specific profile."""

    try:
        profile_name, profile = _camera_profile(camera)
        log(f"Configuring camera with {profile_name} profile...")
        context = gp.Context()

        # --------------------------------------------------
        # ISO
        # --------------------------------------------------
        log(f"Setting ISO to {profile['iso']}")

        try:
            config = camera.get_config(context)
            settings = config.get_child_by_name("imgsettings")
            iso_widget = settings.get_child_by_name("iso")

            iso_widget.set_value(profile["iso"])
            camera.set_config(config, context)

            time.sleep(0.3)

            # Verify ISO
            config = camera.get_config(context)
            settings = config.get_child_by_name("imgsettings")
            iso_widget = settings.get_child_by_name("iso")

            log(f"ISO reported by camera: {iso_widget.get_value()}")

        except gp.GPhoto2Error as exc:
            log(f"Could not set ISO: {exc}")

        if profile["exposure_program"] is not None:
            config = camera.get_config(context)
            settings = config.get_child_by_name("capturesettings")
            widget = settings.get_child_by_name("expprogram")
            value = profile["exposure_program"]
            try:
                choices = widget.get_choices()
                value = next(
                    (
                        choice
                        for choice in choices
                        if choice.lower() in ("m", "manual")
                    ),
                    value,
                )
            except (AttributeError, gp.GPhoto2Error):
                pass
            log(f"Setting Exposure Mode to {value}")
            widget.set_value(value)
            camera.set_config(config, context)

        # --------------------------------------------------
        # Aperture
        # --------------------------------------------------
        config = camera.get_config(context)
        settings = config.get_child_by_name("capturesettings")
        widget = settings.get_child_by_name("f-number")

        log(f"Setting F-Number to {profile['aperture']}")

        widget.set_value(profile["aperture"])
        camera.set_config(config, context)

        # --------------------------------------------------
        # Shutter speed: 1/160 second
        # --------------------------------------------------
        config = camera.get_config(context)
        settings = config.get_child_by_name("capturesettings")
        widget = settings.get_child_by_name("shutterspeed")

        log(f"Setting Shutter Speed to {profile['shutter_speed']}")

        widget.set_value(profile["shutter_speed"])
        camera.set_config(config, context)

        # --------------------------------------------------
        # Exposure metering mode: Center Weighted Average
        # --------------------------------------------------
        config = camera.get_config(context)
        settings = config.get_child_by_name("capturesettings")
        widget = settings.get_child_by_name("exposuremetermode")

        metering_mode = profile["metering_mode"]
        if profile_name == "Z50":
            try:
                choices = widget.get_choices()
                metering_mode = next(
                    (
                        choice for choice in choices
                        if "center" in choice.lower()
                        and "weight" in choice.lower()
                    ),
                    metering_mode,
                )
            except (AttributeError, gp.GPhoto2Error):
                pass
        log(f"Setting Metering Mode to {metering_mode}")

        widget.set_value(metering_mode)
        camera.set_config(config, context)

        # --------------------------------------------------
        # Nikon flash mode: iTTL
        # --------------------------------------------------
        config = camera.get_config(context)
        settings = config.get_child_by_name("capturesettings")
        widget = settings.get_child_by_name("nikonflashmode")

        log(f"Nikon Flash Mode set to {profile['flash_mode']}")

        widget.set_value(profile["flash_mode"])
        camera.set_config(config, context)

        # --------------------------------------------------
        # Display current settings
        # --------------------------------------------------
        config = camera.get_config(context)
        settings = config.get_child_by_name("capturesettings")

        log("Camera configuration:")

        for label, widget_name in (
            ("Exposure", "expprogram"),
            ("Aperture", "f-number"),
            ("Shutter", "shutterspeed"),
            ("Metering", "exposuremetermode"),
            ("Flash", "nikonflashmode"),
        ):
            try:
                value = settings.get_child_by_name(
                    widget_name
                ).get_value()

                log(f"  {label}: {value}")

            except gp.GPhoto2Error as exc:
                log(f"  {label}: unavailable ({exc})")

    except gp.GPhoto2Error as exc:
        log(f"Could not configure camera: {exc}")


def autofocus(camera, context):
    """Trigger autofocus on the connected Nikon camera."""

    try:
        log("Reading autofocus control...")

        widget = camera.get_single_config(
            "autofocusdrive",
            context
        )

        log(f"Autofocus widget: {widget.get_name()}")
        log(f"Widget type: {widget.get_type()}")
        log(f"Current value: {widget.get_value()}")

        widget.set_value(1)

        log("Sending autofocus command...")

        camera.set_single_config(
            "autofocusdrive",
            widget,
            context
        )

        log("Autofocus command accepted.")

        time.sleep(1.0)

        return True

    except gp.GPhoto2Error as exc:
        log(f"gphoto2 autofocus error: {exc}")
        return False

    except Exception as exc:
        log(f"Unexpected autofocus error: {exc}")
        return False
