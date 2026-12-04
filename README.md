# Jarvis for Home Assistant

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://github.com/hacs/integration)
[![GitHub Release](https://img.shields.io/github/release/Shadowlord31/ha-jarvis.svg)](https://github.com/Shadowlord31/ha-jarvis/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

One connection between the self-hosted family assistant **Jarvis** and Home Assistant:

```
Jarvis (NAS, Docker)  <-- WebSocket (outbound from HA) -->  Integration "jarvis"  -->  Gateway add-on  -->  Home Assistant
```

---

## 🇩🇪 Deutsch

### Was macht die Integration?

- Verbindet sich **ausgehend** per WebSocket mit Jarvis (`ws://<NAS-IP>:8340/ws/ha`) – kein offener Port in Home Assistant nötig.
- Reicht Anfragen von Jarvis an das **Jarvis-Gateway-Add-on** durch (nur eine feste Positivliste von Pfaden).
- Meldet Zustandsänderungen der im Gateway freigegebenen Entitäten an Jarvis.
- Stellt Dienste, Sensoren, ein Ereignis, Routinen-Ereignisse und vier Kalender für Timer, Meldungen und Aufgaben bereit.

### Installation (HACS)

1. HACS → Integrationen → ⋮ → *Benutzerdefinierte Repositories* → `https://github.com/Shadowlord31/ha-jarvis` (Kategorie *Integration*).
2. **Jarvis** installieren und Home Assistant **neu starten** (nicht nur den Browser neu laden).
3. In Jarvis (`config.json`) `"ha_integration": {"aktiv": true, "token": "<mind. 16 Zeichen>"}` setzen und den Container neu starten.
4. Einstellungen → Geräte & Dienste → Integration hinzufügen → **Jarvis**: Instanz, Jarvis-Adresse und -Token, Gateway-Adresse (Standard `http://3744e95d-jarvis-gateway:3003`) und Gateway-Token eintragen. Beide Verbindungen werden geprüft.

### Dienste

| Dienst | Zweck |
|---|---|
| `jarvis.timer_starten` | Timer starten (`dauer`, `name`, `ueberall`); Antwort `{id, ende}` |
| `jarvis.timer_stoppen` | Timer stoppen (genau eins von `id`, `name`, `alle`) |
| `jarvis.meldung` | Meldung anzeigen (`nachricht`, `titel`, `symbol`, `dringend`, `sprechen`, `ziel`, `person`); Antwort `{erreicht, personen, nicht_erreicht}` |
| `jarvis.aufgabe_anlegen` | To-Do-Aufgabe anlegen |
| `jarvis.aufgabe_erledigt` | To-Do-Aufgabe abhaken |

#### Meldung an bestimmte Personen

`ziel` ist `alle`, `handy`, `browser`, `display` oder der Name eines Geräts (Jarvis ab dem Stand „eine Ansicht“; ältere Werte `hub` und `flur` gelten weiter). `person` schickt die Meldung nur auf die Geräte dieser Personen (Geräte, bei denen in Jarvis der Standardsprecher gesetzt ist): ein Name (`Thomas`), mehrere Namen (`Thomas, Jenny` oder als YAML-Liste) oder eine Gruppe (`erwachsene`, `kinder`, `admins`, `familie`). Ohne `person` geht die Meldung wie bisher an das `ziel`. Ein unbekannter Name bricht die Aktion mit einer lesbaren Fehlermeldung ab, es wird nichts gesendet. Mit `response_variable` lässt sich prüfen, ob jemand erreicht wurde (setzt Jarvis ab dem Stand mit Meldung an Personen voraus):

```yaml
- action: jarvis.meldung
  data:
    nachricht: Die Waschmaschine ist fertig.
    person: Thomas
  response_variable: antwort
- if:
    - condition: template
      value_template: "{{ antwort.erreicht == 0 }}"
  then:
    - action: script.telegram_notify   # Rückfall
```

Antwort: `erreicht` (Zahl der Verbindungen), `personen` (erreichte Personen), `nicht_erreicht` (Personen ohne verbundenes Gerät).

### Entitäten (Gerät „Jarvis (<Instanz>)“)

`binary_sensor.jarvis_verbunden`, `sensor.jarvis_aktive_timer`, `sensor.jarvis_naechster_timer`, `event.jarvis_ereignisse` (`timer_fertig`, `erinnerung_faellig`). Ist Jarvis nicht erreichbar, sind die Sensoren *nicht verfügbar* und die Dienste melden „Jarvis ist nicht erreichbar“. Es wird nichts zwischengespeichert.

### Routinen (ab 0.4.0)

Je Jarvis-Routine mit eingeschalteter Übergabe (Jarvis-Admin → *Routinen*) gibt es `event.jarvis_routine_<id>` (die ID zeigt der Jarvis-Admin mit Kopierknopf). Ereignistyp `gestartet`, Attribute `routine_id`, `name`, `person` (Name oder `unbekannt`) und `geraet` (Gerätename in Jarvis). **Die Integration führt selbst nichts aus** – was passiert, legst du in Automationen fest.

- Anlegen, Umbenennen, Deaktivieren und Löschen in Jarvis kommt ohne Neustart an. Deaktivierte Routinen sind *nicht verfügbar*, gelöschte verschwinden.
- Ist die Verbindung weg, sind die Entitäten nicht verfügbar, gelöscht wird dabei nichts. Verpasste Ereignisse werden nicht nachgeholt.
- Voraussetzung ist ein Jarvis-Stand mit Routinen; mit einem älteren passiert nichts.

Beispiel-Automation:

```yaml
- alias: Nach der Guten-Morgen-Routine
  triggers:
    - trigger: state
      entity_id: event.jarvis_routine_guten_morgen
  conditions:
    # nicht beim Wiederverbinden oder Neustart auslösen
    - condition: template
      value_template: >
        {{ trigger.from_state is not none and trigger.from_state.state != 'unavailable'
           and trigger.to_state.state not in ['unavailable', 'unknown'] }}
    - condition: template
      value_template: "{{ trigger.to_state.attributes.geraet == 'Echo Küche' }}"
    - condition: template
      value_template: "{{ trigger.to_state.attributes.person in ['unbekannt', 'Anna'] }}"
  actions:
    - action: light.turn_on
      target:
        entity_id: light.kueche
```

### Kalender (ab 0.3.0, nur Anzeige)

Vier Kalender-Entitäten zeigen, was in Jarvis ansteht: `calendar.jarvis_haupt_termine`, `calendar.jarvis_haupt_geburtstage`, `calendar.jarvis_haupt_aufgaben`, `calendar.jarvis_haupt_dienst` (der Teil nach `jarvis_` ist der Instanzname; in einer englischen HA-Oberfläche heißen sie *Appointments*, *Birthdays*, *Tasks*, *Duty*). Anlegen, Ändern und Abhaken bleibt in Jarvis.

- Abruf von gestern bis in 14 Tage, alle 5 Minuten, nach jedem Wiederverbinden und sofort, wenn sich in Jarvis etwas ändert (Meldung `kalender_geaendert`).
- Die Entität zeigt den laufenden oder nächsten Eintrag; die Kalenderansicht holt ihren Zeitraum direkt bei Jarvis (höchstens 100 Tage).
- *Nicht verfügbar* ist ein Kalender, wenn die Verbindung steht, Jarvis den Befehl nicht kennt (älterer Stand) oder das Modul dahinter in Jarvis nicht aktiv ist (z. B. `dienstplan` für „Dienst“). Das steht einmal im Log; alles andere läuft weiter.
- Nach dem Update in HACS Home Assistant **neu starten**.

### Sicherheit

Siehe [SECURITY.md](SECURITY.md). Zugangsdaten stehen nur im Config Entry; die Diagnose schwärzt sie.

---

## 🇬🇧 English

### What does it do?

- Connects **outbound** via WebSocket to Jarvis (`ws://<NAS-IP>:8340/ws/ha`) – no open port needed in Home Assistant.
- Forwards Jarvis requests to the **Jarvis gateway add-on** (fixed allow-list of paths only).
- Reports state changes of entities released by the gateway to Jarvis.
- Provides services, sensors and an event entity for timers, notices and tasks.

### Installation (HACS)

1. HACS → Integrations → ⋮ → *Custom repositories* → `https://github.com/Shadowlord31/ha-jarvis` (type *Integration*).
2. Install **Jarvis** and **restart** Home Assistant (a browser reload is not enough).
3. In Jarvis' `config.json` set `"ha_integration": {"aktiv": true, "token": "<at least 16 characters>"}` and restart the container.
4. Settings → Devices & services → Add integration → **Jarvis**: instance, Jarvis address and token, gateway address (default `http://3744e95d-jarvis-gateway:3003`) and gateway token. Both connections are checked.

### Services

`jarvis.timer_starten`, `jarvis.timer_stoppen`, `jarvis.meldung`, `jarvis.aufgabe_anlegen`, `jarvis.aufgabe_erledigt` (see Deutsch above for fields).

### Entities (device "Jarvis (<instance>)")

`binary_sensor.jarvis_verbunden`, `sensor.jarvis_aktive_timer`, `sensor.jarvis_naechster_timer`, `event.jarvis_ereignisse`. While Jarvis is unreachable the sensors are *unavailable* and services raise "Jarvis ist nicht erreichbar". Nothing is cached.

### Routines (since 0.4.0)

Every Jarvis routine with hand-over enabled (Jarvis admin → *Routinen*) gets `event.jarvis_routine_<id>`. Event type `gestartet`, attributes `routine_id`, `name`, `person` (name or `unbekannt`) and `geraet` (device name in Jarvis). The integration runs no actions itself; use automations (trigger on the state change, condition on `person`/`geraet`, ignore transitions from `unavailable`, see the example in the German section). Creating, renaming, disabling and deleting in Jarvis arrives without a restart; a dropped connection deletes nothing and missed events are not replayed.

### Calendars (since 0.3.0, display only)

Four calendar entities show what is coming up in Jarvis: `calendar.jarvis_haupt_appointments`, `calendar.jarvis_haupt_birthdays`, `calendar.jarvis_haupt_tasks`, `calendar.jarvis_haupt_duty` (the part after `jarvis_` is the instance name; a German HA UI names them *Termine*, *Geburtstage*, *Aufgaben*, *Dienst*). Creating, changing and completing stays in Jarvis.

- Fetched from yesterday up to 14 days ahead, every 5 minutes, after every reconnect and immediately when something changes in Jarvis (message `kalender_geaendert`).
- The entity shows the current or next entry; the calendar view asks Jarvis directly for its range (at most 100 days).
- A calendar is *unavailable* when the connection is down, Jarvis does not know the command (older version) or the module behind it is not active in Jarvis (e.g. `dienstplan` for "Duty"). This is logged once; everything else keeps working.
- After updating in HACS, **restart** Home Assistant.

### Security

See [SECURITY.md](SECURITY.md). Credentials live only in the config entry; diagnostics redact them.
