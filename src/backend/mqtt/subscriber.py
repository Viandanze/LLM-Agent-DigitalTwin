"""
MQTT订阅器 - 桥接MQTT消息到WebSocket
增强版：自动重连、连接状态管理、消息缓存
"""
import asyncio
import json
from typing import Callable, Optional, Dict, Any
from collections import defaultdict
import threading
import logging

logger = logging.getLogger(__name__)


class MqttBridge:
    """MQTT与WebSocket之间的消息桥接 - 增强版"""
    
    def __init__(self):
        self._subscribers: Dict[str, list[Callable]] = defaultdict(list)
        self._mqtt_client = None
        self._mqtt_thread = None
        self._connected = False
        # 设备状态缓存
        self._device_status: Dict[str, Dict[str, Any]] = {}
        # MQTT配置
        self._broker_host = "localhost"
        self._broker_port = 1883
        # 自动重连配置
        self._reconnect_delay = 5  # 初始重连延迟(秒)
        self._max_reconnect_delay = 60  # 最大重连延迟
        self._should_reconnect = True
        self._reconnect_task: Optional[asyncio.Task] = None
        # Mock模式
        self._mock_mode = False
    
    def connect(self):
        """连接MQTT Broker"""
        if self._mqtt_client is None:
            try:
                import paho.mqtt.client as mqtt
                
                def on_connect(client, userdata, flags, rc):
                    if rc == 0:
                        print(f"[MQTT] Connected to broker at {self._broker_host}:{self._broker_port}")
                        self._connected = True
                        self._mock_mode = False
                        # 重置重连延迟
                        self._reconnect_delay = 5
                        # 订阅全局设备状态主题
                        client.subscribe("factory/+/device/+/state")
                    else:
                        print(f"[MQTT] Connection failed with code {rc}")
                
                def on_disconnect(client, userdata, rc):
                    print(f"[MQTT] Disconnected with code {rc}")
                    self._connected = False
                    # 如果是非主动断开，尝试重连
                    if rc != 0 and self._should_reconnect:
                        print(f"[MQTT] Unexpected disconnect, scheduling reconnect...")
                        self._schedule_reconnect()
                
                def on_message(client, userdata, msg):
                    try:
                        payload = json.loads(msg.payload.decode())
                        
                        # 提取房间和设备ID
                        topic_parts = msg.topic.split('/')
                        if len(topic_parts) >= 4:
                            room = topic_parts[1]
                            device_id = topic_parts[3]
                            
                            # 缓存设备状态
                            self._device_status[device_id] = payload
                            
                            # 转发给订阅者
                            for callback in self._subscribers.get(room, []):
                                if asyncio.iscoroutinefunction(callback):
                                    asyncio.create_task(self._safe_callback(callback, payload))
                                else:
                                    self._safe_callback(callback, payload)
                    except Exception as e:
                        print(f"[MQTT] Parse error: {e}")
                
                self._mqtt_client = mqtt.Client()
                self._mqtt_client.on_connect = on_connect
                self._mqtt_client.on_disconnect = on_disconnect
                self._mqtt_client.on_message = on_message
                
                # 尝试连接
                try:
                    self._mqtt_client.connect(self._broker_host, self._broker_port, 60)
                    self._mqtt_client.loop_start()
                except Exception as e:
                    print(f"[MQTT] Connection error: {e}")
                    # MQTT不可用时使用模拟模式
                    self._start_mock_mode()
                    
            except ImportError:
                print("[MQTT] paho-mqtt not installed, using mock mode")
                self._start_mock_mode()
    
    def _schedule_reconnect(self):
        """调度重连任务"""
        # 取消之前的重连任务
        if self._reconnect_task and not self._reconnect_task.done():
            self._reconnect_task.cancel()
            try:
                # 等待任务取消
                asyncio.get_event_loop().run_until_complete(self._reconnect_task)
            except Exception:
                pass
        
        # 创建新的重连任务
        self._reconnect_task = asyncio.create_task(self._reconnect_with_backoff())
    
    async def _reconnect_with_backoff(self):
        """指数退避重连"""
        delay = self._reconnect_delay
        
        while self._should_reconnect:
            try:
                print(f"[MQTT] Attempting to reconnect in {delay} seconds...")
                await asyncio.sleep(delay)
                
                if not self._should_reconnect:
                    break
                
                # 尝试连接
                if self._mqtt_client:
                    self._mqtt_client.reconnect()
                    # 重连成功
                    self._reconnect_delay = 5  # 重置延迟
                    return
                    
            except Exception as e:
                print(f"[MQTT] Reconnection failed: {e}")
                # 指数退避
                delay = min(delay * 2, self._max_reconnect_delay)
        
        print("[MQTT] Stopped reconnection attempts")
    
    def _start_mock_mode(self):
        """启动模拟模式（MQTT不可用时）"""
        print("[MQTT] Starting mock mode - simulating device updates")
        self._connected = True
        self._mock_mode = True
        
        # 定期发送模拟设备状态
        async def mock_update():
            rooms = ["1", "2", "3"]
            device_types = ["air_conditioner", "light", "temperature_sensor"]
            counter = 0
            
            while self._connected and self._mock_mode:
                import random
                
                for room in rooms:
                    for i, dev_type in enumerate(device_types):
                        device_id = f"{dev_type.split('_')[0]}_{room}_{i+1}"
                        
                        mock_data = {
                            "deviceId": device_id,
                            "room": room,
                            "type": dev_type,
                            "timestamp": asyncio.get_event_loop().time()
                        }
                        
                        if "air_conditioner" in dev_type:
                            mock_data.update({
                                "power": random.choice([True, False]),
                                "target_temp": random.randint(22, 28),
                                "current_temp": random.uniform(20, 30)
                            })
                        elif "light" in dev_type:
                            mock_data.update({
                                "power": random.choice([True, False]),
                                "brightness": random.randint(0, 100)
                            })
                        elif "temperature" in dev_type:
                            mock_data.update({
                                "temperature": random.uniform(20, 30),
                                "humidity": random.uniform(40, 70)
                            })
                        
                        # 更新缓存
                        self._device_status[device_id] = mock_data
                        
                        # 转发给订阅者
                        for callback in self._subscribers.get(room, []):
                            if asyncio.iscoroutinefunction(callback):
                                asyncio.create_task(self._safe_callback(callback, mock_data))
                            else:
                                self._safe_callback(callback, mock_data)
                
                counter += 1
                await asyncio.sleep(5)  # 每5秒更新一次
        
        # 在后台任务中运行
        asyncio.create_task(mock_update())
    
    def subscribe_room(self, room: str, callback: Callable):
        """订阅房间的MQTT消息"""
        # 确保MQTT已连接
        if not self._connected:
            self.connect()
        
        self._subscribers[room].append(callback)
        print(f"[MQTT] Subscribed to room: {room}")
    
    async def _safe_callback(self, callback: Callable, payload: dict):
        """安全执行回调"""
        try:
            if asyncio.iscoroutinefunction(callback):
                await callback(payload)
            else:
                callback(payload)
        except Exception as e:
            print(f"[MQTT] Callback error: {e}")
    
    async def publish_control(self, device_id: str, command: str, params: dict):
        """发布控制命令到MQTT"""
        if self._mqtt_client and self._connected:
            topic = "factory/device/control"
            payload = json.dumps({
                "device_id": device_id,
                "command": command,
                "params": params,
                "timestamp": asyncio.get_event_loop().time()
            })
            self._mqtt_client.publish(topic, payload)
            print(f"[MQTT] Published control: {device_id} -> {command}")
        else:
            # 模拟模式：直接更新状态
            print(f"[MQTT Mock] Control: {device_id} -> {command} with {params}")
            # 更新缓存的设备状态
            if device_id in self._device_status:
                self._device_status[device_id].update(params)
    
    async def get_device_status(self, device_id: str) -> Optional[dict]:
        """获取设备状态"""
        return self._device_status.get(device_id)
    
    async def get_all_status(self) -> Dict[str, dict]:
        """获取所有设备状态"""
        return self._device_status.copy()
    
    def disconnect(self):
        """断开MQTT连接"""
        self._should_reconnect = False
        self._connected = False
        
        # 取消重连任务
        if self._reconnect_task and not self._reconnect_task.done():
            self._reconnect_task.cancel()
        
        if self._mqtt_client:
            self._mqtt_client.loop_stop()
            self._mqtt_client.disconnect()
            self._mqtt_client = None
    
    def is_connected(self) -> bool:
        """检查连接状态"""
        return self._connected


# 全局实例
mqtt_bridge = MqttBridge()
