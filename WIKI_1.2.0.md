# Netatmo Weather Connect 1.2.0 – Wiki-Ergänzung

## Wichtiger Update-Hinweis

Ab 1.2.0 wird nur noch OAuth unterstützt. Der Legacy-Login (Netatmo-Kontopasswort und Web-Session) wurde entfernt. Anwender mit Legacy-Login müssen OAuth mit Client ID, Client Secret und Refresh Token vor dem Upgrade einrichten und prüfen. Bestehende OAuth-Installationen benötigen keine neue Anmeldung.

## Neuerungen

- Strenge UDP-Validierung; ausschliesslich sichere numerische Werte. Gültige UDP-Namen inklusive Umlauten bleiben unverändert.
- Fehlerhafte Einzelwerte werden isoliert. Konfigurierbare Ersatzwerte bleiben bei bekannten veralteten Werten auch dann wirksam, wenn der Rohwert ungültig ist.
- Gemeinsame Sperre für Worker und UDP-Auswahl; Benutzerentscheidungen bleiben erhalten.
- Sichere Dateirechte, atomare Konfigurations-/OAuth-Speicherung und zusätzliche CGI-Sicherheitsprüfungen.
- Upgrade-Sperren und Schutz vor der Wiederherstellung älterer Refresh-Tokens.
- Ausschliesslich verschlüsselte HTTPS-Verbindungen mit Zertifikatsprüfung zur Netatmo-API, kein Folgen von Weiterleitungen, Antwortlimit 5 MiB.
- Datenschutz-Hinweis auf der Log-Seite. In Loxone die Senderadresse auf die LoxBerry-IP begrenzen.
- AutoUpdate aktiv; LoxBerry ab 4.0.0.

Der tägliche Betrieb, der Minuten-Heartbeat, das bestehende Polling-Intervall und die gültigen UDP-Namen bleiben unverändert. Keine zusätzlichen Einstellungen bei bereits funktionierendem OAuth notwendig.

Danke an DiabloVmax1200 für den Security-Review: https://github.com/fuul1984/netatmo-weather-connect/issues/2

Repository: https://github.com/fuul1984/netatmo-weather-connect

Release: https://github.com/fuul1984/netatmo-weather-connect/releases/tag/v1.2.0
