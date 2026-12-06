# Echo Time Clock — Home Assistant Integration

Native Home Assistant Marketplace (HACS) integration for managing a fleet of **Echo Time Clock** Android tablets over your local network (zero cloud, zero YAML).

## Features
- **UI Config Flow:** Add as many bedside/wall tablets as you want from **Settings → Devices & Services → Add Integration**.
- **Live Clockface Control (`select`):** Switch any tablet across all 14 Echo Time clockfaces from dashboards or automations.
- **Timers & Alarms (`sensor`, `binary_sensor`, `button`, services):** Start Echo countdown timers with glowing progress rings, schedule/ring/snooze/dismiss alarms, and track timer & alarm states natively.
- **Sunrise Wake-Up (`echo_time_clock.start_sunrise`):** Smoothly ramp the Circadian Dawn face from night-red to golden sunrise on demand.
- **Voice Halo & Announcements (`echo_time_clock.announce`, `echo_time_clock.set_voice_state`):** Drive the perimeter voice halo and floating glass announcement card directly from Home Assistant automations.

## Installation (Home Assistant Marketplace / HACS)
1. Open Home Assistant → **Settings → Marketplace** (or **HACS**).
2. Click the **⋮** menu → **Custom repositories**.
3. Add `https://github.com/bchurch95/echo-time-ha` with category **Integration**.
4. Search for **Echo Time Clock**, click **Download**, and restart Home Assistant.
5. Go to **Settings → Devices & Services → Add Integration → Echo Time Clock** and enter each tablet's local IP address (shown in the tablet app under **Alarms & Customize → HA & Voice**, default port `8787`).
