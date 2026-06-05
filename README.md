# 交通标志智能检测系统 v2.2.0

基于 **YOLOv8 + FastAPI + WebSocket** 的微服务架构交通标志智能检测系统，支持图片/视频/摄像头/批量四种检测模式，具备 JWT 认证、角色权限、实时流式推送、数据持久化与导出等完整功能。

---

## 目录

- [系统概述](#系统概述)
- [功能特性](#功能特性)
- [技术栈](#技术栈)
- [系统架构](#系统架构)
- [项目结构](#项目结构)
- [环境要求](#环境要求)
- [快速启动](#快速启动)
- [使用指南](#使用指南)
- [API 文档](#api-文档)
- [数据库设计](#数据库设计)
- [配置说明](#配置说明)
- [生产部署](#生产部署)
- [常见问题](#常见问题)
- [许可证](#许可证)

---

## 系统概述

本系统面向交通管理、智能驾驶测试等场景，基于自训练的 YOLOv8 模型（`best.pt`），可识别 40+ 种交通标志。系统采用微服务架构，将用户认证与检测推理分离为独立服务，通过 JWT 实现无状态认证，通过 WebSocket 实现视频/摄像头实时帧推送。

### 核心能力

- **四种检测模式**: 单张图片、视频文件、摄像头实时流、批量文件处理
- **实时流式推送**: 视频/摄像头通过 WebSocket 实时传输标注帧（~8 FPS）
- **参数可调**: 置信度阈值、切割尺寸（Tile Size）、重叠比例、帧跳过率
- **设备切换**: 支持 CPU / GPU (CUDA) 在线切换
- **模型管理**: 模型热加载、自定义模型上传
- **数据持久化**: 所有检测任务和结果写入 SQLite 数据库
- **报告导出**: CSV / JSON 格式导出
- **权限控制**: admin / operator / viewer 三级角色
- **数据隔离**: 每个用户只能查看自己的检测数据

---

## 功能特性

| 功能模块 | 功能项 | 说明 |
|---------|--------|------|
| **检测** | 图片检测 | 上传单张图片，YOLOv8 推理并标注边界框，结果持久化 |
| | 视频实时检测 | 上传视频文件，逐帧检测并通过 WebSocket 流式推送 |
| | 摄像头检测 | 调用本地摄像头实时检测，WebSocket 双向控制 |
| | 批量处理 | 多文件上传批量检测 |
| **播放控制** | 暂停/恢复/Seek | 视频检测支持播放、暂停、进度拖拽 |
| | 播放速度 | 支持倍速播放 |
| **参数调节** | 置信度阈值 | 滑块实时调节，过滤低置信度目标 |
| | 切割尺寸 | 512-1280px 可选，适配大图检测 |
| | 重叠比例 | Tile 间重叠率调节 |
| | 帧跳过率 | 控制视频采样密度 |
| **模型管理** | 模型状态查看 | 当前加载模型、设备信息 |
| | 模型切换 | 在线加载不同 .pt 模型文件 |
| | 设备切换 | CPU / GPU (CUDA) 下拉选择 |
| | 模型上传 | 管理员可上传自定义模型 |
| **数据管理** | 检测历史记录 | 分页查询、按日期和类型筛选 |
| | 任务详情 | 查看单次检测的所有目标结果 |
| | 删除任务 | 级联删除任务及关联结果 |
| | 导出 CSV/JSON | 按时间范围或任务导出数据 |
| | 保存标注图 | Canvas 导出带标注的 PNG 图片 |
| **统计仪表板** | 实时统计卡片 | 检测总数、文件数、响应时间 |
| | 7天趋势图 | Chart.js 折线图展示每日检测量 |
| | 类型统计 | 按交通标志类别统计检测次数 |
| **用户认证** | 注册/登录 | JWT Token 认证，自动刷新 |
| | 密码修改 | 旧密码验证后更新 |
| | 退出登录 | Token 注销，清除会话 |
| **用户管理** | 用户列表 | 管理员查看、分页 |
| (管理员) | 角色修改 | 切换 admin/operator/viewer |
| | 启用/禁用 | 控制用户是否可登录 |
| | 删除用户 | 不可删除自己和最后一个管理员 |
| **安全** | 数据隔离 | 用户只能访问自己的检测数据 |
| | 文件安全 | Magic bytes 校验、大小限制、UUID 重命名 |
| | XSS 防护 | 前端 esc() 函数转义 |
| | 密码加密 | bcrypt 哈希存储 |
| | Token 脱敏 | 日志中 Token 自动截断 |

---

## 技术栈

### 后端

| 组件 | 技术 | 版本 | 用途 |
|------|------|------|------|
| Web 框架 | FastAPI | 0.115.0 | 异步 HTTP API |
| ASGI 服务器 | Uvicorn | 0.30.0 | 应用服务器 |
| WebSocket | websockets | 12.0 | 实时帧推送 |
| ORM | SQLAlchemy | 2.x | 数据库对象映射 |
| 数据库 | SQLite 3 | 内置 | WAL 模式，外键约束 |
| 认证 | PyJWT | 2.8+ | JWT 签发/验证 |
| 密码 | passlib + bcrypt | 1.7+ | 密码哈希 |
| HTTP 客户端 | httpx | 0.27+ | 开发模式反向代理 |
| 文件上传 | python-multipart | 0.0.9 | Multipart 表单处理 |

### 检测引擎

| 组件 | 技术 | 用途 |
|------|------|------|
| 检测模型 | YOLOv8 (ultralytics 8.3.0+) | 交通标志目标检测 |
| 深度学习 | PyTorch 2.0+ | 模型推理后端 |
| 计算机视觉 | OpenCV 4.10.0+ (headless) | 图像/视频处理 |
| 数值计算 | NumPy 1.24.0+ | 边界框变换、NMS |
| 图像处理 | Pillow 10.0.0+ | 图像格式转换 |

### 前端

| 组件 | 技术 | 用途 |
|------|------|------|
| 结构 | HTML5 | 语义化标记 |
| 样式 | CSS3 | 工业风 SCADA 暗色主题 |
| 逻辑 | Vanilla JavaScript | 无框架，原生实现 |
| 图表 | Chart.js 4.4.7 (CDN) | 仪表板趋势图 |
| 通信 | Fetch API + WebSocket | HTTP 请求 + 实时流 |

---

## 系统架构

```
┌─────────────────────────────────────────────────────────────┐
│                      Nginx Gateway (端口 80, 可选)           │
│              反向代理 / 静态文件 / WebSocket 升级              │
└───────────────┬──────────────────────────┬──────────────────┘
                │                          │
     ┌──────────▼───────────┐   ┌─────────▼──────────────────┐
     │   User Service       │   │   Detection Service         │
     │   端口 8001           │   │   端口 8000                  │
     │   FastAPI + SQLite   │   │   FastAPI + SQLite + YOLOv8 │
     │                      │   │                              │
     │  - 用户注册/登录      │   │  - 图片/视频/摄像头检测      │
     │  - JWT 签发与刷新     │   │  - 批量处理                 │
     │  - 密码修改          │   │  - WebSocket 实时推送        │
     │  - 用户管理 (Admin)   │   │  - 模型管理/设备切换         │
     │  - 会话管理          │   │  - 历史记录/统计/导出        │
     └──────────┬───────────┘   └─────────┬──────────────────┘
                │                          │
         ┌──────▼──────┐           ┌───────▼────────┐
         │  users.db   │           │ detections.db  │
         └─────────────┘           └────────────────┘

┌─────────────────────────────────────────────────────────────┐
│                      Frontend (Browser)                      │
│  login.html → 登录/注册    index.html → 检测主界面            │
│  auth.js → Token 管理      api.js → 统一请求封装              │
│  app.js → 业务逻辑         labels.js → 交通标志类别映射       │
└─────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────┐
│                    Shared Modules                            │
│  auth.py → JWT 认证核心    config.py → 统一配置              │
│  database.py → ORM 工厂    exceptions.py → 异常层次          │
│  logger.py → 日志管理      middleware.py → CORS/NoCache      │
└─────────────────────────────────────────────────────────────┘
```

### 请求流程

```
浏览器 → [Nginx:80 / 直接:8000] → Detection Service
                                   ├── HTTP API: 图片/批量检测
                                   ├── WebSocket: 视频/摄像头流
                                   └── 代理 → User Service (认证/用户管理)
```

- **开发模式**（默认）: Detection Service 内置 httpx 代理，前端通过端口 8000 访问所有 API
- **生产模式**: 设置 `WITH_GATEWAY=1`，由 Nginx 统一路由分发

---

## 项目结构

```
traffic_sign_web/
├── shared/                          # 共享模块（两个微服务共同引用）
│   ├── auth.py                      # JWT 签发/验证/依赖注入
│   ├── config.py                    # 统一配置（端口、密钥、DB 路径）
│   ├── database.py                  # SQLAlchemy Engine/Session 工厂
│   ├── exceptions.py                # 自定义异常类 + 全局处理器
│   ├── logger.py                    # 统一日志（RotatingFileHandler）
│   └── middleware.py                # CORS / NoCache 中间件
│
├── user_service/                    # 用户微服务（端口 8001）
│   ├── main.py                      # FastAPI 入口
│   ├── models.py                    # User + UserSession ORM 模型
│   ├── schemas.py                   # Pydantic 请求/响应模型
│   ├── crud.py                      # 数据库 CRUD 操作
│   └── routers/
│       ├── auth.py                  # 注册/登录/注销/刷新/修改密码
│       └── users.py                 # 用户管理（仅管理员）
│
├── detection_service/               # 检测微服务（端口 8000）
│   ├── main.py                      # FastAPI 入口 + 开发代理
│   ├── models.py                    # DetectionTask + DetectionResult
│   ├── schemas.py                   # Pydantic 模型
│   ├── crud.py                      # 检测数据 CRUD + 导出工具
│   ├── detector.py                  # TileDetector 切割检测器
│   ├── worker.py                    # VideoProcessThread / CameraProcessThread
│   └── routers/
│       ├── detect.py                # 图片/视频/摄像头/批量检测 API
│       ├── model_mgmt.py            # 模型加载/切换/上传
│       ├── history.py               # 历史数据查询/导出
│       └── stats.py                 # 兼容旧接口
│
├── frontend/                        # 前端
│   ├── templates/
│   │   ├── index.html               # 检测主页面（仪表板/检测/分析/历史）
│   │   └── login.html               # 登录/注册页
│   └── static/
│       ├── css/
│       │   ├── style.css            # 主页面样式（SCADA 暗色主题）
│       │   └── login.css            # 登录页样式
│       └── js/
│           ├── app.js               # 核心业务逻辑
│           ├── auth.js              # 认证模块（Token 管理）
│           ├── api.js               # 统一请求封装（自动注入 Token）
│           └── labels.js            # 交通标志类别中文名映射
│
├── gateway/                         # API 网关（可选）
│   └── nginx.conf                   # Nginx 反向代理配置
│
├── logs/                            # 日志目录（自动创建）
├── start_services.py                # 一键启动脚本
├── init_db.py                       # 数据库初始化/迁移脚本
├── requirements.txt                 # Python 依赖清单
└── README.md
```

---

## 环境要求

| 项目 | 要求 |
|------|------|
| **Python** | >= 3.9 |
| **操作系统** | Windows / Linux / macOS |
| **内存** | >= 4GB（GPU 推理建议 8GB+） |
| **磁盘** | >= 2GB（含模型文件和依赖） |
| **GPU（可选）** | NVIDIA GPU + CUDA 11.8+（加速推理） |
| **浏览器** | Chrome 90+ / Firefox 88+ / Edge 90+ |

---

## 快速启动

### 1. 克隆项目

```bash
git clone https://github.com/wzjames3-maker/TRAFFIC-SIGN-RECOGNITION-SYSTEM-BASED-ON-YOLO.git
cd TRAFFIC-SIGN-RECOGNITION-SYSTEM-BASED-ON-YOLO
```

### 2. 创建虚拟环境（推荐）

```bash
python -m venv venv

# Windows
venv\Scripts\activate

# Linux / macOS
source venv/bin/activate
```

### 3. 安装依赖

```bash
pip install -r requirements.txt
```

> **GPU 加速**: 如需使用 CUDA 加速推理，安装对应版本的 PyTorch:
> ```bash
> pip install torch torchvision --index-url https://download.pytorch.org/whl/cu118
> ```

### 4. 放置模型文件

将预训练的 YOLOv8 交通标志检测模型 `best.pt` 放到项目根目录：

```bash
# 示例
cp /path/to/best.pt .
```

> 模型文件不包含在此仓库中，需自行训练或从其他渠道获取。

### 5. 一键启动

```bash
python start_services.py
```

启动脚本将：
1. 自动运行 `init_db.py` 初始化数据库
2. 创建默认管理员账户（首次运行）
3. 启动 User Service（端口 8001）
4. 启动 Detection Service（端口 8000）
5. 等待健康检查通过
6. 自动打开浏览器访问 `http://127.0.0.1:8000/`

### 6. 登录系统

| 用户名 | 密码 | 角色 |
|--------|------|------|
| `admin` | `admin123` | admin |

> 首次登录后请立即修改默认密码。

---

## 使用指南

### 检测模式

#### 图片检测
1. 切换到「检测」页面
2. 拖拽或点击上传区域选择图片文件
3. 调节置信度阈值等参数
4. 点击「检测」按钮
5. 查看标注结果图和目标列表

#### 视频检测
1. 上传视频文件（支持 MP4/AVI/MOV，最大 500MB）
2. 系统通过 WebSocket 实时推送检测帧
3. 支持暂停/恢复/拖拽进度条
4. 检测完成后结果自动写入数据库

#### 摄像头检测
1. 选择摄像头设备
2. 点击「开始摄像头」
3. 实时查看检测标注流
4. 点击停止结束检测

#### 批量处理
1. 选择多张图片文件
2. 系统依次处理所有文件
3. 完成后在历史记录中查看

### 参数说明

| 参数 | 范围 | 默认值 | 说明 |
|------|------|--------|------|
| 置信度阈值 | 0.1 - 1.0 | 0.5 | 低于此值的目标将被过滤 |
| 切割尺寸 | 512 - 1280 px | 1024 | Tile 检测的分块大小 |
| 重叠比例 | 0 - 0.5 | 0.2 | 相邻 Tile 的重叠比例 |
| 帧跳过 | 1 - 10 | 自适应 | 视频处理时每 N 帧取一帧 |

### 数据导出

- **CSV 导出**: 历史记录页面选择时间范围，点击「导出 CSV」
- **JSON 导出**: 同上，点击「导出 JSON」
- **标注图保存**: 检测结果页面点击「保存结果图」，导出带边界框标注的 PNG

---

## API 文档

系统启动后可访问自动生成的 Swagger 文档：

- 检测服务: `http://127.0.0.1:8000/docs`
- 用户服务: `http://127.0.0.1:8001/docs`

### 用户服务 API（端口 8001）

| 方法 | 路径 | 说明 | 需认证 |
|------|------|------|--------|
| POST | `/api/auth/config` | 获取注册配置 | 否 |
| POST | `/api/auth/register` | 用户注册 | 否 |
| POST | `/api/auth/login` | 用户登录 | 否 |
| POST | `/api/auth/logout` | 注销会话 | 是 |
| POST | `/api/auth/refresh` | 刷新 Token | 是 |
| GET | `/api/auth/me` | 当前用户信息 | 是 |
| PUT | `/api/auth/password` | 修改密码 | 是 |
| GET | `/api/users` | 用户列表（分页） | admin |
| GET | `/api/users/{id}` | 用户详情 | admin |
| PUT | `/api/users/{id}` | 修改用户 | admin |
| DELETE | `/api/users/{id}` | 删除用户 | admin |

### 检测服务 API（端口 8000）

**所有检测接口均需 Bearer Token 认证**

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/detect/image` | 图片检测 |
| POST | `/api/detect/video/start` | 开始视频检测 |
| POST | `/api/detect/video/stop/{task_id}` | 停止视频检测 |
| WS | `/ws/video/{task_id}?token=xxx` | 视频帧 WebSocket |
| POST | `/api/detect/camera/start` | 启动摄像头检测 |
| POST | `/api/detect/camera/stop` | 停止摄像头 |
| WS | `/ws/camera?token=xxx` | 摄像头 WebSocket |
| POST | `/api/detect/batch` | 批量检测 |
| GET | `/api/model/status` | 模型状态 |
| POST | `/api/model/load` | 加载模型 |
| POST | `/api/model/device` | 切换设备 |
| POST | `/api/model/upload` | 上传模型 |
| GET | `/api/history/tasks` | 检测任务列表 |
| GET | `/api/history/tasks/{id}` | 任务详情 |
| DELETE | `/api/history/tasks/{id}` | 删除任务 |
| GET | `/api/history/stats` | 汇总统计 |
| GET | `/api/history/stats/by-class` | 按类别统计 |
| GET | `/api/history/dashboard` | 仪表板数据 |
| GET | `/api/history/export/csv` | 导出 CSV |
| GET | `/api/history/export/json` | 导出 JSON |

### 认证方式

所有需认证的接口通过 `Authorization` Header 传递 JWT Token:

```
Authorization: Bearer <access_token>
```

WebSocket 连接通过 URL 参数传递:

```
ws://127.0.0.1:8000/ws/video/{task_id}?token=<access_token>
```

### JWT Token 结构

```json
{
  "sub": "admin",
  "user_id": 1,
  "role": "admin",
  "jti": "uuid-token-id",
  "exp": 1715000000,
  "iat": 1714996400
}
```

- 算法: HS256
- 有效期: 120 分钟
- 前端在 Token 过期前 15 分钟自动刷新

---

## 数据库设计

### users.db — 用户服务

**users 表**

| 字段 | 类型 | 约束 | 说明 |
|------|------|------|------|
| id | INTEGER | PK | 用户 ID |
| username | VARCHAR(64) | UNIQUE, NOT NULL | 用户名 |
| hashed_password | VARCHAR(256) | NOT NULL | bcrypt 哈希密码 |
| email | VARCHAR(128) | UNIQUE | 邮箱 |
| role | VARCHAR(16) | DEFAULT 'operator' | 角色 |
| is_active | BOOLEAN | DEFAULT TRUE | 是否启用 |
| created_at | DATETIME | DEFAULT NOW | 创建时间 |
| last_login | DATETIME | | 最近登录 |

**user_sessions 表**

| 字段 | 类型 | 约束 | 说明 |
|------|------|------|------|
| id | INTEGER | PK | 会话 ID |
| user_id | INTEGER | FK(users.id) | 关联用户 |
| token_jti | VARCHAR(64) | UNIQUE | JWT ID |
| ip_address | VARCHAR(45) | | 登录 IP |
| created_at | DATETIME | DEFAULT NOW | 创建时间 |
| expires_at | DATETIME | NOT NULL | 过期时间 |
| is_revoked | BOOLEAN | DEFAULT FALSE | 是否注销 |

### detections.db — 检测服务

**detection_tasks 表**

| 字段 | 类型 | 约束 | 说明 |
|------|------|------|------|
| id | INTEGER | PK | 任务 ID |
| user_id | INTEGER | INDEX, NOT NULL | 操作用户 |
| task_type | VARCHAR(16) | NOT NULL | image/video/camera/batch |
| filename | VARCHAR(256) | | 原始文件名 |
| status | VARCHAR(16) | DEFAULT 'completed' | 任务状态 |
| total_detections | INTEGER | DEFAULT 0 | 检测目标数 |
| elapsed | FLOAT | | 耗时（秒） |
| device | VARCHAR(16) | DEFAULT 'cpu' | 使用设备 |
| confidence_threshold | FLOAT | DEFAULT 0.5 | 置信度 |
| created_at | DATETIME | INDEX | 创建时间 |

**detection_results 表**

| 字段 | 类型 | 约束 | 说明 |
|------|------|------|------|
| id | INTEGER | PK | 结果 ID |
| task_id | INTEGER | FK(tasks.id), INDEX | 所属任务 |
| class_name | VARCHAR(64) | INDEX | 标志类别 |
| confidence | FLOAT | NOT NULL | 置信度 |
| bbox_x1/y1/x2/y2 | FLOAT | NOT NULL | 边界框坐标 |
| frame_index | INTEGER | | 视频帧号 |

---

## 配置说明

所有配置项均支持环境变量覆盖，在 `shared/config.py` 中定义：

| 配置项 | 环境变量 | 默认值 | 说明 |
|--------|---------|--------|------|
| JWT 密钥 | `JWT_SECRET_KEY` | 自动生成并持久化到 `.jwt_secret` | HS256 签名密钥 |
| Token 有效期 | - | 120 分钟 | Access Token 过期时间 |
| 用户服务地址 | `USER_SERVICE_URL` | `http://127.0.0.1:8001` | User Service URL |
| 检测服务地址 | `DETECTION_SERVICE_URL` | `http://127.0.0.1:8000` | Detection Service URL |
| 图片大小限制 | - | 20 MB | 上传图片最大体积 |
| 视频大小限制 | - | 500 MB | 上传视频最大体积 |
| 日志级别 | `LOG_LEVEL` | `DEBUG` | DEBUG/INFO/WARNING/ERROR |
| 日志目录 | `LOG_DIR` | `logs` | 日志文件存储路径 |
| 网关模式 | `WITH_GATEWAY` | `0` | 设为 `1` 禁用内置代理 |
| 注册开关 | - | `True` | 是否允许新用户注册 |
| 视频超时 | - | 30 分钟 | 超时自动标记为 failed |

---

## 生产部署

### 使用 Nginx 网关

1. 设置环境变量 `WITH_GATEWAY=1` 禁用检测服务的内置代理
2. 配置 `gateway/nginx.conf`，修改静态文件路径为实际部署路径
3. 启动 Nginx 监听端口 80 作为统一入口

### 进程管理

推荐使用 `systemd`、`supervisor` 或 `PM2` 管理两个微服务进程：

```bash
# supervisor 示例
[program:user_service]
command=uvicorn user_service.main:app --host 127.0.0.1 --port 8001
directory=/path/to/traffic_sign_web

[program:detection_service]
command=uvicorn detection_service.main:app --host 127.0.0.1 --port 8000
directory=/path/to/traffic_sign_web
```

### 安全建议

- 使用 HTTPS（配置 SSL 证书）
- 修改默认管理员密码
- 设置强随机 `JWT_SECRET_KEY` 环境变量
- 限制 CORS `allow_origins` 为实际域名
- 定期备份 SQLite 数据库文件

---

## 常见问题

### Q: 模型文件 `best.pt` 从哪里获取？

A: `best.pt` 是自训练的 YOLOv8 交通标志检测模型，不包含在此仓库中。你可以：
- 使用 ultralytics 提供的预训练模型作为基础
- 使用自己的交通标志数据集训练（推荐使用 COCO 格式标注）
- 使用 `ultralytics` 的 `yolo train` 命令进行训练

### Q: GPU 推理报错 CUDA out of memory

A: 系统内置了 CUDA 内存管理，OOM 时会自动清理缓存。如频繁出现：
- 降低 Tile Size（如 512px）
- 减小 Batch Size
- 切换到 CPU 推理

### Q: 视频检测卡顿

A: 系统采用自适应跳帧策略（目标 ~8 FPS 输出），如仍卡顿：
- 增大帧跳过值
- 降低置信度阈值减少后处理开销
- 使用 GPU 加速

### Q: WebSocket 连接失败

A: 检查以下事项：
- 浏览器控制台确认 WebSocket URL 正确
- Token 是否有效（未过期）
- 如使用 Nginx，确认 WebSocket 升级配置正确

### Q: 数据库锁定错误

A: SQLite 已开启 WAL 模式以改善并发性能。如仍出现锁定：
- 确保没有长时间运行的数据库事务
- 考虑迁移到 PostgreSQL（生产高并发场景）

---

## 许可证

本项目仅供学习和研究使用。
