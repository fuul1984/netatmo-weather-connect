# Releases erstellen

Dieses Repository benötigt für Releases **keine GitHub Action und keinen speziellen Build-Job**. LoxBerry lädt das von GitHub automatisch erzeugte ZIP des jeweiligen Git-Tags.

## Vor einem Release

1. Code, Regressionen und Security prüfen.
2. Upgrade-Sicherheit prüfen: Auth/OAuth/Tokens, Miniserver, UDP-Auswahl, Intervalle, Pluginstatus, Gerätezuordnungen und Heartbeat-Einstellungen müssen erhalten bleiben.
3. `plugin.cfg` -> `[PLUGIN] VERSION` auf die neue Version setzen.
4. `release.cfg` bzw. bei einem getrennten Testkanal `prerelease.cfg` auf dieselbe Version und den passenden Tag aktualisieren.
5. `CHANGELOG.md` und bei Bedarf `README.md` aktualisieren.
6. Python- und Shell-Syntax sowie das Installationspaket prüfen.

## Tag und AutoUpdate

Für Version `X.Y.Z` werden folgende URLs verwendet:

```text
ARCHIVEURL=https://github.com/fuul1984/netatmo-weather-connect/archive/refs/tags/vX.Y.Z.zip
INFOURL=https://github.com/fuul1984/netatmo-weather-connect/releases/tag/vX.Y.Z
```

Danach:

```text
git add .
git commit -m "Release X.Y.Z"
git push origin main
git tag -a vX.Y.Z -m "Netatmo Weather Connect X.Y.Z"
git push origin vX.Y.Z
```

Anschließend kann auf GitHub ein Release aus dem Tag `vX.Y.Z` erstellt werden. Ein separates ZIP-Release-Asset ist nicht erforderlich.

## Wichtige Reihenfolge

Der Tag darf erst erstellt werden, wenn der Commit bereits exakt den zu veröffentlichenden Stand enthält. Ein einmal veröffentlichter Tag sollte nicht nachträglich auf einen anderen Commit verschoben werden.

## Release Candidate 0.9.0

0.9.0 dient insbesondere dazu, den realen Upgrade- und AutoUpdate-Weg vor 1.0.0 zu testen:

```text
0.0.14 -> 0.9.0 -> spaeterer Testrelease -> 1.0.0
```

Vor 1.0.0 sollen mindestens geprüft sein:

- AutoUpdate erkennt die neue Version
- Download des GitHub-Tag-Archivs funktioniert
- Upgrade läuft ohne Verlust der Konfiguration
- OAuth/Refresh Token bleiben erhalten
- Heartbeat-Schwelle bleibt erhalten
- Scheduler/Worker starten nach Upgrade und Reboot zuverlässig
- UDP-Versand funktioniert nach Upgrade und Reboot
- keine alten direkten Cron-Auslöser tauchen wieder auf
