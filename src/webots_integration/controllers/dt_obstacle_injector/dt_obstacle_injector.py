#!/usr/bin/env python3
"""
webots_obstacle_injector.py — Physical -> virtual obstacle injection
(Week24 Day5).

DEPLOY COPY for the local single-machine runtime (webots_runtime/):
only difference vs src/webots_integration is the broker host, which
here defaults to 127.0.0.1 (override with DT_BROKER_HOST env).

A Webots Supervisor controller. It subscribes to dt/fusion/world and
moves a physics box inside the arena to the position derived from the
real HC-SR04 reading — a hand in front of the sensor becomes an
obstacle the virtual LiDAR must see, and the Day4 decision engine
reacts to it exactly like any other obstacle.

Design notes
------------
* The box is created on demand (DEF FUSION_OBSTACLE) if the scene does
  not have one yet — zero scene-file edits required.
* Hidden obstacle (out of range / Arduino offline) PARKS the box far
  outside the arena instead of deleting it: re-importing a node every
  frame would thrash the physics engine.
* Motion is lerped (~0.15 per 32 ms step): a teleporting box would be a
  LiDAR glitch, not an obstacle. At 10 Hz LiDAR sampling a 0.15 lerp
  still moves ~0.3 m between samples — fast enough to trip the Day4 L1
  jump detector when you wave your hand quickly, and slow enough to
  look like a physical object.
* The box is STATIC (no Physics node). Lesson from the live Webots
  run: a dynamic body whose position a Supervisor pins every step
  still accumulates velocity — the ODE solver diverges and the whole
  physics world explodes (the robot was flung against the wall and
  Webots crashed, reproducibly). A static solid is still visible to
  the LiDAR (ray casting uses the boundingObject), never diverges,
  and reads as an immovable obstacle — exactly the semantics we want.
"""

import json
import os

from controller import Supervisor
import paho.mqtt.client as mqtt

BROKER_HOST = os.environ.get("DT_BROKER_HOST", "127.0.0.1")
TOPIC_WORLD = "dt/fusion/world"

PARK = (50.0, 0.15, 50.0)        # far outside the arena, y=box half-height
LERP = 0.15                      # per 32 ms step

BOX_VRML = (
    "DEF FUSION_OBSTACLE Solid { "
    "translation 50 0.15 50 "
    "children [ Shape { appearance PBRAppearance { baseColor 1 0.2 0.1 } "
    "geometry Box { size 0.3 0.3 0.3 } } ] "
    "boundingObject Box { size 0.3 0.3 0.3 } }"
)


class ObstacleInjector(Supervisor):

    def __init__(self):
        super().__init__()
        self.timestep = int(self.getBasicTimeStep())

        node = self.getFromDef("FUSION_OBSTACLE")
        if node is None:
            root = self.getRoot()
            children = root.getField("children")
            children.importMFNodeFromString(-1, BOX_VRML)
            node = self.getFromDef("FUSION_OBSTACLE")
        self.box = node
        self.t_field = self.box.getField("translation")
        self.target = list(PARK)

        self.mqtt = mqtt.Client()
        self.mqtt.on_message = self._on_message
        self.mqtt.connect(BROKER_HOST, 1883)
        self.mqtt.subscribe(TOPIC_WORLD)
        self.mqtt.loop_start()

    def _on_message(self, client, userdata, msg):
        """MQTT network thread: only update the target, never touch
        Webots API from here (same threading rule as Day3)."""
        try:
            world = json.loads(msg.payload)
        except (ValueError, TypeError):
            return
        obstacle = world.get("obstacle") if isinstance(world, dict) else None
        if obstacle is None:
            self.target = list(PARK)
        else:
            try:
                self.target = [float(obstacle["x"]), 0.15,
                               float(obstacle["z"])]
            except (KeyError, TypeError, ValueError):
                self.target = list(PARK)

    def run(self):
        while self.step(self.timestep) != -1:
            cur = self.t_field.getSFVec3f()
            nxt = [cur[i] + (self.target[i] - cur[i]) * LERP
                   for i in range(3)]
            self.t_field.setSFVec3f(nxt)


if __name__ == "__main__":
    ObstacleInjector().run()
