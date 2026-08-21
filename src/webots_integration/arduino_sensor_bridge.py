#!/usr/bin/env python3
"""
arduino_sensor_bridge.py — Serial -> MQTT bridge for signed HC-SR04
telemetry (Week24 Day5).

Runs on the Raspberry Pi (or any host wired to the UNO over USB):

    UNO serial (115200, one JSON line per frame, ~5 Hz)
        -> HMAC verified HERE (an unverified frame never reaches the bus)
        -> bridge_ts stamped at receive time (the UNO has no RTC)
        -> MQTT dt/sensor/ultrasonic (QoS 1)

The bridge OWNS the wall clock for the sensor leg (decision #2 in
fusion_engine.py): the firmware cannot attest "when", only "what".
Replay is stopped by seq monotonicity inside SensorVerifier.

Usage:
    python arduino_sensor_bridge.py --list
    python arduino_sensor_bridge.py --port COM5 --broker 192.168.1.50
    python arduino_sensor_bridge.py --port /dev/ttyUSB0 --broker 192.168.1.50
"""

import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fusion_engine import SensorVerifier, TOPIC_SENSOR_US
from ai_decision_engine import MQTTTransport


def parse_line(line):
    """Parse one serial line into a sensor frame dict, or None.

    Kept pure (no I/O) so tests can exercise it without a serial port.
    """
    line = line.strip()
    if not line.startswith("{"):
        return None
    try:
        msg = json.loads(line)
    except (ValueError, TypeError):
        return None
    if not isinstance(msg, dict):
        return None
    required = ("src", "seq", "ts_ms", "dist_mm", "sig")
    if not all(k in msg for k in required):
        return None
    return msg


class SerialBridge:
    """Reads signed frames from the UNO, verifies them, publishes to MQTT.

    Reconnects on serial errors (USB unplugged, board reset). Stats are
    printed on shutdown for quick health checks."""

    def __init__(self, transport, port, baud=115200,
                 verifier=None, topic=TOPIC_SENSOR_US):
        self.transport = transport
        self.port = port
        self.baud = baud
        self.topic = topic
        self.verifier = verifier or SensorVerifier()
        self.stats = {"lines": 0, "accepted": 0,
                      "rejected": 0, "garbage": 0}

    def run(self):
        import serial
        while True:
            try:
                with serial.Serial(self.port, self.baud, timeout=2) as ser:
                    print(f"[bridge] {self.port} @ {self.baud} — streaming")
                    self._stream(ser)
            except serial.SerialException as e:
                print(f"[bridge] serial error: {e} — retrying in 3 s")
                time.sleep(3)

    def _stream(self, ser):
        while True:
            raw = ser.readline()
            if not raw:
                continue                      # timeout tick, keep looping
            self.stats["lines"] += 1
            text = raw.decode("utf-8", errors="ignore")
            frame = parse_line(text)
            if frame is None:
                self.stats["garbage"] += 1
                continue
            frame["bridge_ts"] = time.time()
            ok, reason = self.verifier.verify(frame)
            if not ok:
                self.stats["rejected"] += 1
                print(f"[bridge] REJECT {reason}: {text.strip()[:80]}")
                continue
            self.stats["accepted"] += 1
            self.transport.publish(self.topic, frame, qos=1)


def main():
    ap = argparse.ArgumentParser(description="Serial -> MQTT sensor bridge")
    ap.add_argument("--port", help="serial port, e.g. COM5 or /dev/ttyUSB0")
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--broker", default="127.0.0.1")
    ap.add_argument("--mqtt-port", type=int, default=1883)
    ap.add_argument("--list", action="store_true",
                    help="list candidate serial ports and exit")
    args = ap.parse_args()

    if args.list or not args.port:
        try:
            from serial.tools import list_ports
            ports = list(list_ports.comports())
            if not ports:
                print("no serial ports found")
            for p in ports:
                print(f"{p.device}  {p.description}")
        except ImportError:
            print("pyserial not installed: pip install pyserial")
        if not args.port:
            print("use --port <device> to start bridging")
        return

    transport = MQTTTransport(args.broker, args.mqtt_port)
    transport.start()
    bridge = SerialBridge(transport, args.port, args.baud)
    try:
        bridge.run()
    except KeyboardInterrupt:
        pass
    finally:
        transport.stop()
        print(f"[bridge] stats: {bridge.stats}")


if __name__ == "__main__":
    main()
