#ifndef PROJECT_CONF_H_
#define PROJECT_CONF_H_
/*---------------------------------------------------------------------------*/
/* Enable TCP */
#define UIP_CONF_TCP 1

/* Change to 1 to use with the IBM Watson IoT platform */
#define MQTT_CLIENT_CONF_WITH_IBM_WATSON 0

#ifdef CONTIKI_TARGET_COOJA
#define MQTT_CLIENT_CONF_BROKER_IP_ADDR "fd01::1"
#else
#define MQTT_CLIENT_CONF_BROKER_IP_ADDR "fd00::1"
#endif

/* Cooja only: number of motes running mqtt-client (N). */
#define SYNTH_TEMP_CONF_NUM_NODES 5

#ifndef MQTT_CLIENT_CONF_ORG_ID
#define MQTT_CLIENT_CONF_ORG_ID "wsn"
#endif

#define MQTT_CLIENT_CONF_USERNAME "mqtt-client-username"
#define MQTT_CLIENT_CONF_AUTH_TOKEN "AUTHTOKEN"

/* Nivel de depuracion para registrar el tiempo de conexion MQTT en Cooja */
#define MQTT_CLIENT_CONF_LOG_LEVEL LOG_LEVEL_DBG
/*---------------------------------------------------------------------------*/
#endif /* PROJECT_CONF_H_ */