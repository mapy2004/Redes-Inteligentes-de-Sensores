/*
 * Cooja platform extension for the MQTT client example.
 *
 * Synthetic temperature sensor. A protothread computes a new temperature
 * every second and the MQTT client publishes the latest value. Two fields
 * are added to the published JSON:
 *   "Node":3,"Sim Temp (deg C)":27.43
 *
 * A different field name from the real network ("On-Chip Temp (deg C)")
 * keeps the simulated values apart from the real node and its alarm.
 */
#include "contiki.h"
#include "sys/node-id.h"
#include "lib/random.h"
#include "mqtt-client.h"

#include <stdio.h>
#include <stdint.h>
#include <math.h>

#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif
/*---------------------------------------------------------------------------*/
/* Number of motes running mqtt-client (N). Set it in project-conf.h */
#ifdef SYNTH_TEMP_CONF_NUM_NODES
#define SYNTH_TEMP_NUM_NODES SYNTH_TEMP_CONF_NUM_NODES
#else
#define SYNTH_TEMP_NUM_NODES 5
#endif

/* Temperature profile. Temperatures in hundredths of a degree Celsius */
#define SYNTH_TEMP_MEAN       2500   /* T_m = 25.00 deg C                  */
#define SYNTH_TEMP_AMPLITUDE  1000   /* A   = 10.00 deg C                  */
#define SYNTH_TEMP_PERIOD      900   /* T   = 15 min, in seconds           */
#define SYNTH_TEMP_NOISE        50   /* noise in [-0.50, +0.50] deg C      */

/* Time between two consecutive samples */
#define SYNTH_TEMP_SAMPLE_INTERVAL CLOCK_SECOND
/*---------------------------------------------------------------------------*/
/* Latest sample, in hundredths of a degree Celsius */
static int32_t current_temp = SYNTH_TEMP_MEAN;
static char temp_buf[64];
/*---------------------------------------------------------------------------*/
PROCESS(synthetic_temperature_process, "Synthetic temperature sensor");
/*---------------------------------------------------------------------------*/
static int32_t
synthetic_temperature_sensor(unsigned long t, uint16_t k, uint16_t n)
{
  double angle = (2.0 * M_PI * (double)t / (double)SYNTH_TEMP_PERIOD)
               + (2.0 * M_PI * (double)(k - 1) / (double)n);
  double sine_val = (double)SYNTH_TEMP_AMPLITUDE * sin(angle);
  double noise = ((double)random_rand() / (double)RANDOM_RAND_MAX) * (2.0 * SYNTH_TEMP_NOISE) - (double)SYNTH_TEMP_NOISE;

  return (int32_t)(SYNTH_TEMP_MEAN + sine_val + noise);
}
/*---------------------------------------------------------------------------*/
PROCESS_THREAD(synthetic_temperature_process, ev, data)
{
  static struct etimer sample_timer;

  PROCESS_BEGIN();

  etimer_set(&sample_timer, SYNTH_TEMP_SAMPLE_INTERVAL);

  while(1) {
    PROCESS_WAIT_EVENT_UNTIL(etimer_expired(&sample_timer));
    current_temp = synthetic_temperature_sensor(clock_seconds(), node_id,
                                                SYNTH_TEMP_NUM_NODES);
    etimer_reset(&sample_timer);
  }

  PROCESS_END();
}
/*---------------------------------------------------------------------------*/
static void
temp_init(void)
{
  current_temp = synthetic_temperature_sensor(clock_seconds(), node_id,
                                              SYNTH_TEMP_NUM_NODES);
  process_start(&synthetic_temperature_process, NULL);
}
/*---------------------------------------------------------------------------*/
static char *
temp_value(void)
{
  int32_t t = current_temp;
  int32_t ent = t / 100;
  int32_t dec = (t < 0 ? -t : t) % 100;

  snprintf(temp_buf, sizeof(temp_buf),
           "\"Node\":%u,\"Sim Temp (deg C)\":%s%ld.%02ld",
           (unsigned)node_id, (t < 0 && ent == 0) ? "-" : "",
           (long)ent, (long)dec);
  return temp_buf;
}
/*---------------------------------------------------------------------------*/
static const mqtt_client_extension_t synth_temp_ext = { temp_init, temp_value };
/*---------------------------------------------------------------------------*/
MQTT_CLIENT_EXTENSIONS(&synth_temp_ext);