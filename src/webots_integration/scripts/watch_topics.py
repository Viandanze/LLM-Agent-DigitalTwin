#!/usr/bin/env python3
"""watch_topics.py -- MQTT topic observer for the local runtime.

Subscribes to the given topics, prints every message with a timestamp
and optionally saves the capture to a file. Uses the same global
paho-mqtt install as the engine / cli tools.
"""
import argparse
import time

import paho.mqtt.client as mqtt


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--topics", nargs="+", default=["dt/webots/state"])
    ap.add_argument("--seconds", type=float, default=10.0)
    ap.add_argument("--out", default=None)
    a = ap.parse_args()

    buf = []

    def on_msg(client, userdata, msg):
        line = (f"{time.strftime('%H:%M:%S')} {msg.topic} "
                f"{msg.payload.decode('utf-8', 'replace')}")
        print(line)
        buf.append(line)

    c = mqtt.Client()
    c.on_message = on_msg
    c.connect("127.0.0.1", 1883)
    for t in a.topics:
        c.subscribe(t)
    c.loop_start()
    time.sleep(a.seconds)
    c.loop_stop()

    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write("\n".join(buf))
    print(f"--- captured {len(buf)} messages ---")


if __name__ == "__main__":
    main()
