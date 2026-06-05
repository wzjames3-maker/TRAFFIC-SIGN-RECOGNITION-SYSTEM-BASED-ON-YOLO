# 交通标志智能检测系统 — 微服务化开发计划

## 一、架构总览

### 1.1 目标架构

```
                    ┌─────────────────────────────────┐
                    │         Nginx (端口 80)          │
                    │     API Gateway / 静态文件        │
                    │         (可选, 阶段 9)            │
                    └──────────┬──────────┬────────────┘
                               │          │
              ┌────────────────┘          └────────────────┐
              ▼                                            ▼
   ┌──────────────────────┐                  ┌──────────────────────┐
   │   User Service       │                  │  Detection Service   │
   │   端口 8001          │    JWT 共享密钥    │  端口 8000           │
   │   FastAPI + SQLite   │◄────────────────│  FastAPI + SQLite    │
   │   users.db           │                  │  detections.db       │
   │                      │                  │                      │
   │  - 用户注册/登录       │                  │  - 图片/视频/摄像头    │
   │  - JWT 签发与刷新      │                  │  - 批量检测           │
   │  - 密码修改           │                  │  - 检测日志持久化      │
   │  - 用户管理 (管理员)   │                  │  - 历史统计查询        │
   │  - 在线会话管理        │                  │  - 文件上传安全校验    │
   └──────────────────────┘                  └──────────────────────┘
              │                                            │
              ▼                                            ▼
        ┌───────────┐                              ┌───────────┐
        │ users.db  │                              │detects.db │
        └───────────┘                              └───────────┘


   ┌──────────────────────────────────────────────────────────────┐
   │                        Frontend                              │
   │  login.html → 登录/注册                                      │
   │  index.html → 检测主页面 (检测视图/日志/历史记录/用户管理)     │
   │  auth.js → 认证状态管理                                      │
   │  api.js → 统一请求封装, 自动注入 Token, 401 拦截             │
   └──────────────────────────────────────────────────────────────┘
```

### 1.2 最终项目目录

```
traffic_sign_web/
├── shared/                          # 共享模块 (两个服务共同引用)
│   ├── __init__.py
│   ├── config.py                    # 统一配置 (端口、密钥、DB路径)
│   ├── database.py                  # SQLAlchemy Base + Session 工厂
│   ├── auth.py                      # JWT 签发/验证/依赖注入
│   ├── logger.py                    # 统一日志配置 (RotatingFileHandler)
│   ├── exceptions.py                # 自定义异常类
│   └── middleware.py                # CORS、NoCache 等公共中间件
│
├── user_service/                    # 用户微服务 (端口 8001)
│   ├── main.py                      # FastAPI 入口
│   ├── models.py                    # User, UserSession ORM 模型
│   ├── schemas.py                   # Pydantic 请求/响应模型
│   ├── crud.py                      # 数据库 CRUD 操作
│   ├── routers/
│   │   ├── __init__.py
│   │   ├── auth.py                  # POST /api/auth/register, /login, /logout, /password
│   │   └── users.py                 # GET/PUT/DELETE /api/users/...
│   └── users.db                     # SQLite 数据库文件 (自动生成)
│
├── detection_service/               # 检测微服务 (端口 8000)
│   ├── main.py                      # FastAPI 入口 (重构自 backend/main.py)
│   ├── models.py                    # DetectionTask, DetectionResult 模型
│   ├── schemas.py                   # Pydantic 模型
│   ├── crud.py                      # 检测数据 CRUD
│   ├── detector.py                  # TileDetector 类 (原样迁移)
│   ├── routers/
│   │   ├── __init__.py
│   │   ├── detect.py                # 图片/视频/摄像头/批量检测 API
│   │   ├── model_mgmt.py            # 模型加载/切换/上传
│   │   ├── history.py               # 历史检测记录查询
│   │   └── stats.py                 # 统计报表 API
│   ├── worker.py                    # VideoProcessThread / CameraProcessThread
│   ├── detections.db                # SQLite 数据库文件 (自动生成)
│   ├── uploads/
│   └── temp/
│
├── gateway/                         # API 网关 (阶段 9, 可选)
│   └── nginx.conf                   # Nginx 反向代理配置
│
├── frontend/                        # 前端
│   ├── templates/
│   │   ├── index.html               # 检测主页面 (需添加 token 注入 + 历史/管理 tab)
│   │   └── login.html               # 新增：登录/注册页
│   └── static/
│       ├── css/
│       │   ├── style.css            # 检测页面样式
│       │   └── login.css            # 新增：登录页样式
│       └── js/
│           ├── app.js               # 检测逻辑 (需添加 token 注入)
│           ├── auth.js              # 新增：认证模块
│           └── api.js               # 新增：统一请求封装 (自动带 token)
│
├── start_services.py                # 一键启动脚本 (启动两个服务)
├── requirements.txt                 # 更新后的依赖
├── init_db.py                       # 数据库初始化/迁移脚本
└── backend/                         # 旧目录 (迁移完成后删除)
```

### 1.3 技术选型

| 组件 | 技术 | 版本 | 用途 |
|------|------|------|------|
| Web 框架 | FastAPI | 0.115.0 | 两个微服务均使用 |
| ORM | SQLAlchemy | 2.x | 数据库映射 |
| 数据库 | SQLite 3 (WAL 模式) | 内置 | 每服务独立 DB 文件 |
| 认证 | JWT (PyJWT) | 2.x | 无状态令牌认证 |
| 密码加密 | passlib + bcrypt | - | 密码哈希存储 |
| 网关 | Nginx | - | 反向代理 + 静态文件 (可选) |
| 进程管理 | Python subprocess | 内置 | 一键启动多服务 |

---

## 二、数据库设计

### 2.1 users.db — 用户服务数据库

#### users 表

