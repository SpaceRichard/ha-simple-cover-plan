"""The 16 compass directions used to pick a window orientation."""

from __future__ import annotations

# German-style abbreviations (O = east) match the UI labels; N is 0 degrees.
DIRECTIONS = (
    "N", "NNO", "NO", "ONO", "O", "OSO", "SO", "SSO",
    "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW",
)  # fmt: skip


def bearing(direction: str) -> float:
    """Return the bearing in degrees (N = 0, E = 90, S = 180, W = 270)."""
    try:
        return DIRECTIONS.index(direction.upper()) * 22.5
    except ValueError as err:
        raise ValueError(f"Unknown compass direction: {direction}") from err
