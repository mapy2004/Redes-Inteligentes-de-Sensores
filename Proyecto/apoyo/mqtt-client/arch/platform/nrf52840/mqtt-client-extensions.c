/*
 * nRF52840 legacy platform (TARGET=nrf52840) extension for the MQTT client
 * example.
 *
 * Adds the on-chip temperature of the nRF52840 to the published JSON:
 *   "On-Chip Temp (deg C)":28.25
 *
 * The platform temperature sensor (arch/platform/nrf52840/common/
 * temperature-sensor.c) returns the raw TEMP register, in units of
 * 0.25 deg C.
 */
#include "contiki.h"
#include "lib/sensors.h"
#include "temperature-sensor.h"
#include "mqtt-client.h"

#include <stdio.h>
/*---------------------------------------------------------------------------*/
static char temp_buf[48];
/*---------------------------------------------------------------------------*/
static void
temp_init(void)
{
  SENSORS_ACTIVATE(temperature_sensor);
}
/*---------------------------------------------------------------------------*/
static char *
temp_value(void)
{
  int c100 = temperature_sensor.value(0) * 25;   /* hundredths of a degree */
  int ent = c100 / 100;
  int dec = (c100 < 0 ? -c100 : c100) % 100;

  snprintf(temp_buf, sizeof(temp_buf), "\"On-Chip Temp (deg C)\":%s%d.%02d",
           (c100 < 0 && ent == 0) ? "-" : "", ent, dec);
  return temp_buf;
}
/*---------------------------------------------------------------------------*/
static const mqtt_client_extension_t nrf52840_temp_ext = {
  temp_init, temp_value
};
/*---------------------------------------------------------------------------*/
MQTT_CLIENT_EXTENSIONS(&nrf52840_temp_ext);
