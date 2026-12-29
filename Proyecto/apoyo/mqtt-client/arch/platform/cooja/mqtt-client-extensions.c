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
 *
 * Only synthetic_temperature_sensor() has to be completed.
 */
#include "contiki.h"
#include "sys/node-id.h"
#include "lib/random.h"
#include "mqtt-client.h"

#include <stdio.h>
#include <stdint.h>
#include <math.h>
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
/**
 * \brief   Synthetic temperature of mote k at time t
 * \param t Seconds elapsed since the mote booted
 * \param k Mote identifier in Cooja (node_id), from 1 to N
 * \param n Number of motes running mqtt-client (N)
 * \return  Temperature in hundredths of a degree Celsius (2743 = 27.43 C)
 *
 * The temperature must follow:
 *
 *   T_k(t) = T_m + A * sin(2 * pi * t / T + dPhi_k) + r_k(t)
 *
 *   dPhi_k = 2 * pi * (k - 1) / N
 *   r_k(t) = uniform noise in [-SYNTH_TEMP_NOISE, +SYNTH_TEMP_NOISE]
 *
 * using SYNTH_TEMP_MEAN, SYNTH_TEMP_AMPLITUDE and SYNTH_TEMP_PERIOD.
 *
 * Hints:
 * - random_rand() returns a value in [0, RANDOM_RAND_MAX].
 * - The sine may be computed with sin() from <math.h> (the Makefile links
 *   the math library for Cooja) or with a precomputed lookup table.
 */
#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif

static int32_t
synthetic_temperature_sensor(unsigned long t, uint16_t k, uint16_t n)
{
  if(n == 0) {
    n = 1;
  }

  double phase = (2.0 * M_PI * (double)t) / (double)SYNTH_TEMP_PERIOD
               + (2.0 * M_PI * (double)(k - 1)) / (double)n;

  /* Ruido uniforme en [-SYNTH_TEMP_NOISE, +SYNTH_TEMP_NOISE] (centesimas de C) */
  double u = (double)random_rand() / (double)RANDOM_RAND_MAX;
  double noise = (2.0 * u - 1.0) * (double)SYNTH_TEMP_NOISE;

  double temp = (double)SYNTH_TEMP_MEAN
              + (double)SYNTH_TEMP_AMPLITUDE * sin(phase)
              + noise;

  return (int32_t)(temp >= 0.0 ? temp + 0.5 : temp - 0.5);
}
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
