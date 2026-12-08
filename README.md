# Echo Time Clock — Home Assistant Integration

Native Home Assistant Marketplace (HACS) integration for managing a fleet of **Echo Time Clock** Android tablets over your local network (zero cloud, zero YAML).

## Features
- **UI Config Flow:** Add as many bedside/wall tablets as you want from **Settings → Devices & Services → Add Integration**.
- **Live Clockface Control (`select`):** Switch any tablet across all 14 Echo Time clockfaces from dashboards or automations.
- **Native Timer List Entity (`timer_list`, HA 2026.12+):** Works directly with Home Assistant's built-in **Timer List Card** and `timer_list.*` triggers/actions — start, pause, resume, add time, or cancel timers from your dashboard or automations, synced bidirectionally with the tablet's Echo countdown overlay!
- **Timers & Alarms (`sensor`, `binary_sensor`, `button`, services):** Start Echo countdown timers with glowing progress rings, schedule/ring/snooze/dismiss alarms with repeat days & sunrise toggle, and track timer & alarm states natively.
- **Sunrise Wake-Up (`echo_time_clock.start_sunrise`):** Smoothly ramp the Circadian Dawn face from night-red to golden sunrise on demand.
- **Voice Halo & Announcements (`echo_time_clock.announce`, `echo_time_clock.set_voice_state`):** Drive the perimeter voice halo and floating glass announcement card directly from Home Assistant automations.

## Installation (Home Assistant Marketplace / HACS)
1. Open Home Assistant → **Settings → Marketplace** (or **HACS**).
2. Click the **⋮** menu → **Custom repositories**.
3. Add `https://github.com/bchurch95/echo-time-ha` with category **Integration**.
4. Search for **Echo Time Clock**, click **Download**, and restart Home Assistant.
5. Go to **Settings → Devices & Services → Add Integration → Echo Time Clock** and enter each tablet's local IP address (shown in the tablet app under **Alarms & Customize → HA & Voice**, default port `8787`).

## Dynamic Fleet Timer Card (Home Assistant 2026.12+)
Every clock creates its own `timer_list.<clock>_timers` entity **plus** one shared fleet-wide **`timer_list.all_echo_time_timers`** entity that aggregates live timers from **all clocks in your home** (labeled `Kitchen: Pasta`, `Bedroom: Nap`, etc.).

Drop this conditional card onto any dashboard so it **appears automatically whenever any clock has a running timer** and hides when idle:

```yaml
type: conditional
conditions:
  - condition: numeric_state
    entity: timer_list.all_echo_time_timers
    above: 0
card:
  type: timer-list
  entity: timer_list.all_echo_time_timers
  title: Active Timers
```
