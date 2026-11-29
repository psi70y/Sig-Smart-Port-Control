# Sigenergy Cloud Control for Home Assistant

A custom Home Assistant integration that controls your Sigenergy system through Sigenergy's cloud, using the same API as the mySigen app. It gives full two-way control, and shows the *real* state in HA, not just whatever was last written:

- **Smart Port loads**: switch them on and off, and between Manual and Auto (Sig Schedule)
- **Energy Profile**: read and switch your system's overall profile (built-in modes and your own saved custom profiles)
- **Instant Manual Control**: charge, discharge, hold or self-consume for a set time (see [Instant Manual Control](#instant-manual-control))
- **Off-grid control**: disconnect your home from the grid and reconnect it, like the mySigen app's off-grid switch (see [Off-Grid Control](#off-grid-control))
- **Sigenergy AC EV Charger**: monitor it and change its charging settings (see [AC EV Charger](#ac-ev-charger))

> **Formerly "Sigenergy Smart Port".** It was renamed in version 2.9.0 because it now does much more than control Smart Ports. Nothing changes for existing installs: it's the same HACS repository, and your devices, entity IDs and automations stay as they are.

> **Setup is email and password again (from version 3.0.0).** mySigen 4.1 broke the password login that versions 2.12.x sent, so those versions needed a refresh token copied from the browser. Version 3.0.0 sends the login the way the mySigen app does, which still works, and finds your station by itself. A refresh token is still accepted as a fallback. Existing setups keep working with nothing to change. See [The mySigen 4.1 login change](#the-mysigen-41-login-change).

> **Credit where it's due:** this is a fork of [CDSSBR/Sig-Smart-Port-Control](https://github.com/CDSSBR/Sig-Smart-Port-Control), which did the hard work of reverse-engineering the Sigen cloud auth and write endpoints in the first place. This fork adds read/sync, safer session handling, energy profile control, and a proper HACS + UI setup flow on top of that foundation.

## Why This Integration Exists

The official Sigenergy OpenAPI restricts or completely locks out remote control commands for Smart Port relays for regular consumer tiers. This integration works by mimicking the exact request sequences used by the official **mySigen Web App** (`api-aus.sigencloud.com`) — the same endpoints the app itself calls, not a published developer API.

⚠️ **A note on Sigenergy's Terms & Conditions:** this relies on Sigenergy's private app API rather than an official developer API. Their T&Cs grant a fairly narrow personal-use license and reserve the right to suspend cloud account access at their discretion. This hasn't caused issues in testing, but there's a real, likely low, risk if it gets flagged on their end. Use at your own risk.

---

## What's New in This Fork

- **Two-way sync** — the original wrote commands but never read anything back, so HA's state was just "whatever we last told the cloud to do." This fork polls the cloud every 60 seconds (configurable) and reflects the *actual* switch state and mode — including correctly after a Home Assistant restart, instead of resetting to defaults.
- **Energy Profile control** — read and switch your system's overall operation mode/profile (Maximum Self-Powered, TOU, Fully Fed to Grid, or one of your own saved custom profiles), available with a Smart Port load, an AC EV Charger, or both — only ever one per station. The option list stays in sync automatically (see below).
- **Session handling that doesn't log you out of the mySigen app** — token and refresh token persist to disk across restarts, and renewal uses Sigen's own `refresh_token` grant instead of a full password re-login. There's no explicit logout call; tokens simply expire naturally.
- **Configurable poll interval** — defaults to 300 seconds (5 minutes), adjustable at setup or later via the integration's **Configure** button, without needing to remove and re-add the device.
- **No more YAML** — setup is now a guided UI wizard (Settings → Integrations → Add Integration). No editing `configuration.yaml`, no restart-to-apply-changes for adding a device.
- **HACS-installable** — add as a HACS custom repository instead of manually copying files.
- **Instant Manual Control** — start Charging, Discharging, Hold Battery or Self-Consumption for 1–1440 minutes, from the UI, a dashboard button or an automation, and see what's running and when it ends. See [Instant Manual Control](#instant-manual-control).
- **Price Spike Export** — discharge the battery to the grid while a price entity from any other integration is at or above a threshold, and hand control back when the spike ends. Off by default. See [Price Spike Export](#price-spike-export).
- **AC EV Charger support** — read charging status, current and energy totals, and change Charging Mode, Battery Boost, Grid Charging and their limits from HA.
- **Devices, not loose entities** — the switch and mode selector for each Smart Port load are grouped together as one Device in the HA UI; the Energy Profile selector gets its own Station-level device.

---

## Features

- **Power switch**: turn a Smart Port load (e.g. hot water system, pool pump, EV charger) on or off manually, with state that reflects reality.
- **Mode selector**: switch between **Manual** and **Auto (Sig Schedule)**, synced with the cloud.
- **Energy Profile selector**: switch between built-in system modes and your own saved custom profiles, synced with the cloud.
- **Instant Manual Control**: start or stop the mySigen app's Instant Manual Control, with a status sensor that also shows manual control started from the app, plus actions for automations — see [Instant Manual Control](#instant-manual-control).
- **Price Spike Export** (optional): force-discharge during price spikes, using any price entity — see [Price Spike Export](#price-spike-export).
- **Off-Grid Control** (optional): take the home off the grid and back on, plus a sensor showing whether it's on-grid, off-grid or reconnecting — see [Off-Grid Control](#off-grid-control). Local Modbus integrations don't offer this.
- **Refresh Energy Profiles button**: manually re-fetch the profile/mode option list on demand — useful right after creating a new custom profile in the mySigen app.
- **Configurable poll interval**: how often HA checks the cloud for real state, adjustable per device.
- **Configurable Energy Profile list refresh**: how often the full list of selectable profiles/modes is automatically re-checked in the background (default 30 days) — a safety net alongside the manual button.
- **Station only** (optional): no Smart Port load or AC charger? Add just the station, and get the Energy Profile, Instant Manual Control, Price Spike Export and Off-Grid Control — see [Station only](#station-only).
- **AC EV Charger** (optional): status, current and energy sensors, plus Charging Mode, Battery Boost and Grid Charging controls — see [AC EV Charger](#ac-ev-charger).
- **Automatic, restart-safe token management**: tokens (and refresh tokens) persist to disk and renew gently via a refresh grant, entirely behind the scenes — no re-authentication prompts in normal use, and no forced logouts of the mySigen app/web portal.

---

## Installation

Requires Home Assistant 2024.1 or later. It's ready for Home Assistant 2026.9 and later, which validate with probatio instead of voluptuous.

### Option A — HACS (recommended)

1. In HA: **HACS → ⋮ (top right) → Custom repositories**
2. Add this repository's URL, category **Integration**
3. Find "Sigenergy Cloud Control" in HACS and install it
4. Restart Home Assistant

### Option B — Manual

Copy the `custom_components/sigen_smartport/` folder from this repo into your HA `config/custom_components/` directory, then restart Home Assistant.

---

## Setup

Once installed, **all setup happens in the UI** — there's no `configuration.yaml` editing.

1. Go to **Settings → Devices & Services → Add Integration**, search for **"Sigenergy Cloud Control"**, and pick the device type: **Smart Port Load**, **AC EV Charger** (the charger steps are described in [AC EV Charger](#ac-ev-charger)) or **Station only** (see [Station only](#station-only))
2. For a Smart Port Load you'll be asked for:
   - **Username** — your mySigen account email
   - **Password** — your normal mySigen password
   - **Refresh token** — leave blank. It's a fallback in case the password login stops working (see [Capturing a refresh token](#capturing-a-refresh-token))
   - **Station ID** — leave blank and it's found for you after the login. Fill it in only if your account has more than one station (see [Finding your station ID](#finding-your-station-id))
   - **Region** — the Sigen cloud region your account lives in (`aus`, `apac`, `eu`, `cn`, `us`, or `custom` to enter an API base URL yourself in the Advanced step)
   - **Poll interval** — how often (in seconds) HA checks the cloud for real state; defaults to `300` (5 minutes)
3. An **Advanced** step follows with pre-filled defaults (API base URL, auth header, device ID, and how often the full Energy Profile list is auto-refreshed — default `30` days) — only change these if you know you need to.
4. The wizard logs in, looks up your station and lists its Smart Port loads. On the **Choose your Smart Port load** page, pick the load (for example "Hot Water (port 1)"); loads you've already added aren't listed, and if they're all added, setup stops and says so. **Name** is optional: left blank, the device gets the load's name from the mySigen app. If the list can't be read, you type the load path instead (`1` for the first load, `2` for the second, and so on).
5. The wizard checks the load's status before finishing, so bad credentials are caught immediately with a clear error instead of a silently broken entity. If the login fails, it goes back to the first page so you can fix it; if the load can't be read, it stays on the load page.

**About your password.** mySigen doesn't send the password as typed: its apps encode it in a fixed way first. The integration does the same and stores only the encoded form. That form can be decoded, so treat your Home Assistant backups as private. If you'd rather not store your own password, share your system in the mySigen app with a second account (**View and Edit** access) and use that one.

The poll interval and Energy Profile refresh interval can both be changed later at any time via **Settings → Devices & Services → Sigenergy Cloud Control → Configure → Connection settings**, without needing to remove and re-add the device. On the entry that owns the station's Energy Profile, Configure also has a **Price Spike Export** page.

### Station only

From version 3.1.0. If your system has no Smart Port load and no AC charger, choose **Station only** when adding the integration. It asks for the same login and Advanced settings as a Smart Port load, finds your station, and creates the **Sigen Station** device with the station's features: the Energy Profile selector and refresh button, Instant Manual Control, and (turned on under **Configure**) Price Spike Export and Off-Grid Control.

- If you already have a Smart Port load or AC charger set up on the station, you don't need this: it already includes these features, and setup stops and says so.
- If you add a Station only entry first and a load or charger later, the Station only entry keeps the station's features, and the load or charger just adds its own entities.
- Removing or disabling the Station only entry hands the station's features to a load or charger on the same station, if you have one.

### New-version notifications

By default the integration checks GitHub once a day for a newer release. If there is one, it shows a Home Assistant notification with a link to the release notes. You get one notification per release, and it clears itself once you've updated. Only GitHub is contacted, never the Sigenergy cloud, so this doesn't affect your mySigen sessions. HACS also lists the update under **Settings → Updates**.

To turn it off, untick **Notify me about new versions** under **Configure → Connection settings**. If you have several entries, turning it off in any one of them turns it off for the whole integration.

### Capturing a refresh token

You only need this if the password login stops working, for example if Sigenergy changes its login again. A refresh token copied from a browser login still lets you set up the device.

1. Open a **private/Incognito** browser window, open the developer tools (F12, or Cmd+Option+I on a Mac), and go to the **Network** tab
2. Log in at `app-aus.sigencloud.com` (or your region's equivalent) as normal
3. In the Network list, click the `token` request (the POST to `/auth/oauth/token`), open its **Response** tab, and copy the value of `refresh_token`. Copy only the value inside the quotes
4. Paste it into the **Refresh token** field in Home Assistant and finish the setup
5. Once Home Assistant has accepted it, **close the private window without logging out**. Logging out would end the session the token belongs to

Add the integration fairly soon after logging in, while the token is still fresh. If setup says it can't connect, log in again in a new private window and copy a fresh token.

**Each device needs its own refresh token, from its own login.** If you set up several devices with refresh tokens (for example two Smart Port loads, or a Smart Port load and an AC charger), repeat the steps above in a new private window for each one. Two devices sharing one token would end each other's session at the first renewal.

### Finding your station ID

Normally you don't need it: setup finds it after the login. If your account has more than one station and you want a different one, log in at `app-aus.sigencloud.com` (or your region's equivalent) with the browser's developer tools open on the **Network** tab, and filter the list for `stationId`. Your 15-digit station ID appears as a query parameter on several requests.

The Advanced step's **auth header** and **device ID** are pre-filled with values that work. Leave them as they are.

---

## Session Handling, In Detail

- **Token + refresh token are persisted to disk**, tied to each device's config entry. A Home Assistant or Supervisor restart reuses the still-valid session instead of forcing a fresh login every time.
- **Renewal uses the `refresh_token` grant**, the same mechanism Sigen's own mySigen web app uses to extend a session near its ~12-hour expiry, rather than a full username/password login.
- **The password login is the fallback only**, used when there's no valid refresh token, for example at setup or after a long time offline. It's sent the way the mySigen app sends it (see below).
- **There's no explicit logout call.** Tokens are simply left to expire naturally rather than being proactively revoked.

### The mySigen 4.1 login change

With mySigen 4.1, Sigenergy changed how the web app logs in, and the password login that versions up to 2.13.x sent (modelled on the web app) was rejected from then on. Versions 2.12.0 to 2.13.x worked around it with a refresh token copied from a browser login.

The mySigen app's own, simpler form of the login still works, and from version 3.0.0 the integration sends that. So setup is back to email and password, and a setup made before 4.1 can log in again by itself if its refresh token is ever rejected. A refresh token is still accepted at setup, as a fallback (see [Capturing a refresh token](#capturing-a-refresh-token)). There's no two-factor code step in the login so far.

**Existing setups don't need to do anything.** They renew their session with a refresh token roughly every 12 hours and rarely need the password login.

### If your setup gets logged out

A session can still end. For example, the refresh token can be rejected after Home Assistant has been offline for a long time, or the mySigen password was changed. When Sigenergy rejects the saved login, the log shows one of these errors:

- `Sigenergy Cloud Control: refresh token was rejected and no password is set` (setups made with only a refresh token)
- `Sigen password login rejected` (the password is wrong or was changed, or Sigenergy changed its login again)

From version 3.1.0, Home Assistant then asks you to sign in again, and stops polling that device until you do, so a wrong password isn't retried every few minutes. To reconnect:

1. Go to **Settings → Devices & Services**. The device shows a **Re-authentication required** card (it's also listed under **Settings → Repairs**/notifications)
2. Choose **Reconfigure** / **Re-authenticate**, and enter your mySigen email and password
3. The device reconnects. Its settings (Configure, Price Spike Export, Off-Grid Control, manual control duration and power limit), entities and automations are all kept

Use the same mySigen account the device was set up with. Network problems or Sigenergy's servers being down don't trigger this prompt: the device just shows as unavailable and recovers by itself.

### Reporting problems

If the mySigen app or web portal gets logged out unexpectedly, please open an issue with your Home Assistant logs (filter for "Sigenergy Cloud Control", or "Sigen Smart Port" on versions before 2.9.0) covering that period — the integration logs every login and refresh event at `info` level to help diagnose it.

For any other problem, a diagnostics file helps too (from version 3.1.0): **Settings → Devices & Services → Sigenergy Cloud Control**, open the device's **⋮** menu and choose **Download diagnostics**, then attach the file to the issue. It shows the device's settings, its login state and what the last poll read. Your email, password, tokens, station ID, serial numbers and notify action are replaced with `**REDACTED**`, but have a quick look before you post it.

---

## Energy Profile

Whether you've set up a Smart Port load, an AC EV Charger, or both, this integration reads and controls your system's overall **Energy Profile** — the same setting shown when you tap the current mode/profile name in the mySigen app.

- Appears as a **separate select entity** on its own device (**"Sigen Station {your station ID}"**), since this is a station-wide setting rather than something tied to a specific Smart Port load or charger.
- The list of options is pulled directly from your account — Sigenergy's built-in system modes (e.g. Maximum Self-Powered, TOU, Fully Fed to Grid) plus **any custom profiles you've saved yourself**, exactly as labeled in the mySigen app. Nothing is hardcoded, so labels stay accurate even if Sigen changes their wording.
- The current selection is polled on the same schedule as the entry that provides it (governed by that entry's poll interval setting).
- **One Energy Profile per station.** You get exactly one Energy Profile select and one Refresh button per station, however many entries you add for it (several Smart Port loads, a Smart Port load plus an AC charger, or an AC charger on its own). The first entry set up for the station provides them; the others skip them.
- If the entry providing them is deleted or disabled, another entry on the same station takes over automatically. The entity IDs stay the same, so automations and dashboards keep working.

### Keeping the profile list up to date

The list of *selectable* profiles/modes (as opposed to which one is currently active) is deliberately not re-fetched on every poll, since it rarely changes. Two ways it stays current:

- **Automatically**, on the interval set by the Energy Profile refresh setting (default 30 days, configurable at setup or via Configure).
- **On demand**, via the **"Refresh Energy Profiles"** button on the Station device — press this right after creating a new custom profile in the mySigen app to make it available in HA immediately, without waiting for the automatic check or reloading the integration.

---

## Instant Manual Control

The same feature as **Instant Manual Control** in the mySigen app: tell the battery to do one thing for a set time, then go back to your Energy Profile automatically.

| Action | What the battery does | Power limit |
|---|---|---|
| Charging | Charges the battery | Optional |
| Discharging | Discharges | Optional |
| Hold Battery | Neither charges nor discharges | Not used |
| Self-Consumption | Runs in self-consumption mode | Not used |

Your Energy Profile isn't changed. Manual control runs on top of it, and the profile takes over again when the time is up or you stop it.

### Entities

These are added to the **Sigen Station** device, next to the Energy Profile select. Like the Energy Profile, there's only one set per station, however many entries you have for it.

| Entity | Type | What it does |
|---|---|---|
| Manual Control Action | Select | Charging, Discharging, Hold Battery or Self-Consumption |
| Manual Control Duration | Number (min) | How long to run, 1–1440 minutes (24 hours). Default 30 |
| Manual Control Power Limit | Number (kW) | Maximum charge or discharge power, 0–30 kW. **0 means no limit.** Only used for Charging and Discharging |
| Start Manual Control | Button | Starts manual control with the three settings above |
| Replace Running Manual Control | Switch | Off (default): Start is refused while manual control is already running. On: Start stops the running one and replaces it |
| Stop Manual Control | Button | Ends manual control now |
| Manual Control | Sensor | `Off`, or the action that's running. The raw mode code is in the `mode_code` attribute |
| Manual Control Ends | Sensor (timestamp) | When the running manual control ends (shown as e.g. "in 23 minutes"). Unknown while it's off |

- **Action, Duration, Power Limit and Replace Running Manual Control are settings for the next start.** Changing them sends nothing to Sigenergy. Press **Start Manual Control** to send them.
- **These settings are saved to disk** and survive Home Assistant restarts. Sigenergy doesn't give them back, so the integration keeps its own copy.
- **The two sensors read the real state from Sigenergy**, so manual control started or stopped in the mySigen app shows up too, at the next poll.
- **It changes to Off when the time is up.** Shortly after the end time, the integration checks again so the sensors update, instead of waiting for the next regular poll.

### Actions for automations

Two actions let an automation or script start and stop manual control in one step, without touching the settings entities:

```yaml
action: sigen_smartport.start_manual_control
target:
  device_id: <your Sigen Station device>
data:
  action: charging        # charging, discharging, hold_battery or self_consumption
  duration: 120           # minutes, 1-1440 (optional, default 30)
  power_limit: 5.0        # kW (optional - leave out or use 0 for no limit)
  replace_running: true   # optional, default false - see "Good to know"
```

```yaml
action: sigen_smartport.stop_manual_control
target:
  device_id: <your Sigen Station device>
```

The target can be the Sigen Station device or any entity on it, for example `sensor.sigen_station_1234567890_manual_control`. In the automation editor, search for **"Start manual control"** and pick the device from the list.

Example: charge from the grid for two hours whenever the price goes negative.

```yaml
alias: Charge battery when the price is negative
triggers:
  - trigger: numeric_state
    entity_id: sensor.your_electricity_price
    below: 0
actions:
  - action: sigen_smartport.start_manual_control
    target:
      entity_id: sensor.sigen_station_1234567890_manual_control
    data:
      action: charging
      duration: 120
```

### Dashboard card

The integration doesn't add dashboard cards itself, but here's a card with one-tap buttons, like the presets in the app. Add a **Manual** card to a dashboard, paste this in, and replace `1234567890` with your station ID:

```yaml
type: vertical-stack
cards:
  - type: entities
    title: Battery manual control
    entities:
      - entity: sensor.sigen_station_1234567890_manual_control
        name: Status
      - entity: sensor.sigen_station_1234567890_manual_control_ends
        name: Ends
  - type: grid
    columns: 4
    square: false
    cards:
      - type: button
        name: Charge 1 h
        icon: mdi:battery-charging
        tap_action:
          action: perform-action
          perform_action: sigen_smartport.start_manual_control
          target:
            entity_id: sensor.sigen_station_1234567890_manual_control
          data:
            action: charging
            duration: 60
      - type: button
        name: Discharge 30 min
        icon: mdi:battery-arrow-down
        tap_action:
          action: perform-action
          perform_action: sigen_smartport.start_manual_control
          target:
            entity_id: sensor.sigen_station_1234567890_manual_control
          data:
            action: discharging
            duration: 30
      - type: button
        name: Hold 2 h
        icon: mdi:battery-lock
        tap_action:
          action: perform-action
          perform_action: sigen_smartport.start_manual_control
          target:
            entity_id: sensor.sigen_station_1234567890_manual_control
          data:
            action: hold_battery
            duration: 120
      - type: button
        name: Stop
        icon: mdi:stop
        tap_action:
          action: perform-action
          perform_action: sigen_smartport.stop_manual_control
          target:
            entity_id: sensor.sigen_station_1234567890_manual_control
          confirmation:
            text: Stop manual control and go back to the Energy Profile?
```

For full control with your own action, duration and power limit, use an Entities card with the five control entities instead:

```yaml
type: entities
title: Manual control settings
entities:
  - select.sigen_station_1234567890_manual_control_action
  - number.sigen_station_1234567890_manual_control_duration
  - number.sigen_station_1234567890_manual_control_power_limit
  - button.sigen_station_1234567890_start_manual_control
  - button.sigen_station_1234567890_stop_manual_control
```

`perform-action` needs Home Assistant 2024.8 or later. On older versions, use `action: call-service` and `service:` instead.

### Good to know

- **Charging with no power limit can draw a lot from the grid.** Set a power limit if that matters for your tariff or connection.
- **Starting while manual control is already running:**
  - **By default, Start is refused**, from the button and from the action, with a message saying what's running and until when. This protects manual control you started in the mySigen app.
  - **To replace it instead**, turn on the **Replace Running Manual Control** switch (for the button), or add `replace_running: true` (for the action). The integration then stops the running one, checks with Sigenergy that it has stopped (a few seconds), then starts the new one. If Sigenergy doesn't confirm the stop in time, the new one isn't started, the station stays on its Energy Profile, and Home Assistant shows an error.
  - Just before starting, the integration re-checks the status with Sigenergy, so this also catches manual control started in the mySigen app since the last poll.
- **If Sigenergy rejects a start or stop**, Home Assistant shows an error and the details are logged.
- **Don't combine this with Remote EMS** from a local Modbus integration. See [Using it alongside a local Modbus integration](#using-it-alongside-a-local-modbus-integration).

---

## Price Spike Export

Discharges the battery to the grid while electricity prices spike, then hands control back when the spike is over. It uses [Instant Manual Control](#instant-manual-control) under the hood: when the price reaches your threshold, it starts **Discharging** at the power you set, and stops it again afterwards.

**It's off by default.** Nothing changes for existing users until it's turned on in **Configure**.

### What you need

- **A price entity from another integration.** Any numeric sensor works. This integration doesn't read prices itself, so it works with any market or retailer. For example:
  - **Australia:** [AEMO NEM](https://github.com/cabberley/HA_AemoNemData) wholesale spot price, or Amber Electric
  - **Europe / UK:** Nord Pool, ENTSO-E, EPEX Spot, Tibber or Octopus Energy
- **A battery SOC entity (%)**, for example from a [local Modbus integration](#using-it-alongside-a-local-modbus-integration). The Sigenergy cloud API this integration uses doesn't provide SOC, so it has to come from somewhere else. Price Spike Export won't start without a valid SOC reading.

**The threshold is in your price entity's own unit and currency.** If the entity reports $/kWh, a threshold of `1.0` means $1.00/kWh. If it reports EUR/MWh, use EUR/MWh. The threshold shows the price entity's unit. Some price entities don't report one (check its `unit_of_measurement` attribute in **Developer Tools → States**). For those, enter the unit in **Price unit** in Configure so it's shown on the threshold.

> ⚠️ **Choosing the right price entity is critical. The wrong one can trigger real exports at the wrong time.** The integration can't tell whether an entity is really a price. It only compares the entity's number with your threshold, and starts discharging when that number is at or above it. Price integrations often have several similar-looking entities. For example, the AEMO NEM integration has both `sensor.aemo_nem_nsw1_current_5min_period_price` (the price, in $/kWh) and `sensor.aemo_nem_nsw1_periods_of_current_30min` (a count of periods, often 3 or more). With the second one and a threshold of `1.0`, Price Spike Export would treat every moment as a spike and discharge the battery for as long as it's armed. Picking an entity in the wrong unit (for example $/MWh instead of $/kWh) does the same.
>
> **Before you arm it, check that:**
> - the **Threshold** shows the unit you expect (for example $/kWh), and
> - its `price_entity` and `current_price` attributes (in **Developer Tools → States**) show the right entity, with a value that matches the current price in your retailer's app or on the market operator's website.
>
> If the threshold shows no unit at all, the entity may not be a price. Double-check it before entering a **Price unit** by hand.

> **A price threshold is a proxy, not an official signal.** Retailer events such as critical peak, VPP or demand response are often triggered by high wholesale prices, but your retailer decides when they happen and what they pay. Compare your threshold with your retailer's actual event records (for example, which intervals your bill credited) and adjust it until they match.

### Turning it on

1. Go to **Settings → Devices & Services → Sigenergy Cloud Control → Configure → Price Spike Export**. On a station with several entries (for example two Smart Port loads), it's on the entry that owns the station's Energy Profile.
2. Tick **Turn on Price Spike Export**, choose the **price entity** and the **battery SOC entity**, and optionally a **price unit** (only needed if the price entity doesn't report one) and a **notify action** (for example `notify.mobile_app_your_phone`).
3. Submit. A new **Sigen Station … Price Spike Export** device appears, with the entities below. It's put in the same area as the station. Turning the feature off in Configure removes it again, and stops a discharge session it started.
4. **Check the price entity is the right one** (see the warning above): the threshold shows the expected unit, and its `current_price` attribute matches the actual current price.
5. Check the settings, then turn on the **Price Spike Export** switch to arm it.

### Entities

They're on their own **Sigen Station … Price Spike Export** device. On its device page, the on/off switch is under **Controls**, Active and Discharging under **Sensors**, and the settings under **Configuration**. All settings can be changed from a dashboard at any time, and are saved to disk so they survive restarts. Home Assistant leaves configuration entities out of automatically generated dashboards, so add the ones you want to tune to a card yourself (for example with **Add to dashboard** on the device page).

| Entity | Type | Default | What it does |
|---|---|---|---|
| Price Spike Export (the device's main switch) | Switch | Off | Arms the feature. Turning it off stops a discharge session it started |
| Active | Binary sensor | | On while the price is at or above the threshold (after the start delay) |
| Discharging | Binary sensor | | On only while a session started by Price Spike Export is running, never for one you started |
| Threshold | Number (configuration) | 1.0 | Price at or above which a spike starts, in the price entity's unit |
| Start Delay | Number (configuration, min) | 0 | How long the price must stay at or above the threshold before discharging starts. 0 = straight away |
| Hold Time | Number (configuration, min) | 10 | How long the price must stay below the threshold before discharging stops. Keeps it going through short dips |
| Discharge Power | Number (configuration, kW) | 10 | Discharge power limit, 0–30 kW. **0 means no limit** |
| Session Duration | Number (configuration, min) | 30 | Length of each manual control session. Also the safety backstop, see below |
| Minimum SOC | Number (configuration, %) | 20 | Stops at or below this SOC, and doesn't start again until the next spike |
| Take Over Manual Control | Switch (configuration) | Off | What to do if you've started manual control yourself (in the app or HA) when a spike starts. **Off: leave it alone** and start once it ends, if the spike is still on. On: stop it and start discharging |

The threshold has `price_entity` and `current_price` attributes. Both binary sensors have these attributes: `current_price`, `threshold`, `soc`, `spike_started`, `hold_ends` and `last_stop_reason`.

### How it behaves

- **Start:** when the price reaches the threshold (and stays there for the start delay), the switch is on and SOC is above the minimum, it starts Discharging for the session duration.
- **Short dips don't stop it.** When the price falls below the threshold, the hold time starts. If the price comes back up before it ends, discharging just carries on. Real spikes are often choppy, with high and low 5-minute intervals alternating.
- **Long spikes:** when a session runs out and the spike is still on (or in its hold time), a new session starts. There can be a gap of up to about a minute between sessions.
- **Stop:** when the hold time ends, SOC reaches the minimum, or you turn the switch off. It only ever stops a session it started itself.
- **Your own manual control is respected.** If you stop or replace a Price Spike Export session in the mySigen app, it's left alone for the rest of that spike.
- **When it takes over** your manual control (Take Over switch on), your session isn't brought back afterwards. When the spike ends, the station goes back to its Energy Profile.
- **Unavailable price or SOC** counts as "no spike" (price) or "don't start" (SOC), and a warning is logged once.
- **Restarts:** it remembers whether the running session is its own, so after a restart it carries on, and never stops a session it didn't start.
- **Safety backstop:** every session has a fixed length (the session duration), so if Home Assistant stops, discharging ends by itself when the session does.
- Every decision is logged at INFO level with the price, threshold, SOC and reason.

### Events and notifications

- `sigen_smartport_price_spike_export_started` fires when discharging starts. Data: `station_id`, `price`, `threshold`, `soc`, `power_kw`, `duration_min` and `rearm` (true for the follow-on sessions of a long spike).
- `sigen_smartport_price_spike_export_stopped` fires when it stops, with the same data plus `reason`: `price_below_threshold`, `soc_at_minimum` or `switched_off`.
- If you set a notify action, it's called with a title and message when discharging starts (once per spike) and stops.

### Test it safely

You can test with your real price and SOC sensors. Move the threshold to force a spike instead of waiting for a real one:

1. Turn the feature on in Configure with your real price and SOC entities.
2. Set **Discharge Power** to `1` kW, **Session Duration** to `5` min and **Hold Time** to `2` min, then turn on the **Price Spike Export** switch.
3. **Force a spike:** set **Threshold** below the current price, for example `-1000`. Within a few seconds, **Discharging** turns on, the **Manual Control** sensor shows Discharging, and the mySigen app shows the manual control.
4. **End it:** set **Threshold** far above any real price, for example `100000`. After the hold time, it stops and the station goes back to its Energy Profile.
5. When you're happy, set your real threshold, power, session duration and hold time.

If you'd rather not touch real sensors, two **Number** helpers (**Settings → Devices & Services → Helpers**) also work as the price and SOC entities.

---

## Off-Grid Control

Disconnects your home from the grid and reconnects it, the same as the off-grid switch in the mySigen app. While off-grid, your home runs only on solar and battery. Handy for testing your backup setup, or riding out an expected grid problem on your own terms. Local Modbus integrations don't offer this.

**It needs a Sigen Gateway**, and the control is **off by default**: nothing changes for existing users until it's turned on in **Configure**.

> ⚠️ **This physically disconnects your home from the grid.** While off-grid you can't import power, so if the battery runs low your home can lose power until it is reconnected. Exports and anything that relies on the grid (including [Price Spike Export](#price-spike-export)) stop too. Only automate it if you're sure the automation can't trigger at the wrong time, and keep an eye on your battery while off-grid.

### Turning it on

1. Go to **Settings → Devices & Services → Sigenergy Cloud Control → Configure → Off-Grid Control**. On a station with several entries, it's on the entry that owns the station's Energy Profile.
2. Tick **Turn on Off-Grid Control** and submit. A **Grid Mode** select appears on the **Sigen Station** device.

If your system doesn't report support for switching off-grid (for example, it has no Sigen Gateway), Grid Mode isn't created and a warning is logged. Turning the option off again removes Grid Mode.

### Entities

| Entity | Type | What it does |
|---|---|---|
| Grid Mode | Select | **Off-Grid** disconnects from the grid, **On-Grid** reconnects. Only with Off-Grid Control turned on. Shows the mode last commanded: while the system is still reconnecting, it already shows On-Grid |
| Grid Connection | Sensor | What the system actually reports: **On-Grid**, **Off-Grid** or **Reconnecting**. Created whenever your system reports a grid status, whether Off-Grid Control is on or not. The raw code is the `status_code` attribute |

An automation example:

```yaml
action: select.select_option
target:
  entity_id: select.sigen_station_your_station_id_grid_mode
data:
  option: "Off-Grid"
```

### Good to know

- **Going off-grid takes a few seconds; reconnecting takes longer.** In testing, going off-grid took about 3 seconds. Reconnecting took about 15 seconds, while the gateway synchronises with the grid. During that time Grid Connection shows **Reconnecting**.
- **HA re-checks 30 seconds after a switch**, so Grid Connection shows the result without waiting for the next poll.
- **A switch made in the mySigen app shows up at the next poll.** So does a real grid outage, which also shows as Off-Grid.
- **Choosing the mode it's already in sends nothing.** Choosing Off-Grid while it's still reconnecting is refused with an error. Wait until Grid Connection shows On-Grid.
- **There's no extra confirmation.** The mySigen app asks "are you sure?", but that's only in the app. Home Assistant sends the command as soon as you choose the option.

---

## AC EV Charger

If you have a Sigenergy AC EV Charger on the same station, it can be added as its own device. Tested so far with an EVAC 22 on the EU region.

### Adding the charger

1. **Settings → Devices & Services → Add Integration → "Sigenergy Cloud Control" → AC EV Charger**
2. Enter:
   - **Username** and **Password** — as for a Smart Port load. Leave both blank to reuse the ones from a Smart Port load you've already added
   - **Refresh token** — leave blank; it's the fallback. If you do use one, the charger needs **its own refresh token, from a separate login**, not the one your Smart Port load used
   - **Station ID** and **Region** — as for a Smart Port load (leave the station ID blank to have it found for you)
   - **Poll interval**
3. The **Advanced** step (API base URL, auth header, device ID, Energy Profile list refresh interval) works the same as for a Smart Port load.
4. On the **Choose your AC Charger** page, pick the charger or type its **serial number** (shown in the mySigen app on the charger's Device Info screen). Chargers are suggested only when the station was looked up automatically. **Name** is optional and defaults to "Sigen AC Charger".

A charger-only setup also gets the station's **Energy Profile** select and **Refresh Energy Profiles** button (see [Energy Profile](#energy-profile)). If you already have a Smart Port entry on the same station, the charger doesn't add a second one.

The charger gets its own login session and its own token file, so it follows the same restart-safe session handling described below.

### Entities

All of these are grouped under one **AC EV Charger** device.

| Entity | Type | What it does |
|---|---|---|
| Charge Status Code | Sensor | Raw plug/charge status from the cloud. `0` = not plugged in; other codes are shown as-is (e.g. `3` has been seen while charging) until they are confirmed |
| Charging Mode | Sensor | Current mode as a label |
| Charging Current | Sensor (A) | Last set charging current; the charger's maximum current is an attribute |
| Energy This Week / This Month / Lifetime Energy | Sensor (kWh) | Energy delivered by the charger, usable in the Energy dashboard |
| Charging Mode | Select | Switch between **Fast Charging** and **PV Surplus Charging**. Sigen AI Mode isn't offered yet; if it's selected in the app, this shows as unknown |
| Battery Boost | Switch | Let the home battery supply the charger |
| Battery Boost Cut-Off SOC | Number (%) | Home battery level (5–100 %) below which Battery Boost stops |
| Grid Charging | Switch | Let the charger draw from the grid |
| Grid Charging Max Power | Number (kW) | Maximum grid power while Grid Charging is on (0.5–22 kW) |

### Good to know

- **Every change is read back from the cloud.** The Sigen cloud can report success for a change it ignored, so HA always re-reads the charger after a write. The state you see is what the cloud actually applied.
- **Grid Charging Max Power while Grid Charging is off.** The cloud forces max grid power to 0 whenever Grid Charging is off. While it's off, the number entity shows the value that will be used next time instead, and a value you set then is saved and applied when Grid Charging is switched back on. This value is saved to disk, so it survives Home Assistant restarts. If no earlier value is known at all, 1 kW is used and a warning is logged.
- **Changes made close together are applied in order.** Several changes at once (for example from one automation) are sent one after another, so they can't overwrite each other.

---

## Using it alongside a local Modbus integration

Many Sigenergy owners also run a local Modbus integration, such as [Sigenergy ESS (Local Modbus)](https://github.com/TypQxQ/Sigenergy-Local-Modbus). The two complement each other. Modbus gives fast local readings of power, energy and battery state, and some local controls. This integration does things that are only available through Sigenergy's cloud.

| Feature in this integration | Fine to use alongside a Modbus integration? |
|---|---|
| Smart Port loads (on/off, Manual/Auto) | ✅ Yes. Modbus only reads smart load consumption |
| AC EV Charger settings (Charging Mode, Battery Boost, Grid Charging) | ✅ Yes. Modbus covers different charger controls (start/stop, output current) |
| Energy Profile, Instant Manual Control and Price Spike Export | ⚠️ Not together with Remote EMS (see below) |
| Off-Grid Control | ✅ Yes. Modbus doesn't offer it |

**Recommendation: use only one thing to control what the plant does.** Don't use this integration's **Energy Profile** or **Instant Manual Control** while **Remote EMS** is enabled through a Modbus integration. Both tell the battery and inverter what to do, so they would override each other. Remote EMS takes the plant off its Energy Profile until Remote EMS is switched off again. Instant Manual Control expects the Energy Profile to take over again when it ends.

- **If you control the plant with Remote EMS**, leave this integration's Energy Profile and manual control entities alone. You can disable them in Home Assistant so they can't be used by accident. Smart Port and AC charger control from this integration still work fine.
- **If you control the plant with this integration**, keep Remote EMS switched off in the Modbus integration. Reading sensors from Modbus is fine.

---

## Multiple Devices

If your Sigen setup has more than one Smart Port load (e.g. a hot water heater *and* a pool pump), **add the integration again** via Settings → Devices & Services → Add Integration, with the same email and password, and pick the next load on the **Choose your Smart Port load** page. (If you use refresh tokens instead, each device needs its own, copied from its own login in a new private window; see [Capturing a refresh token](#capturing-a-refresh-token).) Each one becomes its own Device with its own switch + mode selector.

The list shows the loads the mySigen app can switch on the station's own Smart Ports. Loads on other devices, such as a Shelly relay, aren't listed.

---

## Migrating from the YAML-based version

If you were using an earlier version of this integration configured via `configuration.yaml`:

1. Remove the `switch:` and `select:` platform entries for `sigen_smartport` from your YAML
2. Restart Home Assistant
3. Add the integration fresh via **Settings → Devices & Services → Add Integration**, entering your credentials as above

Existing automations/dashboards referencing the old entity IDs will need to be pointed at the new entities after setup.

---

## Disclaimer

This is an unofficial, community-maintained integration and is not affiliated with or endorsed by Sigenergy. It relies on reverse-engineered private API endpoints that could change or break without notice. Use at your own risk.
