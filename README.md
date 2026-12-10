# EOS HA – Akkudoktor-EOS für Home Assistant

Custom-Integration, die den Optimierungsplan des [Akkudoktor-EOS](https://github.com/Akkudoktor-EOS/EOS)-Servers in Home Assistant sichtbar macht.

Sie liest den Plan über die REST-API von EOS aus und stellt ihn als Entitäten bereit. Die Anzeige als Diagramm übernimmt die Karte [eos-karte](../eos-karte).

## Funktionen

- Config-Flow: Host und Port eingeben, die Verbindung wird geprüft.
- Sensoren:
  - `Plan erstellt` und `Plan gültig bis` (Zeitstempel)
  - `Gesamtkosten Plan`, `Gesamterlöse Plan`, `Verluste Plan`
  - je gesteuertem Gerät ein Sensor mit dem aktuellen Betriebsmodus, Attribute mit Faktor, nächstem Modus und Zeitpunkt
- Dienst `eos_ha.run_optimization`: startet im EOS eine neue Optimierung.
- Proxy-Endpunkt `/api/eos_ha/solution` (mit Anmeldung) für die Karte.
- Aktualisierung alle 5 Minuten.

## Voraussetzungen

- Ein laufender EOS-Server, z. B. das Add-on oder ein Docker-Container (Port 8503).
- Home Assistant 2024.8 oder neuer.

## Installation über HACS

1. HACS → Integrationen → Menü → Benutzerdefinierte Repositories → dieses Repository als Typ „Integration“ hinzufügen.
2. Integration installieren und Home Assistant neu starten.
3. Einstellungen → Geräte & Dienste → Integration hinzufügen → „Akkudoktor EOS“.

## Hinweise

- Diese Integration steuert keine Geräte. Sie zeigt den Plan an und kann die Optimierung starten. Umsetzen müssen Automationen.
- Getestet gegen EOS `0.4.0rc5` mit einer synthetischen Konfiguration (1 Akku, 1 Wechselrichter, 24-h-Horizont). Auf realer Hardware noch nicht geprüft.

## Entwicklung

```bash
uv venv --python 3.13 .venv
uv pip install --python .venv/bin/python pytest-homeassistant-custom-component
.venv/bin/python -m pytest -q tests
```

Die Testdaten liegen unter `tests/fixtures/` und stammen aus einem echten EOS-Lauf.
