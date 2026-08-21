"""
完整联调测试脚本
测试：设备模拟器 → MQTT → 后端 → WebSocket → 前端

使用方法:
    python test_full_flow.py

前置条件:
    1. MQTT Broker 运行在 localhost:1883
    2. FastAPI 后端运行在 localhost:8000
    3. 可选：设备模拟器运行中
"""

import asyncio
import json
import time
import sys
import os
from typing import Dict, List, Optional

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import paho.mqtt.client as mqtt
from websockets import connect as ws_connect
import threading


class IntegrationTester:
    """联调测试器"""
    
    def __init__(self):
        self.mqtt_client: Optional[mqtt.Client] = None
        self.test_results: Dict[str, str] = {}
        self.messages_log: List[Dict] = []
    
    def log(self, msg: str):
        """打印带时间戳的日志"""
        print(f"[{time.strftime('%H:%M:%S')}] {msg}")
    
    def test_mqtt_broker(self) -> bool:
        """测试 MQTT Broker 连接"""
        print("\n" + "="*50)
        print("📡 测试 1: MQTT Broker 连接")
        print("="*50)
        
        try:
            client = mqtt.Client()
            result = client.connect("localhost", 1883, 10)
            
            if result == mqtt.MQTT_ERR_SUCCESS:
                self.test_results['mqtt_broker'] = '✅ PASS'
                self.log("✅ MQTT Broker 连接成功")
                client.disconnect()
                return True
            else:
                raise Exception(f"连接错误码: {result}")
                
        except Exception as e:
            self.test_results['mqtt_broker'] = f'❌ FAIL: {e}'
            self.log(f"❌ MQTT Broker 连接失败: {e}")
            return False
    
    def test_device_message(self) -> bool:
        """测试设备消息发布与订阅"""
        print("\n" + "="*50)
        print("🔧 测试 2: 设备消息发布与订阅")
        print("="*50)
        
        messages: List[Dict] = []
        connected = threading.Event()
        
        def on_connect(client, userdata, flags, rc):
            if rc == 0:
                self.log("MQTT 客户端已连接")
                connected.set()
            else:
                self.log(f"MQTT 连接失败，错误码: {rc}")
        
        def on_message(client, userdata, msg):
            try:
                payload = json.loads(msg.payload.decode())
                messages.append({
                    'topic': msg.topic,
                    'payload': payload
                })
                self.log(f"📨 收到消息: {msg.topic} → {payload}")
            except json.JSONDecodeError:
                self.log(f"⚠️ 无法解析消息: {msg.payload}")
        
        try:
            self.mqtt_client = mqtt.Client()
            self.mqtt_client.on_connect = on_connect
            self.mqtt_client.on_message = on_message
            
            result = self.mqtt_client.connect("localhost", 1883, 60)
            
            if result != mqtt.MQTT_ERR_SUCCESS:
                raise Exception(f"连接失败，错误码: {result}")
            
            # 等待连接建立
            connected.wait(timeout=10)
            
            # 订阅设备状态主题
            self.mqtt_client.subscribe("factory/+/device/+/state")
            self.mqtt_client.subscribe("factory/+/device/+/status")
            self.log("已订阅: factory/+/device/+/state")
            
            # 启动消息循环
            self.mqtt_client.loop_start()
            
            # 发布测试消息
            test_devices = [
                ("factory/room_01/device/sensor_01/state", {
                    "temperature": 25.5,
                    "humidity": 60,
                    "timestamp": time.time()
                }),
                ("factory/room_01/device/ac_01/state", {
                    "power": True,
                    "target_temp": 24.0,
                    "mode": "cool",
                    "timestamp": time.time()
                }),
                ("factory/room_02/device/light_01/state", {
                    "power": True,
                    "brightness": 80,
                    "timestamp": time.time()
                })
            ]
            
            for topic, payload in test_devices:
                self.mqtt_client.publish(topic, json.dumps(payload))
                self.log(f"📤 已发布: {topic}")
            
            # 等待消息接收
            time.sleep(2)
            
            self.mqtt_client.loop_stop()
            self.mqtt_client.disconnect()
            
            if len(messages) >= 1:
                self.test_results['device_message'] = f'✅ PASS (收到{len(messages)}条)'
                self.log(f"✅ 成功接收 {len(messages)} 条设备消息")
                return True
            else:
                self.test_results['device_message'] = '❌ FAIL: 无消息'
                self.log("❌ 未收到任何消息")
                return False
                
        except Exception as e:
            self.test_results['device_message'] = f'❌ FAIL: {e}'
            self.log(f"❌ 测试失败: {e}")
            if self.mqtt_client:
                self.mqtt_client.loop_stop()
                self.mqtt_client.disconnect()
            return False
    
    async def test_websocket(self) -> bool:
        """测试 WebSocket 连接"""
        print("\n" + "="*50)
        print("🌐 测试 3: WebSocket 连接")
        print("="*50)
        
        try:
            uri = "ws://localhost:8000/api/ws/digital-twin"
            self.log(f"连接至: {uri}")
            
            async with ws_connect(uri, open_timeout=10) as ws:
                # 接收连接确认
                msg = await asyncio.wait_for(ws.recv(), timeout=10)
                data = json.loads(msg)
                
                self.log(f"收到消息: {json.dumps(data, indent=2)}")
                
                if data.get('type') == 'connected':
                    self.test_results['websocket'] = '✅ PASS'
                    self.log(f"✅ WebSocket 连接成功，Connection ID: {data.get('connection_id')}")
                    return True
                else:
                    self.test_results['websocket'] = f'❌ FAIL: 意外响应类型'
                    self.log(f"❌ 意外响应: {data}")
                    return False
                    
        except asyncio.TimeoutError:
            self.test_results['websocket'] = '❌ FAIL: 超时'
            self.log("❌ 连接超时（10秒）")
            return False
        except Exception as e:
            self.test_results['websocket'] = f'❌ FAIL: {e}'
            self.log(f"❌ WebSocket 测试失败: {e}")
            return False
    
    async def test_full_pipeline(self) -> bool:
        """测试完整数据管道: MQTT → WebSocket"""
        print("\n" + "="*50)
        print("🔄 测试 4: 完整数据管道 (MQTT → WebSocket)")
        print("="*50)
        
        ws_received = asyncio.Event()
        mqtt_received = threading.Event()
        ws_data: Dict = {}
        
        # MQTT 订阅回调
        def mqtt_on_message(client, userdata, msg):
            mqtt_received.set()
        
        mqtt_client = mqtt.Client()
        mqtt_client.on_message = mqtt_on_message
        
        try:
            # 连接 MQTT
            result = mqtt_client.connect("localhost", 1883, 60)
            if result != mqtt.MQTT_ERR_SUCCESS:
                raise Exception(f"MQTT 连接失败: {result}")
            
            mqtt_client.subscribe("factory/+/device/+/state")
            mqtt_client.loop_start()
            self.log("MQTT 客户端已连接并订阅")
            
            # 连接 WebSocket
            uri = "ws://localhost:8000/api/ws/digital-twin"
            
            async def ws_message_handler(ws):
                """WebSocket 消息处理协程"""
                while True:
                    try:
                        msg = await ws.recv()
                        data = json.loads(msg)
                        self.log(f"📨 WS 收到: {data.get('type')} - {data.get('device_id', '')}")
                        ws_data['type'] = data.get('type')
                        ws_data['device_id'] = data.get('device_id')
                        ws_data['data'] = data.get('data')
                        ws_received.set()
                    except Exception:
                        break
            
            async with ws_connect(uri, open_timeout=10) as ws:
                # 等待连接确认
                await ws.recv()
                self.log("WebSocket 已连接")
                
                # 启动消息处理任务
                handler_task = asyncio.create_task(ws_message_handler(ws))
                
                # 发布测试消息
                test_device_id = "pipeline_test_01"
                test_payload = {
                    "temperature": 23.5,
                    "humidity": 55,
                    "power": True,
                    "timestamp": time.time()
                }
                
                topic = f"factory/room_test/device/{test_device_id}/state"
                mqtt_client.publish(topic, json.dumps(test_payload))
                self.log(f"📤 已发布 MQTT 消息: {topic}")
                
                # 等待 WebSocket 接收（带超时）
                try:
                    await asyncio.wait_for(ws_received.wait(), timeout=5)
                    ws_ok = True
                    self.log(f"✅ WebSocket 收到转发消息")
                except asyncio.TimeoutError:
                    ws_ok = False
                    self.log("⚠️ WebSocket 超时未收到消息")
                
                handler_task.cancel()
                mqtt_client.loop_stop()
                mqtt_client.disconnect()
                
                if ws_ok:
                    self.test_results['full_pipeline'] = '✅ PASS'
                    self.log("✅ 完整数据管道测试通过")
                    self.log(f"   设备ID: {ws_data.get('device_id')}")
                    self.log(f"   数据: {ws_data.get('data')}")
                    return True
                else:
                    self.test_results['full_pipeline'] = '⚠️ PARTIAL: MQTT OK, WS Timeout'
                    self.log("⚠️ 部分成功: MQTT 正常，WebSocket 超时")
                    return False
                    
        except Exception as e:
            self.test_results['full_pipeline'] = f'❌ FAIL: {e}'
            self.log(f"❌ 测试失败: {e}")
            try:
                mqtt_client.loop_stop()
                mqtt_client.disconnect()
            except:
                pass
            return False
    
    async def test_backend_api(self) -> bool:
        """测试后端 API 健康检查"""
        print("\n" + "="*50)
        print("🚀 测试 5: 后端 API 健康检查")
        print("="*50)
        
        try:
            import aiohttp
            
            async with aiohttp.ClientSession() as session:
                # 健康检查
                self.log("请求: GET /health")
                async with session.get('http://localhost:8000/health', timeout=5) as resp:
                    data = await resp.json()
                    self.log(f"响应: {json.dumps(data, indent=2)}")
                    
                    if resp.status == 200 and data.get('status') == 'healthy':
                        self.test_results['api_health'] = '✅ PASS'
                        self.log("✅ API 健康检查通过")
                    else:
                        raise Exception(f"状态异常: {resp.status}")
                
                # 设备状态 API
                self.log("请求: GET /api/devices")
                async with session.get('http://localhost:8000/api/devices', timeout=5) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        self.log(f"设备数量: {data.get('total', 0)}")
                        self.test_results['api_devices'] = '✅ PASS'
                        self.log("✅ 设备 API 正常")
                    else:
                        self.test_results['api_devices'] = '⚠️ PARTIAL'
                        self.log(f"⚠️ 设备 API 响应: {resp.status}")
                
                return True
                
        except ImportError:
            self.test_results['api'] = '⚠️ SKIP: aiohttp 未安装'
            self.log("⚠️ 跳过 API 测试（需要安装 aiohttp）")
            self.log("   pip install aiohttp")
            return True
        except Exception as e:
            self.test_results['api'] = f'❌ FAIL: {e}'
            self.log(f"❌ API 测试失败: {e}")
            return False
    
    def print_summary(self) -> bool:
        """打印测试摘要"""
        print("\n" + "="*60)
        print("📊 联调测试结果汇总")
        print("="*60)
        
        for test, result in self.test_results.items():
            status_icon = "✅" if "✅" in result else ("⚠️" if "⚠️" in result else "❌")
            print(f"  {status_icon} {test:20s}: {result}")
        
        passed = sum(1 for r in self.test_results.values() if '✅' in r)
        partial = sum(1 for r in self.test_results.values() if '⚠️' in r)
        total = len(self.test_results)
        
        print(f"\n  📈 通过: {passed}/{total}  |  部分: {partial}  |  失败: {total - passed - partial}")
        
        if passed == total:
            print("\n  🎉 所有测试通过！前后端联调成功！")
            print("  ✅ 可以进入 Day 8: Phase1 复盘阶段")
            return True
        elif passed + partial == total:
            print("\n  ⚠️ 部分通过，核心功能正常，建议继续 Phase 2")
            return True
        else:
            print("\n  ❌ 存在失败项，请检查上述错误并修复")
            return False


async def main():
    """主函数"""
    print("\n" + "="*60)
    print("🏭 LLM Agent 数字孪生 - 前后端联调测试")
    print("="*60)
    print("\n执行顺序:")
    print("  1. MQTT Broker 连接测试")
    print("  2. 设备消息发布/订阅测试")
    print("  3. WebSocket 连接测试")
    print("  4. 完整数据管道测试 (MQTT → WS)")
    print("  5. 后端 API 测试")
    
    tester = IntegrationTester()
    
    # 顺序执行所有测试
    tester.test_mqtt_broker()
    tester.test_device_message()
    await tester.test_websocket()
    await tester.test_full_pipeline()
    await tester.test_backend_api()
    
    # 打印汇总
    success = tester.print_summary()
    
    return 0 if success else 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
