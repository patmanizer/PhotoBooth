"""Nikon camera profiles, configuration, and autofocus."""

import re
import time

import gphoto2 as gp

from .config import CAMERA_PROFILES
from .logging_utils import log


def get_camera_model(camera):
    """Return the connected camera model reported by libgphoto2."""

    return camera.get_abilities().model


def _get_camera_profile(model):
    normalized_model = re.sub(r"[^a-z0-9]", "", model.lower())
    for profile_name, profile in CAMERA_PROFILES.items():
        if profile_name.lower() in normalized_model:
            return profile_name, profile

    log(
        f"No camera profile matches '{model}'; "
        "using the D7000 profile."
    )
    return "D7000", CAMERA_PROFILES["D7000"]


def _resolve_widget_choice(widget, requested, setting_name):
    """Use a camera-supported choice matching a requested setting."""

    try:
        choices = widget.get_choices()
    except (AttributeError, gp.GPhoto2Error):
        return requested

    requested_normalized = re.sub(r"[^a-z0-9]", "", requested.lower())
    for choice in choices:
        if re.sub(r"[^a-z0-9]", "", choice.lower()) == requested_normalized:
            return choice

    if setting_name == "Metering":
        for choice in choices:
            normalized_choice = re.sub(r"[^a-z0-9]", "", choice.lower())
            if "center" in normalized_choice and "weight" in normalized_choice:
                return choice

    if setting_name == "Exposure":
        for choice in choices:
            if choice.lower() == "manual":
                return choice

    available_choices = ", ".join(choices)
    raise ValueError(
        f"Camera does not offer {setting_name} value '{requested}'. "
        f"Available choices: {available_choices}"
    )


def _set_setting(camera, context, group, widget_name, label, value):
    config = camera.get_config(context)
    widget = config.get_child_by_name(group).get_child_by_name(widget_name)
    supported_value = _resolve_widget_choice(widget, value, label)
    log(f"Setting {label} to {supported_value}")
    widget.set_value(supported_value)
    camera.set_config(config, context)


def configure_camera(camera):
    """Configure the connected Nikon using its model-specific profile."""

    model = get_camera_model(camera)
    profile_name, profile = _get_camera_profile(model)
    log(f"Configuring camera with {profile_name} profile ({model})...")
    context = gp.Context()

    _set_setting(
        camera, context, "imgsettings", "iso", "ISO", profile["iso"]
    )
    time.sleep(0.3)
    config = camera.get_config(context)
    iso = config.get_child_by_name("imgsettings").get_child_by_name("iso")
    log(f"ISO reported by camera: {iso.get_value()}")

    if profile["exposure_program"] is not None:
        _set_setting(
            camera,
            context,
            "capturesettings",
            "expprogram",
            "Exposure",
            profile["exposure_program"],
        )

    for widget_name, label, profile_key in (
        ("f-number", "F-Number", "aperture"),
        ("shutterspeed", "Shutter Speed", "shutter_speed"),
        ("exposuremetermode", "Metering", "metering_mode"),
        ("nikonflashmode", "Flash", "flash_mode"),
    ):
        _set_setting(
            camera,
            context,
            "capturesettings",
            widget_name,
            label,
            profile[profile_key],
        )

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
            value = settings.get_child_by_name(widget_name).get_value()
            log(f"  {label}: {value}")
        except gp.GPhoto2Error as exc:
            log(f"  {label}: unavailable ({exc})")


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