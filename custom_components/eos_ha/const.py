"""Constants for the EOS integration."""

from datetime import timedelta

from homeassistant.const import Platform

DOMAIN = "eos_ha"
DEFAULT_PORT = 8503
DEFAULT_NAME = "EOS"
SCAN_INTERVAL = timedelta(minutes=5)
RUN_TIMEOUT = 240  # seconds; an optimization run can take a while
PLATFORMS = [Platform.SENSOR]

CONF_HOST = "host"
CONF_PORT = "port"

SERVICE_RUN_OPTIMIZATION = "run_optimization"

# Setup wizard answers (stored in the config entry)
CONF_LATITUDE = "latitude"
CONF_LONGITUDE = "longitude"
CONF_PLANES = "planes"
CONF_BATTERY = "battery"
CONF_INVERTER_AC_CHARGE_W = "inverter_ac_charge_w"
CONF_PRICE_SOURCE = "price_source"
CONF_FIXED_PRICE_EUR_KWH = "fixed_price_eur_kwh"
CONF_FEED_IN_EUR_KWH = "feed_in_eur_kwh"
CONF_ANNUAL_CONSUMPTION_KWH = "annual_consumption_kwh"
CONF_PUSHED = "config_pushed"

PRICE_ENERGYCHARTS = "energycharts"
PRICE_AKKUDOKTOR = "akkudoktor"
PRICE_FIXED = "fixed"
