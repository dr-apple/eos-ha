# EOS HA – Akkudoktor-EOS für Home Assistant

Custom-Integration, die den Optimierungsplan des [Akkudoktor-EOS](https://github.com/Akkudoktor-EOS/EOS)-Servers in Home Assistant sichtbar macht.

Sie liest den Plan über die REST-API von EOS aus und stellt ihn als Entitäten bereit. Die Anzeige als Diagramm übernimmt die Karte [eos-karte](https://github.com/dr-apple/eos-karte).

## Funktionen

- Einrichtungsassistent (Config-Flow) in sieben Schritten:
  1. EOS-Server (Host, Port), die Verbindung wird geprüft
  2. Standort (Breiten- und Längengrad, Vorgabe aus Home Assistant)
  3. PV-Flächen: Peakleistung, Neigung, Ausrichtung, AC-Leistung des Wechselrichters, beliebig viele Flächen
  4. Akku und Wechselrichter (0 Wh = kein Akku): Kapazität, Lade- und Entladeleistung, Ladestand-Grenzen, AC-Ladeleistung
  5. Strompreis (Energy-Charts, Akkudoktor oder fester Preis) und Einspeisevergütung
  5a. Bei „§14a-Tarif aus Home Assistant“: Arbeitspreis-Helfer und die Netzentgelte HT, ST, NT
  5b. PV-Prognose: Solcast-Sensoren aus Home Assistant (heute und morgen), alternativ Akkudoktor
  6. Haushaltsverbrauch pro Jahr
  7. Zusammenfassung, danach werden die Werte einmalig in den EOS-Server geschrieben
  Werte, die du später in der EOS-Oberfläche änderst, werden beim Neustart nicht überschrieben.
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

## Solcast- und §14a-Sync (ab 0.2.0)

Stündlich (5 Minuten nach der vollen Stunde) und einmal beim Start übernimmt die Integration:

- **PV-Prognose:** Die stündlichen Werte der Solcast-Sensoren (`detailedHourly`, heute und morgen) werden als Watt je Stunde an EOS geschrieben. Lücken werden nicht mit Null gefüllt. Reicht die Prognose nicht für 24 Stunden, wird nichts geschrieben.
- **§14a-Strompreis:** Der Arbeitspreis aus dem HA-Helfer wird je Stunde um das passende Netzentgelt angepasst. Winter (Okt–Mär): HT 18–22 Uhr, NT 0–6 Uhr, sonst ST. Sommer: durchgehend ST. Das entspricht dem Template-Helfer „Aktueller Strompreis §14a“.
- Danach startet die Integration eine neue Optimierung in EOS.

## Bekannte Probleme

- **EOS 0.4.0rc5 mit Akkudoktor-PV-Prognose:** (Mit Solcast-Sync umgehbar.) Die Remote-Prognose schlägt im Test fehl. Die API lehnt Ausrichtung 0 ab, und die Antwort passt nicht zum Format, das EOS erwartet (`meta.horizont` fehlt). Dadurch entsteht kein Plan. Der Assistent schreibt die Werte trotzdem korrekt. Sobald EOS das behoben hat, läuft die Optimierung ohne Änderung an dieser Integration.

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