| 字段 | 类型 | 约束 | 说明 |
|------|------|------|------|
| id | INTEGER | PK, AUTOINCREMENT | 用户 ID |
| username | VARCHAR(64) | UNIQUE, NOT NULL | 用户名 |
| hashed_password | VARCHAR(256) | NOT NULL | bcrypt 哈希密码 |
| email | VARCHAR(128) | UNIQUE, NULLABLE | 邮箱 |
| role | VARCHAR(16) | DEFAULT 'operator' | 角色: admin/operator/viewer |
| is_active | BOOLEAN | DEFAULT TRUE | 是否启用 |
| created_at | DATETIME | DEFAULT NOW() | 创建时间 |
| last_login | DATETIME | NULLABLE | 最近登录时间 |

#### user_sessions 表

| 字段 | 类型 | 约束 | 说明 |
|------|------|------|------|
| id | INTEGER | PK, AUTOINCREMENT | 会话 ID |
| user_id | INTEGER | FK(users.id), NOT NULL | 关联用户 |
| token_jti | VARCHAR(64) | UNIQUE, NOT NULL | JWT ID (用于注销) |
| ip_address | VARCHAR(45) | NULLABLE | 登录 IP |
| user_agent | VARCHAR(256) | NULLABLE | 浏览器 UA |
| created_at | DATETIME | DEFAULT NOW() | 创建时间 |
| expires_at | DATETIME | NOT NULL | 过期时间 |
| is_revoked | BOOLEAN | DEFAULT FALSE | 是否已注销 |

### 2.2 detections.db — 检测服务数据库

#### detection_tasks 表 (检测任务)

| 字段 | 类型 | 约束 | 说明 |
|------|------|------|------|
| id | INTEGER | PK, AUTOINCREMENT | 任务 ID |
| user_id | INTEGER | NOT NULL, INDEX | 操作用户 ID (来自 JWT) |
| task_type | VARCHAR(16) | NOT NULL | 类型: image/video/camera/batch |
| filename | VARCHAR(256) | NULLABLE | 原始文件名 |
| source_path | VARCHAR(512) | NULLABLE | 存储路径 |
| status | VARCHAR(16) | DEFAULT 'completed' | pending/processing/completed/failed |
| total_detections | INTEGER | DEFAULT 0 | 检测目标总数 |
| elapsed | FLOAT | NULLABLE | 处理耗时 (秒) |
| device | VARCHAR(16) | DEFAULT 'cpu' | 使用设备 |
| confidence_threshold | FLOAT | DEFAULT 0.5 | 置信度阈值 |
| error_message | TEXT | NULLABLE | 失败原因 (status='failed' 时) |
| created_at | DATETIME | DEFAULT NOW(), INDEX | 创建时间 |

#### detection_results 表 (检测结果明细)

| 字段 | 类型 | 约束 | 说明 |
|------|------|------|------|
| id | INTEGER | PK, AUTOINCREMENT | 结果 ID |
| task_id | INTEGER | FK(detection_tasks.id), NOT NULL, INDEX | 所属任务 |
| class_name | VARCHAR(64) | NOT NULL, INDEX | 交通标志类别名 |
| confidence | FLOAT | NOT NULL | 置信度 |
| bbox_x1 | FLOAT | NOT NULL | 边界框 x1 |
| bbox_y1 | FLOAT | NOT NULL | 边界框 y1 |
| bbox_x2 | FLOAT | NOT NULL | 边界框 x2 |
| bbox_y2 | FLOAT | NOT NULL | 边界框 y2 |
| frame_index | INTEGER | NULLABLE | 视频帧号 (图片为 NULL) |
| created_at | DATETIME | DEFAULT NOW() | 创建时间 |

> **说明**: 统计功能直接从 `detection_tasks` + `detection_results` 聚合查询, 不设独立统计表。对于本项目数据量级, 实时聚合已足够。

---

## 三、接口设计

### 3.1 User Service API (端口 8001)

#### 认证接口

| 方法 | 路径 | 说明 | 需认证 | Body |
|------|------|------|--------|------|
| POST | /api/auth/register | 用户注册 | 否 | {username, password, email} |
| POST | /api/auth/login | 用户登录 | 否 | {username, password} → 返回 JWT |
| POST | /api/auth/logout | 注销当前会话 | 是 | 无 (从 header 取 token) |
| POST | /api/auth/refresh | 刷新 Token | 是 | 无 → 返回新 JWT |
| GET  | /api/auth/me | 获取当前用户信息 | 是 | 无 |
| PUT  | /api/auth/password | 修改自己的密码 | 是 | {old_password, new_password} |

#### 用户管理接口 (仅管理员)

| 方法 | 路径 | 说明 | 需认证 |
|------|------|------|--------|
| GET | /api/users | 用户列表 (分页) | admin |
| GET | /api/users/{id} | 用户详情 | admin |
| PUT | /api/users/{id} | 修改用户 (角色/启用) | admin |
| DELETE | /api/users/{id} | 删除用户 | admin |
| GET | /api/users/online | 在线用户列表 | admin |

#### JWT Token 结构

```json
{
  "sub": "admin",           // 用户名
  "user_id": 1,             // 用户 ID
  "role": "admin",          // 角色
  "jti": "uuid-xxx",        // Token 唯一 ID
  "exp": 1715000000,        // 过期时间
  "iat": 1714996400         // 签发时间
}
```

- Access Token 有效期: 2 小时
- 使用 HS256 算法
- 密钥: 从 shared/config.py 读取

### 3.2 Detection Service API (端口 8000)

**所有接口均需 Bearer Token 认证**

#### 检测接口 (重构, 添加持久化)

| 方法 | 路径 | 说明 | 变更 |
|------|------|------|------|
| POST | /api/detect/image | 图片检测 | 结果写入 DB |
| POST | /api/detect/video/start | 开始视频检测 | 创建 task 记录 |
| POST | /api/detect/video/stop/{id} | 停止视频检测 | 更新 task 状态 |
| POST | /api/detect/camera/start | 启动摄像头 | 创建 task 记录 |
| POST | /api/detect/camera/stop | 停止摄像头 | 更新 task 状态 |
| POST | /api/detect/batch | 批量检测 | 结果写入 DB |
| WS   | /ws/video/{task_id}?token=xxx | 视频 WebSocket | 需传 token |
| WS   | /ws/camera?token=xxx | 摄像头 WebSocket | 需传 token |

