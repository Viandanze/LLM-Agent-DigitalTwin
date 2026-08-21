"""MQTT告警发布器"""
import json
import logging
from src.models.alert import Alert

logger = logging.getLogger(__name__)


class MQTTAlertPublisher:
    """MQTT告警发布器"""

    def __init__(self, mqtt_client):
        self.client = mqtt_client

    def publish(self, alert: Alert):
        """发布单个告警到MQTT"""
        topic = f"factory/alert/{alert.severity.value}/{alert.device_type}/{alert.device_id}"
        payload = json.dumps(alert.to_mqtt_payload())

        try:
            result = self.client.publish(topic, payload, qos=1)
            if result.rc == 0:
                logger.info(f"[ALERT] Published: {alert.severity.value.upper()}: {alert.message}")
            else:
                logger.error(f"[ALERT] Failed to publish: {result.rc}")
        except Exception as e:
            logger.error(f"[ALERT] Publish error: {e}")

    def publish_batch(self, alerts: list[Alert]):
        """批量发布告警"""
        for alert in alerts:
            self.publish(alert)

    def publish_critical(self, device_id: str, device_type: str, message: str, details: dict = None):
        """快捷发布严重告警"""
        from src.models.alert import AlertSeverity, AlertType
        alert = Alert(
            severity=AlertSeverity.CRITICAL,
            type=AlertType.SAFETY_VIOLATION,
            device_id=device_id,
            device_type=device_type,
            message=message
        )
        if details:
            alert.value = details.get("value")
            alert.threshold = details.get("threshold")
        self.publish(alert)
