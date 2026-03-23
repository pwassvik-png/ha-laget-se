# 🏆 laget.se – Home Assistant Integration

Custom integration för Home Assistant som hämtar data från [laget.se](https://www.laget.se) – Sveriges största föreningssystem.

## Funktioner

### Sensorer (per lag)
| Sensor | Beskrivning |
|--------|------------|
| **Nästa aktivitet** | Titel, tid, plats och beskrivning för nästa aktivitet |
| **Nästa match** | Motståndare, tid och plats för nästa match |
| **Kommande aktiviteter** | Antal kommande aktiviteter (räknare) |
| **Senaste resultat** | Resultat från senaste spelade match |
| **Obesvarade kallelser** | Antal kallelser du inte svarat på |
| **Nästa kallelse** | Detaljer om nästa kallelse inkl. din svarsstatus |

### Binära sensorer (per lag)
| Sensor | Beskrivning |
|--------|------------|
| **Kallelse väntar svar** | ON/OFF – slår på när du har obesvarade kallelser |

### Kalender (per lag)
En kalenderentitet per lag som visar:
- 📋 **Aktiviteter** – träningar, möten, övriga händelser
- ⚽ **Matcher** – kommande och spelade (med resultat)
- 📨 **Kallelser** – med svarsstatus (✅ Ja / ❌ Nej / ❓ Kanske / ⏳ Ej svarat), närvarosammanställning och deadline

## Installation

### HACS (rekommenderat)
1. Öppna HACS i Home Assistant
2. Klicka **⋮** → **Custom repositories**
3. Lägg till repository-URL och välj kategori **Integration**
4. Sök efter "laget.se" och installera
5. Starta om Home Assistant

### Manuell installation
1. Kopiera mappen `custom_components/laget_se/` till din Home Assistant-installations `custom_components/`-mapp
2. Starta om Home Assistant

## Konfiguration

1. Gå till **Inställningar** → **Enheter och tjänster** → **Lägg till integration**
2. Sök efter **laget.se**
3. Ange din e-postadress och lösenord (samma som du använder på laget.se eller i appen)
4. Välj vilka lag du vill följa
5. Klart!

## Automationsexempel

### Notis vid obesvarad kallelse
```yaml
automation:
  - alias: "Påminnelse om obesvarad kallelse"
    trigger:
      - platform: state
        entity_id: binary_sensor.laget_se_mitt_lag_pending_invitation
        to: "on"
    action:
      - service: notify.mobile_app_din_telefon
        data:
          title: "📨 Kallelse väntar svar!"
          message: >
            Du har {{ state_attr('sensor.laget_se_mitt_lag_unanswered_invitations', 'unanswered_count') }}
            obesvarade kallelser i {{ state_attr('sensor.laget_se_mitt_lag_unanswered_invitations', 'team_name') }}.
```

### Notis inför match
```yaml
automation:
  - alias: "Matchpåminnelse"
    trigger:
      - platform: calendar
        event: start
        entity_id: calendar.laget_se_mitt_lag
        offset: "-02:00:00"
    condition:
      - condition: template
        value_template: "{{ '⚽' in trigger.calendar_event.summary }}"
    action:
      - service: notify.mobile_app_din_telefon
        data:
          title: "⚽ Match om 2 timmar!"
          message: "{{ trigger.calendar_event.summary }} @ {{ trigger.calendar_event.location }}"
```

### Dashboard-kort med matchresultat
```yaml
type: entities
title: "Mitt lag"
entities:
  - entity: sensor.laget_se_mitt_lag_next_match
  - entity: sensor.laget_se_mitt_lag_last_match
  - entity: sensor.laget_se_mitt_lag_unanswered_invitations
  - entity: binary_sensor.laget_se_mitt_lag_pending_invitation
```

## Datauppdatering

Integrationen pollar laget.se var **15:e minut**. Detta kan justeras i `const.py` via `DEFAULT_SCAN_INTERVAL`.

## Filstruktur

```
custom_components/laget_se/
├── __init__.py          # Integration setup
├── api.py               # API-klient (web scraping + JSON)
├── binary_sensor.py     # Binär sensor: kallelse väntar svar
├── calendar.py          # Kalenderentitet per lag
├── config_flow.py       # UI-konfiguration med lagval
├── const.py             # Konstanter
├── coordinator.py       # DataUpdateCoordinator
├── manifest.json        # Integration metadata
├── sensor.py            # Sensorer (aktiviteter, matcher, kallelser)
├── strings.json         # Standardsträngar
└── translations/
    ├── en.json          # English
    └── sv.json          # Svenska
```

## Viktig information

- **Autentisering**: Integrationen loggar in med dina laget.se-uppgifter via web scraping. Lösenordet lagras krypterat i Home Assistant.
- **API**: laget.se har inget publikt API. Integrationen testar flera kända endpoints (JSON och HTML) och faller tillbaka på web scraping vid behov.
- **Anpassning**: Om laget.se ändrar sin webbstruktur kan parsing behöva uppdateras. Skapa gärna en issue om något slutar fungera.

## Licens

MIT