#### 模型管理接口

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | /api/model/status | 模型状态 |
| POST | /api/model/load | 加载模型 |
| POST | /api/model/device | 切换设备 |
| POST | /api/model/upload | 上传模型 |

#### 历史数据接口 (新增)

| 方法 | 路径 | 说明 | 参数 |
|------|------|------|------|
| GET | /api/history/tasks | 检测任务列表 (仅当前用户) | ?page=&size=&type=&date= |
| GET | /api/history/tasks/{id} | 任务详情+结果 | 无 |
| GET | /api/history/stats | 汇总统计 (当前用户) | ?start_date=&end_date= |
| GET | /api/history/stats/by-class | 按类别统计 (当前用户) | ?start_date=&end_date= |
| GET | /api/history/export/csv | 导出 CSV | ?task_id=&start_date=&end_date= |
| GET | /api/history/export/json | 导出 JSON | 同上 |
| DELETE | /api/history/tasks/{id} | 删除任务 | 无 |

#### 旧接口 (保留兼容, 标记废弃)

| 方法 | 路径 | 说明 | 变更 |
|------|------|------|------|
| GET | /api/stats | 会话统计 | 迁移为 DB 查询, 保留兼容 |
| GET | /api/log | 检测日志 | 迁移为 DB 查询, 保留兼容 |
| POST | /api/clear | 清空结果 | 改为清空当前用户数据 |

### 3.3 API Gateway (Nginx, 端口 80) — 阶段 9 可选

```
/                        → detection_service (前端页面)
/static/*                → 本地文件 (前端资源)
/api/auth/*              → user_service
/api/users/*             → user_service
/api/detect/*            → detection_service
/api/model/*             → detection_service
/api/history/*           → detection_service
/ws/*                    → detection_service (WebSocket 升级)
```

---

## 四、开发阶段与详细步骤

### 阶段 0: 项目基础搭建 (0.5 天)

**目标**: 建立目录结构, 安装依赖, 验证环境

**步骤**:

0.1 创建目录结构
   - 创建 `shared/`、`user_service/`、`user_service/routers/`、`detection_service/`、`detection_service/routers/`、`gateway/`
   - 各目录添加 `__init__.py`

0.2 更新 requirements.txt
   - 新增: `sqlalchemy>=2.0`, `pyjwt>=2.8`, `passlib[bcrypt]>=1.7`
   - 保留原有全部依赖

0.3 创建 shared/config.py
   - `JWT_SECRET_KEY`: `secrets.token_hex(32)` 随机生成, 支持环境变量覆盖
   - `JWT_ALGORITHM = "HS256"`
   - `JWT_EXPIRE_MINUTES = 120`
   - `USER_SERVICE_URL = "http://127.0.0.1:8001"`
   - `DETECTION_SERVICE_URL = "http://127.0.0.1:8000"`
   - `USER_DB_PATH = "sqlite:///user_service/users.db"`
   - `DETECTION_DB_PATH = "sqlite:///detection_service/detections.db"`
   - `MAX_IMAGE_SIZE = 20 * 1024 * 1024` (20MB)
   - `MAX_VIDEO_SIZE = 500 * 1024 * 1024` (500MB)

0.4 创建 shared/database.py
   - SQLAlchemy Engine 工厂函数 `get_engine(db_url)`, 启用 WAL 模式和外键约束:
     ```python
     def get_engine(db_url):
         engine = create_engine(db_url, connect_args={"check_same_thread": False})
         @event.listens_for(engine, "connect")
         def set_sqlite_pragma(dbapi_conn, _):
             cursor = dbapi_conn.cursor()
             cursor.execute("PRAGMA journal_mode=WAL")
             cursor.execute("PRAGMA foreign_keys=ON")
             cursor.close()
         return engine
     ```
   - SessionLocal 工厂函数
   - Base = declarative_base()

0.5 验证
   - `pip install -r requirements.txt` 成功
   - `python -c "from shared.config import *"` 无报错

**验证点**: 目录结构完整, 依赖安装无报错

---

### 阶段 1: 共享认证模块 (1 天)

**目标**: 实现 JWT 签发/验证/依赖注入, 两个服务均可引用

**步骤**:

1.1 创建 shared/auth.py — 核心认证逻辑
   - `create_access_token(data: dict) -> str`: 签发 JWT, 注入 sub/user_id/role/jti/exp
   - `decode_token(token: str) -> dict`: 验证并解码 JWT, 校验签名与过期时间, 返回 payload dict; 签名无效或过期抛出 HTTPException(401)
   - `get_current_user(authorization: Header)`: FastAPI Depends 依赖注入
     - 解析 `Authorization: Bearer <token>` header
     - 调用 `decode_token` 验证
     - 返回用户信息 dict `{user_id, username, role}`
   - `require_role(*roles)`: 角色权限依赖注入工厂
     - 返回一个 Depends 函数, 检查 `current_user["role"] in roles`, 不满足抛 403

1.2 创建 shared/middleware.py — 公共中间件
   - `NoCacheStaticMiddleware`: 禁用静态文件缓存 (从原 backend/main.py 迁移)
   - CORS 配置工厂函数 `setup_cors(app)`

1.3 单元验证
   - 手动测试: `create_access_token({"sub":"test","user_id":1,"role":"admin"})` → 返回 JWT 字符串
   - 手动测试: `decode_token(token)` → 返回原始数据
   - 手动测试: 过期 token → 抛出异常

**验证点**: JWT 能正确签发和解码, 过期 token 被拒绝

---

### 阶段 2: User Service 开发 (2 天)

**目标**: 完整的用户注册/登录/密码修改/管理微服务

**步骤**:

2.1 创建 user_service/models.py — 数据库模型
   - `User` 模型 (对应 users 表)
   - `UserSession` 模型 (对应 user_sessions 表)
   - relationship: User.sessions

2.2 创建 user_service/schemas.py — Pydantic 请求响应模型
   - `RegisterRequest`: username (min 3, max 64), password (min 6), email (optional)
   - `LoginRequest`: username, password
   - `LoginResponse`: access_token, token_type="bearer", user_info
   - `UserResponse`: id, username, email, role, is_active, created_at, last_login
   - `UserUpdateRequest`: email, role, is_active
   - `PasswordChangeRequest`: old_password, new_password (min 6)

