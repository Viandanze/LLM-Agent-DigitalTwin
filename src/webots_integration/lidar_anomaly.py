"""
lidar_anomaly.py — Two-stage LiDAR anomaly detection (Week24 Day4).

Stage L1 (instant, <5ms per frame)
    Rule-based jump / minimum-distance detection on the streaming
    minimum-range value. Fires immediately: "brake first, argue later".
    Uses an EWMA baseline so slow drift (robot approaching a wall at
    normal cruise speed) does NOT trigger, while sudden occlusions
    (someone steps in front of the robot) do.

Stage L2 (confirmation, ~window of N frames)
    Sequence autoencoder reconstruction error. If the L2 model confirms
    the anomaly, the E-STOP is kept and escalated. If L2 vetoes it
    (reconstruction error normal), the engine treats the L1 trigger as
    a false positive and may issue a recovery command.

    Two interchangeable backends, same interface:
      * TorchLSTMAutoencoder  — real LSTM autoencoder (PyTorch), optional
        pretrained weights, lazy warm-start on the first healthy window.
      * StatisticalAutoencoder — pure-numpy fallback (EWMA one-step
        prediction error + robust z-score). Zero dependency, always
        available. Used automatically when torch is missing.

The two-stage "instant trigger + slower confirmation" pattern mirrors
industrial fast/slow dual-channel protection: the fast channel favours
safety (false positives are cheap, collisions are not), the slow channel
removes false positives after the fact.
"""

import math
from collections import deque

# ---------------------------------------------------------------------------
# Stage L1: instant rule-based detector
# ---------------------------------------------------------------------------

class LidarInstantDetector:
    """Level-1 detector on the streaming minimum LiDAR distance.

    Fires when EITHER:
      * hard minimum breach:  d < hard_min           (e.g. 0.30 m)
      * jump detection:       |d - ewma| > jump_sigma * ewma_std
    EWMA baseline distinguishes "approaching normally" (baseline tracks
    down smoothly) from "obstacle appeared" (measurement collapses far
    below baseline).
    """

    def __init__(self, hard_min=0.30, jump_sigma=4.0,
                 alpha=0.15, warmup=12):
        self.hard_min = hard_min
        self.jump_sigma = jump_sigma
        self.alpha = alpha
        self.warmup = warmup
        self._ewma = None
        self._var = 0.0
        self._n = 0

    def update(self, min_dist: float) -> dict:
        """Feed one frame, return detection result.

        Returns {"trigger": bool, "reason": str, "stats": {...}}.
        Designed to stay well under 1 ms per call (pure float math).

        IMPORTANT: the jump test uses the baseline statistics as they
        were BEFORE this frame — otherwise the anomalous frame itself
        drags the EWMA/std towards the anomaly and masks its own
        detection (classic bug in streaming detectors).
        """
        d = float(min_dist)
        if not math.isfinite(d) or d <= 0:
            d = 99.0  # sensor glitch (no return) -> treat as clear

        # ---- judge against the PREVIOUS baseline ----
        if self._ewma is None:
            trigger, reason = False, ""
            baseline, std, frames = d, 0.0, 0
        else:
            baseline = self._ewma
            std = math.sqrt(max(self._var, 1e-6))
            frames = self._n
            if d < self.hard_min:
                trigger, reason = True, (
                    f"HARD_MIN d={d:.2f}<{self.hard_min}")
            elif (self._n >= self.warmup
                  and (self._ewma - d) > self.jump_sigma * std):
                # only react to NEGATIVE jumps (obstacle appearing),
                # positive jumps = obstacle leaving, harmless
                trigger, reason = True, (
                    f"JUMP d={d:.2f} vs baseline={self._ewma:.2f} "
                    f"(>{self.jump_sigma}sigma={self.jump_sigma * std:.2f})")
            else:
                trigger, reason = False, ""

        # ---- update the baseline AFTER judging ----
        if self._ewma is None:
            self._ewma = d
            self._var = 0.01
            self._n = 1
        else:
            diff = d - self._ewma
            self._ewma += self.alpha * diff
            self._var = (1 - self.alpha) * (self._var
                                            + self.alpha * diff * diff)
            self._n += 1

        return {
            "trigger": trigger,
            "reason": reason,
            "stats": {"d": round(d, 3), "baseline": round(baseline, 3),
                      "std": round(std, 4), "frames": frames},
        }


# ---------------------------------------------------------------------------
# Stage L2: sequence autoencoder (two backends, one interface)
# ---------------------------------------------------------------------------

