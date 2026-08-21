"""
时序数据模拟生成器
生成测试数据用于开发调试
"""
import random
import math
import asyncio
import argparse
from datetime import datetime, timedelta
from typing import List
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.services.timeseries import TimeSeriesStore


class TimeSeriesSimulator:
    """时序数据模拟器"""
    
    def __init__(self, db_path: str = "data/timeseries.db"):
        self.store = TimeSeriesStore(db_path)
        self.devices = ['ac_1', 'ac_2', 'ac_3', 'sensor_1', 'sensor_2', 'light_1', 'valve_1']
        self.device_names = {
            'ac_1': '1号空调', 'ac_2': '2号空调', 'ac_3': '3号空调',
            'sensor_1': '1号温湿度传感器', 'sensor_2': '2号温湿度传感器',
            'light_1': '照明控制柜', 'valve_1': '1号阀门'
        }
    
    def generate_historical(self, days: int = 7):
        """生成历史模拟数据"""
        print(f"开始生成 {days} 天历史数据...")
        
        end_time = datetime.now()
        start_time = end_time - timedelta(days=days)
        current = start_time
        
        batch = []
        interval = timedelta(minutes=5)
        total_points = 0
        
        while current <= end_time:
            for device_id in self.devices:
                # 温度：基于时间的周期性变化 + 随机噪声
                hour_factor = math.sin((current.hour - 6) * math.pi / 12)  # 6点最低，14点最高
                base_temp = 24 + hour_factor * 4  # 基础温度20-28°C波动
                noise = random.gauss(0, 0.5)
                temp = round(base_temp + noise, 1)
                
                # 湿度：与温度负相关
                base_humidity = 55 - hour_factor * 15
                humidity_noise = random.gauss(0, 2)
                humidity = round(max(30, min(85, base_humidity + humidity_noise)), 1)
                
                # 功率：根据设备类型和运行状态
                if 'ac' in device_id:
                    power = round(1.5 + random.uniform(-0.3, 0.8), 2)
                elif 'sensor' in device_id:
                    power = round(0.05 + random.uniform(-0.01, 0.02), 2)
                elif 'light' in device_id:
                    # 白天功率低，晚上功率高
                    power = round(0.3 if 8 <= current.hour <= 18 else 1.2, 2)
                else:
                    power = round(random.uniform(0.1, 0.5), 2)
                
                # 状态值（0-100表示某种百分比）
                status = round(random.uniform(60, 100), 1) if random.random() > 0.1 else 0
                
                batch.append({
                    'device_id': device_id,
                    'metric': 'temperature',
                    'value': temp,
                    'unit': '°C',
                    'timestamp': current,
                    'quality': 'good'
                })
                batch.append({
                    'device_id': device_id,
                    'metric': 'humidity',
                    'value': humidity,
                    'unit': '%',
                    'timestamp': current,
                    'quality': 'good'
                })
                batch.append({
                    'device_id': device_id,
                    'metric': 'power',
                    'value': power,
                    'unit': 'kW',
                    'timestamp': current,
                    'quality': 'good'
                })
                batch.append({
                    'device_id': device_id,
                    'metric': 'status',
                    'value': status,
                    'unit': '%',
                    'timestamp': current,
                    'quality': 'good'
                })
                
                total_points += 4
            
            current += interval
            
            # 每5000条批量写入
            if len(batch) >= 5000:
                self.store.batch_insert(batch)
                print(f"  已写入 {total_points} 条数据点...")
                batch = []
        
        # 写入剩余数据
        if batch:
            self.store.batch_insert(batch)
        
        print(f"✓ 历史数据生成完成！共 {total_points} 条数据点")
        return total_points
    
    def generate_realtime(self, interval_seconds: int = 5):
        """持续生成实时数据（用于测试实时更新）"""
        print(f"开始实时数据生成（每 {interval_seconds} 秒）...")
        print("按 Ctrl+C 停止")
        
        try:
            while True:
                for device_id in self.devices:
                    # 温度（基于上次值的小幅波动）
                    temp = round(24 + random.uniform(-1, 1), 1)
                    humidity = round(55 + random.uniform(-3, 3), 1)
                    power = round(1.0 + random.uniform(-0.2, 0.3), 2)
                    
                    self.store.insert(device_id, 'temperature', temp, '°C')
                    self.store.insert(device_id, 'humidity', humidity, '%')
                    self.store.insert(device_id, 'power', power, 'kW')
                
                print(f"  [{datetime.now().strftime('%H:%M:%S')}] 写入 {len(self.devices) * 3} 条实时数据")
                asyncio.run(asyncio.sleep(interval_seconds))
                
        except KeyboardInterrupt:
            print("\n✓ 实时数据生成已停止")


async def run_simulation(mode: str, days: int = 7, interval: int = 5):
    """运行模拟器"""
    simulator = TimeSeriesSimulator()
    
    if mode == 'history':
        simulator.generate_historical(days)
    elif mode == 'realtime':
        simulator.generate_realtime(interval)
    elif mode == 'both':
        simulator.generate_historical(days)
        print("\n" + "="*50)
        simulator.generate_realtime(interval)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='时序数据模拟生成器')
    parser.add_argument('mode', choices=['history', 'realtime', 'both'],
                        help='运行模式: history=生成历史数据, realtime=实时生成, both=两者')
    parser.add_argument('-d', '--days', type=int, default=7,
                        help='历史数据天数 (默认7)')
    parser.add_argument('-i', '--interval', type=int, default=5,
                        help='实时生成间隔秒数 (默认5)')
    
    args = parser.parse_args()
    asyncio.run(run_simulation(args.mode, args.days, args.interval))
