# Releases erstellen

Das Repository benötigt für Releases keine GitHub Action und keinen speziellen Build-Job. LoxBerry lädt das automatisch erzeugte ZIP des jeweiligen Git-Tags.

## Vor einem Release

1. Regressionen, Security, Python-/Shell-Syntax, CGI, Paket und Update-Sicherheit prüfen.
2. Sicherstellen, dass Config, OAuth-Tokens, Miniserver, UDP-Auswahl, Intervalle, Gerätezuordnungen und Heartbeat-Einstellungen erhalten bleiben.
3. Versionsnummer zentral in `plugin.cfg` aktualisieren; generierte Fallback-Werte in postinstall/postupgrade aus dieser Version ableiten.
4. `release.cfg` und `prerelease.cfg` auf die neue Version und den passenden Tag ausrichten (bei separaten Vorab-Versionen nur den Vorabkanal ändern).
5. CHANGELOG, README, Release-Beschreibung und Wiki-Informationen aktualisieren.
6. Den installierbaren ZIP-Stand mit dem freigegebenen Teststand vergleichen.

## Git-Tag und AutoUpdate

Für Version X.Y.Z gelten:

```text
ARCHIVEURL=https://github.com/fuul1984/netatmo-weather-connect/archive/refs/tags/vX.Y.Z.zip
INFOURL=https://github.com/fuul1984/netatmo-weather-connect/releases/tag/vX.Y.Z
```

Die AutoUpdate-Metadaten auf main dürfen erst auf den neuen Tag verweisen, wenn Tag-Archiv und Release-Seite verfügbar sind. Praktischer Ablauf:

1. Vom aktuellen main einen Release-Branch erstellen und alle vorbereiteten Dateien dort als gemeinsamen Stand committen.
2. Tag vX.Y.Z auf genau diesem fertigen Commit erstellen und pushen.
3. GitHub-Release aus dem Tag veröffentlichen, als stabil (kein Pre-Release) markieren und ZIP-Archiv prüfen.
4. Release-Branch ohne Änderungen am Release-Stand nach main übernehmen. Damit werden beide AutoUpdate-Kanäle erst nach Verfügbarkeit des Archivs umgestellt.
5. In LoxBerry ein AutoUpdate von der bisherigen stabilen Version und anschliessend API, OAuth, UDP, Heartbeat, Einstellungen sowie Reboot prüfen.

Ein einmal veröffentlichter Tag wird nicht verschoben. Ein separates ZIP-Asset ist bei dieser Architektur nicht erforderlich; der GitHub-Quellcode-ZIP enthält die Plugin-Dateien.

## Validierter Release-Pfad zu 1.0.0

0.0.14 → 0.9.0 → 0.9.1 → 1.0.0 wurde praktisch geprüft (AutoUpdate, Konfiguration, OAuth, Scheduler/Worker, UDP, Reboot und Cron-Bereinigung).
