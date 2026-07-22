<div align="center">

# 🚦 Traffic Sign Detection System

**基于 YOLOv8 的微服务架构交通标志智能检测系统**

图片 / 视频 / 摄像头 / 批量 — 四种检测模式，WebSocket 实时流式推送，40+ 种交通标志识别。

[![YOLOv8](https://img.shields.io/badge/YOLOv8-ultralytics-00FFFF?logo=ultralytics)](https://docs.ultralytics.com)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi)](https://fastapi.tiangolo.com)
[![PyTorch](https://img.shields.io/badge/PyTorch-2.0+-EE4C2C?logo=pytorch)](https://pytorch.org)
[![WebSocket](https://img.shields.io/badge/Realtime-WebSocket-010101)](https://developer.mozilla.org/en-US/docs/Web/API/WebSocket)
[![Python](https://img.shields.io/badge/Python-3.9+-3776AB?logo=python)](https://python.org)

</div>

---

## ✨ 核心能力

| 能力 | 说明 |
|------|------|
| 🖼️ 图片检测 | 单张上传 → YOLOv8 推理 → 边界框标注 → 结果持久化 |
| 🎬 视频实时检测 | 逐帧检测 + WebSocket 流式推送（~8 FPS） |
| 📷 摄像头检测 | 本地摄像头实时推理，WebSocket 双向控制 |
| 📦 批量处理 | 多文件上传，依次处理，结果入库 |
| ⚙️ 参数可调 | 置信度阈值 / Tile Size / 重叠比例 / 帧跳过率 |
| 🔄 设备切换 | CPU / GPU (CUDA) 在线切换，模型热加载 |
| 📊 统计仪表板 | 7 天趋势图 + 类型统计 + 实时卡片 |
| 🔐 权限控制 | admin / operator / viewer 三级角色 + 数据隔离 |

## 🏗️ 系统架构

```
┌─────────────────────────────────────────────────────┐
│              Nginx Gateway (端口 80, 可选)           │
└────────────────┬────────────────────┬───────────────┘
                 │                    │
     ┌───────────▼──────────┐   ┌────▼──────────────────┐
     │   User Service       │   │  Detection Service     │
     │   端口 8001          │   │  端口 8000             │
     │   FastAPI + SQLite   │   │  FastAPI + YOLOv8      │
     │                      │   │                        │
     │  - 注册/登录/JWT     │   │  - 图片/视频/摄像头    │
     │  - 用户管理 (Admin)  │   │  - WebSocket 实时推送  │
     │  - 会话管理          │   │  - 模型管理/设备切换   │
     └──────────┬───────────┘   └────────┬──────────────┘
                │                        │
         ┌──────▼───────┐         ┌──────▼────────┐
         │  users.db    │         │ detections.db │
         └──────────────┘         └───────────────┘

┌─────────────────────────────────────────────────────┐
│              Frontend (Browser)                      │
│  SCADA 暗色主题 · Chart.js 仪表板 · WebSocket 流    │
└─────────────────────────────────────────────────────┘
```

## 🚀 快速开始

### 1. 克隆 & 安装

```bash
git clone https://github.com/wzjames3-maker/TRAFFIC-SIGN-RECOGNITION-SYSTEM-BASED-ON-YOLO.git
cd TRAFFIC-SIGN-RECOGNITION-SYSTEM-BASED-ON-YOLO

python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

> **GPU 加速（可选）：**
> ```bash
> pip install torch torchvision --index-url https://download.pytorch.org/whl/cu118
> ```

### 2. 放置模型

将自训练的 YOLOv8 模型 `best.pt` 放到项目根目录。

### 3. 一键启动

```bash
python start_services.py
```

自动完成：数据库初始化 → 创建管理员 → 启动双服务 → 打开浏览器

### 4. 登录

| 用户名 | 密码 | 角色 |
|--------|------|------|
| `admin` | `admin123` | 管理员 |

访问 `http://127.0.0.1:8000/`

## 🛠️ 技术栈

| 层 | 技术 |
|----|------|
| 检测引擎 | YOLOv8 (ultralytics 8.3+) + PyTorch 2.0+ |
| 视觉处理 | OpenCV 4.10+ (headless) + NumPy + Pillow |
| 后端 | FastAPI + Uvicorn + SQLAlchemy 2.x |
| 数据库 | SQLite 3 (WAL 模式) |
| 实时通信 | WebSocket (websockets 12.0) |
| 认证 | PyJWT + passlib/bcrypt |
| 前端 | Vanilla JS + Chart.js 4.4 + SCADA 暗色主题 |
| 网关 | Nginx（生产可选） |

## 📡 API 概览

启动后访问 Swagger 文档：
- 检测服务：`http://127.0.0.1:8000/docs`
- 用户服务：`http://127.0.0.1:8001/docs`

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/detect/image` | 图片检测 |
| POST | `/api/detect/video/start` | 开始视频检测 |
| WS | `/ws/video/{task_id}` | 视频帧 WebSocket |
| POST | `/api/detect/camera/start` | 启动摄像头 |
| WS | `/ws/camera` | 摄像头 WebSocket |
| POST | `/api/detect/batch` | 批量检测 |
| GET | `/api/model/status` | 模型状态 |
| POST | `/api/model/device` | 切换设备 |
| GET | `/api/history/tasks` | 检测历史 |
| GET | `/api/history/export/csv` | 导出 CSV |

## ⚙️ 检测参数

| 参数 | 范围 | 默认 | 说明 |
|------|------|------|------|
| 置信度阈值 | 0.1 - 1.0 | 0.5 | 低于此值的目标被过滤 |
| 切割尺寸 | 512 - 1280 px | 1024 | Tile 检测切块大小 |
| 重叠比例 | 0 - 0.5 | 0.2 | 相邻 Tile 重叠率 |
| 帧跳过 | 1 - 10 | 自适应 | 视频每 N 帧取一帧 |

## 🏭 生产部署

```bash
# 设置网关模式
export WITH_GATEWAY=1

# 配置 Nginx
# 编辑 gateway/nginx.conf 修改静态文件路径

# 使用 supervisor 管理进程
supervisord -c supervisor.conf
```

**安全建议：** HTTPS + 强 JWT_SECRET + 限制 CORS + 定期备份 SQLite

## ❓ FAQ

| 问题 | 解决方案 |
|------|----------|
| 模型 `best.pt` 从哪来？ | 自训练或使用 ultralytics 预训练模型 |
| CUDA OOM | 降低 Tile Size / 减小 Batch / 切 CPU |
| 视频卡顿 | 增大帧跳过 / 降低置信度 / 用 GPU |
| WebSocket 失败 | 检查 Token 有效性 + Nginx 升级配置 |

## 📄 License

本项目仅供学习和研究使用。

---

<div align="center">

**40+ 种交通标志，毫秒级检测，开箱即用。**

Star ⭐ if this helps your project!

</div>
