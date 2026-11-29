# Installation

## Option 1: HACS (custom repository)

1. In Home Assistant open **HACS → ⋮ → Custom repositories**.
2. Add `https://github.com/GJurriens/ha-soccer-tracker` with type **Integration**.
3. Search for **Soccer Tracker**, open it and select **Download**.
4. Restart Home Assistant.

## Option 2: Manual

1. Download the latest release from
   [GitHub](https://github.com/GJurriens/ha-soccer-tracker/releases).
2. Copy the folder `custom_components/soccer_tracker` to the `custom_components`
   folder in your Home Assistant configuration directory (create it if it does not
   exist). The result is `/config/custom_components/soccer_tracker/manifest.json`.
3. Restart Home Assistant.

To copy files you can use, for example, the *Samba share*, *SSH & Web Terminal* or
*Studio Code Server* add-on.

## API key (API-Football only)

The default data source, ESPN, needs no account. Only if you choose API-Football:

1. Register at [dashboard.api-football.com](https://dashboard.api-football.com/register).
2. Copy the API key shown on the dashboard.
3. Choose a plan; see [Data sources](data-source.md#api-football) for which
   plan you need.

Use the API key from the API-Football dashboard itself (api-sports.io). Keys
from RapidAPI are not supported.

## Add the integration

[Configuration](configuration.md) describes each setup step.

## Remove the integration

1. Go to **Settings → Devices & services → Soccer Tracker**.
2. Open the ⋮ menu of the entry and select **Delete**.
3. To remove the files too, delete `custom_components/soccer_tracker` (or remove it in
   HACS) and restart Home Assistant.

All entities, devices and the stored settings (including an API key) are removed. Automations that use the
integration's events stay, but no longer trigger.
