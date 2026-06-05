"""
一键启动脚本
启动 user_service (8001) + detection_service (8000)
自动打开浏览器 http://127.0.0.1:8000/
"""
import subprocess
import sys
import os
import time
import signal
import webbrowser
import urllib.request

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
os.chdir(PROJECT_ROOT)

print("=" * 50)
print("  交通标志智能检测系统 — 微服务启动")
print("=" * 50)

# 1. 初始化数据库
print("\n[init] 初始化数据库...")
r = subprocess.run([sys.executable, "init_db.py"], capture_output=True, text=True)
if r.stderr:
    print(r.stderr.strip())
if r.stdout:
    print(r.stdout.strip())

# 2. 启动两个服务
print("\n[start] 启动 User Service (8001) 和 Detection Service (8000)")
print("  [user]  → http://127.0.0.1:8001")
print("  [detect] → http://127.0.0.1:8000")
print("  按 Ctrl+C 停止所有服务\n")

procs = []

try:
    p1 = subprocess.Popen(
        [sys.executable, "-m", "user_service.main"],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        encoding="utf-8", errors="replace",
    )
    procs.append(("user", p1))

    p2 = subprocess.Popen(
        [sys.executable, "-m", "detection_service.main"],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        encoding="utf-8", errors="replace",
    )
    procs.append(("detect", p2))

    print("  服务已启动, 等待就绪...\n")

    # 等待 user_service 就绪（最多等 15 秒）
    for i in range(30):
        try:
            resp = urllib.request.urlopen("http://127.0.0.1:8001/health", timeout=1)
            if resp.status == 200:
                print("  ✓ User Service 就绪")
                break
        except Exception:
            pass
        time.sleep(0.5)
    else:
        print("  ⚠ User Service 未在预期时间内就绪，仍在启动中...")

    # 等待 detection_service 就绪（最多等 15 秒）
    for i in range(30):
        try:
            resp = urllib.request.urlopen("http://127.0.0.1:8000/health", timeout=1)
            if resp.status == 200:
                print("  ✓ Detection Service 就绪")
                break
        except Exception:
            pass
        time.sleep(0.5)
    else:
        print("  ⚠ Detection Service 未在预期时间内就绪，仍在启动中...")

    # 自动打开浏览器
    print("\n  正在打开浏览器...")
    webbrowser.open("http://127.0.0.1:8000/")
    print("  → http://127.0.0.1:8000/")

    # 实时输出日志
    import threading

    def tail_output(name, proc):
        for line in proc.stdout:
            print(f"  [{name}] {line.rstrip()}")

    for name, p in procs:
        t = threading.Thread(target=tail_output, args=(name, p), daemon=True)
        t.start()

    # 等待子进程
    for _, p in procs:
        p.wait()

except KeyboardInterrupt:
    print("\n  正在停止所有服务...")
    for name, p in procs:
        p.terminate()
        try:
            p.wait(timeout=5)
        except subprocess.TimeoutExpired:
            p.kill()
    print("  所有服务已停止")
