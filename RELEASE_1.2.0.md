# Netatmo Weather Connect v1.2.0 – Security & OAuth

Dieses Release verbessert die Sicherheit und Update-Stabilität von Netatmo Weather Connect. Vielen Dank an **DiabloVmax1200** für den ausführlichen Security- und Code-Review in [GitHub Issue #2](https://github.com/fuul1984/netatmo-weather-connect/issues/2).

## Wichtig vor dem Update

**Version 1.2.0 unterstützt ausschliesslich OAuth.** Der bisherige Legacy-Login mit Netatmo-Kontopasswort und Web-Session wurde vollständig entfernt.

Wer noch den Legacy-Login verwendet, muss vor dem Update in der bisherigen Version OAuth mit Client ID, Client Secret und Refresh Token einrichten und einen erfolgreichen Abruf prüfen. In der Netatmo Developer App nur die benötigte Berechtigung `read_station` wählen. Bereits funktionierende OAuth-Installationen benötigen keine erneute Anmeldung. Ohne vollständige OAuth-Einrichtung ist nach dem Update kein API-Abruf möglich.

## Neuerungen

- **UDP-Sicherheit:** Strikte Validierung der Messwerte und UDP-Schlüssel. Ungültige Werte oder Schlüssel werden nicht gesendet; bestehende gültige UDP-Namen inklusive Umlauten bleiben erhalten.
- **Robustere Messwertverarbeitung:** Einzelne fehlerhafte Werte brechen den gesamten Abruf nicht mehr ab. Bei bekannten veralteten Messwerten bleibt die konfigurierte numerische Ersatzwertlogik auch bei ungültigen Rohwerten wirksam.
- **Sichere UDP-Auswahl:** Gemeinsame Sperre verhindert, dass ein laufender Worker parallel gespeicherte Benutzerentscheidungen überschreibt.
- **Sichere Speicherung:** Private temporäre Dateien, atomare Speicherung, strengere CGI- und CSRF-Prüfungen sowie koordinierte OAuth-Speicherung.
- **Robusteres Upgrade:** Ein laufender Worker bzw. Token-Refresh wird vor dem Sichern berücksichtigt. Zeitlich begrenzte Upgrade-Sperren und Schutz vor dem Überschreiben neuerer Refresh-Tokens.
- **Netatmo-API:** Ausschliesslich HTTPS mit Zertifikatsprüfung, keine Weiterleitungen, maximal 5 MiB Antwortgrösse.
- **Weitere Verbesserungen:** Sichere LoxBerry-Pfade, Codebereinigung, Heartbeat-Key-Prüfung sowie Hinweise zu UDP-Sicherheit und Datenschutz.

## Kompatibilität

- LoxBerry **4.0.0 oder neuer**.
- Bestehende gültige UDP-Namen, die UDP-Auswahl, Miniserver, OAuth-Daten, Intervalle, Heartbeat- und Ersatzwert-Einstellungen bleiben erhalten.
- Scheduler, Worker und Logging aus Version 1.1.0 bleiben bestehen.
- AutoUpdate ist aktiviert; beide Update-Kanäle verwenden den gemeinsamen stabilen Release-Tag `v1.2.0`.
- Empfehlung in Loxone: Die Senderadresse des virtuellen UDP-Eingangs auf die LoxBerry-IP beschränken. Persönliche Stations- oder Modulnamen vor dem Teilen von Logs anonymisieren.

## Praxistest

Die internen Security-Teststände wurden am 18.12.2026 auf einem produktiv genutzten LoxBerry getestet. Die Logs zeigen erfolgreiche regelmässige und manuelle Abrufe und die selbstständige Wiederaufnahme nach temporären HTTP-503-Fehlern. Die automatische OAuth-Token-Erneuerung mit dem abschliessenden Teststand 1.1.2 war ebenfalls erfolgreich.

Aus diesem getesteten Stand entstand die Version 1.2.0 ohne funktionale Änderungen.

Vielen Dank an alle Tester und Anwender!
