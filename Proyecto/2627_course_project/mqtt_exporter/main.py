#!/usr/bin/env python3

"""MQTT exporter: Contiki-NG mqtt-client (nRF52840 dongle) -> Prometheus.

Se suscribe al topic que publica el ejemplo examples/mqtt-client de
Contiki-NG (iot-2/evt/status/fmt/json), extrae la temperatura y otros
campos del JSON y los expone en :9000 para Prometheus.

Payload esperado (ejemplo):
  {"d":{"Platform":"nrf","Seq #":12,"Uptime (sec)":360,
        "Def Route":"fe80::...","RSSI (dBm)":-62,
        "On-Chip Temp (deg C)":24.75}}

Tambien acepta un numero suelto (p. ej. "24.75"), como hacia la
version anterior con el topic "Temp".
"""

import json
import logging
import os
import signal
import sys
import time

import paho.mqtt.client as mqtt
from prometheus_client import Counter, Gauge, start_http_server

# ---------------------------------------------------------------------------
# Configuracion (variables de entorno del docker-compose)
# ---------------------------------------------------------------------------
MQTT_ADDRESS = os.getenv("MQTT_ADDRESS", "mosquitto")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
MQTT_TOPIC = os.getenv("MQTT_TOPIC", "iot-2/evt/status/fmt/json")
TEMP_KEY = os.getenv("TEMP_KEY", "On-Chip Temp (deg C)")
PROM_PORT = int(os.getenv("PROM_PORT", "9000"))
LOG_FILE = os.getenv("LOG_FILE", "/mqtt_exporter/log/register.log")

# ---------------------------------------------------------------------------
# Logging: a fichero (volumen) y a stdout (docker logs)
# ---------------------------------------------------------------------------
handlers = [logging.StreamHandler(sys.stdout)]
try:
    os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
    handlers.append(logging.FileHandler(LOG_FILE))
except OSError:
    pass
logging.basicConfig(level=logging.INFO, handlers=handlers,
                    format="%(asctime)s %(levelname)s %(message)s")
LOG = logging.getLogger("mqtt-exporter")

# ---------------------------------------------------------------------------
# Metricas Prometheus (se mantienen los nombres antiguos: number_msgs, temp)
# ---------------------------------------------------------------------------
prom_msg_counter = Counter("number_msgs", "Number of received messages")
prom_temp_gauge = Gauge("temp", "Temperature [Celsius Degrees]")
prom_temp_sim_gauge = Gauge("temp_sim", "Simulated Temperature [Celsius Degrees]", ["node"])
prom_rssi_gauge = Gauge("rssi_dbm", "RSSI of the default route [dBm]")
prom_uptime_gauge = Gauge("node_uptime_seconds", "Node uptime [s]")
prom_seq_gauge = Gauge("node_seq_number", "Last MQTT sequence number")
prom_parse_errors = Counter("parse_errors", "Messages that could not be parsed")


# ---------------------------------------------------------------------------
# Parseo
# ---------------------------------------------------------------------------
def parse_payload(raw_payload):
    """Devuelve un dict con los campos del nodo o None si no se puede parsear."""
    try:
        data = json.loads(raw_payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as err:
        LOG.error("Payload no valido (%s): %r", err, raw_payload)
        return None

    # Formato antiguo: numero suelto
    if isinstance(data, (int, float)):
        return {TEMP_KEY: float(data)}

    # Formato Contiki-NG: {"d": {...}}
    if isinstance(data, dict):
        return data.get("d", data)

    LOG.error("Formato de payload inesperado: %r", data)
    return None


def set_if_present(gauge, fields, key):
    value = fields.get(key)
    if value is None:
        return
    try:
        gauge.set(float(value))
    except (TypeError, ValueError):
        LOG.warning("Campo %s no numerico: %r", key, value)


# ---------------------------------------------------------------------------
# Callbacks MQTT (paho-mqtt >= 2.0, CallbackAPIVersion.VERSION2)
# ---------------------------------------------------------------------------
def on_connect(client, userdata, flags, reason_code, properties=None):
    if reason_code.is_failure:
        LOG.error("Conexion rechazada por el broker: %s", reason_code)
        return
    LOG.info("Conectado a %s:%d, suscribiendo a '%s'",
             MQTT_ADDRESS, MQTT_PORT, MQTT_TOPIC)
    client.subscribe(MQTT_TOPIC)


def on_disconnect(client, userdata, flags, reason_code, properties=None):
    LOG.warning("Desconectado del broker (%s); paho reintentara", reason_code)


def on_message(client, userdata, msg):
    LOG.info("[%s] %s", msg.topic, msg.payload)
    prom_msg_counter.inc()

    fields = parse_payload(msg.payload)
    if fields is None:
        prom_parse_errors.inc()
        return

    if TEMP_KEY in fields:
        set_if_present(prom_temp_gauge, fields, TEMP_KEY)
    elif "Sim Temp (deg C)" in fields:
        node_id = fields.get("Node")
        if node_id is not None:
            try:
                prom_temp_sim_gauge.labels(node=str(node_id)).set(float(fields["Sim Temp (deg C)"]))
            except (TypeError, ValueError):
                LOG.warning("Valor no numerico en Sim Temp o Node: %r", fields)
        else:
            LOG.warning("Mensaje simulado sin campo 'Node': %r", fields)
    else:
        LOG.warning("El mensaje no trae temperatura (claves: %s)", list(fields.keys()))
        
    set_if_present(prom_rssi_gauge, fields, "RSSI (dBm)")
    set_if_present(prom_uptime_gauge, fields, "Uptime (sec)")
    set_if_present(prom_seq_gauge, fields, "Seq #")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    start_http_server(PROM_PORT)
    LOG.info("Servidor Prometheus en :%d", PROM_PORT)

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                         client_id="mqtt-exporter")
    client.on_connect = on_connect
    client.on_disconnect = on_disconnect
    client.on_message = on_message
    client.reconnect_delay_set(min_delay=1, max_delay=30)

    # Esperar a que mosquitto este disponible
    while True:
        try:
            client.connect(MQTT_ADDRESS, MQTT_PORT, keepalive=60)
            break
        except OSError as err:
            LOG.error("No se pudo conectar a %s:%d (%s); reintento en 5 s",
                      MQTT_ADDRESS, MQTT_PORT, err)
            time.sleep(5)

    def stop(signum, frame):
        LOG.info("Senal %d recibida, saliendo", signum)
        client.disconnect()
        sys.exit(0)

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)

    client.loop_forever(retry_first_connection=True)


if __name__ == "__main__":
    main()