2.3 创建 user_service/crud.py — 数据库操作
   - `get_user_by_username(db, username)` → User or None
   - `get_user_by_id(db, user_id)` → User or None
   - `create_user(db, username, password, email, role)` → User
   - `verify_password(plain, hashed)` → bool
   - `hash_password(plain)` → str (bcrypt)
   - `update_last_login(db, user_id)`
   - `change_password(db, user_id, old_password, new_password)` → bool
     - 先验证旧密码, 通过后哈希新密码并更新
   - `create_session(db, user_id, jti, ip, ua, expires_at)` → UserSession
   - `revoke_session(db, jti)` → bool
   - `get_active_sessions(db, user_id)` → list
   - `cleanup_expired_sessions(db)`: 删除 `expires_at < now()` 或 `is_revoked=True` 的记录
     - 在登录接口中顺带调用, 避免表无限膨胀
   - `list_users(db, page, size, keyword)` → (list, total)
   - `update_user(db, user_id, data)` → User
   - `delete_user(db, user_id)` → bool

2.4 创建 user_service/routers/auth.py — 认证路由
   - `POST /api/auth/register`
     - 校验请求体 (Pydantic 自动)
     - 检查用户名是否已存在 → 409
     - 检查是否是第一个用户 → 自动设为 admin
     - 哈希密码, 写入 DB
     - 返回用户信息 (不含密码)
   - `POST /api/auth/login`
     - 查询用户 → 401 "用户名或密码错误"
     - 验证密码 → 401 "用户名或密码错误"
     - 检查 is_active → 403 "账户已禁用"
     - 签发 JWT (含 user_id, role, jti)
     - 调用 `cleanup_expired_sessions()` 清理过期会话
     - 创建 session 记录
     - 更新 last_login
     - 返回 {access_token, token_type, user_info}
   - `POST /api/auth/logout` (需认证)
     - 从 JWT 取 jti, 标记 session 为 revoked
   - `POST /api/auth/refresh` (需认证)
     - 签发新 JWT, 撤销旧 session, 创建新 session
   - `GET /api/auth/me` (需认证)
     - 从 DB 查询最新用户信息 (非 JWT 缓存)
     - 返回当前用户完整信息
   - `PUT /api/auth/password` (需认证)
     - 请求体: {old_password, new_password}
     - 调用 `change_password()`
     - 旧密码错误 → 400
     - 成功后撤销所有旧 session, 要求重新登录

2.5 创建 user_service/routers/users.py — 用户管理路由
   - `GET /api/users` (admin only)
     - 分页查询, 支持 ?page=1&size=20&keyword=xxx
   - `GET /api/users/{id}` (admin only)
   - `PUT /api/users/{id}` (admin only)
     - 可修改 role, is_active, email
     - 不能修改自己的 role (防止锁死)
   - `DELETE /api/users/{id}` (admin only)
     - 不能删除自己
     - 不能删除最后一个 admin
   - `GET /api/users/online` (admin only)
     - 查询未过期且未撤销的 session 关联的用户

2.6 创建 user_service/main.py — 服务入口
   - 初始化 DB Engine + 建表 (create_all)
   - 挂载 routers
   - 添加 CORS / NoCache 中间件
   - 添加健康检查 `GET /health`
   - uvicorn 启动: host=127.0.0.1, port=8001

2.7 验证
   - 启动 user_service: `python -m user_service.main`
   - 测试注册: `curl -X POST http://localhost:8001/api/auth/register -H "Content-Type: application/json" -d '{"username":"admin","password":"123456"}'`
   - 测试登录: 获取 JWT token
   - 测试修改密码: 带 token 请求 PUT /api/auth/password
   - 测试用户列表: 带 Bearer token 请求

**验证点**: 注册→登录→修改密码→用户列表 全流程通过

---

### 阶段 3: 检测服务数据库层 (1 天)

**目标**: 为检测服务添加 SQLite 持久化能力

**步骤**:

3.1 创建 detection_service/models.py — 数据库模型
   - `DetectionTask` 模型 (对应 detection_tasks 表)
     - 添加 `Index("ix_task_user_created", "user_id", "created_at")` 复合索引
     - `error_message` 字段: TEXT NULLABLE, 任务失败时记录异常信息
   - `DetectionResult` 模型 (对应 detection_results 表)
   - relationship: Task.results (lazy="select")

3.2 创建 detection_service/schemas.py — Pydantic 模型
   - `DetectionResultSchema`: class_name, confidence, bbox (list of 4 floats), frame_index
   - `TaskResponse`: task 全部字段 + results 列表
   - `TaskListItem`: task 基本字段 (不含 results, 用于列表)
   - `StatsResponse`: total_files, total_detections, type_counts, date_range
   - `ClassStatsItem`: class_name, count, percentage
   - `HistoryQueryParams`: page, size, type, start_date, end_date

3.3 创建 detection_service/crud.py — 数据库操作
   - `create_task(db, user_id, task_type, filename, ...)` → DetectionTask
   - `add_detection_results(db, task_id, results_list)`: **批量写入**检测结果
     - 使用 `db.bulk_save_objects()` 或 `db.execute(insert(...))` 一次写入
     - 参数 results_list 为 dict 列表, 避免逐条 commit
   - `complete_task(db, task_id, total_detections, elapsed)`: 更新任务完成状态
   - `get_tasks(db, user_id, page, size, type_filter, date_filter)` → (list, total)
     - 默认按 created_at DESC 排序
   - `get_task_detail(db, task_id)` → DetectionTask with results
   - `get_stats(db, user_id, start_date, end_date)` → StatsResponse
     - 从 detection_tasks 聚合: `COUNT(*)`, `SUM(total_detections)`
   - `get_class_stats(db, user_id, start_date, end_date)` → list[ClassStatsItem]
     - 从 detection_results JOIN detection_tasks 按 class_name GROUP BY
   - `delete_task(db, task_id)` → bool (级联删除关联的 results)
   - `export_tasks_csv(db, user_id, task_id)` → generator (逐行 yield)
   - `export_tasks_json(db, user_id, task_id)` → dict

