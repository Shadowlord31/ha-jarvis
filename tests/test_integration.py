from __future__ import annotations

import asyncio
import logging

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.diagnostics import get_diagnostics_for_config_entry

from custom_components.jarvis import airfryer
from custom_components.jarvis.const import (CONF_AIRFRYER_SENSOR, CONF_AIRFRYER_SKRIPT, CONF_INSTANZ, CONF_JARVIS_TOKEN,
                                            CONF_JARVIS_URL, DOMAIN)

from .conftest import JARVIS_TOKEN


def _id(hass, plattform, schluessel):
    return er.async_get(hass).async_get_entity_id(plattform, DOMAIN, f"{{}}_{schluessel}".format(
        hass.config_entries.async_entries(DOMAIN)[0].entry_id))


# ---------- Config Flow
async def _flow(hass, daten):
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert r["type"] is FlowResultType.FORM
    return await hass.config_entries.flow.async_configure(r["flow_id"], daten)


async def test_flow_erfolg(hass, daten):
    r = await _flow(hass, daten)
    assert r["type"] is FlowResultType.CREATE_ENTRY
    assert r["title"] == "Jarvis (haupt)"
    assert r["data"][CONF_JARVIS_TOKEN] == JARVIS_TOKEN
    await hass.async_block_till_done()
    for e in hass.config_entries.async_entries(DOMAIN):
        await hass.config_entries.async_unload(e.entry_id)


async def test_flow_falsches_jarvis_token(hass, daten):
    r = await _flow(hass, {**daten, CONF_JARVIS_TOKEN: "falsch-falsch-falsch"})
    assert r["type"] is FlowResultType.FORM and r["errors"] == {CONF_JARVIS_TOKEN: "jarvis_token"}


async def test_flow_jarvis_nicht_erreichbar(hass, daten):
    r = await _flow(hass, {**daten, CONF_JARVIS_URL: "ws://127.0.0.1:9/ws/ha"})
    assert r["errors"] == {CONF_JARVIS_URL: "jarvis_nicht_erreichbar"}


async def test_flow_ungueltige_adresse(hass, daten):
    r = await _flow(hass, {**daten, CONF_JARVIS_URL: "ftp://x"})
    assert r["errors"] == {CONF_JARVIS_URL: "ungueltige_adresse"}


async def test_flow_doppelt(hass, daten, eintrag):
    r = await _flow(hass, daten)
    assert r["type"] is FlowResultType.ABORT


