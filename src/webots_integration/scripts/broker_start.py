# -*- coding: utf-8 -*-
"""Minimal amqtt broker for the LLM-Agent-DigitalTwin runtime.

Binds 127.0.0.1:1883, anonymous auth, MQTT 3.1.1.
Logs to stdout/stderr (redirected to logs/broker.*.log by Start-Process).
"""
import asyncio
import signal
import sys

from amqtt.broker import Broker

CONFIG = {
    "listeners": {
        "default": {
            "type": "tcp",
            "bind": "127.0.0.1:1883",
            "max_connections": 1000,
        },
    },
    "sys_interval": 10,
    "auth": {
        "allow-anonymous": True,
        "plugins": {"auth_anonymous": {}},
    },
    "topic-check": {
        "enabled": False,
    },
}


async def main() -> int:
    stop = asyncio.Event()

    def _sig(*_):
        stop.set()

    loop = asyncio.get_running_loop()
    for s in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(s, _sig)
        except NotImplementedError:
            # Windows ProactorEventLoop: signal handlers unavailable, Ctrl+C via KeyboardInterrupt
            pass

    broker = Broker(CONFIG)
    await broker.start()
    print("[broker] amqtt up on 127.0.0.1:1883", flush=True)
    try:
        await stop.wait()
    except KeyboardInterrupt:
        pass
    finally:
        await broker.shutdown()
        print("[broker] shutdown clean", flush=True)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(asyncio.run(main()))
    except KeyboardInterrupt:
        sys.exit(0)
