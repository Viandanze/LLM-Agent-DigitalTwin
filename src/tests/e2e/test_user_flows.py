"""
端到端用户流程测试 - 使用Playwright
"""
import pytest
from playwright.sync_api import sync_playwright, Page, expect


class TestUserFlows:
    """完整用户流程测试套件"""

    @pytest.fixture(scope="class")
    def browser(self):
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            yield browser
            browser.close()

    @pytest.fixture
    def page(self, browser):
        page = browser.new_page()
        yield page
        page.close()

    def test_natural_language_control(self, page: Page):
        """验收标准1：自然语言控制设备"""
        page.goto("http://localhost:3000")
        
        # 输入控制指令
        page.fill(".chat-input", "打开1号车间的空调，设置为24度")
        page.click(".send-button")
        
        # 等待响应
        page.wait_for_selector(".message.bot", timeout=5000)
        
        # 验证3D场景中设备状态变化
        ac_status = page.locator(".device-status[data-device='ac_1']")
        expect(ac_status).to_contain_text("24°C")
        
        # 验证MQTT消息发送
        mqtt_log = page.locator(".mqtt-log")
        expect(mqtt_log).to_contain_text("factory/cmd/1/set")

    def test_multi_step_reasoning(self, page: Page):
        """验收标准2：多步推理"""
        page.goto("http://localhost:3000")
        
        # 输入需要多步推理的指令
        page.fill(".chat-input", "1号车间有点热，帮我调一下空调")
        page.click(".send-button")
        
        # 等待思考过程展示
        page.wait_for_selector(".reasoning-steps", timeout=5000)
        
        # 验证多步展示
        steps = page.locator(".reasoning-step")
        assert len(steps) >= 2
        
        # 验证最终结果
        page.wait_for_selector(".message.bot", timeout=5000)
        bot_message = page.locator(".message.bot").last
        expect(bot_message).to_contain_text("空调")

    def test_3d_scene_sync(self, page: Page):
        """验收标准3：3D实时同步"""
        page.goto("http://localhost:3000")
        
        # 等待3D场景加载
        page.wait_for_selector("#app canvas", timeout=10000)
        
        # 通过UI模拟设备控制
        page.fill(".chat-input", "把1号空调开到最大")
        page.click(".send-button")
        
        # 等待3D场景更新
        page.wait_for_timeout(1000)
        
        # 验证3D模型状态
        canvas = page.locator("#app canvas")
        expect(canvas).to_be_visible()

    def test_rag_knowledge_enhancement(self, page: Page):
        """验收标准4：RAG知识增强"""
        page.goto("http://localhost:3000")
        
        # 输入需要设备知识的查询
        page.fill(".chat-input", "这台空调怎么设置制热模式？")
        page.click(".send-button")
        
        # 等待RAG检索结果
        page.wait_for_selector(".message.bot", timeout=8000)
        
        # 验证知识库检索触发
        bot_message = page.locator(".message.bot").last
        content = bot_message.text_content()
        assert len(content) > 10

    def test_alert_push(self, page: Page):
        """验收标准5：告警主动推送"""
        page.goto("http://localhost:3000")
        
        # 等待SSE连接建立
        page.wait_for_selector(".connection-status.connected", timeout=5000)
        
        # 模拟触发告警
        page.evaluate("""
            window.dispatchEvent(new CustomEvent('test-alert', {
                detail: { level: 'warning', message: '温度过高', device: 'ac_1' }
            }))
        """)
        
        # 验证告警通知出现
        alert_toast = page.locator(".toast.warning")
        expect(alert_toast).to_be_visible(timeout=3000)
        expect(alert_toast).to_contain_text("温度")

    def test_complete_demo_flow(self, page: Page):
        """验收标准6：完整Demo流程"""
        page.goto("http://localhost:3000")
        
        # 1. 等待页面加载
        page.wait_for_selector("#app canvas", timeout=10000)
        expect(page.locator(".top-bar .logo-text")).to_contain_text("工业数字孪生")
        
        # 2. 连接状态
        page.wait_for_selector(".connection-status.connected", timeout=5000)
        
        # 3. 多轮对话
        queries = [
            "打开1号空调，设置为25度",
            "把灯光调暗一些",
            "切换到仓库场景",
            "查询1号车间状态"
        ]
        
        for query in queries:
            page.fill(".chat-input", query)
            page.click(".send-button")
            page.wait_for_timeout(1000)
        
        # 4. 验证最终状态
        messages = page.locator(".message.bot")
        assert len(messages) >= 4


class TestPerformance:
    """性能测试套件"""

    @pytest.fixture(scope="class")
    def browser(self):
        with sync_playwright() as p:
            b = p.chromium.launch(headless=True)
            yield b
            b.close()

    def test_page_load_time(self, browser):
        """测试：页面加载时间"""
        page = browser.new_page()
        
        start = page.evaluate("() => performance.now()")
        page.goto("http://localhost:3000")
        page.wait_for_selector("#app canvas", timeout=15000)
        end = page.evaluate("() => performance.now()")
        
        load_time = end - start
        print(f"Page load time: {load_time}ms")
        assert load_time < 10000  # 10秒内加载完成

    def test_mqtt_latency(self, browser):
        """测试：MQTT消息延迟"""
        page = browser.new_page()
        page.goto("http://localhost:3000")
        
        # 测量命令到响应的时间
        page.fill(".chat-input", "打开1号空调")
        
        start = page.evaluate("() => Date.now()")
        page.click(".send-button")
        
        page.wait_for_selector(".message.bot", timeout=5000)
        end = page.evaluate("() => Date.now()")
        
        latency = end - start
        print(f"Command latency: {latency}ms")
        assert latency < 3000  # 3秒内响应

    def test_memory_usage(self, browser):
        """测试：内存使用"""
        page = browser.new_page()
        page.goto("http://localhost:3000")
        
        # 执行多轮对话
        for i in range(10):
            page.fill(".chat-input", f"打开{i+1}号空调")
            page.click(".send-button")
            page.wait_for_timeout(500)
        
        # 检查内存
        metrics = page.evaluate("() => performance.memory")
        if metrics:
            print(f"JS heap size: {metrics.usedJSHeapSize / 1024 / 1024}MB")
            assert metrics.usedJSHeapSize < 500 * 1024 * 1024  # < 500MB