async def test_options_flow(hass, eintrag):
    r = await hass.config_entries.options.async_init(eintrag.entry_id)
    assert r["type"] is FlowResultType.FORM
    felder = {str(k) for k in r["data_schema"].schema}
    assert felder == {CONF_JARVIS_URL, CONF_JARVIS_TOKEN, CONF_AIRFRYER_SKRIPT, CONF_AIRFRYER_SENSOR}
    basis = {CONF_JARVIS_URL: eintrag.data[CONF_JARVIS_URL], CONF_JARVIS_TOKEN: JARVIS_TOKEN}
    r = await hass.config_entries.options.async_configure(r["flow_id"], {**basis, CONF_JARVIS_TOKEN: "falsch-falsch-falsch"})
    assert r["errors"] == {CONF_JARVIS_TOKEN: "jarvis_token"}
    r = await hass.config_entries.options.async_configure(r["flow_id"], {**basis, CONF_AIRFRYER_SKRIPT: "script.fritteuse", CONF_AIRFRYER_SENSOR: "sensor.meldung"})
    assert r["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert eintrag.state is ConfigEntryState.LOADED
    assert eintrag.runtime_data.client.airfryer.skript == "script.fritteuse" and eintrag.runtime_data.client.airfryer.sensor == "sensor.meldung"


# ---------- Umstellung von 0.4.x
async def test_umstellung_ohne_gateway(hass, daten, fake_jarvis):
    alt = {**daten, "gateway_url": "http://gateway.invalid:3003", "gateway_token": "gateway-geheim"}
    e = MockConfigEntry(domain=DOMAIN, data=alt, options={"gateway_url": "http://x.invalid", "gateway_token": "y"}, unique_id="haupt", version=1)
    e.add_to_hass(hass)
    register = er.async_get(hass)
    routine = register.async_get_or_create("event", DOMAIN, f"{e.entry_id}_routine_guten_morgen", config_entry=e).entity_id
    assert await hass.config_entries.async_setup(e.entry_id)
    h = await fake_jarvis.naechste("hallo")
    await hass.async_block_till_done()
    assert e.version == 2 and "gateway_url" not in {**e.data, **e.options} and "gateway_token" not in {**e.data, **e.options}
    assert e.data[CONF_JARVIS_TOKEN] == JARVIS_TOKEN
    assert e.data[CONF_AIRFRYER_SKRIPT] == "script.airfryer_programm" and e.data[CONF_AIRFRYER_SENSOR] == "sensor.cosori_dual_blaze_letzte_meldung"
    assert register.async_get(routine) is None
    assert h["kann"] == ["airfryer"] and "gateway" not in h
    assert await hass.config_entries.async_unload(e.entry_id)


# ---------- Airfryer
PROGRAMM = {"typ": "airfryer", "zone": "zone_1", "modus": "AirFry", "temperatur": 180, "zeit": 12}


@pytest.fixture
async def fritteuse(hass, eintrag):
    """Ein Skript, das den Aufruf merkt und die Rueckmeldung im Sensor setzt (wie das Cosori-Skript)."""
    aufrufe = []
    sensor = "sensor.cosori_dual_blaze_letzte_meldung"
    hass.states.async_set(sensor, "alt")
    hass.states.async_set("script.airfryer_programm", "off")
    a = eintrag.runtime_data.client.airfryer
    a.skript, a.sensor = "script.airfryer_programm", sensor
    antwort = {"text": "OK - Zone 1: AirFry 180 C 12 min gesendet"}

    async def turn_on(call):
        aufrufe.append(dict(call.data))
        if antwort["text"]:
            hass.loop.call_later(0.05, hass.states.async_set, sensor, antwort["text"])

    hass.services.async_register("script", "turn_on", turn_on)
    return aufrufe, antwort


async def test_airfryer_senden(hass, fritteuse, fake_jarvis):
    aufrufe, _ = fritteuse
    a = await fake_jarvis.frage({"id": "1", **PROGRAMM})
    assert a == {"id": "1", "ok": True, "daten": {"vorher": "alt", "nachher": "OK - Zone 1: AirFry 180 C 12 min gesendet"}}
    assert aufrufe == [{"entity_id": "script.airfryer_programm", "variables": {"zone": "zone_1", "modus": "AirFry", "temperatur": 180, "zeit": 12}}]


async def test_airfryer_ohne_neue_meldung(hass, fritteuse, fake_jarvis, monkeypatch):
    monkeypatch.setattr(airfryer, "AIRFRYER_WARTEN_S", 0.2)
    aufrufe, antwort = fritteuse
    antwort["text"] = ""
    a = await fake_jarvis.frage({"id": "1", **PROGRAMM})
    assert a["ok"] is True and a["daten"] == {"vorher": "alt", "nachher": "alt"} and len(aufrufe) == 1


@pytest.mark.parametrize("aenderung", [{"temperatur": 300}, {"temperatur": "180"}, {"zeit": 0}, {"zone": ""}, {"modus": "x{{ 1 }}"}])
async def test_airfryer_falsche_werte(hass, fritteuse, fake_jarvis, aenderung):
    aufrufe, _ = fritteuse
    a = await fake_jarvis.frage({"id": "1", **PROGRAMM, **aenderung})
    assert a["ok"] is False and a["fehler"]["code"] == "invalid" and aufrufe == []


async def test_airfryer_skript_kommt_nicht_von_jarvis(hass, fritteuse, fake_jarvis):
    aufrufe, _ = fritteuse
    await fake_jarvis.frage({"id": "1", **PROGRAMM, "entity_id": "script.anderes", "skript": "script.anderes", "variables": {"x": 1}})
    assert aufrufe[0]["entity_id"] == "script.airfryer_programm" and set(aufrufe[0]["variables"]) == {"zone", "modus", "temperatur", "zeit"}


@pytest.mark.parametrize("skript,code", [("", "nicht_eingerichtet"), ("script.gibt_es_nicht", "nicht_gefunden"), ("switch.steckdose", "nicht_gefunden")])
async def test_airfryer_ohne_skript(hass, eintrag, fritteuse, fake_jarvis, skript, code):
    aufrufe, _ = fritteuse
    hass.states.async_set("switch.steckdose", "off")
    eintrag.runtime_data.client.airfryer.skript = skript
    a = await fake_jarvis.frage({"id": "1", **PROGRAMM})
    assert a["ok"] is False and a["fehler"]["code"] == code and aufrufe == []


async def test_gateway_anfrage_wird_sofort_abgelehnt(hass, eintrag, fake_jarvis):
    a = await fake_jarvis.frage({"id": "7", "typ": "gateway", "methode": "POST", "pfad": "/call", "body": {"entity_id": "lock.tuer"}})
    assert a["ok"] is False and a["fehler"]["code"] == "not_allowed"


# ---------- Anmeldung, hallo, Entitaeten
async def test_anmeldung_und_hallo(hass, daten, fake_jarvis):
    e = MockConfigEntry(domain=DOMAIN, data=daten, unique_id="haupt", version=2)
    e.add_to_hass(hass)
    assert await hass.config_entries.async_setup(e.entry_id)
    h = await fake_jarvis.naechste("hallo")
    assert fake_jarvis.kopfzeilen[0]["Authorization"] == f"Bearer {JARVIS_TOKEN}"
    assert fake_jarvis.abfragen[0]["instanz"] == "haupt" and fake_jarvis.abfragen[0]["version"]
    assert h["instanz"] == "haupt" and h["ha_version"] and h["kann"] == ["airfryer"]


async def test_ping_pong(hass, eintrag, fake_jarvis):
    await fake_jarvis.senden({"typ": "ping"})
    assert (await fake_jarvis.naechste("pong"))["typ"] == "pong"


async def test_entitaeten_und_timer(hass, eintrag, fake_jarvis):
    assert hass.states.get("binary_sensor.jarvis_haupt_connected").state == "on"
    assert hass.states.get("sensor.jarvis_haupt_active_timers").state == "0"
    assert hass.states.get("sensor.jarvis_haupt_next_timer").state == "unknown"
    await fake_jarvis.senden({"typ": "timer", "liste": [
        {"id": "a", "name": "Nudeln", "ende": "2030-01-01T12:10:00+00:00", "geraet": ""},
        {"id": "b", "name": "Ei", "ende": "2030-01-01T12:05:00+00:00", "geraet": ""}]})
    await asyncio.sleep(0.1)
    assert hass.states.get("sensor.jarvis_haupt_active_timers").state == "2"
    assert hass.states.get("sensor.jarvis_haupt_active_timers").attributes["timer"][0]["name"] == "Nudeln"
    assert hass.states.get("sensor.jarvis_haupt_next_timer").state == "2030-01-01T12:05:00+00:00"


async def test_ereignis(hass, eintrag, fake_jarvis):
    await fake_jarvis.senden({"typ": "ereignis", "art": "timer_fertig", "id": "a", "name": "Nudeln"})
    await asyncio.sleep(0.1)
    s = hass.states.get("event.jarvis_haupt_events")
    assert s.attributes["event_type"] == "timer_fertig" and s.attributes["id"] == "a" and s.attributes["name"] == "Nudeln"
    await fake_jarvis.senden({"typ": "ereignis", "art": "erinnerung_faellig", "id": "b", "name": "Arzt"})
    await asyncio.sleep(0.1)
    assert hass.states.get("event.jarvis_haupt_events").attributes["event_type"] == "erinnerung_faellig"
    await fake_jarvis.senden({"typ": "ereignis", "art": "unbekannt", "id": "c", "name": ""})
    await asyncio.sleep(0.1)
    assert hass.states.get("event.jarvis_haupt_events").attributes["event_type"] == "erinnerung_faellig"


# ---------- Services
async def test_timer_starten(hass, eintrag, fake_jarvis):
    fake_jarvis.befehl_antwort = lambda m: {"id": m["id"], "ok": True, "daten": {"id": "x1", "ende": "2030-01-01T00:10:00+00:00"}}
    r = await hass.services.async_call(DOMAIN, "timer_starten", {"dauer": {"minutes": 10}, "name": "Nudeln"}, blocking=True, return_response=True)
    assert r == {"id": "x1", "ende": "2030-01-01T00:10:00+00:00"}
    b = await fake_jarvis.naechste("befehl")
    assert (b["aktion"], b["dauer"], b["name"], b["ueberall"]) == ("timer_starten", 600, "Nudeln", True)


async def test_timer_stoppen(hass, eintrag, fake_jarvis):
    await hass.services.async_call(DOMAIN, "timer_stoppen", {"id": "abc"}, blocking=True)
    b = await fake_jarvis.naechste("befehl")
    assert b["aktion"] == "timer_stoppen" and b["timer_id"] == "abc" and b["id"] != "abc"
    await hass.services.async_call(DOMAIN, "timer_stoppen", {"alle": True}, blocking=True)
    assert (await fake_jarvis.naechste("befehl"))["alle"] is True
    for d in ({}, {"id": "a", "name": "b"}, {"alle": True, "name": "x"}):
        with pytest.raises(HomeAssistantError):
            await hass.services.async_call(DOMAIN, "timer_stoppen", d, blocking=True)


async def test_meldung(hass, eintrag, fake_jarvis):
    await hass.services.async_call(DOMAIN, "meldung", {"nachricht": "Wasch fertig", "titel": "Haus", "dringend": True, "ziel": "hub"}, blocking=True)
    b = await fake_jarvis.naechste("befehl")
    assert (b["aktion"], b["nachricht"], b["titel"], b["dringend"], b["sprechen"], b["ziel"]) == ("meldung", "Wasch fertig", "Haus", True, False, "hub")


async def test_meldung_person_wird_durchgereicht(hass, eintrag, fake_jarvis):
    for eingabe, soll in (("Thomas", ["Thomas"]), ("Thomas, Jenny", ["Thomas", "Jenny"]), (["Thomas", " Jenny "], ["Thomas", "Jenny"]), ("erwachsene", ["erwachsene"])):
        await hass.services.async_call(DOMAIN, "meldung", {"nachricht": "x", "person": eingabe}, blocking=True)
        b = await fake_jarvis.naechste("befehl")
        assert b["person"] == soll, (eingabe, b)
    for leer in ("", "  ", []):
        await hass.services.async_call(DOMAIN, "meldung", {"nachricht": "x", "person": leer}, blocking=True)
        assert "person" not in await fake_jarvis.naechste("befehl")
    await hass.services.async_call(DOMAIN, "meldung", {"nachricht": "x"}, blocking=True)
    assert "person" not in await fake_jarvis.naechste("befehl")


async def test_meldung_antwort_als_service_response(hass, eintrag, fake_jarvis):
    fake_jarvis.befehl_antwort = lambda m: {"id": m["id"], "ok": True, "daten": {
        "zugestellt": 1, "erreicht": 1, "personen": ["Thomas"], "nicht_erreicht": ["Jenny"]}}
    r = await hass.services.async_call(DOMAIN, "meldung", {"nachricht": "x", "person": "Thomas, Jenny"}, blocking=True, return_response=True)
    assert r == {"zugestellt": 1, "erreicht": 1, "personen": ["Thomas"], "nicht_erreicht": ["Jenny"]}
    fake_jarvis.befehl_antwort = lambda m: {"id": m["id"], "ok": True, "daten": {
        "zugestellt": 0, "erreicht": 0, "personen": [], "nicht_erreicht": ["Jenny"]}}
    r = await hass.services.async_call(DOMAIN, "meldung", {"nachricht": "x", "person": "Jenny"}, blocking=True, return_response=True)
    assert r["erreicht"] == 0 and r["nicht_erreicht"] == ["Jenny"]


async def test_meldung_antwort_von_aelterem_jarvis(hass, eintrag, fake_jarvis):
    fake_jarvis.befehl_antwort = lambda m: {"id": m["id"], "ok": True, "daten": {"zugestellt": 3}}
    r = await hass.services.async_call(DOMAIN, "meldung", {"nachricht": "x"}, blocking=True, return_response=True)
    assert r == {"zugestellt": 3, "erreicht": 3, "personen": [], "nicht_erreicht": []}


async def test_meldung_unbekannte_person_lesbarer_fehler(hass, eintrag, fake_jarvis):
    text = "Person oder Gruppe unbekannt: Oma. Erlaubt sind Thomas, Jenny und erwachsene, kinder, admins, familie."
    fake_jarvis.befehl_antwort = lambda m: {"id": m["id"], "ok": False, "fehler": {"code": "unknown_person", "text": text}}
    with pytest.raises(HomeAssistantError, match="Person oder Gruppe unbekannt: Oma"):
        await hass.services.async_call(DOMAIN, "meldung", {"nachricht": "x", "person": "Oma"}, blocking=True, return_response=True)
    with pytest.raises(HomeAssistantError, match="Erlaubt sind Thomas"):
        await hass.services.async_call(DOMAIN, "meldung", {"nachricht": "x", "person": "Oma"}, blocking=True)


async def test_aufgaben(hass, eintrag, fake_jarvis):
    await hass.services.async_call(DOMAIN, "aufgabe_anlegen", {"titel": "Müll", "liste": "Haus", "faellig_datum": "2030-02-03", "faellig_zeit": "18:30"}, blocking=True)
    b = await fake_jarvis.naechste("befehl")
    assert b["aktion"] == "aufgabe_anlegen" and b["faellig_datum"] == "2030-02-03" and b["faellig_zeit"] == "18:30" and "notiz" not in b
    await hass.services.async_call(DOMAIN, "aufgabe_erledigt", {"titel": "Müll"}, blocking=True)
    assert (await fake_jarvis.naechste("befehl"))["aktion"] == "aufgabe_erledigt"
    with pytest.raises(Exception):
        await hass.services.async_call(DOMAIN, "aufgabe_anlegen", {"titel": "x", "faellig_datum": "morgen"}, blocking=True)


async def test_service_fehler_von_jarvis(hass, eintrag, fake_jarvis):
    fake_jarvis.befehl_antwort = lambda m: {"id": m["id"], "ok": False, "fehler": {"code": "invalid", "text": "Dauer ungueltig"}}
    with pytest.raises(HomeAssistantError, match="Dauer ungueltig"):
        await hass.services.async_call(DOMAIN, "timer_starten", {"dauer": {"seconds": 5}}, blocking=True)


async def test_service_zeitgrenze(hass, eintrag, fake_jarvis, monkeypatch):
    from custom_components.jarvis import client
    monkeypatch.setattr(client, "BEFEHL_ZEIT", 0.2)
    fake_jarvis.befehl_antwort = lambda m: {"id": "andere", "ok": True, "daten": {}}
    with pytest.raises(HomeAssistantError, match="nicht rechtzeitig"):
        await hass.services.async_call(DOMAIN, "meldung", {"nachricht": "x"}, blocking=True)


# ---------- getrennt, Reconnect
async def test_getrennt_und_reconnect(hass, eintrag, fake_jarvis):
    n = fake_jarvis.verbindungen
    await fake_jarvis.senden({"typ": "timer", "liste": [{"id": "a", "name": "x", "ende": "2030-01-01T00:00:00+00:00"}]})
    await asyncio.sleep(0.1)
    await fake_jarvis.trennen()
    await asyncio.sleep(0.02)
    assert hass.states.get("binary_sensor.jarvis_haupt_connected").state == "off"
    assert hass.states.get("sensor.jarvis_haupt_active_timers").state == "unavailable"
    assert hass.states.get("sensor.jarvis_haupt_next_timer").state == "unavailable"
    assert hass.states.get("event.jarvis_haupt_events").state == "unavailable"
    with pytest.raises(HomeAssistantError, match="Jarvis ist nicht erreichbar"):
        await hass.services.async_call(DOMAIN, "meldung", {"nachricht": "x"}, blocking=True)
    await asyncio.wait_for(fake_jarvis.verbunden.wait(), 5)
    await fake_jarvis.naechste("hallo")
    await asyncio.sleep(0.05)
    assert fake_jarvis.verbindungen == n + 1
    assert hass.states.get("binary_sensor.jarvis_haupt_connected").state == "on"
    assert hass.states.get("sensor.jarvis_haupt_active_timers").state == "0"


async def test_jarvis_nicht_da_service(hass, daten):
    e = MockConfigEntry(domain=DOMAIN, data={**daten, CONF_JARVIS_URL: "ws://127.0.0.1:9/ws/ha"}, unique_id="haupt", version=2)
    e.add_to_hass(hass)
    assert await hass.config_entries.async_setup(e.entry_id)
    await asyncio.sleep(0.1)
    assert hass.states.get("binary_sensor.jarvis_haupt_connected").state == "off"
    with pytest.raises(HomeAssistantError, match="Jarvis ist nicht erreichbar"):
        await hass.services.async_call(DOMAIN, "timer_starten", {"dauer": {"seconds": 5}}, blocking=True)
    assert await hass.config_entries.async_unload(e.entry_id)


# ---------- Diagnose, Unload, Reload
async def test_diagnose_ohne_geheimnisse(hass, hass_client, eintrag, fake_jarvis):
    d = await get_diagnostics_for_config_entry(hass, hass_client, eintrag)
    text = str(d)
    for geheim in (JARVIS_TOKEN, fake_jarvis.url):
        assert geheim not in text
    assert d["status"]["verbunden"] is True


async def test_token_nicht_im_log(hass, caplog, daten, fake_jarvis):
    caplog.set_level(logging.DEBUG)
    e = MockConfigEntry(domain=DOMAIN, data={**daten, CONF_JARVIS_TOKEN: "falsch-falsch-falsch"}, unique_id="haupt", version=2)
    e.add_to_hass(hass)
    await hass.config_entries.async_setup(e.entry_id)
    await asyncio.sleep(0.2)
    await hass.config_entries.async_unload(e.entry_id)
    assert "falsch-falsch-falsch" not in caplog.text


async def test_unload_reload(hass, eintrag, fake_jarvis):
    assert hass.services.has_service(DOMAIN, "meldung")
    assert await hass.config_entries.async_unload(eintrag.entry_id)
    assert eintrag.state is ConfigEntryState.NOT_LOADED
    assert not hass.services.has_service(DOMAIN, "meldung")
    await asyncio.sleep(0.1)
    assert hass.states.get("binary_sensor.jarvis_haupt_connected").state == "unavailable"
    fake_jarvis.verbunden.clear()
    assert await hass.config_entries.async_setup(eintrag.entry_id)
    await asyncio.wait_for(fake_jarvis.verbunden.wait(), 5)
    await fake_jarvis.naechste("hallo")
    await asyncio.sleep(0.05)
    assert hass.services.has_service(DOMAIN, "meldung")
    assert hass.states.get("binary_sensor.jarvis_haupt_connected").state == "on"
    assert await hass.config_entries.async_reload(eintrag.entry_id)
    assert await hass.config_entries.async_unload(eintrag.entry_id)


def test_nur_der_eine_service_aufruf():
    """Ausser dem Airfryer-Skript ruft die Integration nichts in Home Assistant auf."""
    import pathlib
    treffer = {f.name: f.read_text(encoding="utf-8").count("async_call(") for f in pathlib.Path("custom_components/jarvis").glob("*.py")}
    assert {n: k for n, k in treffer.items() if k} == {"airfryer.py": 1}
    assert 'async_call("script", "turn_on", {"entity_id": self.skript' in pathlib.Path("custom_components/jarvis/airfryer.py").read_text(encoding="utf-8")


def _texte(knoten):
    if isinstance(knoten, dict):
        for v in knoten.values():
            yield from _texte(v)
    elif isinstance(knoten, list):
        for v in knoten:
            yield from _texte(v)
    elif isinstance(knoten, str):
        yield knoten


@pytest.mark.parametrize("datei", ["strings.json", "translations/de.json", "translations/en.json"])
def test_uebersetzungen_ohne_spitze_klammern(datei):
    import json
    import pathlib
    pfad = pathlib.Path(__file__).parent.parent / "custom_components" / "jarvis" / datei
    for text in _texte(json.loads(pfad.read_text(encoding="utf-8"))):
        assert "<" not in text and ">" not in text, f"{datei}: {text}"


async def test_timer_attribute_mit_id(hass, eintrag, fake_jarvis):
    await fake_jarvis.senden({"typ": "timer", "liste": [
        {"id": "a", "name": "Nudeln", "ende": "2030-01-01T12:10:00+00:00", "geraet": "pixel"},
        {"id": "b", "name": "Ei", "ende": "2030-01-01T12:05:00+00:00", "geraet": ""}]})
    await asyncio.sleep(0.1)
    erwartet = [{"id": "b", "name": "Ei", "endet": "2030-01-01T12:05:00+00:00", "geraet": ""},
                {"id": "a", "name": "Nudeln", "endet": "2030-01-01T12:10:00+00:00", "geraet": "pixel"}]
    assert hass.states.get("sensor.jarvis_haupt_next_timer").attributes["timer"] == erwartet
    assert sorted(hass.states.get("sensor.jarvis_haupt_active_timers").attributes["timer"], key=lambda t: t["id"]) == sorted(erwartet, key=lambda t: t["id"])