3.4 创建 init_db.py — 数据库初始化
   - 检查并创建 users.db 和 detections.db (create_all)
   - 创建默认管理员账户 (admin/admin123)
   - **数据库迁移**: 检查现有表是否缺少列, 缺少则 `ALTER TABLE ADD COLUMN`
     - 对比 models 定义与 PRAGMA table_info, 自动补齐缺失列
     - 第一版够用, 后续复杂变更再引入 Alembic
   - 输出初始化结果

3.5 验证
   - 运行 `python init_db.py` → 两个 DB 文件创建成功
   - SQLite 工具检查表结构正确, 索引存在

**验证点**: 两个数据库文件生成, 表结构符合设计, 默认管理员可登录

---

### 阶段 4: 检测服务重构 + 启动脚本 (2 天)

**目标**: 将原 main.py 拆分为微服务结构, 添加认证, 数据持久化, 一键启动

**步骤**:

4.1 创建 detection_service/detector.py — 检测核心 (迁移)
   - 从原 backend/main.py 提取 `TileDetector` 类 (约 140 行)
   - 代码零修改, 原样迁移

4.2 创建 detection_service/worker.py — 视频/摄像头线程 (迁移+改造)
   - 从原 backend/main.py 提取 `VideoProcessThread` 和 `CameraProcessThread`
   - **关键改造: 内存缓冲 + 批量写入** (避免逐帧 DB 写入拖慢实时流)
     - 在线程中维护 `self._result_buffer: list = []`
     - 每帧检测后将结果 append 到 buffer, 实时仍通过 WebSocket 推送
     - 每累积 50 条结果 **或** 视频结束时, 调用 `add_detection_results()` 批量写入
     - 线程结束时 flush 剩余 buffer 并调用 `complete_task()`
   - 构造函数接收 `db_session_factory` (非单个 session, 避免跨线程问题)
     - 每次批量写入时新建 session, 写完关闭
   - 构造函数接收 `user_id` 和 `task_id`
   - **异常处理**: 线程 `_run_sync` 中 `try/except` 捕获所有异常:
     - 发生异常时调用 `fail_task(db, task_id, error_message)` 更新 task status='failed' 并写入 `error_message` 字段
     - 异常仍通过 WebSocket 推送 `{"type": "error", "message": "..."}` 给前端
     - 确保 `cap.release()` 在 finally 中执行, 避免资源泄漏

4.3 创建 detection_service/crud.py 补充 — 失败处理
   - `fail_task(db, task_id, error_message)`: 更新 task status='failed', 写入 error_message
   - 视频/摄像头线程启动后, 若 30 分钟内 task 仍为 'processing', 由定时任务自动标记为 'failed' (超时机制)

4.4 创建 detection_service/routers/detect.py — 检测路由 (重构)
   - 从原 backend/main.py 迁移所有检测 API
   - 每个接口添加 `current_user = Depends(get_current_user)` 依赖
   - `POST /api/detect/image`:
     - **文件安全校验**: 检查 Content-Length ≤ MAX_IMAGE_SIZE, 检查文件头 magic bytes
     - 创建 DetectionTask (user_id 来自 JWT)
     - 执行检测
     - 调用 `add_detection_results()` 写入结果
     - 调用 `complete_task()` 更新状态
     - 返回格式不变 (兼容前端): {image, detections, count, elapsed, filename}
   - `POST /api/detect/video/start`:
     - **文件安全校验**: 检查大小 ≤ MAX_VIDEO_SIZE
     - 创建 DetectionTask (status="processing")
     - 启动 VideoProcessThread (传入 db_session_factory, user_id, task_id)
     - 返回 {task_id, filename}
   - WebSocket 端点:
     - `ws/video/{task_id}?token=xxx`: 从 query param 获取 token, 调用 `decode_token` 验证
     - `ws/camera?token=xxx`: 同上
     - 验证失败: 返回 4001 close code 并关闭连接

4.5 创建 detection_service/routers/model_mgmt.py — 模型管理路由
   - 迁移 `/api/model/*` 端点
   - 添加认证依赖
   - 逻辑不变

4.6 创建 detection_service/routers/history.py — 历史数据路由 (新)
   - `GET /api/history/tasks` — 分页查询当前用户的检测任务 (user_id 过滤)
   - `GET /api/history/tasks/{id}` — 获取任务详情 (含检测结果), 验证 user_id 匹配
   - `DELETE /api/history/tasks/{id}` — 删除任务 (级联 results), 验证 user_id 匹配
   - `GET /api/history/stats` — 按日期范围统计当前用户数据
   - `GET /api/history/stats/by-class` — 按类别统计当前用户数据
   - `GET /api/history/export/csv` — 导出 CSV
   - `GET /api/history/export/json` — 导出 JSON
   - **数据隔离**: 所有查询强制 `WHERE user_id = current_user["user_id"]`, 普通用户不能访问他人数据

4.7 创建 detection_service/routers/stats.py — 兼容旧接口
   - `GET /api/stats` — 从 DB 查询当前用户数据, 保持返回格式兼容
   - `GET /api/log` — 从 DB 查询当前用户数据, 保持返回格式兼容
   - `POST /api/clear` — 清空当前用户的检测数据

4.8 创建 detection_service/main.py — 服务入口
   - 初始化 DB Engine + 建表
   - 创建 AppState 实例
   - 挂载所有 routers
   - 挂载静态文件和前端模板
   - 添加 CORS / NoCache 中间件
   - 添加健康检查 `GET /health`
   - startup 事件: 加载模型
   - shutdown 事件: 停止所有运行中的 video/camera 任务
   - **开发模式代理**: 当未配置 Nginx 时, 添加 `/api/auth/*` 和 `/api/users/*` 的反向代理到 user_service (通过 httpx 或 aiohttp), 使前端可通过单一端口 8000 访问所有 API
     - 通过环境变量 `WITH_GATEWAY=1` 或配置项控制是否启用代理
     - 有 Nginx 时代理自动跳过 (Nginx 直接路由)
   - uvicorn 启动: host=127.0.0.1, port=8000

