#include "contiki.h"
#include "sys/etimer.h"
#include "temperature-sensor.h"
#include "dev/button-hal.h"
#include <stdio.h>
#include <stdlib.h>
#include <stdbool.h>

PROCESS(ej2_monitor_process, "Ejercicio 2 - Temp C, Temp F y Switch");
AUTOSTART_PROCESSES(&ej2_monitor_process);

PROCESS_THREAD(ej2_monitor_process, ev, data)
{
  static struct etimer periodic_timer;
  static bool switch_active = false;

  PROCESS_BEGIN();

  SENSORS_ACTIVATE(temperature_sensor);
  etimer_set(&periodic_timer, 2 * CLOCK_SECOND);

  /* Estado inicial desactivado al arrancar */
  printf("switch:OFF\n");

  while(1) {
    PROCESS_WAIT_EVENT();

    if(ev == button_hal_press_event) {
      switch_active = !switch_active;
      printf("switch:%s\n", switch_active ? "ON" : "OFF");
    } else if(ev == PROCESS_EVENT_TIMER && data == &periodic_timer) {
      int raw = temperature_sensor.value(0);
      int temp_c_100 = raw * 25;
      int temp_f_100 = (temp_c_100 * 9) / 5 + 3200;

      printf("temp_c:%d.%02d\n", temp_c_100 / 100, abs(temp_c_100) % 100);
      printf("temp_F:%d.%02d\n", temp_f_100 / 100, abs(temp_f_100) % 100);
      printf("switch:%s\n", switch_active ? "ON" : "OFF");

      etimer_reset(&periodic_timer);
    }
  }

  SENSORS_DEACTIVATE(temperature_sensor);
  PROCESS_END();
}