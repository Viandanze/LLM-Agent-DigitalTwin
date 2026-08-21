"""
设备模拟器启动入口
"""
import os
import sys
import signal
import logging
import argparse
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from simulator.devices.temperature_sensor import TemperatureSensor
from simulator.devices.air_conditioner import AirConditioner
from simulator.devices.lighting import Lighting

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
    datefmt='%H:%M:%S'
)
logger = logging.getLogger("simulator")

devices = []


def create_devices(args):
    """创建设备实例"""
    global devices
    
    if args.sensors or args.all:
        for i in range(1, 3):
            sensor = TemperatureSensor(
                device_id=f"sensor_{i:02d}",
                room_id=f"room_{i:02d}"
            )
            devices.append(("sensor", sensor))
    
    if args.ac or args.all:
        for i in range(1, 4):
            ac = AirConditioner(
                device_id=f"ac_{i:02d}",
                room_id=f"room_{i:02d}",
                initial_temp=26.0 + i
            )
            devices.append(("ac", ac))
    
    if args.lights or args.all:
        for i in range(1, 4):
            light = Lighting(
                device_id=f"light_{i:02d}",
                room_id=f"room_{i:02d}"
            )
            devices.append(("light", light))
    
    logger.info(f"Created {len(devices)} devices")


def signal_handler(signum, frame):
    """信号处理 - 优雅退出"""
    logger.info("\nReceived shutdown signal, stopping devices...")
    for device_type, device in devices:
        try:
            device.stop()
            logger.info(f"Stopped {device_type}: {device.device_id}")
        except Exception as e:
            logger.error(f"Error stopping {device.device_id}: {e}")
    sys.exit(0)


def main():
    parser = argparse.ArgumentParser(description="Industrial IoT Device Simulator")
    parser.add_argument("--all", action="store_true", help="Run all devices")
    parser.add_argument("--sensors", action="store_true", help="Run temperature sensors")
    parser.add_argument("--ac", action="store_true", help="Run air conditioners")
    parser.add_argument("--lights", action="store_true", help="Run lighting devices")
    parser.add_argument("--broker", default="localhost", help="MQTT broker address")
    parser.add_argument("--port", type=int, default=1883, help="MQTT broker port")
    
    args = parser.parse_args()
    
    # 设置MQTT配置
    TemperatureSensor.MQTT_BROKER = args.broker
    AirConditioner.MQTT_BROKER = args.broker
    Lighting.MQTT_BROKER = args.broker
    
    TemperatureSensor.MQTT_PORT = args.port
    AirConditioner.MQTT_PORT = args.port
    Lighting.MQTT_PORT = args.port
    
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    if not (args.all or args.sensors or args.ac or args.lights):
        args.all = True
    
    create_devices(args)
    
    logger.info("=" * 50)
    logger.info("Industrial IoT Device Simulator")
    logger.info(f"Broker: {args.broker}:{args.port}")
    logger.info(f"Devices: {len(devices)}")
    logger.info("=" * 50)
    
    try:
        with ThreadPoolExecutor(max_workers=len(devices)) as executor:
            futures = []
            for device_type, device in devices:
                logger.info(f"Starting {device_type}: {device.device_id}")
                future = executor.submit(device.run)
                futures.append(future)
            
            for future in futures:
                future.result()
    except KeyboardInterrupt:
        logger.info("Keyboard interrupt received")
    except Exception as e:
        logger.error(f"Error: {e}")
    finally:
        for device_type, device in devices:
            device.stop()


if __name__ == "__main__":
    main()
