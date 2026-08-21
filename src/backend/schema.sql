-- 时序数据数据库Schema
-- SQLite版本

-- 原始时序数据表
CREATE TABLE IF NOT EXISTS time_series_data (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id TEXT NOT NULL,
    metric TEXT NOT NULL,
    value REAL NOT NULL,
    unit TEXT DEFAULT '',
    timestamp DATETIME NOT NULL,
    quality TEXT DEFAULT 'good',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- 索引优化
CREATE INDEX IF NOT EXISTS idx_ts_device_metric ON time_series_data(device_id, metric);
CREATE INDEX IF NOT EXISTS idx_ts_timestamp ON time_series_data(timestamp);
CREATE INDEX IF NOT EXISTS idx_ts_device_metric_time ON time_series_data(device_id, metric, timestamp);

-- 预聚合统计数据表（每小时/每天聚合一次）
CREATE TABLE IF NOT EXISTS device_statistics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id TEXT NOT NULL,
    metric TEXT NOT NULL,
    period_start DATETIME NOT NULL,
    period_end DATETIME NOT NULL,
    avg_value REAL,
    max_value REAL,
    min_value REAL,
    sum_value REAL,
    count INTEGER,
    aggregation TEXT DEFAULT 'hourly',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(device_id, metric, period_start, aggregation)
);

CREATE INDEX IF NOT EXISTS idx_stats_device_metric ON device_statistics(device_id, metric);
CREATE INDEX IF NOT EXISTS idx_stats_period ON device_statistics(period_start, period_end);

-- 告警历史表（关联时序数据）
CREATE TABLE IF NOT EXISTS alert_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id TEXT NOT NULL,
    metric TEXT NOT NULL,
    alert_type TEXT NOT NULL,  -- warning/critical
    threshold REAL NOT NULL,
    actual_value REAL NOT NULL,
    message TEXT,
    timestamp DATETIME NOT NULL,
    acknowledged INTEGER DEFAULT 0,
    acknowledged_at DATETIME,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_alert_device_time ON alert_history(device_id, timestamp);
