"""Konstanten der Jarvis-Integration."""

from datetime import timedelta

DOMAIN = "jarvis"
VERSION = "0.5.0"

CONF_INSTANZ = "instanz"
CONF_JARVIS_URL = "jarvis_url"
CONF_JARVIS_TOKEN = "jarvis_token"
CONF_AIRFRYER_SKRIPT = "airfryer_skript"
CONF_AIRFRYER_SENSOR = "airfryer_meldung_sensor"
ALT_GATEWAY = ("gateway_url", "gateway_token")          # bis 0.4.x gespeichert; die Umstellung entfernt sie

STANDARD_INSTANZ = "haupt"
STANDARD_AIRFRYER_SKRIPT = "script.airfryer_programm"
STANDARD_AIRFRYER_SENSOR = "sensor.cosori_dual_blaze_letzte_meldung"
INSTANZEN = ("haupt", "garten")

AIRFRYER_WARTEN_S = 15
BEFEHL_ZEIT = 10
VERBINDEN_ZEIT = 10
BACKOFF_START = 1
BACKOFF_MAX = 60

EREIGNISSE = ("timer_fertig", "erinnerung_faellig")

SERVICE_TIMER_STARTEN = "timer_starten"
SERVICE_TIMER_STOPPEN = "timer_stoppen"
SERVICE_MELDUNG = "meldung"
SERVICE_AUFGABE_ANLEGEN = "aufgabe_anlegen"
SERVICE_AUFGABE_ERLEDIGT = "aufgabe_erledigt"

NICHT_ERREICHBAR = "Jarvis ist nicht erreichbar"

KALENDER_QUELLEN = ("termine", "geburtstage", "aufgaben", "dienst")
KALENDER_INTERVALL = timedelta(minutes=5)
KALENDER_ENTPRELLUNG = 1.0
KALENDER_MAX_TAGE = 100
