"""Der einzige Befehl, den Jarvis in Home Assistant ausloesen kann: ein Airfryer-Programm an das hier gewaehlte Skript geben.

Jarvis nennt nur Zone, Modus, Temperatur und Zeit. Welches Skript laeuft und welcher Sensor die Rueckmeldung traegt, wird allein in der
Integration eingestellt. Nach dem Start wird bis zu 15 s auf eine neue Meldung des Sensors gewartet; bewertet wird sie in Jarvis.
"""

from __future__ import annotations

import asyncio
import re

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_track_state_change_event

from .const import AIRFRYER_WARTEN_S

WORT = re.compile(r"^[A-Za-z0-9ÄÖÜäöüß _-]{1,40}$")
OHNE_WERT = ("", "unknown", "unavailable")


class AirfryerFehler(Exception):
    def __init__(self, code: str, text: str):
        super().__init__(text)
        self.code, self.text = code, text


def werte_pruefen(m: dict) -> dict:
    """Nur die vier erwarteten Angaben, in den Grenzen des Geraets."""
    zone, modus, temperatur, zeit = (m.get(k) for k in ("zone", "modus", "temperatur", "zeit"))
    for text in (zone, modus):
        if not isinstance(text, str) or not WORT.match(text):
            raise AirfryerFehler("invalid", "Zone oder Modus ist ungültig.")
    for zahl, von, bis, name in ((temperatur, 35, 240, "Temperatur"), (zeit, 1, 720, "Zeit")):
        if not isinstance(zahl, int) or isinstance(zahl, bool) or not von <= zahl <= bis:
            raise AirfryerFehler("invalid", f"{name} ist ungültig ({von} bis {bis}).")
    return {"zone": zone, "modus": modus, "temperatur": temperatur, "zeit": zeit}


class Airfryer:
    def __init__(self, hass: HomeAssistant, skript: str, sensor: str) -> None:
        self.hass, self.skript, self.sensor = hass, skript or "", sensor or ""
        self._sperre = asyncio.Lock()

    def _meldung(self) -> str | None:
        zustand = self.hass.states.get(self.sensor) if self.sensor else None
        return None if zustand is None or zustand.state in OHNE_WERT else zustand.state

    async def senden(self, m: dict) -> dict:
        """{"vorher": Meldung | None, "nachher": Meldung | None}. Wirft AirfryerFehler; dann wurde nichts gestartet."""
        werte = werte_pruefen(m)
        if not self.skript:
            raise AirfryerFehler("nicht_eingerichtet", "In der Jarvis-Integration ist kein Airfryer-Skript gewählt.")
        zustand = self.hass.states.get(self.skript)
        if not self.skript.startswith("script.") or zustand is None or zustand.state == "unavailable":
            raise AirfryerFehler("nicht_gefunden", f"Das Airfryer-Skript {self.skript} gibt es in Home Assistant nicht.")
        async with self._sperre:
            neu = asyncio.Event()

            @callback
            def geaendert(event) -> None:
                alt, jetzt = event.data.get("old_state"), event.data.get("new_state")
                if jetzt is not None and jetzt.state not in OHNE_WERT and (alt is None or alt.state != jetzt.state):
                    neu.set()

            abmelden = async_track_state_change_event(self.hass, [self.sensor], geaendert) if self.sensor else None
            try:
                vorher = self._meldung()
                try:
                    await self.hass.services.async_call("script", "turn_on", {"entity_id": self.skript, "variables": werte}, blocking=True)
                except Exception as e:  # noqa: BLE001 - jede Ablehnung von HA geht als Text an Jarvis
                    raise AirfryerFehler("skript_fehler", f"Das Skript ließ sich nicht starten ({type(e).__name__}).")
                if vorher is not None:                  # ohne lesbaren Sensor gibt es keine Rueckmeldung, auf die man warten koennte
                    try:
                        await asyncio.wait_for(neu.wait(), AIRFRYER_WARTEN_S)
                    except TimeoutError:
                        pass
                return {"vorher": vorher, "nachher": self._meldung()}
            finally:
                if abmelden:
                    abmelden()
