#!/usr/bin/env python3
"""engine_sim.py -- resident keep-alive loop simulating the engine's
sustained goto publishing (single process, no cold-start latency).

Usage:
  python engine_sim.py --goto 1.0 0.0 --speed 0.3 --duration 8 --interval 0.2
"""
import argparse
import json
import sys
import time

from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import paho.mqtt.client as mqtt
from security import sign_command

TOPIC = "dt/webots/control"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--broker", default="127.0.0.1")
    ap.add_argument("--speed", type=float, default=0.3)
    ap.add_argument("--goto", nargs=2, type=float, metavar=("X", "Z"))
    ap.add_argument("--duration", type=float, default=8.0)
    ap.add_argument("--interval", type=float, default=0.2)
    a = ap.parse_args()

    c = mqtt.Client()
    c.connect(a.broker, 1883)
    c.loop_start()
    time.sleep(0.3)

    sent = 0
    t_end = time.time() + a.duration
    while time.time() < t_end:
        cmd = {"command_id": f"cmd-sim-{int(time.time() * 1000)}",
               "timestamp": time.time(), "issued_by": "cli:bruce",
               "type": "goto", "priority": "normal",
               "target": {"x": a.goto[0], "z": a.goto[1]},
               "max_speed": a.speed}
        signed = sign_command(cmd, "cli:bruce")
        c.publish(TOPIC, json.dumps(signed), qos=1)
        sent += 1
        time.sleep(a.interval)

    c.loop_stop()
    print(f"sent {sent} gotos in {a.duration}s (interval {a.interval}s)")


if __name__ == "__main__":
    main()
