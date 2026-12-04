from __future__ import annotations

import re

from homeassistant.components.event import EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er

from .const import EREIGNISSE, ROUTINE_EREIGNIS
from .entity import JarvisEntitaet

ROUTINE_ID = re.compile(r"[a-z0-9_]{1,64}")


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([Ereignisse(entry)])
    routinen = Routinen(hass, entry, async_add_entities)
    entry.async_on_unload(entry.runtime_data.client.bei_routinen(routinen.abgleichen))
    entry.async_on_unload(entry.runtime_data.client.bei_routine(routinen.gestartet))


class Ereignisse(JarvisEntitaet, EventEntity):
    _attr_event_types = list(EREIGNISSE)

    def __init__(self, entry) -> None:
        super().__init__(entry, "ereignisse")

    @property
    def available(self) -> bool:
        return self.client.verbunden

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self.client.bei_ereignis(self._ereignis))

    def _ereignis(self, m: dict) -> None:
        if m.get("art") in EREIGNISSE:
            self._trigger_event(m["art"], {"id": m.get("id"), "name": m.get("name")})
            self.async_write_ha_state()


class Routine(JarvisEntitaet, EventEntity):
    """Eine Routine aus Jarvis. Fuehrt selbst nichts aus; Automationen haengen an der Zustandsaenderung."""

    _attr_event_types = [ROUTINE_EREIGNIS]
    _attr_icon = "mdi:playlist-play"

    def __init__(self, entry, routine_id: str, name: str, aktiv: bool) -> None:
        super().__init__(entry, f"routine_{routine_id}")
        self._attr_translation_key = "routine"
        self._attr_name = name
        self.routine_id, self.aktiv = routine_id, aktiv
        self.entity_id = f"event.jarvis_routine_{routine_id}"

    @property
    def available(self) -> bool:
        return self.client.verbunden and self.client.routinen is not None and self.aktiv

    @callback
    def ausloesen(self, m: dict) -> None:
        self._trigger_event(ROUTINE_EREIGNIS, {k: m.get(k) for k in ("routine_id", "name", "person", "geraet")})
        self.async_write_ha_state()


class Routinen:
    """Haelt die Event-Entitaeten passend zur Liste von Jarvis. Geloescht wird nur, wenn eine Liste da ist, nie wegen einer getrennten Leitung."""

    def __init__(self, hass: HomeAssistant, entry, async_add_entities) -> None:
        self.hass, self.entry, self.hinzu = hass, entry, async_add_entities
        self.entitaeten: dict[str, Routine] = {}

    @callback
    def abgleichen(self, liste: list[dict]) -> None:
        soll = {str(r.get("id")): r for r in liste if ROUTINE_ID.fullmatch(str(r.get("id")))}
        register = er.async_get(self.hass)
        praefix = f"{self.entry.entry_id}_routine_"
        for e in er.async_entries_for_config_entry(register, self.entry.entry_id):
            if e.domain == "event" and e.unique_id.startswith(praefix) and e.unique_id[len(praefix):] not in soll:
                register.async_remove(e.entity_id)
        for rid in [r for r in self.entitaeten if r not in soll]:
            del self.entitaeten[rid]
        neu = []
        for rid, r in soll.items():
            name, aktiv = str(r.get("name") or rid), r.get("aktiv") is True
            entitaet = self.entitaeten.get(rid)
            if entitaet is None:
                self.entitaeten[rid] = Routine(self.entry, rid, name, aktiv)
                neu.append(self.entitaeten[rid])
                continue
            entitaet._attr_name, entitaet.aktiv = name, aktiv
            if entitaet.hass is not None:          # in HA deaktivierte Entitaeten sind nicht geladen
                entitaet.async_write_ha_state()
        if neu:
            self.hinzu(neu)

    @callback
    def gestartet(self, m: dict) -> None:
        entitaet = self.entitaeten.get(str(m.get("routine_id")))
        if entitaet is not None and entitaet.hass is not None and entitaet.aktiv:
            entitaet.ausloesen(m)
