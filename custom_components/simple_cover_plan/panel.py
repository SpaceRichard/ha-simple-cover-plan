"""Registers the configuration panel (a single JavaScript module without build step)."""

from __future__ import annotations

from pathlib import Path

from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant

from .const import DOMAIN, PANEL_STATIC_URL, PANEL_TITLE, PANEL_URL_PATH, VERSION
from .state import Settings

_STATIC_KEY = f"{DOMAIN}_static_registered"
_ENTRY_KEY = f"{DOMAIN}_sidebar"  # what the registered panel shows in the sidebar


async def async_register_panel(hass: HomeAssistant, settings: Settings) -> None:
    """Register the panel, or again if its sidebar entry has changed."""
    if not hass.data.get(_STATIC_KEY):
        folder = Path(__file__).parent / "frontend"
        await hass.http.async_register_static_paths([StaticPathConfig(PANEL_STATIC_URL, str(folder), cache_headers=False)])
        hass.data[_STATIC_KEY] = True
    title = (settings.panel_title or PANEL_TITLE) if settings.panel_show else None
    entry = (title, settings.panel_icon)
    if PANEL_URL_PATH in hass.data.get(frontend.DATA_PANELS, {}):
        if hass.data.get(_ENTRY_KEY) == entry:
            return
        frontend.async_remove_panel(hass, PANEL_URL_PATH)
    hass.data[_ENTRY_KEY] = entry
    await panel_custom.async_register_panel(
        hass,
        webcomponent_name="simple-cover-plan-panel",
        frontend_url_path=PANEL_URL_PATH,
        module_url=f"{PANEL_STATIC_URL}/panel.js?v={VERSION}",
        sidebar_title=title,  # None: no sidebar entry, the address still works
        sidebar_icon=settings.panel_icon,
        config_panel_domain=DOMAIN,  # settings button on the integration page
        require_admin=True,
        config={},
        embed_iframe=False,
    )


def async_remove_panel(hass: HomeAssistant) -> None:
    if PANEL_URL_PATH in hass.data.get(frontend.DATA_PANELS, {}):
        frontend.async_remove_panel(hass, PANEL_URL_PATH)
