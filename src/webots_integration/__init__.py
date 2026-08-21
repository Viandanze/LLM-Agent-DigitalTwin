"""
webots_integration — Week24: Webots x Digital-Twin cross-system integration.

Day4 (AI decision loop):
    security.py                     JWT(HS256) + HMAC-SHA256 command auth
    lidar_anomaly.py                L1 instant detector + L2 autoencoder
    congestion_predictor.py         ARIMA/linear forecast + reroute planner
    audit_service.py                hash-chained JSONL audit log
    ai_decision_engine.py           autonomous decision loop (main entry)
    webots_receiver_controller_v2.py  Day3 receiver + auth + goal echo
    test_day4_ai_closed_loop.py     full suite, runs without broker/Webots
"""

from security import sign_command, verify_command          # noqa: F401
from lidar_anomaly import TwoStageLidarGuard               # noqa: F401
from congestion_predictor import CongestionPredictor, ReroutePlanner  # noqa
from audit_service import AuditService                     # noqa: F401

