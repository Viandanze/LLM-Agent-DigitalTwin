"""
测试执行脚本 - 支持分层测试
"""
import sys
import subprocess
from pathlib import Path


def run_command(cmd: list, description: str):
    """执行命令并打印结果"""
    print(f"\n{'='*60}")
    print(f"  {description}")
    print('='*60)
    result = subprocess.run(cmd, cwd=Path(__file__).parent.parent)
    return result.returncode == 0


def main():
    print("LLM Agent Digital Twin - Test Runner")
    print("="*60)
    
    all_passed = True
    
    # 1. 单元测试
    if not run_command(
        ["python", "-m", "pytest", "tests/unit/", "-v", "--tb=short"],
        "1. Running Unit Tests"
    ):
        all_passed = False
        print("⚠️  Unit tests failed")
    
    # 2. 集成测试
    if not run_command(
        ["python", "-m", "pytest", "tests/integration/", "-v", "--tb=short"],
        "2. Running Integration Tests"
    ):
        all_passed = False
        print("⚠️  Integration tests failed")
    
    # 3. E2E测试（需要前端运行）
    e2e_test = input("\nRun E2E tests? (requires frontend running on localhost:3000) [y/N]: ")
    if e2e_test.lower() == 'y':
        if not run_command(
            ["python", "-m", "pytest", "tests/e2e/", "-v", "--tb=short"],
            "3. Running E2E Tests"
        ):
            all_passed = False
            print("⚠️  E2E tests failed")
    
    # 4. 覆盖率报告
    if input("\nGenerate coverage report? [y/N]: ").lower() == 'y':
        run_command(
            [
                "python", "-m", "pytest", 
                "tests/unit/", "tests/integration/",
                "--cov=backend", "--cov-report=html", "--cov-report=term"
            ],
            "Coverage Report"
        )
        print("\n📊 Coverage report generated at: htmlcov/index.html")
    
    print("\n" + "="*60)
    if all_passed:
        print("✅ All tests passed!")
    else:
        print("❌ Some tests failed. Please check the output above.")
    print("="*60)
    
    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
