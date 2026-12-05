# Jarvis for Home Assistant

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://github.com/hacs/integration)
[![GitHub Release](https://img.shields.io/github/release/Shadowlord31/ha-jarvis.svg)](https://github.com/Shadowlord31/ha-jarvis/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

One connection between the self-hosted family assistant **Jarvis** and Home Assistant:

```
Jarvis (NAS, Docker)  <-- WebSocket (outbound from HA) -->  Integration "jarvis"  -->  Home Assistant
```

---

## 🇩🇪 Deutsch

### Was macht die Integration?

- Verbindet sich **ausgehend** per WebSocket mit Jarvis (`ws://<NAS-IP>:8340/ws/ha`, am besten über das Heimnetz) – kein offener Port in Home Assistant nötig.
- Stellt Dienste, Sensoren, ein Ereignis und vier Kalender für Timer, Meldungen und Aufgaben bereit.
- Führt für Jarvis genau **eines** aus: ein Airfryer-Programm an das hier gewählte Skript geben. Sonst steuert Jarvis nichts.

### Installation (HACS)

1. HACS → Integrationen → ⋮ → *Benutzerdefinierte Repositories* → `https://github.com/Shadowlord31/ha-jarvis` (Kategorie *Integration*).
2. **Jarvis** installieren und Home Assistant **neu starten** (nicht nur den Browser neu laden).
3. In der Jarvis-Admin-Seite unter Verbindungen die Home-Assistant-Integration einschalten und ein Token (mind. 16 Zeichen) setzen.
4. Einstellungen → Geräte & Dienste → Integration hinzufügen → **Jarvis**: Instanz, Jarvis-Adresse im Heimnetz und Token; optional Airfryer-Skript und Meldungs-Sensor.

### Update von 0.4.x

Die Einrichtung stellt sich beim ersten Start selbst um: Gateway-Adresse und -Token werden gelöscht, die Routinen-Ereignisse (`event.jarvis_routine_*`) entfernt, als Airfryer-Skript wird `script.airfryer_programm` und als Sensor `sensor.cosori_dual_blaze_letzte_meldung` eingetragen. Abweichende Namen wählst du unter **Konfigurieren**. Automationen, die auf `event.jarvis_routine_*` hören, laufen nicht mehr. Das Gateway-Add-on braucht die Integration nicht mehr.

### Airfryer

Jarvis schickt nur Zone, Modus, Temperatur (35–240 °C) und Zeit (1–720 Minuten). Die Integration startet damit das gewählte Skript (Variablen `zone`, `modus`, `temperatur`, `zeit`), wartet bis zu 15 Sekunden auf eine neue Meldung des Sensors und gibt sie an Jarvis zurück. Rückfrage und Berechtigung prüft Jarvis.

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

- Connects **outbound** via WebSocket to Jarvis (`ws://<NAS-IP>:8340/ws/ha`, preferably over the home network) – no open port needed in Home Assistant.
- Provides services, sensors, an event entity and four calendars for timers, notices and tasks.
- Executes exactly **one** thing for Jarvis: handing an air fryer programme to the script chosen here.

### Installation (HACS)

1. HACS → Integrations → ⋮ → *Custom repositories* → `https://github.com/Shadowlord31/ha-jarvis` (type *Integration*).
2. Install **Jarvis** and **restart** Home Assistant (a browser reload is not enough).
3. In the Jarvis admin page (connections) enable the Home Assistant integration and set a token (at least 16 characters).
4. Settings → Devices & services → Add integration → **Jarvis**: instance, Jarvis address in the home network and token; optionally air fryer script and message sensor.

Updating from 0.4.x migrates the setup by itself: gateway address and token and the routine events are removed; the air fryer script and sensor get their usual default names.

### Services

`jarvis.timer_starten`, `jarvis.timer_stoppen`, `jarvis.meldung`, `jarvis.aufgabe_anlegen`, `jarvis.aufgabe_erledigt` (see Deutsch above for fields).

### Entities (device "Jarvis (<instance>)")

`binary_sensor.jarvis_verbunden`, `sensor.jarvis_aktive_timer`, `sensor.jarvis_naechster_timer`, `event.jarvis_ereignisse`. While Jarvis is unreachable the sensors are *unavailable* and services raise "Jarvis ist nicht erreichbar". Nothing is cached.

### Calendars (since 0.3.0, display only)

Four calendar entities show what is coming up in Jarvis: `calendar.jarvis_haupt_appointments`, `calendar.jarvis_haupt_birthdays`, `calendar.jarvis_haupt_tasks`, `calendar.jarvis_haupt_duty` (the part after `jarvis_` is the instance name; a German HA UI names them *Termine*, *Geburtstage*, *Aufgaben*, *Dienst*). Creating, changing and completing stays in Jarvis.

- Fetched from yesterday up to 14 days ahead, every 5 minutes, after every reconnect and immediately when something changes in Jarvis (message `kalender_geaendert`).
- The entity shows the current or next entry; the calendar view asks Jarvis directly for its range (at most 100 days).
- A calendar is *unavailable* when the connection is down, Jarvis does not know the command (older version) or the module behind it is not active in Jarvis (e.g. `dienstplan` for "Duty"). This is logged once; everything else keeps working.
- After updating in HACS, **restart** Home Assistant.

### Security

See [SECURITY.md](SECURITY.md). Credentials live only in the config entry; diagnostics redact them.
