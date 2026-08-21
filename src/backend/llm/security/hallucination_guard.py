"""
LLM 幻觉检测与兜底策略
"""
import json
import logging
import re
from typing import Optional, Any
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class HallucinationCheck:
    is_valid: bool
    confidence: float
    issues: list
    suggested_fix: Optional[str] = None


class HallucinationGuard:
    """幻觉检测器"""
    
    def __init__(self):
        self.known_devices = {
            "rooms": [1, 2, 3],
            "ac_temp_range": (16, 30),
            "light_brightness_range": (0, 100),
        }
    
    def check_response(self, llm_response: str, context: Optional[dict] = None) -> HallucinationCheck:
        """检查 LLM 响应是否包含幻觉"""
        issues = []
        
        # 1. 检查声明执行的操作
        actions_claimed = self._extract_claimed_actions(llm_response)
        
        for action in actions_claimed:
            if action.get("tool") == "control_ac":
                room = action.get("args", {}).get("room")
                if room not in self.known_devices["rooms"]:
                    issues.append(f"声称操作不存在的车间: {room}号车间")
                
                temp = action.get("args", {}).get("temperature")
                if temp:
                    min_t, max_t = self.known_devices["ac_temp_range"]
                    if not (min_t <= temp <= max_t):
                        issues.append(f"声称设置异常温度: {temp}°C (范围: {min_t}-{max_t}°C)")
        
        # 2. 检查确定性声明
        if any(kw in llm_response for kw in ["确定", "肯定", "绝对", "100%"]):
            if "不确定" not in llm_response and "可能" not in llm_response:
                issues.append("使用了绝对性表述但缺乏不确定性声明")
        
        # 3. 评估置信度
        confidence = 1.0 - (len(issues) * 0.2)
        confidence = max(0.0, min(1.0, confidence))
        
        return HallucinationCheck(
            is_valid=len(issues) == 0,
            confidence=confidence,
            issues=issues,
            suggested_fix=self._generate_fix_suggestion(issues) if issues else None
        )
    
    def _extract_claimed_actions(self, response: str) -> list:
        """提取响应中声称执行的操作"""
        actions = []
        pattern = r'Action:\s*(\w+)\s*\n\s*Action_Args:\s*(\{[^}]+\})'
        matches = re.findall(pattern, response)
        
        for tool_name, args_str in matches:
            try:
                args = json.loads(args_str)
                actions.append({"tool": tool_name, "args": args})
            except json.JSONDecodeError:
                pass
        
        return actions
    
    def _generate_fix_suggestion(self, issues: list) -> str:
        """生成修复建议"""
        if not issues:
            return ""
        
        suggestions = []
        for issue in issues:
            if "不存在" in issue:
                suggestions.append("请仅报告实际存在的车间状态")
            elif "异常温度" in issue:
                suggestions.append("请在设备允许范围内报告温度设置")
        
        return " ".join(suggestions) if suggestions else "请核实信息准确性后重新回复"


# 全局实例
hallucination_guard = HallucinationGuard()
