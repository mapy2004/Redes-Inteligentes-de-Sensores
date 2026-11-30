#!/usr/bin/env python3

""" MQTT exporter """

import json
import logging
import os
import sys
import serial
import time

import paho.mqtt.client as mqtt
from prometheus_client import Counter, Enum, Gauge, start_http_server

# Environment configuration
MQTT_ADDRESS = os.getenv("MQTT_ADDRESS", "mosquitto")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))

ALLOWED_TOPICS = {"temp_F", "temp_c", "switch"}
VALID_SWITCH_STATES = {"OFF", "ON"}

# Prometheus metrics
prom_msg_counter = None
prom_temp_gauges = {}
prom_switch_enum = None

# Create logging
logging.basicConfig(filename='/mqtt_exporter/log/register.log', level=logging.DEBUG)
LOG = logging.getLogger("[mqtt-exporter]")


def create_metrics():
    global prom_msg_counter, prom_temp_gauges, prom_switch_enum
    LOG.info("Creating Prometheus metrics")
    prom_msg_counter = Counter('number_msgs', 'Number of received messages')
    prom_temp_gauges = {
        "temp_F": Gauge('temp_F', 'Temperature [Fahrenheit Degrees]'),
        "temp_c": Gauge('temp_c', 'Temperature [Celsius Degrees]'),
    }
    prom_switch_enum = Enum(
        'switch',
        'Button switch state',
        states=list(VALID_SWITCH_STATES)
    )
    prom_switch_enum.state("OFF")


def parse_message(raw_topic, raw_payload):
    raw_str = raw_payload.decode("utf-8", errors="ignore").strip()

    if raw_topic == "switch":
        state = raw_str.strip('"').upper()
        if state in VALID_SWITCH_STATES:
            return raw_topic, state
        LOG.error("Invalid switch state: %s", raw_str)
        return None, None

    try:
        payload = float(json.loads(raw_str))
        return raw_topic, payload
    except (json.JSONDecodeError, ValueError, TypeError):
        LOG.error("Failed to parse numeric payload: %s", raw_str)
        return None, None


def on_connect(client, userdata, flags, rc, properties=None):
    LOG.info("Connected with result code: %s", rc)
    if rc == mqtt.CONNACK_ACCEPTED:
        for topic in ALLOWED_TOPICS:
            client.subscribe(topic)
            LOG.info("Subscribed to topic: %s", topic)
    else:
        LOG.error("[ERROR]: MQTT %s", rc)


def on_message(client, userdata, msg):
    LOG.info("[Topic: %s] %s", msg.topic, msg.payload)

    topic, payload = parse_message(msg.topic, msg.payload)
    if topic is None or payload is None:
        return

    prom_msg_counter.inc()
    if topic == "switch":
        prom_switch_enum.state(payload)
        LOG.info("Updated Prometheus enum switch = %s", payload)
    elif topic in prom_temp_gauges:
        prom_temp_gauges[topic].set(payload)
        LOG.info("Updated Prometheus gauge %s = %s", topic, payload)


def main():
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)

    create_metrics()
    start_http_server(9000)

    client.on_connect = on_connect
    client.on_message = on_message

    while True:
        try:
            client.connect(MQTT_ADDRESS, MQTT_PORT, 60)
            break
        except Exception:
            print("MQTT client could not connect to Mosquitto", flush=True)
            time.sleep(5)

    client.loop_start()

    try:
        ser = serial.Serial(
            port="/dev/ttyACM0",
            baudrate=115200,
            parity=serial.PARITY_NONE,
            stopbits=serial.STOPBITS_ONE,
            bytesize=serial.EIGHTBITS,
            timeout=2
        )
        ser.reset_input_buffer()
        LOG.info("Serial Port /dev/ttyACM0 is opened")
    except IOError:
        LOG.error("Serial port is already opened or does not exist")
        sys.exit(1)

    while True:
        raw_line = ser.readline()
        if not raw_line:
            continue

        line = raw_line.decode("utf-8", errors="ignore").strip()
        if ":" not in line:
            continue

        topic, val_str = line.split(":", 1)
        topic = topic.strip()
        val_str = val_str.strip()

        if topic not in ALLOWED_TOPICS:
            continue

        if topic == "switch":
            state = val_str.upper()
            if state not in VALID_SWITCH_STATES:
                continue
            print(f"Publishing -> switch: {state}", flush=True)
            client.publish(topic="switch", payload=state, qos=0, retain=False)
        else:
            try:
                value = float(val_str)
            except ValueError:
                continue
            print(f"Publishing -> {topic}: {value}", flush=True)
            client.publish(topic=topic, payload=value, qos=0, retain=False)


if __name__ == "__main__":
    main()