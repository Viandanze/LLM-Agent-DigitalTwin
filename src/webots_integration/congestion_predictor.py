"""
congestion_predictor.py — ARIMA-based congestion prediction and
reroute decision (Week24 Day4, scenario 2).

Pipeline
--------
1. The engine feeds per-frame minimum LiDAR distance + robot speed.
2. A forecast model predicts the distance trajectory for the next
   `horizon` frames:
     * ARIMAForecast  — statsmodels ARIMA(1,1,1) refit on a sliding
       window (the "textbook" answer; heavier).
     * LinearForecast — pure-numpy linear extrapolation of the recent
       trend (the pragmatic answer; always available).
   Same interface, auto-selected by availability.
3. Congestion = forecast says the frontal clearance will drop below
   `congest_dist` within the horizon while the robot still has speed.
4. Reroute: pick an alternative waypoint from the candidate set that
   is outside the congested heading sector, biased towards the
   original goal (smallest detour first).

Design decisions worth defending in an interview
------------------------------------------------
* Why predict instead of react? The LiDAR guard (L1/L2) is reactive
  — it fires when the obstacle is ALREADY close. Congestion
  prediction looks ahead so the robot can slow down / change course
  BEFORE entering the blocked sector. Reactive safety + predictive
  efficiency is the classic two-layer control stack.
* Why a candidate-waypoint table instead of full path planning?
  Same argument as Day3's go-to-goal: single robot, open arena,
  a handful of pre-authored waypoints beats a full A* implementation
  for clarity. The interface (`plan(...) -> goto target`) is the
  seam where a real planner slots in later.
"""

import math
from collections import deque


# ---------------------------------------------------------------------------
# Forecast backends (same interface)
# ---------------------------------------------------------------------------

class LinearForecast:
    """Least-squares linear extrapolation of the recent trend.

    Robust, dependency-free, and honest about what it is: a trend
    detector, not a statistical model. Good enough for 'distance is
    collapsing at k m/s, will hit threshold in T seconds'.
    """

    BACKEND = "linear"

    def __init__(self, window=40):
        self.window = window
        self._buf = deque(maxlen=window)

    def feed(self, value: float):
        self._buf.append(float(value))
        return self

    def forecast(self, horizon: int):
        """Return list of `horizon` predicted values (may be empty)."""
        n = len(self._buf)
        if n < 8:
            return []
        xs = list(range(n))
        ys = list(self._buf)
        mx = sum(xs) / n
        my = sum(ys) / n
        sxx = sum((x - mx) ** 2 for x in xs) or 1e-9
        sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
        slope = sxy / sxx
        return [ys[-1] + slope * (i + 1) for i in range(horizon)]


class ARIMAForecast:
    """statsmodels ARIMA(1,1,1) on a sliding window.

    Refits every call (window is small, ~40 points, fits in ms).
    Falls back internally to LinearForecast if statsmodels is missing
    or the fit fails (short/degenerate series).
    """

    BACKEND = "arima"

    def __init__(self, window=40):
        self.window = window
        self._buf = deque(maxlen=window)
        self._fallback = LinearForecast(window)

    def feed(self, value: float):
        self._buf.append(float(value))
        self._fallback.feed(value)
        return self

    def forecast(self, horizon: int):
        data = list(self._buf)
        if len(data) < 12:
            return self._fallback.forecast(horizon)
        try:
            from statsmodels.tsa.arima.model import ARIMA
            model = ARIMA(data, order=(1, 1, 1)).fit()
            return list(model.forecast(steps=horizon))
        except Exception:
            return self._fallback.forecast(horizon)


def make_forecaster(prefer_arima=True, **kwargs):
    if prefer_arima:
        try:
            from statsmodels.tsa.arima.model import ARIMA  # noqa: F401
            return ARIMAForecast(**kwargs)
        except ImportError:
            pass
    kw = {k: v for k, v in kwargs.items() if k in ("window",)}
    return LinearForecast(**kw)


# ---------------------------------------------------------------------------
# Congestion decision + reroute planner
# ---------------------------------------------------------------------------

