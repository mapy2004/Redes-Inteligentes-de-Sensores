#include "contiki.h"
#include "sys/etimer.h"
#include "temperature-sensor.h"
#include <stdio.h>
#include <stdlib.h>

PROCESS(ej1_temp_f_process, "Ejercicio 1 - Temperatura Fahrenheit");
AUTOSTART_PROCESSES(&ej1_temp_f_process);

PROCESS_THREAD(ej1_temp_f_process, ev, data)
{
  static struct etimer periodic_timer;

  PROCESS_BEGIN();

  SENSORS_ACTIVATE(temperature_sensor);
  etimer_set(&periodic_timer, 2 * CLOCK_SECOND);

  while(1) {
    PROCESS_WAIT_EVENT_UNTIL(etimer_expired(&periodic_timer));

    /* El sensor interno del nRF52840 entrega múltiplos de 0.25 °C (punto fijo 10.2) */
    int raw = temperature_sensor.value(0);
    int temp_c_100 = raw * 25;
    int temp_f_100 = (temp_c_100 * 9) / 5 + 3200;

    int ent_f = temp_f_100 / 100;
    int dec_f = abs(temp_f_100) % 100;

    printf("temp_F:%d.%02d\n", ent_f, dec_f);

    etimer_reset(&periodic_timer);
  }

  SENSORS_DEACTIVATE(temperature_sensor);
  PROCESS_END();
}