class StatisticalAutoencoder:
    """Pure-numpy sequence 'autoencoder': EWMA one-step-ahead predictor.

    Reconstruction error := normalized deviation of the actual sequence
    from its own EWMA forecast. Threshold is learned online from the
    first `fit_frames` healthy frames (mean + k*std of the error).
    No dependencies, deterministic, fast.
    """

    def __init__(self, window=16, alpha=0.3, threshold_k=4.0, fit_frames=64):
        self.window = window
        self.alpha = alpha
        self.threshold_k = threshold_k
        self.fit_frames = fit_frames
        self._buf = deque(maxlen=window)
        self._err_hist = []
        self._thr = None

    # -- interface ---------------------------------------------------------

    def observe(self, value: float) -> float:
        """Feed one sample. Returns current reconstruction error
        (0.0 until the window is full)."""
        v = float(value)
        if not math.isfinite(v) or v <= 0:
            v = 99.0
        self._buf.append(v)
        if len(self._buf) < self.window:
            return 0.0
        seq = list(self._buf)
        # one-step-ahead EWMA forecast over the window
        err = self._forecast_error(seq)
        if self._thr is None:
            self._err_hist.append(err)
            if len(self._err_hist) >= self.fit_frames:
                self._fit_threshold()
        return err

    def is_anomalous(self, err: float) -> bool:
        """Confirm anomaly given a reconstruction error."""
        if self._thr is None:
            return False  # not calibrated yet -> never confirm
        return err > self._thr

    @property
    def calibrated(self) -> bool:
        return self._thr is not None

    @property
    def threshold(self):
        return self._thr

    # -- internals ----------------------------------------------------------

    def _forecast_error(self, seq):
        pred = seq[0]
        err_acc = 0.0
        for actual in seq[1:]:
            err_acc += abs(actual - pred) / max(pred, 0.05)
            pred += self.alpha * (actual - pred)
        return err_acc / (len(seq) - 1)

    def _fit_threshold(self):
        errs = self._err_hist
        m = sum(errs) / len(errs)
        var = sum((e - m) ** 2 for e in errs) / len(errs)
        std = math.sqrt(var)
        self._thr = m + self.threshold_k * max(std, 1e-3)


class TorchLSTMAutoencoder:
    """LSTM autoencoder backend (used when PyTorch is available).

    Encoder: LSTM(window,1) -> latent
    Decoder: repeats latent -> LSTM -> reconstructed window
    Trained lazily on the first healthy windows (self-supervised on
    normal data only — that is the whole point of anomaly detection:
    you only ever have 'normal' data).
    """

    BACKEND = "torch"

    def __init__(self, window=16, latent=4, lr=1e-3, epochs=40,
                 threshold_k=4.0, fit_windows=48, weights_path=None):
        import torch
        import torch.nn as nn
        self.torch = torch
        self.window = window
        self.latent = latent
        self.threshold_k = threshold_k
        self.fit_windows = fit_windows
        self.weights_path = weights_path
        self._buf = deque(maxlen=window)
        self._train_buf = []
        self._thr = None
        self._model = None

        class _LSTMAE(nn.Module):
            def __init__(self, w, latent):
                super().__init__()
                self.enc = nn.LSTM(1, latent, batch_first=True)
                self.dec = nn.LSTM(latent, 1, batch_first=True)
                self.register_buffer("dummy", torch.zeros(1))

            def forward(self, x):            # x: (B, W, 1)
                _, (h, _) = self.enc(x)
                z = h[-1].unsqueeze(1).repeat(1, x.size(1), 1)  # (B, W, L)
                out, _ = self.dec(z)
                return out

        self._cls = _LSTMAE

    # -- interface (same as StatisticalAutoencoder) --------------------------

    def observe(self, value: float) -> float:
        v = float(value)
        if not math.isfinite(v) or v <= 0:
            v = 99.0
        self._buf.append(v)
        if len(self._buf) < self.window:
            return 0.0
        seq = list(self._buf)
        if self._model is None:
            self._train_buf.append(seq)
            if len(self._train_buf) >= self.fit_windows:
                self._fit()
            return 0.0
        return self._reconstruction_error(seq)

    def is_anomalous(self, err: float) -> bool:
        return self._thr is not None and err > self._thr

    @property
    def calibrated(self) -> bool:
        return self._thr is not None

    @property
    def threshold(self):
        return self._thr

    # -- internals ----------------------------------------------------------

    def _fit(self):
        t = self.torch
        data = t.tensor(self._train_buf, dtype=t.float32).unsqueeze(-1)
        mu, sd = float(data.mean()), float(data.std()) + 1e-6
        self._norm = (mu, sd)
        data = (data - mu) / sd
        model = self._cls(self.window, self.latent)
        opt = t.optim.Adam(model.parameters(), lr=1e-3)
        lossf = t.nn.MSELoss()
        for _ in range(40):
            opt.zero_grad()
            loss = lossf(model(data), data)
            loss.backward()
            opt.step()
        self._model = model.eval()
        with t.no_grad():
            errs = [float((model(d.unsqueeze(0)) - d.unsqueeze(0))
                           .pow(2).mean())
                    for d in data]
        m = sum(errs) / len(errs)
        var = sum((e - m) ** 2 for e in errs) / len(errs)
        std = math.sqrt(var)
        self._thr = m + self.threshold_k * max(std, 1e-4)

    def _reconstruction_error(self, seq):
        t = self.torch
        with t.no_grad():
            x = t.tensor([seq], dtype=t.float32).unsqueeze(-1)
            mu, sd = self._norm
            x = (x - mu) / sd
            rec = self._model(x)
            return float((rec - x).pow(2).mean().item())