class CongestionPredictor:
    """Turns a distance/speed stream into reroute decisions."""

    def __init__(self, horizon=24, congest_dist=0.9, min_speed=0.15,
                 forecast=None, cool_down=5.0, clock=None):
        self.horizon = horizon
        self.congest_dist = congest_dist
        self.min_speed = min_speed
        self.forecast = forecast or make_forecaster()
        self.cool_down = cool_down
        self._clock = clock or (lambda: 0.0)
        self._speed = 0.0
        self._last_reroute_t = -math.inf
        self._last_min_d = math.inf

    def feed(self, min_dist: float, speed: float):
        self._speed = float(speed)
        self._last_min_d = float(min_dist)
        self.forecast.feed(min_dist)

    def check(self) -> dict:
        """Evaluate congestion NOW.

        Returns {"congested": bool, "reason": str, "forecast_min": float}
        Congested = current frontal clearance predicted to violate the
        threshold within the horizon, while the robot is still closing
        in (speed above floor).
        """
        preds = self.forecast.forecast(self.horizon)
        if not preds:
            return {"congested": False, "reason": "NO_DATA",
                    "forecast_min": None}
        fmin = min(min(preds), self._last_min_d)
        congested = (fmin < self.congest_dist
                     and self._speed > self.min_speed)
        reason = (f"forecast_min={fmin:.2f}m < {self.congest_dist}m "
                  f"within {self.horizon} frames, speed={self._speed:.2f}"
                  if congested else "CLEAR")
        return {"congested": congested, "reason": reason,
                "forecast_min": round(fmin, 3)}


class ReroutePlanner:
    """Waypoint-based reroute around a congested heading sector.

    Candidates are authored relative to the arena (matches Day3's
    ARENA bounds). The planner scores each candidate by:
      detour cost (distance from robot + distance to original goal)
      + penalty if the candidate sits inside the blocked sector.
    Lowest score wins.
    """

    def __init__(self, candidates, sector_half_angle=math.radians(60)):
        self.candidates = list(candidates)
        self.sector_half_angle = sector_half_angle

    @staticmethod
    def _angle_between(a, b):
        """Smallest absolute angle between two bearings (radians)."""
        d = (a - b + math.pi) % (2 * math.pi) - math.pi
        return abs(d)

    def plan(self, robot_pose, goal, blocked_heading: float) -> dict:
        """Pick the best intermediate waypoint outside the blocked sector.

        robot_pose: {"x","z","yaw"} ; goal: {"x","z"}
        Returns {"reroute": bool, "waypoint": {"x","z"}|None, "reason": str}
        """
        rx, rz, ryaw = robot_pose["x"], robot_pose["z"], robot_pose["yaw"]
        goal_heading = math.atan2(-(goal["z"] - rz), goal["x"] - rx)
        best, best_score = None, math.inf
        for wp in self.candidates:
            wp_heading = math.atan2(-(wp["z"] - rz), wp["x"] - rx)
            in_blocked = (self._angle_between(wp_heading, blocked_heading)
                          < self.sector_half_angle)
            detour = (math.hypot(wp["x"] - rx, wp["z"] - rz)
                      + math.hypot(goal["x"] - wp["x"], goal["z"] - wp["z"]))
            score = detour + (1e6 if in_blocked else 0.0)
            if score < best_score:
                best, best_score = wp, score
        if best is None:
            return {"reroute": False, "waypoint": None, "reason": "NO_CANDIDATE"}
        # if the direct route is already outside the blocked sector, no reroute
        direct_in = (self._angle_between(goal_heading, blocked_heading)
                     < self.sector_half_angle)
        if not direct_in:
            return {"reroute": False, "waypoint": None,
                    "reason": "GOAL_OUTSIDE_BLOCKED_SECTOR"}
        return {"reroute": True, "waypoint": {"x": best["x"], "z": best["z"]},
                "reason": f"detour via ({best['x']},{best['z']}) "
                          f"cost={best_score:.2f}"}

