# Netatmo Weather Connect v1.0.2

**Release-Titel:** Netatmo Weather Connect v1.0.2 – Unicode-Fix für UDP-Auswahl

## Beschreibung für GitHub

Dieses Wartungsrelease behebt einen Fehler beim Speichern der UDP-Auswahl: Werte von Netatmo-Modulen mit Umlauten, `ß` oder anderen Unicode-Zeichen wurden nach dem Speichern unbeabsichtigt deaktiviert. Die Formularfeldnamen werden jetzt ASCII-sicher kodiert; gespeicherte UDP-Schlüssel und die an Loxone übertragenen UDP-Namen bleiben unverändert.

Außerdem wird eine unvollständige Formularübertragung erkannt und abgewiesen, statt aktivierte Werte still auf `false` zu setzen.

Enthält alle Verbesserungen aus v1.0.1: konfigurierbare Ersatzwerte, korrigierte Scheduler-/Heartbeat-Logik, UDP-Auffrischung und Logrotation (2,5 MiB + eine Sicherung).

**Upgrade:** ZIP über LoxBerry-Pluginverwaltung installieren. Vorhandene OAuth-Tokens, Konfiguration, Geräte- und UDP-Auswahl bleiben erhalten.

**Vor Veröffentlichung prüfen:** Praxis-Test der UDP-Auswahl bei Unicode-Modulen und bei unveränderten Modulen; API/Heartbeat/UDP nach dem Upgrade; anschließend Commit, Tag `v1.0.2`, Release Label `None`.

**AutoUpdate:** `release.cfg` und `prerelease.cfg` zeigen auf `v1.0.2`. Die Links werden erst nach dem Hochladen von Commit und Tag gültig.
