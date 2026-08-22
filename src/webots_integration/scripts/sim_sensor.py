#!/usr/bin/env python3
"""sim_sensor.py -- stand-in for the UNO + HC-SR04 sensor leg (L2).

Publishes HMAC-signed integer frames to dt/sensor/ultrasonic exactly
like arduino_sensor_bridge.py would after reading the serial port:
same src ("arduino:hcsr04"), strict seq monotonicity, bridge_ts wall
clock, and the same signature scheme (fusion_engine.sign_sensor_frame
over the integer payload src|seq|ts_ms|dist_mm). No Arduino hardware
needed.

Scenario baked in (a hand approaching the sensor):
  2500 mm x 15 frames (3 s calm baseline)
  then 2000/1600/1200/900/700/600 (fast approach, trips the L1 jump)
  then hold 600 mm.
"""
import argparse
import json
import sys
import time

from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import paho.mqtt.client as mqtt
from fusion_engine import sign_sensor_frame, SENSOR_SOURCE

TOPIC = "dt/sensor/ultrasonic"

SCENARIO = [2500] * 15 + [2000, 1600, 1200, 900, 700, 600] + [600] * 400


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--broker", default="127.0.0.1")
    ap.add_argument("--rate", type=float, default=5.0,
                    help="frame rate in Hz (real HC-SR04 leg: 5 Hz)")
    a = ap.parse_args()

    c = mqtt.Client()
    c.connect(a.broker, 1883)
    c.loop_start()

    seq = 1
    for d in SCENARIO:
        ts_ms = int(time.time() * 1000) % 1000000
        msg = {
            "src": SENSOR_SOURCE,
            "seq": seq,
            "ts_ms": ts_ms,
            "dist_mm": d,
            "sig": sign_sensor_frame(SENSOR_SOURCE, seq, ts_ms, d),
            "bridge_ts": time.time(),
        }
        c.publish(TOPIC, json.dumps(msg), qos=1)
        print(f"frame seq={seq} dist_mm={d}")
        seq += 1
        time.sleep(1.0 / a.rate)


if __name__ == "__main__":
    main()
