"""
测试运行器
执行pytest测试并生成报告
"""

import subprocess
import sys
import os

def run_tests():
    """运行pytest测试"""
    backend_dir = os.path.dirname(os.path.abspath(__file__))

    # 激活虚拟环境中的pytest
    venv_python = os.path.join(backend_dir, 'venv', 'Scripts', 'python.exe')

    if not os.path.exists(venv_python):
        print(f"虚拟环境Python不存在: {venv_python}")
        sys.exit(1)

    # 运行pytest
    cmd = [venv_python, '-m', 'pytest', '-v', '--tb=short']

    print(f"运行命令: {' '.join(cmd)}")
    print(f"工作目录: {backend_dir}\n")

    try:
        result = subprocess.run(
            cmd,
            cwd=backend_dir,
            capture_output=False,  # 直接输出到终端
            text=True
        )

        print(f"\n测试完成，返回码: {result.returncode}")
        return result.returncode

    except Exception as e:
        print(f"运行测试时出错: {e}")
        return 1

if __name__ == "__main__":
    exit_code = run_tests()
    sys.exit(exit_code)