4.9 创建 start_services.py — 一键启动脚本 (在此阶段创建, 便于验证)
   - 启动前自动调用 init_db.py
   - 使用 subprocess.Popen 启动两个 uvicorn 进程
   - 实时输出两个服务的日志 (带 [user] / [detect] 前缀区分)
   - 捕获 KeyboardInterrupt, 优雅关闭所有子进程

4.10 验证
   - 运行 `python start_services.py` → 两个服务启动
   - 先登录获取 token
   - 用 token 调用图片检测 → 结果写入 DB
   - 重启服务 → 历史数据仍在
   - 视频检测 → 实时推送正常, DB 批量写入

**验证点**: 检测功能正常, 数据持久化成功, 无 token 请求被 401 拒绝, 一键启动正常

---

### 阶段 5: 前端登录页 (1 天)

**目标**: 添加独立登录/注册页面, 所有 API 自动携带 Token

**步骤**:

5.1 创建 frontend/templates/login.html — 登录页
   - 左右分栏: 左侧品牌介绍, 右侧表单
   - 登录表单: 用户名 + 密码 + 登录按钮
   - 注册表单: 用户名 + 密码 + 确认密码 + 邮箱(可选) + 注册按钮
   - 登录/注册 Tab 切换
   - 错误提示区域
   - 与主页面相同的工业风格配色

5.2 创建 frontend/static/css/login.css — 登录页样式
   - 与主站一致的工业 SCADA 风格
   - 居中卡片式布局
   - 表单输入框样式
   - 按钮样式
   - 错误/成功消息样式

5.3 创建 frontend/static/js/auth.js — 认证前端模块
   - `handleLogin()`: POST /api/auth/login, 存储 token 到 sessionStorage
   - `handleRegister()`: POST /api/auth/register, 成功后切换到登录 Tab
   - `logout()`: POST /api/auth/logout, 清除 token, 跳转登录页
   - `getToken()`: 从 sessionStorage 获取 token
   - `isAuthenticated()`: 检查 token 是否存在且未过期 (解析 JWT exp 字段)
   - `getUserInfo()`: GET /api/auth/me, 获取用户信息
   - `changePassword(oldPw, newPw)`: PUT /api/auth/password
   - 页面加载时检查认证状态, 未登录跳转登录页

5.4 创建 frontend/static/js/api.js — 统一请求封装
   - `apiRequest(url, options)`: 自动注入 `Authorization: Bearer <token>` header
   - 拦截 401 响应: 清除 token, 自动跳转登录页
   - 封装 GET/POST/PUT/DELETE 快捷方法
   - `createWebSocket(path)`: 返回 WebSocket, URL 自动附带 `?token=xxx`

5.5 修改 frontend/templates/index.html
   - `<head>` 中引入 auth.js 和 api.js
   - 顶栏添加用户名显示: `<span id="user-display">admin</span>`
   - 顶栏添加退出按钮
   - 页面加载时调用 `isAuthenticated()` 检查, 未登录跳转 `/login`
   - 页面加载时调用 `getUserInfo()` 填充用户名

5.6 修改 frontend/static/js/app.js
   - 将所有 `fetch(url)` 调用替换为 `apiRequest(url, options)`
   - 将 WebSocket URL 附带 `?token=xxx` (通过 `createWebSocket()`)
   - 添加退出按钮事件绑定: `onclick="logout()"`

5.7 修改 detection_service/main.py
   - 添加 `GET /login` 路由 → 返回 login.html
   - 添加根路由重定向: `GET /` → 如果未登录跳转 `/login`, 已登录返回 index.html

5.8 验证
   - 访问 http://127.0.0.1:8000 → 自动跳转到 /login
   - 登录成功 → 跳转到检测页面, 顶栏显示用户名
   - API 请求自动携带 token
   - 直接访问检测页面 (未登录) → 重定向到登录页
   - 退出 → 清除 token, 跳转登录页
   - token 过期 → 401 拦截, 自动跳转登录页

**验证点**: 完整登录→检测→退出流程, 未登录不可访问检测页面

---

### 阶段 6: 旧代码清理 (0.25 天)

**目标**: 确认所有功能迁移完毕，删除旧 `backend/` 目录和 `traffic_sign_app.py`，更新 README

**步骤**:

6.1 确认 backend/main.py 全部功能已在 detection_service/ 中实现
   - 对照 README.md 功能对照表逐项验证
   - 图片检测 / 视频检测 / 摄像头 / 批量处理 / 模型管理 / 统计日志 全部可用

6.2 删除旧目录
   - 删除 `backend/` 目录
   - 删除 `traffic_sign_app.py` (PyQt5 桌面版)

6.3 更新 README.md
   - 更新项目结构说明 (反映新的微服务目录)
   - 更新快速启动说明 (使用 `start_services.py`)
   - 添加认证说明 (默认管理员账户 admin/admin123)

6.4 验证
   - `python start_services.py` 启动正常
   - 全功能回归测试通过

**验证点**: 旧目录已删除, 新结构可独立运行, README 准确

---

### 阶段 7: 前端历史数据 + 用户数据隔离 (1 天)

**目标**: 在前端添加历史检测记录查看和管理, 普通用户只能看到自己的数据

**步骤**:

7.1 修改 index.html — 添加历史记录标签页
   - 在 "检测视图" 和 "检测日志" 标签旁添加 "历史记录" 标签
   - 历史记录页面:
     - 顶部筛选栏: 日期范围选择 + 类型筛选
     - 任务列表表格: 时间 / 类型 / 文件名 / 检测数 / 耗时 / 操作
     - 分页控件 (上一页/下一页/页码)
     - 点击任务行 → 展开检测结果详情 (AJAX 加载)
     - 导出按钮: 导出 CSV / 导出 JSON

7.2 修改 style.css — 添加历史记录相关样式
   - 筛选栏样式
   - 分页样式
   - 详情展开动画样式

7.3 在 app.js 中添加历史记录功能
   - `loadHistory(page, filters)`: GET /api/history/tasks, 渲染列表
   - `loadTaskDetail(taskId)`: GET /api/history/tasks/{id}, 展开详情
   - `deleteTask(taskId)`: DELETE /api/history/tasks/{id}, 确认后删除
   - `exportHistory(format)`: 导出
   - 标签页切换时自动加载历史数据
   - **数据隔离**: 后端 API 已过滤 user_id, 前端无需额外处理, 正常调用即可

