# Sicherheitshinweise

Dies ist ein privates Hobbyprojekt ohne Garantie und ohne kommerziellen Support. Die Nutzung erfolgt auf eigene Verantwortung (siehe Lizenz).

## Was die Integration tut und nicht tut

- Die Integration verbindet sich **ausgehend** zu Jarvis. Sie öffnet keinen Port in Home Assistant.
- Das Jarvis-Token liegt nur im Config Entry und wird weder geloggt noch in der Diagnose ausgegeben.
- Jarvis kann über die Leitung genau eine Sache auslösen: das in der Integration gewählte Airfryer-Skript, mit Zone, Modus, Temperatur und Zeit in festen Grenzen. Welches Skript läuft, bestimmt allein Home Assistant.
- Verwende `wss://`, wenn die Leitung nicht im vertrauenswürdigen Heimnetz bleibt.

## Sicherheitslücke melden

Bitte melde Sicherheitslücken **nicht** als öffentliches Issue, sondern vertraulich über den Reiter **Security → Report a vulnerability** dieses Repositories.

Ich kümmere mich in meiner Freizeit darum, kann aber keine festen Reaktionszeiten zusagen.
