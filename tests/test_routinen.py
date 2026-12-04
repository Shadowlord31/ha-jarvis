from __future__ import annotations

import asyncio

from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.helpers import entity_registry as er

from custom_components.jarvis.const import DOMAIN

MORGEN = {"id": "guten_morgen", "name": "Guten Morgen", "aktiv": True}
NACHT = {"id": "gute_nacht", "name": "Gute Nacht", "aktiv": True}
EID = "event.jarvis_routine_guten_morgen"


async def _liste(hass, fake, *routinen):
    await fake.senden({"typ": "routinen", "liste": list(routinen)})
    await asyncio.sleep(0.1)
    await hass.async_block_till_done()


async def _ausloesen(hass, fake, rid="guten_morgen", **mehr):
    await fake.senden({"typ": "routine", "routine_id": rid, "name": "Guten Morgen", "person": "unbekannt", "geraet": "Echo", **mehr})
    await asyncio.sleep(0.1)
    await hass.async_block_till_done()


def _register(hass):
    return sorted(e.unique_id.split("_routine_")[1] for e in er.async_get(hass).entities.values()
                  if e.platform == DOMAIN and "_routine_" in e.unique_id)


async def test_anlegen_und_ereignis(hass, eintrag, fake_jarvis):
    await _liste(hass, fake_jarvis, MORGEN, NACHT)
    s = hass.states.get(EID)
    assert s is not None and s.state == "unknown"
    assert s.attributes["friendly_name"].endswith("Guten Morgen")
    assert er.async_get(hass).async_get(EID).unique_id == f"{eintrag.entry_id}_routine_guten_morgen"
    assert hass.states.get("event.jarvis_routine_gute_nacht") is not None
    await _ausloesen(hass, fake_jarvis)
    s = hass.states.get(EID)
    assert s.state != "unknown" and s.attributes["event_type"] == "gestartet"
    assert {k: s.attributes[k] for k in ("routine_id", "name", "person", "geraet")} == {
        "routine_id": "guten_morgen", "name": "Guten Morgen", "person": "unbekannt", "geraet": "Echo"}
    assert hass.states.get("event.jarvis_routine_gute_nacht").state == "unknown"
    vorher = s.state
    await asyncio.sleep(0.05)
    await _ausloesen(hass, fake_jarvis, person="Anna")
    s = hass.states.get(EID)
    assert s.state != vorher and s.attributes["person"] == "Anna"
    await _ausloesen(hass, fake_jarvis, rid="gibt_es_nicht")


async def test_umbenennen_deaktivieren_loeschen(hass, eintrag, fake_jarvis):
    await _liste(hass, fake_jarvis, MORGEN, NACHT)
    await _liste(hass, fake_jarvis, {**MORGEN, "name": "Morgens"}, NACHT)
    assert hass.states.get(EID).attributes["friendly_name"].endswith("Morgens")
    assert _register(hass) == ["gute_nacht", "guten_morgen"]
    await _liste(hass, fake_jarvis, {**MORGEN, "aktiv": False}, NACHT)
    assert hass.states.get(EID).state == STATE_UNAVAILABLE
    await _ausloesen(hass, fake_jarvis)
    assert hass.states.get(EID).state == STATE_UNAVAILABLE
    await _liste(hass, fake_jarvis, MORGEN, NACHT)
    assert hass.states.get(EID).state != STATE_UNAVAILABLE
    await _liste(hass, fake_jarvis, NACHT)
    assert hass.states.get(EID) is None and _register(hass) == ["gute_nacht"]
    await _liste(hass, fake_jarvis, MORGEN, NACHT)
    assert hass.states.get(EID) is not None


async def test_getrennt_loescht_nichts_und_reconnect(hass, eintrag, fake_jarvis):
    await _liste(hass, fake_jarvis, MORGEN, NACHT)
    await _ausloesen(hass, fake_jarvis)
    vorher = hass.states.get(EID).state
    n = fake_jarvis.verbindungen
    await fake_jarvis.trennen()
    await asyncio.wait_for(fake_jarvis.verbunden.wait(), 5)
    assert fake_jarvis.verbindungen > n
    await hass.async_block_till_done()
    assert _register(hass) == ["gute_nacht", "guten_morgen"]
    assert hass.states.get(EID).state == STATE_UNAVAILABLE      # ohne neue Liste: nichts geloescht, nicht verfuegbar
    await _liste(hass, fake_jarvis, MORGEN)                     # Gute Nacht wurde inzwischen geloescht
    assert hass.states.get(EID).state == vorher
    assert _register(hass) == ["guten_morgen"]


async def test_neu_laden_und_loeschen_waehrend_ha_aus(hass, eintrag, fake_jarvis):
    await _liste(hass, fake_jarvis, MORGEN, NACHT)
    assert await hass.config_entries.async_reload(eintrag.entry_id)
    await fake_jarvis.naechste("hallo")                          # die neue Leitung
    await hass.async_block_till_done()
    assert _register(hass) == ["gute_nacht", "guten_morgen"]
    await _liste(hass, fake_jarvis, MORGEN)
    assert _register(hass) == ["guten_morgen"]
    assert hass.states.get(EID).state != STATE_UNAVAILABLE


async def test_aelteres_jarvis_ohne_routinen(hass, eintrag, fake_jarvis):
    assert _register(hass) == []
    await _ausloesen(hass, fake_jarvis)
    assert hass.states.get(EID) is None
    assert hass.states.get("event.jarvis_haupt_events") is not None
    await fake_jarvis.senden({"typ": "routinen", "liste": "kaputt"})
    await asyncio.sleep(0.1)
    assert hass.states.get("binary_sensor.jarvis_haupt_connected").state == "on"