7.4 验证
   - 完成多次检测后 → 历史记录中可见
   - 重启服务 → 历史数据仍存在
   - 筛选、分页、导出功能正常
   - 用户 A 登录 → 看不到用户 B 的检测记录

**验证点**: 检测数据持久化, 历史查询准确, 分页正确, 数据隔离生效

---

### 阶段 8: 管理后台 (1 天)

**目标**: 管理员用户管理界面

**步骤**:

8.1 修改 index.html — 管理员可见的管理菜单
   - 顶栏添加 "用户管理" 按钮 (仅 admin 角色可见, 由 `getUserInfo().role` 控制)
   - 用户管理模态框/面板

8.2 添加用户管理功能 (app.js)
   - `loadUserList(page)`: GET /api/users, 渲染表格
   - `updateUserRole(userId, role)`: PUT /api/users/{id}
   - `toggleUserActive(userId)`: PUT /api/users/{id} (切换 is_active)
   - `deleteUser(userId)`: DELETE /api/users/{id} (二次确认)
   - 用户列表表格: 用户名 / 邮箱 / 角色 / 状态 / 注册时间 / 最后登录 / 操作
   - 分页控件

8.3 添加修改密码功能
   - 顶栏用户名旁添加 "修改密码" 按钮 (所有角色可见)
   - 修改密码模态框: 旧密码 + 新密码 + 确认新密码
   - 调用 `changePassword()`

8.4 验证
   - admin 角色可见用户管理按钮, operator/viewer 不可见
   - 角色修改、启用禁用、删除功能正常
   - 不能删除自己, 不能删除最后一个 admin
   - 修改密码成功后需重新登录

**验证点**: 管理员能正常管理用户, 权限控制生效, 密码修改正常

---

### 阶段 9: API Gateway 配置 (0.5 天, 可选)

**目标**: Nginx 反向代理统一入口 (适用于部署场景; 开发环境用阶段 4 内置代理即可)

**步骤**:

9.1 创建 gateway/nginx.conf

```nginx
server {
    listen 80;
    server_name localhost;

    # 前端静态文件
    location /static/ {
        alias /path/to/traffic_sign_web/frontend/static/;
        add_header Cache-Control "no-cache";
    }

    # 前端页面
    location / {
        proxy_pass http://127.0.0.1:8000;
    }

    # 用户服务 API
    location /api/auth/ {
        proxy_pass http://127.0.0.1:8001;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
    location /api/users/ {
        proxy_pass http://127.0.0.1:8001;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }

    # 检测服务 API
    location /api/detect/ {
        proxy_pass http://127.0.0.1:8000;
    }
    location /api/model/ {
        proxy_pass http://127.0.0.1:8000;
    }
    location /api/history/ {
        proxy_pass http://127.0.0.1:8000;
    }

    # WebSocket (需特殊配置)
    location /ws/ {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_read_timeout 3600s;
    }
}
```

9.2 配置检测服务禁用内置代理
   - 使用 Nginx 时, 设置环境变量 `WITH_GATEWAY=1`, detection_service 内置代理不启用

9.3 验证
   - Nginx 启动后访问 http://localhost → 登录页显示
   - 登录后跳转检测页面
   - 所有 API 通过同一端口 (80) 访问
   - WebSocket 正常升级

**验证点**: Nginx 路由正确分发, WebSocket 正常升级

---

### 阶段 10: 联调测试 (1 天)

**目标**: 全流程验证, 修复边界情况

**测试矩阵**:

| 测试场景 | 步骤 | 预期结果 |
|----------|------|----------|
| 新用户注册 | 注册→登录→使用检测 | 成功, 第一个用户为 admin |
| 登录认证 | 错误密码→正确密码 | 401→200+token |
| Token 过期 | 登录后等待过期 | 自动跳转登录页 |
| 主动退出 | 点击退出按钮 | 清除 token, 跳转登录页 |
| 未登录访问 | 直接访问检测页 | 重定向到登录页 |
| 修改密码 | 旧密码+新密码 | 成功后需重新登录 |
| 停用用户 | admin 禁用某用户 | 该用户被踢出, 无法登录 |
| 图片检测 | 上传图片检测 | 结果持久化, 历史可见 |
| 视频检测 | 上传视频实时检测 | 流式推送正常, DB 批量写入 |
| 批量检测 | 上传多张图片 | 全部检测, 历史记录正确 |
| WebSocket | 视频/摄像头流 | 连接正常, token 验证生效 |
| 历史查询 | 筛选/分页/导出 | 数据准确, 导出完整 |
| 数据隔离 | 用户 A 看不到用户 B 的记录 | 查询结果仅含自己的数据 |
| 用户管理 | admin 管理用户 | CRUD 正常, 权限生效 |
| 角色权限 | operator 尝试管理用户 | 403 拒绝 |
| 服务重启 | 重启后验证数据 | 历史数据不丢失 |
| 文件安全 | 上传超大文件/非法格式 | 被拒绝, 返回明确错误 |
| 并发检测 | 多用户同时检测 | 互不影响, 数据隔离 |
| Session 清理 | 多次登录后检查 DB | 过期 session 已清理 |

**验证点**: 所有测试场景通过, 无数据丢失, 无权限漏洞

---

## 五、关键依赖关系

```
阶段 0 (基础搭建)
    │
    ▼
阶段 1 (共享认证模块)
    │
    ├───► 阶段 2 (User Service)
    │         │
    │         │         ┌───► 阶段 3 (DB 模型) ───┐
    │         │         │                          │
    │         │         │                          ▼
    │         │         │              阶段 4 (检测服务重构 + 启动脚本)
    │         │         │                          │
    │         ├─────────┴──────────────────────────┤
    │         │                                    │
    │         ▼                                    ▼
    │    阶段 5 (前端登录页) ◄──────────────────────┘
    │         │
    │         ▼
    │    阶段 6 (旧代码清理)
    │         │
    │         ▼
    └───► 阶段 7 (历史数据 + 数据隔离)
              │
              ▼
         阶段 8 (管理后台)
              │
              ▼
         阶段 9 (Nginx Gateway, 可选)
              │
              ▼
         阶段 10 (联调测试)
```

