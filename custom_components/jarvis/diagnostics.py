from __future__ import annotations

from homeassistant.components.diagnostics import async_redact_data

from .const import CONF_JARVIS_TOKEN, CONF_JARVIS_URL

SCHWAERZEN = {CONF_JARVIS_TOKEN, CONF_JARVIS_URL}


async def async_get_config_entry_diagnostics(hass, entry) -> dict:
    c = entry.runtime_data.client
    return {
        "eintrag": async_redact_data(dict(entry.data), SCHWAERZEN),
        "optionen": async_redact_data(dict(entry.options), SCHWAERZEN),
        "status": {"verbunden": c.verbunden, "timer": len(c.timer), "airfryer_skript": c.airfryer.skript, "airfryer_sensor": c.airfryer.sensor},
    }
