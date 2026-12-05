"""Jarvis: eine Verbindung zwischen Jarvis und Home Assistant (Timer, Meldungen, Aufgaben, Kalender, Airfryer)."""

from __future__ import annotations

import logging
from dataclasses import dataclass

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .airfryer import Airfryer
from .client import JarvisClient
from .const import (ALT_GATEWAY, CONF_AIRFRYER_SENSOR, CONF_AIRFRYER_SKRIPT, CONF_INSTANZ, CONF_JARVIS_TOKEN, CONF_JARVIS_URL, DOMAIN,
                    STANDARD_AIRFRYER_SENSOR, STANDARD_AIRFRYER_SKRIPT, SERVICE_AUFGABE_ANLEGEN, SERVICE_AUFGABE_ERLEDIGT, SERVICE_MELDUNG, SERVICE_TIMER_STARTEN,
                    SERVICE_TIMER_STOPPEN, NICHT_ERREICHBAR)
from .kalender import KalenderDaten

_LOGGER = logging.getLogger(__name__)
PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR, Platform.EVENT, Platform.CALENDAR]


@dataclass
class Laufzeit:
    client: JarvisClient
    kalender: KalenderDaten


type JarvisConfigEntry = ConfigEntry[Laufzeit]

_INSTANZ = {vol.Optional("instanz"): cv.string}
_DATUM = vol.Match(r"^\d{4}-\d{2}-\d{2}$")
_ZEIT = vol.Match(r"^\d{2}:\d{2}$")

SCHEMA_TIMER_STARTEN = vol.Schema({**_INSTANZ, vol.Required("dauer"): cv.time_period, vol.Optional("name", default=""): cv.string,
                                   vol.Optional("ueberall", default=True): cv.boolean})
SCHEMA_TIMER_STOPPEN = vol.Schema({**_INSTANZ, vol.Optional("id"): cv.string, vol.Optional("name"): cv.string,
                                   vol.Optional("alle"): cv.boolean})
SCHEMA_MELDUNG = vol.Schema({**_INSTANZ, vol.Required("nachricht"): cv.string, vol.Optional("titel"): cv.string,
                             vol.Optional("symbol"): cv.string, vol.Optional("dringend", default=False): cv.boolean,
                             vol.Optional("sprechen", default=False): cv.boolean, vol.Optional("ziel", default="alle"): cv.string,
                             vol.Optional("person"): cv.ensure_list_csv})
SCHEMA_AUFGABE_ANLEGEN = vol.Schema({**_INSTANZ, vol.Required("titel"): cv.string, vol.Optional("liste"): cv.string,
                                     vol.Optional("faellig_datum"): _DATUM, vol.Optional("faellig_zeit"): _ZEIT,
                                     vol.Optional("notiz"): cv.string})
SCHEMA_AUFGABE_ERLEDIGT = vol.Schema({**_INSTANZ, vol.Required("titel"): cv.string, vol.Optional("liste"): cv.string})


def _client(hass: HomeAssistant, instanz: str | None) -> JarvisClient:
    eintraege = [e for e in hass.config_entries.async_entries(DOMAIN) if getattr(e, "runtime_data", None)]
    if instanz:
        eintraege = [e for e in eintraege if e.entry_id == instanz or e.data.get(CONF_INSTANZ) == instanz]
    if not eintraege:
        raise HomeAssistantError(NICHT_ERREICHBAR)
    if len(eintraege) > 1:
        raise HomeAssistantError("Mehrere Jarvis-Instanzen eingerichtet: bitte 'instanz' angeben")
    return eintraege[0].runtime_data.client


def _felder(call: ServiceCall, *namen: str) -> dict:
    return {n: call.data[n] for n in namen if call.data.get(n) not in (None, "")}


async def _timer_starten(call: ServiceCall) -> dict:
    d = await _client(call.hass, call.data.get("instanz")).befehl(
        "timer_starten", dauer=int(call.data["dauer"].total_seconds()), name=call.data["name"], ueberall=call.data["ueberall"])
    return {"id": d.get("id"), "ende": d.get("ende")}


async def _timer_stoppen(call: ServiceCall) -> dict:
    angaben = [bool(call.data.get("id")), bool(call.data.get("name")), bool(call.data.get("alle"))]
    if sum(angaben) != 1:
        raise HomeAssistantError("Bitte genau eine Angabe machen: Id, Name oder Alle (die Id steht in den Attributen des Sensors Nächster Timer).")
    felder = _felder(call, "name")
    if call.data.get("id"):
        felder["timer_id"] = call.data["id"]
    if call.data.get("alle"):
        felder["alle"] = True
    return await _client(call.hass, call.data.get("instanz")).befehl("timer_stoppen", **felder)