- 阶段 0→1 是基础, 必须最先完成
- 阶段 2 和 3 可并行
- 阶段 4 依赖阶段 1 (认证) + 阶段 3 (DB 模型)
- 阶段 5 依赖阶段 2 (User Service) + 阶段 4 (Detection Service 可启动)
- 阶段 6 (旧代码清理) 依赖阶段 5, 确认全部功能迁移后执行
- 阶段 7 依赖阶段 4 + 阶段 5
- 阶段 8 依赖阶段 5 (需要前端框架)
- 阶段 9 (Nginx) 独立, 可随时配置, 建议最后

---

## 六、注意事项

### 6.1 SQLite 并发
- SQLite 支持多读单写, 开启 `PRAGMA journal_mode=WAL` 后并发性能更好
- 每个服务使用独立的 DB 文件, 避免跨服务写锁冲突
- SQLAlchemy session 短生命周期 (请求级别), 用完即关
- 视频/摄像头线程中每次批量写入时新建 session, 不跨线程共享

### 6.2 JWT 安全
- 密钥必须随机生成 (`secrets.token_hex(32)`), 支持通过环境变量 `JWT_SECRET_KEY` 覆盖
- Token 有效期建议 2 小时, 需要更长可通过 refresh 续期
- WebSocket 使用 query parameter 传递 token (浏览器 WS API 不支持自定义 header)
- 生产环境应使用 HTTPS
- 用户被禁用后, detection_service 的 `get_current_user` 应校验用户状态:
  - 方案: detection_service 本地缓存 (LRU, 60 秒 TTL) 用户状态, 定期向 user_service 的 `/api/auth/me` 校验
  - 简化方案: detection_service 直接读 users.db 的 users 表 (只读, 适合同机部署)

### 6.3 视频/摄像头 DB 写入性能
- **禁止逐帧写入 DB**, 会严重拖慢实时流
- 采用 **内存缓冲 + 批量写入** 策略:
  - 检测线程在内存中累积结果 (每 50 条或视频结束时)
  - 单次批量 INSERT 写入 DB
  - 实时推送仍走 WebSocket 队列, 不阻塞

### 6.4 文件上传安全
- 图片大小上限 20MB, 视频大小上限 500MB
- 校验文件头 magic bytes (不只依赖扩展名)
- 上传文件使用 UUID 重命名, 防止路径遍历攻击

### 6.5 数据库迁移
- 第一版: `init_db.py` 中对比现有表结构和目标结构, 自动 `ALTER TABLE ADD COLUMN` (SQLite 支持有限但够用)
- 后续复杂变更 (删列、改类型) 再引入 Alembic

### 6.6 向后兼容
- 旧 API (`/api/stats`, `/api/log`, `/api/clear`) 保留, 返回格式不变
- 前端检测流程不做大改, 仅添加 token 注入
- 旧 `backend/` 目录保留但不再使用, 确认无问题后删除

### 6.7 默认管理员
- `init_db.py` 自动创建默认管理员: admin / admin123
- 首次登录后应修改密码

### 6.8 开发模式 vs 生产模式
- **开发模式** (默认): 不需要 Nginx, detection_service 内置代理 `/api/auth/*` 和 `/api/users/*` 到 user_service, 前端通过端口 8000 访问所有功能
- **生产模式**: 设置 `WITH_GATEWAY=1`, 禁用内置代理, 由 Nginx 统一路由

### 6.9 系统日志规范
- 两个服务统一使用 Python `logging` 模块, 通过 `shared/logger.py` 提供统一的 `get_logger(name)` 工厂函数
- 日志格式: `%(asctime)s [%(levelname)s] [%(name)s] %(message)s`
- 日志级别: 开发环境 `DEBUG`, 生产环境 `INFO` (通过环境变量 `LOG_LEVEL` 控制)
- 输出目标: 控制台 + 文件 (`logs/user_service.log`, `logs/detection_service.log`)
- 日志轮转: 使用 `RotatingFileHandler`, 单文件上限 10MB, 保留 5 个备份
- 敏感信息: 日志中不记录密码明文、完整 Token (仅记录前 8 位用于调试)
- WebSocket query string 中的 token 在日志中脱敏处理 (替换为 `[REDACTED]`)
- 关键操作 (登录、注册、模型加载、检测任务创建/失败) 记录 INFO 级别日志

### 6.10 错误处理规范
- 统一错误响应格式 (所有 API 返回):
  ```json
  {
    "detail": "人类可读的错误描述",
    "error_code": "MACHINE_READABLE_CODE"
  }
  ```
- HTTP 状态码与 error_code 对照:
  | 状态码 | error_code | 场景 |
  |--------|-----------|------|
  | 400 | VALIDATION_ERROR | 请求参数校验失败 |
  | 401 | UNAUTHORIZED | 未认证或 Token 过期 |
  | 403 | FORBIDDEN | 权限不足 |
  | 404 | NOT_FOUND | 资源不存在 |
  | 409 | CONFLICT | 资源冲突 (如用户名已存在) |
  | 413 | PAYLOAD_TOO_LARGE | 上传文件超出大小限制 |
  | 415 | UNSUPPORTED_MEDIA_TYPE | 文件格式不支持 |
  | 422 | BUSINESS_ERROR | 业务逻辑错误 (如旧密码错误) |
  | 429 | RATE_LIMITED | 请求频率超限 |
  | 500 | INTERNAL_ERROR | 服务器内部错误 |
- 全局异常处理器: 两个服务各自注册 `@app.exception_handler(Exception)`, 未捕获异常统一返回 500 + INTERNAL_ERROR
- 500 错误的 `detail` 在生产环境不暴露内部堆栈, 仅返回 "服务器内部错误, 请稍后重试"
- 所有业务异常通过 `shared/exceptions.py` 中定义的自定义异常类抛出, 由全局 handler 统一转换
