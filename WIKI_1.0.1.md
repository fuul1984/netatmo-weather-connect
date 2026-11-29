# Netatmo Weather Connect 1.0.1 – Wiki-Ergänzung

## Neu in Version 1.0.1

- Auf der Seite **UDP** können unter **Ersatzwerte bei veralteten Messdaten konfigurieren** numerische Ersatzwerte pro Messwerttyp festgelegt werden.
- Die unter **Einstellungen** festgelegte Aktualitätsgrenze gilt weiterhin pro Messwert. Ein erfolgreicher API-Abruf bedeutet nicht, dass alle Daten aktuell sind.
- Der Heartbeat `Netatmo.Heartbeat=1/0` wird durch den Minutenscheduler unabhängig vom Wetterdatenabruf gesendet. Seine Fehlerbewertung richtet sich nach der konfigurierten Zahl aufeinanderfolgender API-Fehler und nach ausbleibenden erfolgreichen Abrufen.
- Im UDP-Modus **Nur Änderungen** werden gültige unveränderte Daten spätestens nach 10 Minuten erneut gesendet. Bestehende UDP-Schlüssel bleiben gleich.
- Die Plugin-Logdatei wird bei 2,5 MiB rotiert; die vorherige Datei `.log.1` ist im Reiter **Log** abrufbar.
- Ältere parallele Cron-Installationen mit einer zusätzlichen Kennung (z. B. `_837`) werden nur dann deaktiviert, wenn nachweisbar dieselbe kanonische Netatmo-Datenablage verwendet wird. Die bisherige Installation selbst wird nicht gelöscht.

## UDP-Beispiele

```text
Attikawohnung.OutdoorSPR.Temperature=6.4
Attikawohnung.Bedroom.CO2=620
Attikawohnung.Windsensor.WindStrength=3
Netatmo.Heartbeat=1
```

Die bisherigen Namen bleiben unverändert. Wenn die Aktualitätsgrenze für einen Messwert überschritten ist, wird unter demselben Namen der konfigurierbare Ersatzwert gesendet. Beispiel für die Standardwerte:

```text
Attikawohnung.OutdoorSPR.Temperature=-30
Attikawohnung.Bedroom.CO2=300
```

**Hinweis zu Loxone-Statistiken:** Ersatzwerte sind keine physikalischen Messungen. Sie können Minimal-, Maximal- und Durchschnittswerte beeinflussen. Die Werte deshalb passend zur eigenen Loxone-Visualisierung konfigurieren. Zeitstempel werden bei Veraltung nicht künstlich aktualisiert. Digitale `reachable`-Werte werden bei Veraltung als `0` übertragen.

## Bewährte Einstellungen

- API-Abruf: z. B. 5 Minuten
- Aktualitätsgrenze: z. B. 45 Minuten
- Heartbeat: jede Minute; Fehlerschwelle z. B. 5
- UDP-Auswahl, Miniserver und OAuth-Zugangsdaten werden beim Upgrade übernommen.

## Fehlersuche

Im Plugin unter **Log** zwischen aktuellem Log und **Vorheriges Log (.1)** wechseln. Dabei dürfen keine Tokens oder Passwörter erscheinen. Falls nach einem Upgrade weiterhin doppelte Worker-Starts angezeigt werden, LoxBerry-Cron-Einträge untersuchen, ohne andere Installationen auf Verdacht zu löschen.