async def _meldung(call: ServiceCall) -> dict:
    felder = _felder(call, "nachricht", "titel", "symbol", "ziel")
    personen = [str(p).strip() for p in call.data.get("person") or [] if str(p).strip()]
    if personen:
        felder["person"] = personen
    d = await _client(call.hass, call.data.get("instanz")).befehl(
        "meldung", **felder, dringend=call.data["dringend"], sprechen=call.data["sprechen"])
    erreicht = d.get("erreicht", d.get("zugestellt", 0))
    return {"zugestellt": erreicht, "erreicht": erreicht, "personen": d.get("personen") or [], "nicht_erreicht": d.get("nicht_erreicht") or []}


async def _aufgabe_anlegen(call: ServiceCall) -> dict:
    return await _client(call.hass, call.data.get("instanz")).befehl(
        "aufgabe_anlegen", **_felder(call, "titel", "liste", "faellig_datum", "faellig_zeit", "notiz"))


async def _aufgabe_erledigt(call: ServiceCall) -> dict:
    return await _client(call.hass, call.data.get("instanz")).befehl("aufgabe_erledigt", **_felder(call, "titel", "liste"))


def _services(hass: HomeAssistant) -> None:
    if hass.services.has_service(DOMAIN, SERVICE_TIMER_STARTEN):
        return
    for name, fn, schema, antwort in (
        (SERVICE_TIMER_STARTEN, _timer_starten, SCHEMA_TIMER_STARTEN, SupportsResponse.OPTIONAL),
        (SERVICE_TIMER_STOPPEN, _timer_stoppen, SCHEMA_TIMER_STOPPEN, SupportsResponse.OPTIONAL),
        (SERVICE_MELDUNG, _meldung, SCHEMA_MELDUNG, SupportsResponse.OPTIONAL),
        (SERVICE_AUFGABE_ANLEGEN, _aufgabe_anlegen, SCHEMA_AUFGABE_ANLEGEN, SupportsResponse.OPTIONAL),
        (SERVICE_AUFGABE_ERLEDIGT, _aufgabe_erledigt, SCHEMA_AUFGABE_ERLEDIGT, SupportsResponse.OPTIONAL),
    ):
        hass.services.async_register(DOMAIN, name, fn, schema=schema, supports_response=antwort)


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Bis 0.4.x (Version 1): Gateway-Adresse und -Token waren Pflicht und jede Routine hatte eine Event-Entitaet. Beides entfaellt;
    Airfryer-Skript und Meldungs-Sensor bekommen die bisher in Jarvis ueblichen Werte."""
    if entry.version > 2:
        return False
    if entry.version == 1:
        daten = {k: v for k, v in entry.data.items() if k not in ALT_GATEWAY}
        daten.setdefault(CONF_AIRFRYER_SKRIPT, STANDARD_AIRFRYER_SKRIPT)
        daten.setdefault(CONF_AIRFRYER_SENSOR, STANDARD_AIRFRYER_SENSOR)
        optionen = {k: v for k, v in entry.options.items() if k not in ALT_GATEWAY}
        register = er.async_get(hass)
        for e in er.async_entries_for_config_entry(register, entry.entry_id):
            if e.domain == "event" and e.unique_id.startswith(f"{entry.entry_id}_routine_"):
                register.async_remove(e.entity_id)
        hass.config_entries.async_update_entry(entry, data=daten, options=optionen, version=2)
        _LOGGER.info("Jarvis: Einrichtung ohne Gateway umgestellt")
    return True


async def async_setup_entry(hass: HomeAssistant, entry: JarvisConfigEntry) -> bool:
    session = async_get_clientsession(hass)
    daten = {**entry.data, **entry.options}
    airfryer = Airfryer(hass, daten.get(CONF_AIRFRYER_SKRIPT), daten.get(CONF_AIRFRYER_SENSOR))
    client = JarvisClient(hass, session, daten[CONF_INSTANZ], daten[CONF_JARVIS_URL], daten[CONF_JARVIS_TOKEN], airfryer)
    kalender = KalenderDaten(hass, client)
    entry.async_on_unload(client.bei_verbunden(lambda: hass.async_create_task(kalender.async_request_refresh())))
    entry.async_on_unload(client.bei_kalender(lambda: hass.async_create_task(kalender.async_request_refresh())))
    entry.runtime_data = Laufzeit(client, kalender)
    _services(hass)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    client.start()
    entry.async_on_unload(entry.add_update_listener(_neu_laden))
    return True


async def _neu_laden(hass: HomeAssistant, entry: JarvisConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: JarvisConfigEntry) -> bool:
    ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if ok:
        await entry.runtime_data.client.stop()
        if not any(e.entry_id != entry.entry_id and getattr(e, "runtime_data", None) for e in hass.config_entries.async_entries(DOMAIN)):
            for name in (SERVICE_TIMER_STARTEN, SERVICE_TIMER_STOPPEN, SERVICE_MELDUNG, SERVICE_AUFGABE_ANLEGEN, SERVICE_AUFGABE_ERLEDIGT):
                hass.services.async_remove(DOMAIN, name)
    return ok
