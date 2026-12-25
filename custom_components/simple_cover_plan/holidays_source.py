"""Optional school holiday source: the German school holidays API."""

from __future__ import annotations

import logging
from datetime import date

import aiohttp
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import SCHOOL_HOLIDAYS_API
from .engine.holidays import Holiday, parse_school_holidays

_LOGGER = logging.getLogger(__name__)


class HolidayFetchError(Exception):
    """Raised when holidays could not be loaded."""


async def async_fetch_api(hass: HomeAssistant, state_code: str, today: date) -> list[Holiday]:
    """Load the current and the next year for one federal state."""
    session = async_get_clientsession(hass)
    holidays: list[Holiday] = []
    for year in (today.year, today.year + 1):
        try:
            async with session.get(
                SCHOOL_HOLIDAYS_API.format(year=year),
                params={"states": state_code},
                timeout=aiohttp.ClientTimeout(total=20),
            ) as response:
                response.raise_for_status()
                data = await response.json()
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise HolidayFetchError(f"School holidays API failed for {year}: {err}") from err
        if isinstance(data, list):
            holidays.extend(parse_school_holidays(data))
    return holidays
