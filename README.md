# energy agent for Home Assistant

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz/docs/faq/custom_repositories)
[![Validate](https://github.com/PeterLavan/ha-energy-agent/actions/workflows/validate.yaml/badge.svg)](https://github.com/PeterLavan/ha-energy-agent/actions/workflows/validate.yaml)

Unofficial Home Assistant integration for [energy agent](https://app.energy-agent.at), the platform for
energy communities (Energiegemeinschaften). It reads your community's **generation and consumption
forecasts** (P10 / P50 / P90, 15-minute intervals) through the
[energy agent API v0](https://app.energy-agent.at/api/v0/docs) and ships a ready-made **forecast card**.

*Deutsch: siehe [unten](#deutsch).*

![Forecast card](docs/card.png)

> **Note:** energy agent API v0 is not stable yet; fields may change without notice. This project is not
> affiliated with energy agent.

## Installation

### HACS (recommended)
1. HACS → ⋮ → *Custom repositories* → add `https://github.com/PeterLavan/ha-energy-agent`, type **Integration**.
2. Search HACS for **energy agent**, open it and click *Download*.
3. Restart Home Assistant.

### Manual
Copy `custom_components/energy_agent` into `<config>/custom_components/` and restart Home Assistant.

## Setup
1. Create a personal API key on your energy agent home page (it starts with `ea_`).
2. *Settings → Devices & services → Add integration → energy agent*, paste the key.

If the key is revoked later, Home Assistant asks for a new one (re-authentication).

## Entities
One device per energy community. For each forecast your community has set up (generation and/or consumption):

| Sensor | Unit | Meaning |
|---|---|---|
| Forecast now | kW | current 15-min interval (P50); attributes `p10`, `p90`, `forecast` (curve for charts) |
| Forecast next hour | kWh | next 4 intervals |
| Forecast today / rest of today / tomorrow | kWh | daily totals in local time; attributes `p10`, `p90` |
| Forecast status | – | state of the forecast service (diagnostic) |

The values are for the **whole community**, not your own meter. Data is polled every 15 minutes; "now"
and "rest of today" move on every quarter hour. If your community enables another forecast later, reload
the integration.

## Forecast card
The card is loaded automatically with the integration; no other cards are required. Add it from the card
picker (*energy agent Prognose*) or in YAML:

```yaml
type: custom:energy-agent-card
target: both          # both | generation | consumption
hours: 48             # 6..72
# device_id: ...      # optional, default: first energy agent community
# title: ""           # optional, "" hides the title
```

Colors can be changed with the theme variables `--energy-agent-generation-color` and
`--energy-agent-consumption-color`.

## Development
```bash
pip install -r requirements_test.txt
pytest
```

---

## Deutsch

Inoffizielle Home-Assistant-Integration für [energy agent](https://app.energy-agent.at). Sie liest die
**Erzeugungs- und Verbrauchsprognosen deiner Energiegemeinschaft** (P10/P50/P90, 15-Minuten-Raster) und
bringt eine fertige **Prognose-Karte** mit.

**Installation:** HACS → ⋮ → *Benutzerdefinierte Repositories* → `https://github.com/PeterLavan/ha-energy-agent`
als *Integration* hinzufügen → in HACS nach *energy agent* suchen und herunterladen → Home Assistant neu starten.

**Einrichtung:** Auf der energy-agent-Startseite einen persönlichen API-Schlüssel (`ea_...`) erstellen, dann
*Einstellungen → Geräte & Dienste → Integration hinzufügen → energy agent* und den Schlüssel eintragen.

**Sensoren** (je Gemeinschaft ein Gerät, je eingerichteter Prognose): Prognose aktuell (kW), nächste Stunde,
heute, heute verbleibend, morgen (kWh) und Status. Die Werte gelten für die **ganze Gemeinschaft**.

**Karte:** im Kartendialog *energy agent Prognose* wählen, oder `type: custom:energy-agent-card` (siehe oben).

## License
[MIT](LICENSE)