def make_autoencoder(prefer_torch=True, **kwargs):
    """Factory: prefer the LSTM backend, fall back to the numpy one."""
    if prefer_torch:
        try:
            ae = TorchLSTMAutoencoder(**kwargs)
            return ae
        except ImportError:
            pass
    kw = {k: v for k, v in kwargs.items()
          if k in ("window", "threshold_k")}
    return StatisticalAutoencoder(**kw)


# ---------------------------------------------------------------------------
# Convenience: the two-stage detector used by the engine
# ---------------------------------------------------------------------------

class TwoStageLidarGuard:
    """L1 instant trigger + L2 confirmation, wired together.

    Engine loop calls `feed(min_dist)` each state frame:
      * returns ("TRIGGER", detail)  when L1 fires (act NOW: e-stop)
      * returns ("CONFIRM", detail)  when L2 confirms the ongoing event
      * returns ("VETO", detail)     when L2 declares false positive
      * returns (None, detail)       otherwise

    L2 verdict semantics (after the autoencoder window has rolled over
    with post-event data):
      CONFIRM if the clearance is STILL objectively dangerous
              (min_dist < CONFIRM_DIST) OR the sequence shape is still
              anomalous (reconstruction error above threshold);
      VETO    if the clearance is objectively safe (min_dist >
              VETO_DIST) AND the shape is back to normal.

    The absolute-level criterion matters because a purely shape-based
    autoencoder cannot see a LEVEL SHIFT: a steady 0.3 m wall is a
    perfectly 'predictable' sequence (zero forecast error) yet utterly
    dangerous. Shape + level, two channels, industrial redundancy.
    """

    CONFIRM_DIST = 0.8    # closer than this at verdict time = confirmed
    VETO_DIST = 1.2       # farther than this + normal shape = false positive

    def __init__(self, autoencoder=None):
        self.l1 = LidarInstantDetector()
        self.l2 = autoencoder or make_autoencoder()
        self._armed = False       # between L1 trigger and L2 verdict
        self._armed_frames = 0

    def feed(self, min_dist: float):
        r = self.l1.update(min_dist)
        err = self.l2.observe(min_dist)
        detail = {"l1": r, "l2_err": round(err, 5),
                  "l2_threshold": (round(self.l2.threshold, 5)
                                   if self.l2.threshold is not None else None),
                  "armed_frames": self._armed_frames}

        if not self._armed:
            if r["trigger"]:
                self._armed = True
                self._armed_frames = 0
                return "TRIGGER", detail
            return None, detail

        # armed: wait until the L2 window contains ONLY post-event data,
        # otherwise the pre-event frames mask the verdict
        self._armed_frames += 1
        window = getattr(self.l2, "window", 16)
        if self._armed_frames <= window:
            return None, detail

        d = r["stats"]["d"]
        shape_anomalous = self.l2.calibrated and self.l2.is_anomalous(err)

        if d < self.CONFIRM_DIST or shape_anomalous:
            self._armed = False
            return "CONFIRM", detail
        if d > self.VETO_DIST:
            self._armed = False
            return "VETO", detail
        # gray zone (CONFIRM_DIST..VETO_DIST, shape normal): keep waiting
        return None, detail

