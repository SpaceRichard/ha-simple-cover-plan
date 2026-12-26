"""Sun protection: blind position from sun position and window geometry."""

from __future__ import annotations

import math

from .compass import bearing
from .models import Cover


def angle_diff(a: float, b: float) -> float:
    """Smallest signed difference a - b in degrees, in the range (-180, 180]."""
    return ((a - b + 180.0) % 360.0) - 180.0


def sun_in_view(cover: Cover, azimuth: float, elevation: float, min_elevation: float = 3.0) -> bool:
    """Does the sun shine onto the window (inside the view range and above the minimum height)?"""
    if cover.orientation is None or elevation < min_elevation:
        return False
    if cover.skylight:
        # The sun hits the tilted pane if it is in front of its plane (independent of the view range).
        delta = math.radians(angle_diff(azimuth, bearing(cover.orientation)))
        height, pitch = math.radians(elevation), math.radians(cover.pitch)
        return math.cos(height) * math.cos(delta) * math.sin(pitch) + math.sin(height) * math.cos(pitch) > 1e-6
    delta = abs(angle_diff(azimuth, bearing(cover.orientation)))
    return delta <= cover.view_range and delta < 90.0


def shading_position(
    cover: Cover, azimuth: float, elevation: float, min_elevation: float = 3.0, min_position: int = 0
) -> int | None:
    """Return the position in percent (0 closed, 100 open) or None if no shading is needed.

    The lower edge of the blind sits at h = depth * tan(elevation) / cos(delta), where delta is the
    azimuth difference between sun and window. The position is h mapped onto the window height. The
    result is never below the plan's or the cover's minimum position.
    """
    if not sun_in_view(cover, azimuth, elevation, min_elevation):
        return None
    if cover.skylight:
        return _skylight_position(cover, azimuth, elevation, min_position)
    span = cover.window_top - cover.window_bottom
    if span <= 0:
        return None
    delta = angle_diff(azimuth, bearing(cover.orientation or "N"))
    edge = cover.depth * math.tan(math.radians(elevation)) / math.cos(math.radians(delta))
    percent = round((edge - cover.window_bottom) / span * 100.0)
    if percent >= 100:
        return None
    return int(max(percent, cover.min_position, min_position, 0))


def _skylight_position(cover: Cover, azimuth: float, elevation: float, min_position: int) -> int | None:
    """Roof window: the blind closes from the top. With c = cos(delta)/tan(elevation), sill height u
    and pitch b, an open length s lets the sun reach s*cos(b) + (u + s*sin(b))*c into the room,
    measured from the lower edge of the window."""
    delta = math.radians(angle_diff(azimuth, bearing(cover.orientation or "N")))
    pitch = math.radians(cover.pitch)
    c = math.cos(delta) / math.tan(math.radians(elevation))
    open_length = (cover.depth - cover.window_bottom * c) / (math.cos(pitch) + c * math.sin(pitch))
    percent = round(open_length / cover.window_length * 100.0)
    if percent >= 100:
        return None
    return int(max(percent, cover.min_position, min_position, 0))


def view_windows(cover: Cover, samples: list[tuple[int, float, float]]) -> list[tuple[int, int]]:
    """Times of a day (minute of day) in which the sun shines onto the window. ``samples`` are
    (minute, azimuth, elevation), in order."""
    windows: list[tuple[int, int]] = []
    start: int | None = None
    last = 0
    for minute, azimuth, elevation in samples:
        if sun_in_view(cover, azimuth, elevation):
            start = minute if start is None else start
            last = minute
        elif start is not None:
            windows.append((start, last))
            start = None
    if start is not None:
        windows.append((start, last))
    return windows
