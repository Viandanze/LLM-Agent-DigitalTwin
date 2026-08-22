#!/usr/bin/env python3
"""cli_goal.py -- signed command injector for the local Webots runtime.

Identity 'cli:bruce' is whitelisted in security.py IDENTITY_WHITELIST.
Signs via the SAME security.py as the engine/receiver, publishes to
dt/webots/control with QoS 1.

Usage:
  python cli_goal.py --goto 3.0 0.0 [--speed 0.5]
  python cli_goal.py --estop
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
    ap.add_argument("--speed", type=float, default=0.5)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--goto", nargs=2, type=float, metavar=("X", "Z"))
    g.add_argument("--estop", action="store_true")
    a = ap.parse_args()

    cmd = {"command_id": f"cmd-cli-{int(time.time() * 1000)}",
           "timestamp": time.time(), "issued_by": "cli:bruce"}
    if a.estop:
        cmd.update({"type": "estop", "priority": "emergency"})
    else:
        cmd.update({"type": "goto", "priority": "normal",
                    "target": {"x": a.goto[0], "z": a.goto[1]},
                    "max_speed": a.speed})
    signed = sign_command(cmd, "cli:bruce")

    c = mqtt.Client()
    c.connect(a.broker, 1883)
    c.loop_start()
    c.publish(TOPIC, json.dumps(signed), qos=1)
    time.sleep(0.6)
    print(f"sent {cmd['type']} {cmd['command_id']}")


if __name__ == "__main__":
    main()
