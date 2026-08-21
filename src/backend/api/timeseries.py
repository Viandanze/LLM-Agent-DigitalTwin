"""
时序数据API路由
"""
from fastapi import APIRouter, Query, HTTPException
from datetime import datetime, timedelta
from typing import List, Optional
from pydantic import BaseModel
from ..services.timeseries import get_ts_store

router = APIRouter(prefix="/api/timeseries", tags=["时序数据"])


class TimeSeriesQueryRequest(BaseModel):
    device_ids: List[str]
    metrics: List[str]
    start_time: str  # ISO格式字符串
    end_time: str
    interval: str = "1min"
    aggregation: str = "avg"


@router.post("/query")
async def query_timeseries(req: TimeSeriesQueryRequest):
    """查询时序数据"""
    try:
        start_time = datetime.fromisoformat(req.start_time)
        end_time = datetime.fromisoformat(req.end_time)
    except ValueError:
        raise HTTPException(400, "无效的时间格式，请使用ISO格式")
    
    if (end_time - start_time).days > 90:
        raise HTTPException(400, "查询时间范围不能超过90天")
    
    ts_store = get_ts_store()
    result = ts_store.query(
        req.device_ids, req.metrics,
        start_time, end_time,
        req.interval, req.aggregation
    )
    
    return {"code": 0, "data": result}


@router.get("/statistics/{device_id}")
async def get_device_statistics(
    device_id: str,
    metric: str = Query(...),
    period: str = Query("24h", description="统计周期: 1h/24h/7d/30d")
):
    """获取设备统计数据"""
    period_map = {"1h": 1, "24h": 24, "7d": 168, "30d": 720}
    hours = period_map.get(period, 24)
    start_time = datetime.now() - timedelta(hours=hours)
    
    ts_store = get_ts_store()
    result = ts_store.query(
        [device_id], [metric],
        start_time, datetime.now(),
        "1h", "avg"
    )
    
    return {"code": 0, "data": result.get(f"{device_id}:{metric}", {})}


@router.get("/metrics/{device_id}")
async def get_device_metrics(device_id: str):
    """获取设备支持的指标列表"""
    ts_store = get_ts_store()
    metrics = ts_store.get_device_metrics(device_id)
    return {"code": 0, "data": {"device_id": device_id, "metrics": metrics}}


@router.get("/devices")
async def get_all_devices():
    """获取所有设备ID"""
    ts_store = get_ts_store()
    devices = ts_store.get_all_devices()
    return {"code": 0, "data": {"devices": devices}}


@router.post("/ingest")
async def ingest_timeseries(data: dict):
    """摄入时序数据"""
    ts_store = get_ts_store()
    
    if "readings" in data and "device_id" in data:
        # 批量格式
        batch = []
        for r in data["readings"]:
            batch.append({
                "device_id": data["device_id"],
                "metric": r["metric"],
                "value": r["value"],
                "unit": r.get("unit", ""),
                "timestamp": r.get("timestamp", datetime.now().isoformat()),
                "quality": r.get("quality", "good")
            })
        ts_store.batch_insert(batch)
    else:
        # 单条格式
        ts_store.insert(
            device_id=data["device_id"],
            metric=data["metric"],
            value=data["value"],
            unit=data.get("unit", ""),
            timestamp=datetime.fromisoformat(data["timestamp"]) if "timestamp" in data else None
        )
    
    return {"code": 0, "message": "数据摄入成功"}


@router.delete("/cleanup")
async def cleanup_old_data(days: int = Query(30, ge=1, le=365)):
    """清理旧数据"""
    ts_store = get_ts_store()
    ts_store.cleanup_old_data(days)
    return {"code": 0, "message": f"已清理{days}天前的数据"}
