"""
时序数据存储服务
支持SQLite存储、自动降采样、数据聚合
"""
import sqlite3
import json
from datetime import datetime, timedelta
from typing import List, Optional, Dict
from contextlib import contextmanager
from pathlib import Path
import threading


class TimeSeriesStore:
    """时序数据存储服务（线程安全）"""
    
    def __init__(self, db_path: str = "data/timeseries.db"):
        self.db_path = db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_db()
    
    @contextmanager
    def _get_conn(self):
        """获取数据库连接（线程安全）"""
        with self._lock:
            conn = sqlite3.connect(self.db_path)
            conn.row_factory = sqlite3.Row
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()
    
    def _init_db(self):
        """初始化数据库表"""
        schema_path = Path(__file__).parent.parent / "schema.sql"
        if schema_path.exists():
            with open(schema_path) as f:
                schema = f.read()
            with self._get_conn() as conn:
                conn.executescript(schema)
        else:
            # 内联schema
            with self._get_conn() as conn:
                conn.executescript("""
                    CREATE TABLE IF NOT EXISTS time_series_data (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        device_id TEXT NOT NULL, metric TEXT NOT NULL,
                        value REAL NOT NULL, unit TEXT DEFAULT '',
                        timestamp DATETIME NOT NULL, quality TEXT DEFAULT 'good',
                        created_at DATETIME DEFAULT CURRENT_TIMESTAMP
                    );
                    CREATE INDEX IF NOT EXISTS idx_ts_device_metric ON time_series_data(device_id, metric);
                    CREATE INDEX IF NOT EXISTS idx_ts_timestamp ON time_series_data(timestamp);
                """)
    
    def insert(self, device_id: str, metric: str, value: float,
               unit: str = "", timestamp: datetime = None, quality: str = "good"):
        """插入单条时序数据"""
        ts = timestamp or datetime.now()
        with self._get_conn() as conn:
            conn.execute(
                """INSERT INTO time_series_data 
                   (device_id, metric, value, unit, timestamp, quality)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (device_id, metric, value, unit, ts.isoformat(), quality)
            )
    
    def batch_insert(self, data_list: List[dict]):
        """批量插入时序数据"""
        with self._get_conn() as conn:
            conn.executemany(
                """INSERT INTO time_series_data 
                   (device_id, metric, value, unit, timestamp, quality)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                [(d['device_id'], d['metric'], d['value'],
                  d.get('unit', ''), d['timestamp'].isoformat() if isinstance(d['timestamp'], datetime) else d['timestamp'],
                  d.get('quality', 'good'))
                 for d in data_list]
            )
    
    def query(self, device_ids: List[str], metrics: List[str],
              start_time: datetime, end_time: datetime,
              interval: str = "1min", aggregation: str = "avg") -> Dict:
        """
        查询时序数据
        
        Args:
            device_ids: 设备ID列表
            metrics: 指标列表
            start_time: 开始时间
            end_time: 结束时间
            interval: 采样间隔 (1s/1min/5min/1h)
            aggregation: 聚合方式 (avg/max/min/sum)
        
        Returns:
            {f"{device_id}:{metric}": {data: [], statistics: {}}}
        """
        interval_seconds = {"1s": 1, "1min": 60, "5min": 300, "1h": 3600}.get(interval, 60)
        agg_func = {"avg": "AVG", "max": "MAX", "min": "MIN", "sum": "SUM"}.get(aggregation, "AVG")
        
        results = {}
        start_str = start_time.isoformat()
        end_str = end_time.isoformat()
        
        with self._get_conn() as conn:
            for device_id in device_ids:
                for metric in metrics:
                    # 计算时间桶边界
                    bucket_sql = f"""
                        (CAST(strftime('%s', timestamp) / {interval_seconds} AS INTEGER) * {interval_seconds})
                    """
                    
                    rows = conn.execute(f"""
                        SELECT 
                            datetime({bucket_sql}, 'unixepoch') as ts_bucket,
                            {agg_func}(value) as value,
                            COUNT(*) as count
                        FROM time_series_data
                        WHERE device_id = ? AND metric = ?
                        AND timestamp BETWEEN ? AND ?
                        GROUP BY ts_bucket
                        ORDER BY ts_bucket
                    """, (device_id, metric, start_str, end_str)).fetchall()
                    
                    data = [{"timestamp": row[0], "value": round(row[1], 2) if row[1] else None, "count": row[2]]
                            for row in rows]
                    
                    # 统计数据
                    values = [d['value'] for d in data if d['value'] is not None]
                    stats = {
                        "avg": round(sum(values) / len(values), 2) if values else None,
                        "max": round(max(values), 2) if values else None,
                        "min": round(min(values), 2) if values else None,
                        "count": len(values)
                    }
                    
                    results[f"{device_id}:{metric}"] = {
                        "device_id": device_id,
                        "metric": metric,
                        "data": data,
                        "statistics": stats
                    }
        
        return results
    
    def query_raw(self, device_id: str, metric: str,
                   start_time: datetime, end_time: datetime,
                   limit: int = 1000) -> List[dict]:
        """查询原始数据（不聚合）"""
        with self._get_conn() as conn:
            rows = conn.execute("""
                SELECT timestamp, value, quality FROM time_series_data
                WHERE device_id = ? AND metric = ?
                AND timestamp BETWEEN ? AND ?
                ORDER BY timestamp DESC
                LIMIT ?
            """, (device_id, metric, start_time.isoformat(), end_time.isoformat(), limit)).fetchall()
        
        return [{"timestamp": r[0], "value": r[1], "quality": r[2]} for r in rows]
    
    def get_device_metrics(self, device_id: str) -> List[str]:
        """获取设备所有指标类型"""
        with self._get_conn() as conn:
            rows = conn.execute(
                """SELECT DISTINCT metric FROM time_series_data
                   WHERE device_id = ? ORDER BY metric""",
                (device_id,)
            ).fetchall()
        return [r[0] for r in rows]
    
    def get_all_devices(self) -> List[str]:
        """获取所有设备ID"""
        with self._get_conn() as conn:
            rows = conn.execute(
                """SELECT DISTINCT device_id FROM time_series_data ORDER BY device_id"""
            ).fetchall()
        return [r[0] for r in rows]
    
    def cleanup_old_data(self, days: int = 30):
        """清理旧数据"""
        with self._get_conn() as conn:
            conn.execute(
                """DELETE FROM time_series_data 
                   WHERE timestamp < datetime('now', ?)""",
                (f'-{days} days',)
            )


# 全局单例
_ts_store: Optional[TimeSeriesStore] = None

def get_ts_store() -> TimeSeriesStore:
    global _ts_store
    if _ts_store is None:
        _ts_store = TimeSeriesStore()
    return _ts_store
