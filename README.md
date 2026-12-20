# Syr Oceanic i-Lex Connect Integration for Home Assistant

[![GitHub Release](https://img.shields.io/github/v/release/timg83/hass-syr-oceanic-ilex-connect)](https://github.com/timg83/hass-syr-oceanic-ilex-connect/releases)
[![Validate](https://github.com/timg83/hass-syr-oceanic-ilex-connect/actions/workflows/validate.yaml/badge.svg)](https://github.com/timg83/hass-syr-oceanic-ilex-connect/actions/workflows/validate.yaml)
[![Tests](https://github.com/timg83/hass-syr-oceanic-ilex-connect/actions/workflows/tests.yaml/badge.svg)](https://github.com/timg83/hass-syr-oceanic-ilex-connect/actions/workflows/tests.yaml)

Home Assistant integration for Syr Oceanic water softeners via the i-Lex Connect cloud service.

## Features

- **Real-time Monitoring**: Track water pressure, flow rate, and consumption
- **Water Usage Statistics**: Daily, weekly, monthly, and total water consumption
- **Device Status**: Monitor regeneration cycles, alarms, and connectivity
- **Energy Dashboard Integration**: Track water consumption in the Home Assistant energy dashboard
- **Automatic Session Management**: Handles authentication and session renewal automatically

## Supported Devices

- Syr Oceanic water softeners with i-Lex Connect module (L20, L10, etc.)

## Installation

<!-- ha-marketplace:exclude-start -->
[![Open your Home Assistant instance and open a repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=timg83&repository=hass-syr-oceanic-ilex-connect&category=integration)

The button opens Syr Oceanic i-Lex Connect in the Marketplace of your Home Assistant, and offers to add the repository first.

### Marketplace (Home Assistant 2026.11 and newer)

This integration is not in the Marketplace catalog yet, so you add it from its link. Click the button, or:

1. Go to **Settings → Marketplace**. The first time, accept the community-content warning.
2. In the upper-right corner, select **Add from link**.
3. Under **GitHub link**, enter `timg83/hass-syr-oceanic-ilex-connect` and select **Add**. If you have not connected GitHub yet, the Marketplace asks you to do so first.
4. Open **Syr Oceanic i-Lex Connect**, select **Install**, check the version, and select **Install** again.
5. Continue with [Configuration](#configuration). If Home Assistant asks for a restart, restart first.

Already installed it through HACS? You don't need to do anything. Home Assistant moved it to the Marketplace when you updated to 2026.11, and it keeps receiving updates.

<details>
<summary>HACS (Home Assistant 2026.10 and older)</summary>

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=timg83&repository=hass-syr-oceanic-ilex-connect&category=integration)

Click the button, or in HACS open the menu (⋮) → **Custom repositories**, add `https://github.com/timg83/hass-syr-oceanic-ilex-connect` with type **Integration**. Then open **Syr Oceanic i-Lex Connect**, select **Download**, and restart Home Assistant.

</details>

### Manual

1. Download the source code of the [latest release](https://github.com/timg83/hass-syr-oceanic-ilex-connect/releases/latest).
2. Copy its `custom_components/syr_oceanic_ilex_connect` folder into the `custom_components` folder of your Home Assistant configuration directory, so you get `config/custom_components/syr_oceanic_ilex_connect/`.
3. Restart Home Assistant.

A manual install doesn't get update notifications.
<!-- ha-marketplace:exclude-end -->

### Updating

New versions appear under **Settings → Updates**. After updating, restart Home Assistant (the Marketplace raises a repair with a restart button).

### Removing

In the Marketplace, open **Syr Oceanic i-Lex Connect**, then ⋮ → **Uninstall**. While the integration is still set up, select **Delete and uninstall** to remove its entry, devices and entities as well. On HACS (2026.10 and older), first delete the integration under **Settings → Devices & services**, then open it in HACS and select ⋮ → **Remove**.

## Configuration

[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=syr_oceanic_ilex_connect)

1. Click the button above, or go to **Settings** → **Devices & services**, click **Add integration** and search for **Syr Oceanic i-Lex Connect**.
2. Enter your i-Lex Connect credentials:
   - **Username**: Your i-Lex Connect account username
   - **Password**: Your i-Lex Connect account password
3. Click **Submit**.

The integration will automatically discover all devices linked to your account.

## Entities

### Sensors

#### Water Consumption
- **Current Flow**: Real-time water flow rate (L/min)
- **Water Used Today**: Today's water consumption (m³)
- **Water Used Yesterday**: Yesterday's water consumption (m³)
- **Water Used This Week**: Current week's water consumption (m³)
- **Water Used Last Week**: Previous week's water consumption (m³)
- **Water Used This Month**: Current month's water consumption (m³)
- **Water Used Last Month**: Previous month's water consumption (m³)
- **Total Usage**: Cumulative total water consumption (m³) - *Energy Dashboard compatible*
- **Total Usage Hard Water**: Cumulative total hard water processed (m³)

#### System Status
- **Water Pressure**: Current water pressure (bar)
- **Remaining Capacity**: Remaining softening capacity (L)
- **Days Remaining**: Days until regeneration needed
- **Inbound Water Hardness**: Input water hardness (°fH)
- **Outbound Water Hardness**: Output water hardness (°fH)

#### Regeneration Statistics
- **Last Regeneration**: Timestamp of last regeneration cycle
- **Normal Regenerations**: Count of normal regeneration cycles
- **Service Regenerations**: Count of service regeneration cycles
- **Incomplete Regenerations**: Count of incomplete regeneration cycles

### Binary Sensors

- **Alarm Active**: Indicates if an alarm is active
- **Connected**: On while the device is online and Home Assistant receives its live data. Stays available when the device is offline, so you can use it in automations.
- **Network Connected**: Network connectivity status
- **Regeneration Active**: Indicates if regeneration is in progress

## Energy Dashboard

The integration is fully compatible with Home Assistant's Energy Dashboard:

1. Go to **Settings** → **Dashboards** → **Energy**
2. Click **Add Water Source** under the "Water" section
3. Select the **Total Usage** sensor
4. Save your configuration

The **Total Usage** sensor uses `TOTAL_INCREASING` state class, making it ideal for long-term tracking in the energy dashboard.

## Troubleshooting

### Session Expired Errors

The integration automatically handles session renewal. If authentication fails:

1. You'll receive a notification in Home Assistant
2. Go to **Settings** → **Devices & Services**
3. Click **Configure** on the Syr Oceanic integration
4. Re-enter your password
5. Click **Submit**

### Integration Not Found

If you can't find the integration after installation:

1. Restart Home Assistant, and refresh your browser
2. Check the Home Assistant logs for errors
3. For a manual install, verify the integration files are in `custom_components/syr_oceanic_ilex_connect/`

### No Devices Found

If no devices appear after configuration:

1. Verify your credentials are correct
2. Check that your device is registered to your account in the i-Lex Connect portal
3. Check the integration logs for API errors

### Sensors Unavailable

When the device is offline in the i-Lex Connect cloud, or its live data cannot be fetched, its sensors are unavailable instead of showing outdated values, and **Connected** is off. They recover on their own once the device is back online; no reload is needed.

The integration logs one line at info level when a device becomes unavailable (with the reason) and one when it is available again.

## Development

The repository has a devcontainer with Python and the Home Assistant test packages. Open it in VS Code with **Dev Containers: Reopen in Container**, then run the tests:

```bash
pytest
```

Without VS Code, start the same container yourself:

```bash
docker run --rm -u vscode -v "$PWD":/workspaces/hass-syr-oceanic-ilex-connect \
  -w /workspaces/hass-syr-oceanic-ilex-connect mcr.microsoft.com/devcontainers/python:3.14 \
  bash -c "pip install -q -r requirements_test.txt && python -m pytest"
```

## Support

For issues, feature requests, or questions:
- [Open an issue on GitHub](https://github.com/timg83/hass-syr-oceanic-ilex-connect/issues)

## License

This integration is licensed under the MIT License - see the LICENSE file for details.

## Acknowledgments

- Thanks to Syr / Oceanic for their water softener products
- Built for the Home Assistant community

## Disclaimer

This integration is not officially affiliated with or endorsed by Syr or Oceanic. Use at your own risk.
