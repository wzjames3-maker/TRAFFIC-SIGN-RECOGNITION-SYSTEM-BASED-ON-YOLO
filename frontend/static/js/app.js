/**
 * 交通标志智能检测系统 - 前端逻辑
 * 与后端 FastAPI WebSocket 实时通信
 * v2.2.0 — 修复: 模型加载(torch patch时序)、WebSocket认证、自适应跳帧、前端错误处理
 */

// ============================================================
// 全局状态
// ============================================================
const state = {
    totalDetections: 0,
    totalFiles: 0,
    detectionCounts: {},
    currentFile: null,
    currentAnnotatedImage: null,   // base64 字符串 (不含前缀)

    // 视频
    videoWs: null,
    videoTaskId: null,
    videoPlaying: false,
    videoPaused: false,
    videoTotalFrames: 0,
    videoCurrentFrame: 0,
    videoFps: 30,
    seeking: false,
    videoFinished: false,    // 后端是否已完成处理
    frameBuffer: [],         // 帧缓冲
    playbackTimer: null,     // 播放定时器
    playbackSpeed: 1,        // 播放速度倍率
    baseInterval: 125,       // 基础取帧间隔(ms)
    pendingCommand: null,    // 等待后端确认的命令 ('pause'|'resume')
    _pendingTimer: null,     // pendingCommand 超时定时器
    speedChanging: false,    // 速度切换防抖锁
    _speedTimer: null,       // 速度切换防抖定时器引用

    // 摄像头
    cameraWs: null,
    cameraRunning: false,

    // 批量
    batchRunning: false,

    // 导出

    // 加载中
    loading: false,
};

// ============================================================
// 初始化
// ============================================================
document.addEventListener('DOMContentLoaded', () => {
    // 认证检查
    AUTH.requireAuth();
    // 启动 Token 自动续期
    AUTH.startTokenRefresh();

    const userInfo = AUTH.getUserInfo();
    if (userInfo) {
        document.getElementById('user-display').textContent =
            `[${userInfo.role}] ${userInfo.username}`;
        if (userInfo.role === 'admin') {
            // 管理员在历史页显示用户管理入口
            const section = document.getElementById('user-mgmt-section');
            if (section) section.style.display = '';
            // 兼容旧按钮
            const btn = document.getElementById('btn-user-mgmt');
            if (btn) btn.style.display = '';
            // 管理员可见模型管理控件
            const modelAdmin = document.getElementById('model-admin-controls');
            if (modelAdmin) modelAdmin.style.display = '';
        }
        if (userInfo.role === 'viewer') {
            // viewer 只能查看，隐藏检测操作按钮和拖放区域
            const detectActions = document.getElementById('detect-actions');
            if (detectActions) detectActions.style.display = 'none';
            const dropArea = document.getElementById('drop-area');
            if (dropArea) {
                dropArea.style.display = 'none';
                dropArea.classList.add('viewer-hide');
            }
            // 隐藏快捷操作按钮
            const quickOps = document.querySelector('#result-panel .result-group[data-title="快捷操作"]');
            if (quickOps) quickOps.style.display = 'none';
            // 隐藏历史页"删除所有数据"按钮
            const deleteAllBtn = document.querySelector('.history-filters .small-btn[onclick*="deleteAllData"]');
            if (deleteAllBtn) deleteAllBtn.style.display = 'none';
        }
        document.getElementById('btn-change-pw').style.display = '';
    }

    updateStatusTime();
    setInterval(updateStatusTime, 1000);
    loadModelStatus();
    // 默认加载仪表盘
    loadDashboard();
});

function updateStatusTime() {
    const now = new Date();
    const str = now.getFullYear() + '-' +
        String(now.getMonth() + 1).padStart(2, '0') + '-' +
        String(now.getDate()).padStart(2, '0') + ' ' +
        String(now.getHours()).padStart(2, '0') + ':' +
        String(now.getMinutes()).padStart(2, '0') + ':' +
        String(now.getSeconds()).padStart(2, '0');
    document.getElementById('status-time').textContent = str;
}

// ============================================================
// 页面切换
// ============================================================
function switchPage(page) {
    // 隐藏所有页面
    document.querySelectorAll('.page').forEach(p => p.classList.remove('active'));
    // 取消所有导航标签高亮
    document.querySelectorAll('.nav-tab').forEach(t => t.classList.remove('active'));

    // 显示目标页面
    const target = document.getElementById(`page-${page}`);
    if (target) target.classList.add('active');

    // 高亮导航标签
    const tab = document.querySelector(`.nav-tab[data-page="${page}"]`);
    if (tab) tab.classList.add('active');

    // 离开仪表盘时清理时钟定时器
    if (page !== 'dashboard' && dashClockTimer) {
        clearInterval(dashClockTimer);
        dashClockTimer = null;
    }

    // 切换到历史页时自动加载
    if (page === 'history') loadHistory(1);

    // 切换到仪表盘时自动加载
    if (page === 'dashboard') loadDashboard();

    // 同步分析页统计卡片
    if (page === 'analysis') syncAnalysisStats();
}

/** 同步检测页的统计数据到分析页 */
function syncAnalysisStats() {
    const files = document.getElementById('stat-files').textContent;
    const dets = document.getElementById('stat-detections').textContent;
    const types = document.getElementById('stat-types').textContent;
    document.querySelectorAll('.stat-files-ref').forEach(el => el.textContent = files);
    document.querySelectorAll('.stat-detections-ref').forEach(el => el.textContent = dets);
    document.querySelectorAll('.stat-types-ref').forEach(el => el.textContent = types);
}

// ============================================================
// 仪表盘
// ============================================================
let dashTrendChart = null;
let dashClockTimer = null;

async function loadDashboard() {
    // 更新问候语 + 时钟
    updateGreeting();
    updateDashClock();
    if (!dashClockTimer) dashClockTimer = setInterval(updateDashClock, 1000);

    try {
        const [dashResp, modelResp] = await Promise.all([
            API.get('/api/history/dashboard'),
            API.get('/api/model/status'),
        ]);

        if (!dashResp.ok || !modelResp.ok) {
            // 未认证或其他错误，隐藏 loading 由 requireAuth 重定向处理
            hideLoading();
            if (dashResp.status === 401 || modelResp.status === 401) {
                AUTH.requireAuth();
            }
            return;
        }

        const dash = await dashResp.json();
        const model = await modelResp.json();

        hideLoading();

        // 状态指示灯
        const dot = document.getElementById('dash-status-dot');
        if (dot) {
            dot.className = 'status-dot ' + (model.loaded ? 'online' : 'offline');
        }

        // 模型状态卡片
        document.getElementById('dash-model-status').textContent = model.loaded ? '已加载' : '未加载';
        document.getElementById('dash-model-status').style.color = model.loaded ? '#4caf50' : '#ff9800';
        document.getElementById('dash-device').textContent = model.device || '--';

        // 环形进度条（目标 = max(今日数, 10)，让环形总是相对显示）
        const ringTarget = Math.max(dash.today_count, 10);
        updateRingProgress(dash.today_count, ringTarget);
        const ringTargetEl = document.getElementById('dash-ring-target');
        if (ringTargetEl) ringTargetEl.textContent = `/ ${ringTarget}`;
        document.getElementById('dash-today-count').textContent = dash.today_count;

        // 累计检测数
        document.getElementById('dash-total-detections').textContent = dash.total_detections || 0;
        const totalFilesEl = document.getElementById('dash-total-files');
        if (totalFilesEl) totalFilesEl.textContent = dash.total_files || 0;

        // 耗时统计
        const ts = dash.time_stats;
        document.getElementById('dash-time-min').textContent = ts.min > 0 ? ts.min.toFixed(2) + 's' : '--';
        document.getElementById('dash-time-max').textContent = ts.max > 0 ? ts.max.toFixed(2) + 's' : '--';
        document.getElementById('dash-time-avg').textContent = ts.avg > 0 ? ts.avg.toFixed(2) + 's' : '--';
        document.getElementById('dash-time-p90').textContent = ts.p90 > 0 ? ts.p90.toFixed(2) + 's' : '--';

        // 每日趋势折线图
        renderTrendChart(dash.daily_trend);

        // 最近检测记录
        renderDashRecent(dash.recent_tasks);

    } catch (e) {
        hideLoading();
        console.error('Dashboard load error:', e);
        // 给用户可见的错误提示
        const tbody = document.getElementById('dash-recent-tbody');
        if (tbody) tbody.innerHTML = '<tr><td colspan="6" style="text-align:center;color:#e06060;">数据加载失败，请刷新重试</td></tr>';
        setStatus('仪表盘加载失败: ' + (e.message || '未知错误'));
    }
}

/** 问候语 */
function updateGreeting() {
    const hour = new Date().getHours();
    let greeting = '早上好';
    if (hour >= 12 && hour < 14) greeting = '中午好';
    else if (hour >= 14 && hour < 18) greeting = '下午好';
    else if (hour >= 18) greeting = '晚上好';
    document.getElementById('dash-greeting-text').textContent = greeting;
    const userInfo = AUTH.getUserInfo();
    if (userInfo) document.getElementById('dash-greeting-user').textContent = userInfo.username;
}

/** 实时时钟 */
function updateDashClock() {
    const now = new Date();
    document.getElementById('dash-clock').textContent = now.toTimeString().slice(0, 8);
    const days = ['日','一','二','三','四','五','六'];
    document.getElementById('dash-date').textContent =
        `${now.getFullYear()}年${now.getMonth()+1}月${now.getDate()}日 星期${days[now.getDay()]}`;
}

/** 环形进度条 */
function updateRingProgress(count, target) {
    const pct = Math.min(count / target, 1);
    const offset = 100 - (pct * 100);
    const ring = document.getElementById('dash-ring-fill');
    if (ring) ring.style.strokeDashoffset = offset;
}

function renderTrendChart(data) {
    const ctx = document.getElementById('dash-trend-chart');
    if (!ctx || typeof Chart === 'undefined') return;

    const labels = data.map(d => d.date);
    const counts = data.map(d => d.count);
    const detections = data.map(d => d.detections);

    if (dashTrendChart) dashTrendChart.destroy();

    dashTrendChart = new Chart(ctx, {
        type: 'line',
        data: {
            labels: labels,
            datasets: [
                {
                    label: '任务数',
                    data: counts,
                    borderColor: '#808080',
                    backgroundColor: 'rgba(128,128,128,0.12)',
                    fill: true,
                    tension: 0.4,
                    pointRadius: 5,
                    pointBackgroundColor: '#808080',
                    pointBorderColor: '#252540',
                    pointBorderWidth: 2,
                    borderWidth: 2,
                    yAxisID: 'y',
                },
                {
                    label: '检测数',
                    data: detections,
                    borderColor: '#4caf50',
                    backgroundColor: 'rgba(76,175,80,0.08)',
                    fill: false,
                    tension: 0.4,
                    pointRadius: 5,
                    pointBackgroundColor: '#4caf50',
                    pointBorderColor: '#252540',
                    pointBorderWidth: 2,
                    borderWidth: 2,
                    yAxisID: 'y1',
                },
            ],
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            interaction: { mode: 'index', intersect: false },
            plugins: {
                legend: {
                    labels: { color: '#a0a0a0', font: { size: 11 }, usePointStyle: true, pointStyle: 'circle' },
                },
                tooltip: {
                    backgroundColor: '#1e1e32',
                    titleColor: '#e0e0e0',
                    bodyColor: '#b0b0b0',
                    borderColor: '#3a3a5a',
                    borderWidth: 1,
                    cornerRadius: 4,
                },
            },
            scales: {
                x: {
                    ticks: { color: '#808080', font: { size: 10 } },
                    grid: { color: 'rgba(255,255,255,0.04)' },
                },
                y: {
                    type: 'linear',
                    position: 'left',
                    title: { display: true, text: '任务数', color: '#808080', font: { size: 10 } },
                    ticks: { color: '#808080', font: { size: 10 }, stepSize: 1 },
                    grid: { color: 'rgba(255,255,255,0.04)' },
                    beginAtZero: true,
                },
                y1: {
                    type: 'linear',
                    position: 'right',
                    title: { display: true, text: '检测数', color: '#4caf50', font: { size: 10 } },
                    ticks: { color: '#4caf50', font: { size: 10 } },
                    grid: { drawOnChartArea: false },
                    beginAtZero: true,
                },
            },
        },
    });
}

function renderDashRecent(tasks) {
    const tbody = document.getElementById('dash-recent-tbody');
    tbody.innerHTML = '';
    if (tasks.length === 0) {
        tbody.innerHTML = '<tr><td colspan="6" style="text-align:center;color:var(--text-muted);">暂无检测记录</td></tr>';
        return;
    }
    const badgeMap = { completed: 'badge-success', failed: 'badge-danger', processing: 'badge-warning' };
    tasks.forEach(task => {
        const tr = document.createElement('tr');
        tr.style.cursor = 'pointer';
        tr.title = '点击查看历史详情';
        tr.onclick = () => { switchPage('history'); setTimeout(() => viewTaskDetail(task.id), 200); };
        const time = task.created_at ? task.created_at.slice(0, 19).replace('T', ' ') : '-';
        const badgeCls = badgeMap[task.status] || '';
        tr.innerHTML = `
            <td>${time}</td>
            <td>${esc(task.task_type)}</td>
            <td>${esc(task.filename || '-')}</td>
            <td><span class="badge ${badgeCls}">${task.status}</span></td>
            <td>${task.total_detections}</td>
            <td>${task.elapsed != null ? task.elapsed.toFixed(1) : '-'}</td>`;
        tbody.appendChild(tr);
    });
}

// ============================================================
// 模型管理
// ============================================================
async function loadModelStatus() {
    try {
        const resp = await API.get('/api/model/status');
        const data = await resp.json();

        const statusEl = document.getElementById('model-status');
        const pathEl = document.getElementById('model-path');
        const archEl = document.getElementById('model-arch');
        const deviceSelect = document.getElementById('device-select');
        const statusModel = document.getElementById('status-model');

        statusEl.textContent = `状态: ${data.status}`;
        statusEl.style.color = data.loaded ? '#b0b0b0' : '#e0c060';

        if (data.path) {
            const basename = data.path.split('/').pop().split('\\').pop();
            pathEl.textContent = `权重: ${basename}`;
            pathEl.title = data.path;
            statusModel.textContent = `模型: ${basename}`;
        }

        if (deviceSelect) {
            deviceSelect.innerHTML = '';
            data.available_devices.forEach(d => {
                const opt = document.createElement('option');
                opt.value = d;
                opt.textContent = d;
                if (d === data.device) opt.selected = true;
                deviceSelect.appendChild(opt);
            });
        }

        archEl.textContent = `架构: ${data.device.toUpperCase()}`;
        document.getElementById('status-message').textContent =
            data.loaded ? '模型已加载' : data.status;

    } catch (e) {
        document.getElementById('model-status').textContent = '状态: 连接失败';
        document.getElementById('model-status').style.color = '#e06060';
    }
}

async function switchDevice(device) {
    try {
        const resp = await API.post('/api/model/device', { device });
        const data = await resp.json();
        if (resp.ok) {
            document.getElementById('model-arch').textContent = `架构: ${device.toUpperCase()}`;
            document.getElementById('status-message').textContent = `已切换到 ${device.toUpperCase()}`;
        } else {
            const msg = data.detail || '切换失败';
            document.getElementById('status-message').textContent = msg;
            alert(msg);
        }
    } catch (e) {
        if (e.message && e.message !== 'Failed to fetch') {
            alert(e.message);
        }
    }
}

function selectModelFile() {
    document.getElementById('file-input-model').click();
}

async function handleModelFile(file) {
    if (!file) return;
    const formData = new FormData();
    formData.append('file', file);
    document.getElementById('model-status').textContent = '状态: 加载中...';
    document.getElementById('model-status').style.color = '#e0c060';
    document.getElementById('status-message').textContent = '正在加载模型...';

    try {
        // ★ 使用 API.post 自动注入 JWT Token（原版用 fetch 缺少认证头）
        const resp = await API.post('/api/model/upload', formData);
        if (resp.ok) {
            await loadModelStatus();
        } else {
            const err = await resp.json();
            document.getElementById('model-status').textContent = '状态: 加载失败';
            document.getElementById('model-status').style.color = '#e06060';
            alert(`模型加载失败: ${err.detail}`);
        }
    } catch (e) {
        document.getElementById('model-status').textContent = '状态: 加载失败';
        document.getElementById('model-status').style.color = '#e06060';
    }
    document.getElementById('file-input-model').value = '';
}

// ============================================================
// 获取当前参数
// ============================================================
function getParams() {
    return {
        conf: parseInt(document.getElementById('conf-slider').value) / 100,
        frame_skip: parseInt(document.getElementById('skip-slider').value),
        tile_size: parseInt(document.getElementById('tile-size-select').value),
        overlap: parseInt(document.getElementById('overlap-slider').value) / 100,
    };
}

// ============================================================
// 文件操作入口
// ============================================================
function openImage()  { document.getElementById('file-input-image').click(); }
function openVideo()  { document.getElementById('file-input-video').click(); }
function batchProcess() { document.getElementById('file-input-batch').click(); }

// ============================================================
// 图片检测
// ============================================================
async function handleImageFile(file) {
    if (!file) return;
    stopAllProcessing();

    const params = getParams();
    const formData = new FormData();
    formData.append('file', file);
    formData.append('conf', params.conf);
    formData.append('tile_size', params.tile_size);
    formData.append('overlap', params.overlap);

    setStatus(`正在处理: ${file.name}`);
    showLoading();

    try {
        const resp = await API.post('/api/detect/image', formData);
        if (!resp.ok) {
            const err = await resp.json();
            alert(err.detail || '检测失败');
            hideLoading();
            return;
        }

        const data = await resp.json();
        hideLoading();
        showDetectionImage(data.image, data.detections);

        // 保存 base64 用于后续保存
        state.currentAnnotatedImage = data.image;
        state.currentFile = file.name;

        // 更新统计
        state.totalFiles += 1;
        state.totalDetections += data.count;
        data.detections.forEach(d => {
            state.detectionCounts[d.class] = (state.detectionCounts[d.class] || 0) + 1;
            addLogEntry(file.name, d.class, d.confidence, '-');
            addRealtimeEntry(d.class, d.confidence);
        });

        updateStatCards();
        updateStatsTable();

        // 当前检测信息
        document.getElementById('current-file').textContent = `文件: ${file.name}`;
        document.getElementById('current-time').textContent = `耗时: ${data.elapsed}s`;
        if (data.count > 0) {
            const parts = Object.entries(countBy(data.detections.map(d => cn(d.class))))
                .map(([cls, cnt]) => `${cn(cls)}×${cnt}`);
            document.getElementById('current-result').textContent =
                `检测到 ${data.count} 个标志\n${parts.join('、')}`;
        } else {
            document.getElementById('current-result').textContent = '未检测到标志';
        }

        enableResultButtons();
        setStatus(`完成: ${file.name} · 检测到 ${data.count} 个标志 · 耗时 ${data.elapsed}s`);

        // 实时导出触发

    } catch (e) {
        hideLoading();
        alert(`检测失败: ${e.message}`);
    }
    document.getElementById('file-input-image').value = '';
}

// ============================================================
// 视频检测
// ============================================================
async function handleVideoFile(file) {
    if (!file) return;
    stopAllProcessing();

    const params = getParams();
    const formData = new FormData();
    formData.append('file', file);
    formData.append('conf', params.conf);
    formData.append('frame_skip', params.frame_skip);
    formData.append('tile_size', params.tile_size);
    formData.append('overlap', params.overlap);

    setStatus(`正在上传视频: ${file.name}`);
    showLoading();

    try {
        const resp = await API.post('/api/detect/video/start', formData);
        if (!resp.ok) {
            const err = await resp.json();
            alert(err.detail || '视频处理启动失败');
            hideLoading();
            return;
        }

        const data = await resp.json();
        state.videoTaskId = data.task_id;
        state.videoPlaying = true;
        state.videoPaused = false;

        // 启用视频控件
        document.getElementById('video-controls').classList.remove('hidden');
        document.getElementById('btn-play-pause').disabled = false;
        document.getElementById('btn-play-pause').textContent = '⏸';
        document.getElementById('btn-stop-video').disabled = false;

        connectVideoWs(data.task_id, file.name);
        setStatus(`正在处理视频: ${file.name}`);

    } catch (e) {
        hideLoading();
        alert(`视频处理失败: ${e.message}`);
    }
    document.getElementById('file-input-video').value = '';
}

function connectVideoWs(taskId, filename) {
    state.videoWs = API.createWebSocket(`/api/detect/ws/video/${taskId}`);

    state.videoWs.onopen = () => {
        setStatus(`视频处理中: ${filename}`);
    };

    state.videoWs.onmessage = (event) => {
        const data = JSON.parse(event.data);

        if (data.type === 'frame') {
            hideLoading();
            state.videoTotalFrames = data.total_frames;
            state.videoFps = data.fps || 30;
            // 推入缓冲区
            state.frameBuffer.push({
                image: data.image,
                detections: data.detections,
                frame_idx: data.frame_idx,
                filename: filename,
            });
            document.getElementById('video-duration').textContent =
                frameToTime(data.total_frames, state.videoFps);
            document.getElementById('current-file').textContent = `文件: ${filename}`;
            state.totalFiles = 1;
            updateStatCards();
            // 自动启动播放（仅在非暂停状态下）
            if (!state.playbackTimer && !state.videoPaused) {
                startPlayback();
            }

        } else if (data.type === 'finished') {
            onVideoFinished(data, filename);

        } else if (data.type === 'error') {
            alert(`视频错误: ${data.message}`);
            resetVideoState();

        } else if (data.type === 'control') {
            // 后端确认的暂停/恢复命令
            if (data.action === 'paused' && state.pendingCommand === 'pause') {
                state.pendingCommand = null;
                clearTimeout(state._pendingTimer);
            } else if (data.action === 'resumed' && state.pendingCommand === 'resume') {
                state.pendingCommand = null;
                clearTimeout(state._pendingTimer);
            }
        }
    };

    state.videoWs.onclose = (event) => {
        // ★ 区分认证失败和意外关闭
        if (event.code === 4001) {
            resetVideoState();
            hideLoading();
            // 认证失败消息已由 onmessage 中的 error 类型处理
            // 如果没收到 error 消息就直接关闭了，给兜底提示
            setStatus('认证失败, 请重新登录');
            return;
        }
        if (state.videoPlaying || state.videoPaused) {
            resetVideoState();
            hideLoading();
            setStatus('视频连接中断');
        }
        // 等待确认时连接断开 → 清除 pendingCommand
        state.pendingCommand = null;
        clearTimeout(state._pendingTimer);
        state._pendingTimer = null;
    };

    state.videoWs.onerror = () => {
        setStatus('WebSocket 连接错误');
        hideLoading();
    };
}

/** 启动播放定时器，以恒定速率从缓冲区取帧显示 */
function startPlayback() {
    if (state.playbackTimer) return;
    const interval = Math.max(30, state.baseInterval / state.playbackSpeed); // 最低 30ms 防止浏览器节流
    state.playbackTimer = setInterval(() => {
        if (state.frameBuffer.length > 0) {
            const frame = state.frameBuffer.shift();
            showDetectionImage(frame.image, frame.detections);
            state.currentAnnotatedImage = frame.image;
            state.currentFile = frame.filename;
            enableResultButtons();

            frame.detections.forEach(d => {
                state.totalDetections += 1;
                state.detectionCounts[d.class] = (state.detectionCounts[d.class] || 0) + 1;
                addLogEntry(frame.filename, d.class, d.confidence, frame.frame_idx);
                addRealtimeEntry(d.class, d.confidence);
            });
            updateStatCards();
            updateStatsTable();

            state.videoCurrentFrame = frame.frame_idx;

            if (!state.seeking) {
                const progress = (frame.frame_idx / Math.max(1, state.videoTotalFrames)) * 1000;
                document.getElementById('seek-slider').value = Math.round(progress);
                document.getElementById('video-time').textContent =
                    frameToTime(frame.frame_idx, state.videoFps);
            }

            document.getElementById('current-file').textContent = `文件: ${frame.filename}`;
            document.getElementById('current-result').textContent =
                `处理中: ${frame.frame_idx}/${state.videoTotalFrames} 帧`;
            document.getElementById('current-time').textContent = `帧: ${frame.frame_idx}`;
            state.totalFiles = 1;
            updateStatCards();
        }
        // 后端已处理完且缓冲区为空 → 停止播放
        if (state.frameBuffer.length === 0 && state.videoFinished) {
            stopPlayback();
            // 触发完成 UI（只执行一次）
            if (!state._finishHandled) {
                state._finishHandled = true;
                // onVideoFinished 会由 WebSocket finished 消息触发
            }
        }
    }, interval);
}

/** 停止播放定时器 */
function stopPlayback() {
    if (state.playbackTimer) {
        clearInterval(state.playbackTimer);
        state.playbackTimer = null;
    }
}

function onVideoFinished(data, filename) {
    state.videoFinished = true;
    state.videoPlaying = false;
    state.videoPaused = false;
    document.getElementById('btn-play-pause').disabled = true;
    document.getElementById('btn-play-pause').textContent = '⏸';
    document.getElementById('seek-slider').value = 1000;

    const counts = data.detection_counts || {};
    if (data.total_detections > 0) {
        const top = Object.entries(counts).sort((a, b) => b[1] - a[1]).slice(0, 5);
        const text = top.map(([cls, cnt]) => `${cn(cls)}×${cnt}`).join('、');
        document.getElementById('current-result').textContent =
            `检测到 ${data.total_detections} 个标志: ${text}`;
    } else {
        document.getElementById('current-result').textContent = '未检测到标志';
    }
    document.getElementById('current-time').textContent = `处理: ${data.processed_frames} 帧 · 耗时: ${data.elapsed || '--'}s`;

    const fps = data.elapsed > 0
        ? (data.processed_frames / data.elapsed).toFixed(1)
        : '--';
    document.getElementById('stat-fps').textContent = fps;

    setStatus(`视频处理完成 · ${data.processed_frames} 帧 · ${data.total_detections} 个检测结果`);
}

function togglePlayPause() {
    if (!state.videoWs || state.videoWs.readyState !== WebSocket.OPEN) return;
    const btn = document.getElementById('btn-play-pause');

    if (state.videoPlaying) {
        state.videoWs.send(JSON.stringify({ command: 'pause' }));
        state.pendingCommand = 'pause';
        clearTimeout(state._pendingTimer);
        state._pendingTimer = setTimeout(() => {
            if (state.pendingCommand === 'pause') {
                state.pendingCommand = null;
                setStatus('暂停确认超时，请检查连接');
            }
        }, 2000);
        stopPlayback();
        state.videoPlaying = false;
        state.videoPaused = true;
        btn.textContent = '▶';
        setStatus('已暂停');
    } else {
        state.videoWs.send(JSON.stringify({ command: 'resume' }));
        state.pendingCommand = 'resume';
        clearTimeout(state._pendingTimer);
        state._pendingTimer = setTimeout(() => {
            if (state.pendingCommand === 'resume') {
                state.pendingCommand = null;
                setStatus('恢复确认超时，请检查连接');
            }
        }, 2000);
        startPlayback();
        state.videoPlaying = true;
        state.videoPaused = false;
        btn.textContent = '⏸';
        setStatus('继续播放');
    }
}

/** 设置播放速度 */
function setPlaybackSpeed(speed) {
    if (state.speedChanging) return;
    state.speedChanging = true;
    state.playbackSpeed = speed;
    if (state.playbackTimer) {
        stopPlayback();
        startPlayback();
    }
    // 更新速度标签
    const label = document.getElementById('speed-label');
    if (label) label.textContent = speed + 'x';
    clearTimeout(state._speedTimer);
    state._speedTimer = setTimeout(() => { state.speedChanging = false; }, 100);
}

function seekPressed() {
    state.seeking = true;
    // 拖动进度条时暂停播放（但不通知后端，seekReleased 中恢复）
    stopPlayback();
}

function seekMoved(value) {
    if (state.videoTotalFrames > 0) {
        const frameIdx = Math.round(value / 1000 * state.videoTotalFrames);
        document.getElementById('video-time').textContent =
            frameToTime(frameIdx, state.videoFps);
    }
}

function seekReleased() {
    state.seeking = false;
    if (!state.videoWs || state.videoWs.readyState !== WebSocket.OPEN) return;
    const value = parseInt(document.getElementById('seek-slider').value);
    const targetFrame = Math.round(value / 1000 * state.videoTotalFrames);
    // 清空缓冲区，跳转后重新填充
    state.frameBuffer = [];
    state.videoWs.send(JSON.stringify({ command: 'seek', frame: targetFrame }));
    // 如果 seek 前正在播放，恢复播放
    if (state.videoPlaying && !state.videoPaused) {
        startPlayback();
    }
    setStatus(`跳转到第 ${targetFrame} 帧`);
}

/** 彻底停止视频处理（关闭 WS + 通知后端 + 重置 UI） */
function stopVideoProcessing() {
    if (state.videoWs) {
        try { state.videoWs.send(JSON.stringify({ command: 'stop' })); } catch (e) {}
        try { state.videoWs.close(); } catch (e) {}
        state.videoWs = null;
    }
    if (state.videoTaskId) {
        try { API.post(`/api/detect/video/stop/${state.videoTaskId}`, {}).catch(() => {}); } catch (e) {}
    }
    resetVideoState();
}

/** 重置视频相关 UI 状态（不关闭 WS） */
function resetVideoState() {
    // 先清除待确认命令和超时定时器，再停止播放
    state.pendingCommand = null;
    clearTimeout(state._pendingTimer);
    state._pendingTimer = null;
    clearTimeout(state._speedTimer);
    state._speedTimer = null;
    state.playbackSpeed = 1;
    state.speedChanging = false;
    stopPlayback();
    state.frameBuffer = [];
    state.videoFinished = false;
    state.videoPlaying = false;
    state.videoPaused = false;
    state.videoTaskId = null;
    document.getElementById('btn-play-pause').disabled = true;
    document.getElementById('btn-play-pause').textContent = '⏸';
    document.getElementById('btn-stop-video').disabled = true;
    const label = document.getElementById('speed-label');
    if (label) label.textContent = '1x';
    const sel = document.getElementById('speed-select');
    if (sel) sel.value = '1';
}

// ============================================================
// 摄像头
// ============================================================
async function toggleCamera() {
    if (state.cameraRunning) {
        await stopCamera();
    } else {
        await startCamera();
    }
}

async function startCamera() {
    stopAllProcessing();

    const params = getParams();
    const formData = new FormData();
    formData.append('conf', params.conf);
    formData.append('tile_size', params.tile_size);
    formData.append('overlap', params.overlap);
    formData.append('camera_id', 0);

    setStatus('正在启动摄像头...');

    try {
        const resp = await API.post('/api/detect/camera/start', formData);
        if (!resp.ok) {
            const err = await resp.json();
            alert(err.detail || '摄像头启动失败');
            return;
        }

        state.cameraRunning = true;
        document.getElementById('btn-camera').textContent = '  关闭摄像头';
        document.getElementById('btn-camera').classList.add('active');
        document.getElementById('current-file').textContent = '来源: 摄像头实时';
        setStatus('摄像头已启动');

        connectCameraWs();

    } catch (e) {
        alert(`摄像头启动失败: ${e.message}`);
    }
}

async function stopCamera() {
    // 关闭 WS
    if (state.cameraWs) {
        try { state.cameraWs.close(); } catch (e) {}
        state.cameraWs = null;
    }
    // 通知后端
    try { await API.post('/api/detect/camera/stop', {}); } catch (e) {}

    state.cameraRunning = false;
    document.getElementById('btn-camera').textContent = '  摄像头';
    document.getElementById('btn-camera').classList.remove('active');
    setStatus('摄像头已关闭');
}

function connectCameraWs() {
    state.cameraWs = API.createWebSocket('/api/detect/ws/camera');

    state.cameraWs.onmessage = (event) => {
        const data = JSON.parse(event.data);

        if (data.type === 'frame') {
            showDetectionImage(data.image, data.detections);
            state.currentAnnotatedImage = data.image;
            enableResultButtons();

            data.detections.forEach(d => {
                state.totalDetections += 1;
                state.detectionCounts[d.class] = (state.detectionCounts[d.class] || 0) + 1;
                addRealtimeEntry(d.class, d.confidence);
            });
            updateStatCards();
            updateStatsTable();

            if (data.detections.length > 0) {
                const latest = data.detections[data.detections.length - 1];
                document.getElementById('current-result').textContent =
                    `${cn(latest.class)} (${(latest.confidence * 100).toFixed(1)}%)`;
            }

        } else if (data.type === 'error') {
            alert(`摄像头错误: ${data.message}`);
            stopCamera();
        }
    };

    state.cameraWs.onclose = (event) => {
        // ★ 区分认证失败和意外关闭
        if (event.code === 4001) {
            state.cameraRunning = false;
            document.getElementById('btn-camera').textContent = '  摄像头';
            document.getElementById('btn-camera').classList.remove('active');
            setStatus('认证失败, 请重新登录');
            return;
        }
        if (state.cameraRunning) {
            // 意外关闭
            state.cameraRunning = false;
            document.getElementById('btn-camera').textContent = '  摄像头';
            document.getElementById('btn-camera').classList.remove('active');
            setStatus('摄像头连接中断');
        }
    };
}

// ============================================================
// 批量处理
// ============================================================
async function handleBatchFiles(files) {
    if (!files || files.length === 0) return;
    stopAllProcessing();

    const params = getParams();
    const fd = new FormData();
    for (let i = 0; i < files.length; i++) {
        fd.append('files', files[i]);
    }
    fd.append('conf', params.conf);
    fd.append('tile_size', params.tile_size);
    fd.append('overlap', params.overlap);

    setStatus(`批量处理: ${files.length} 张图片`);
    state.batchRunning = true;
    showLoading();
    // 在 loading 遮罩中显示处理进度提示
    const loadingText = document.querySelector('#loading-overlay span');
    if (loadingText) loadingText.textContent = `正在处理 ${files.length} 张图片...`;

    try {
        const resp = await API.post('/api/detect/batch', fd);
        if (!resp.ok) {
            const err = await resp.json();
            alert(err.detail || '批量处理失败');
            hideLoading();
            state.batchRunning = false;
            return;
        }

        const data = await resp.json();
        hideLoading();

        data.results.forEach(result => {
            if (result.error) return;
            showDetectionImage(result.image, result.detections);
            state.currentAnnotatedImage = result.image;
            state.currentFile = result.filename;

            result.detections.forEach(d => {
                state.totalDetections += 1;
                state.detectionCounts[d.class] = (state.detectionCounts[d.class] || 0) + 1;
                addLogEntry(result.filename, d.class, d.confidence, '-');
                addRealtimeEntry(d.class, d.confidence);
            });
        });

        state.totalFiles += data.total_files;
        updateStatCards();
        updateStatsTable();
        enableResultButtons();

        setStatus(`批量处理完成 · ${data.total_files} 张图片 · ${data.total_detections} 个检测结果 · 历史记录已保存`);

    } catch (e) {
        hideLoading();
        alert(`批量处理失败: ${e.message}`);
    }

    state.batchRunning = false;
    document.getElementById('file-input-batch').value = '';
}

// ============================================================
// 显示控制
// ============================================================
function showDetectionImage(base64Data, detections) {
    document.getElementById('drop-area').classList.add('hidden');
    document.getElementById('image-display').classList.remove('hidden');
    hideLoading();

    const canvas = document.getElementById('detection-canvas');
    const ctx = canvas.getContext('2d');
    canvas.style.display = 'none';  // 等图片加载完成再显示

    const img = new Image();
    img.onload = function() {
        canvas.width = img.naturalWidth;
        canvas.height = img.naturalHeight;
        canvas.style.display = 'block';

        // 绘制底图
        ctx.drawImage(img, 0, 0);

        // 绘制检测框（如果提供了框数据）
        if (detections && detections.length > 0) {
            detections.forEach(d => {
                if (!d.bbox || d.bbox.length < 4) return;
                const [x1, y1, x2, y2] = d.bbox;
                const boxW = x2 - x1;
                const boxH = y2 - y1;

                // 透明绿色边框
                ctx.strokeStyle = '#00ff00';
                ctx.lineWidth = 3;
                ctx.strokeRect(x1, y1, boxW, boxH);

                // 标签背景
                const label = `${esc(cn(d.class))} ${(d.confidence * 100).toFixed(0)}%`;
                ctx.font = 'bold 16px "Microsoft YaHei", sans-serif';
                const metrics = ctx.measureText(label);
                const labelH = 24;
                ctx.fillStyle = 'rgba(0, 200, 0, 0.85)';
                ctx.fillRect(x1, y1 - labelH - 2, metrics.width + 12, labelH);

                // 标签文字
                ctx.fillStyle = '#000000';
                ctx.fillText(label, x1 + 6, y1 - 7);
            });
        }
    };
    img.src = `data:image/jpeg;base64,${base64Data}`;
}

function showLoading() {
    state.loading = true;
    document.getElementById('drop-area').classList.add('hidden');
    const imgDisplay = document.getElementById('image-display');
    imgDisplay.classList.remove('hidden');
    // 隐藏 canvas，显示 loading 遮罩
    document.getElementById('detection-canvas').style.display = 'none';
    document.getElementById('loading-overlay').classList.remove('hidden');
}

function hideLoading() {
    state.loading = false;
    document.getElementById('loading-overlay').classList.add('hidden');
    // 重置 loading 文本
    const loadingText = document.querySelector('#loading-overlay span');
    if (loadingText) loadingText.textContent = '正在处理...';
}

function enableResultButtons() {
    document.getElementById('btn-save-result').disabled = false;
}

function setStatus(msg) {
    document.getElementById('status-message').textContent = msg;
}

// ============================================================
// 拖放处理
// ============================================================
function handleDragOver(e) {
    e.preventDefault();
    e.currentTarget.classList.add('drag-over');
}

function handleDragLeave(e) {
    e.currentTarget.classList.remove('drag-over');
}

function handleDrop(e) {
    e.preventDefault();
    e.currentTarget.classList.remove('drag-over');
    const files = e.dataTransfer.files;
    if (files.length === 0) return;
    const file = files[0];
    const ext = file.name.split('.').pop().toLowerCase();
    if (['jpg', 'jpeg', 'png', 'bmp'].includes(ext)) {
        handleImageFile(file);
    } else if (['mp4', 'avi', 'mov', 'mkv'].includes(ext)) {
        handleVideoFile(file);
    } else {
        alert(`不支持的文件格式: .${ext}`);
    }
}

// ============================================================
// 日志 & 实时列表
// ============================================================
function addLogEntry(filename, className, confidence, frameIdx) {
    const tbody = document.getElementById('log-tbody');
    const tr = document.createElement('tr');
    const now = new Date();
    const timeStr = fmtTime(now);

    tr.innerHTML = `
        <td>${timeStr}</td>
        <td>${esc(filename)}</td>
        <td>${esc(cn(className))}</td>
        <td>${(confidence * 100).toFixed(1)}%</td>
        <td>${frameIdx || '-'}</td>`;
    tbody.appendChild(tr);

    // 限制日志条目数量，防止 DOM 无限增长
    while (tbody.children.length > 500) tbody.removeChild(tbody.firstChild);

    const container = document.getElementById('log-table-container');
    container.scrollTop = container.scrollHeight;
}

function addRealtimeEntry(className, confidence) {
    const tbody = document.getElementById('realtime-tbody');
    const tr = document.createElement('tr');
    const now = new Date();
    const timeStr = fmtTime(now);

    const confPct = confidence * 100;
    let confClass = 'conf-low';
    if (confPct >= 80) confClass = 'conf-high';
    else if (confPct >= 50) confClass = 'conf-mid';

    tr.innerHTML = `
        <td>${timeStr}</td>
        <td>${esc(cn(className))}</td>
        <td class="${confClass}">${(confidence * 100).toFixed(1)}%</td>`;
    tbody.appendChild(tr);

    while (tbody.children.length > 200) tbody.removeChild(tbody.firstChild);

    const scrollParent = tbody.parentElement.parentElement;
    scrollParent.scrollTop = scrollParent.scrollHeight;

    document.getElementById('realtime-count').textContent = `检测数: ${tbody.children.length}`;
}

function clearRealtimeList() {
    document.getElementById('realtime-tbody').innerHTML = '';
    document.getElementById('realtime-count').textContent = '检测数: 0';
}

function clearStatsTable() {
    document.getElementById('stats-tbody').innerHTML = '';
    state.detectionCounts = {};
    state.totalDetections = 0;
    state.totalFiles = 0;
    updateStatCards();
    syncAnalysisStats();
}

function clearLogTable() {
    document.getElementById('log-tbody').innerHTML = '';
}

/** 重置分析页所有状态（state + 表格 + 卡片） */
function resetAnalysisPage() {
    state.detectionCounts = {};
    state.totalDetections = 0;
    state.totalFiles = 0;
    document.getElementById('stats-tbody').innerHTML = '';
    document.getElementById('log-tbody').innerHTML = '';
    document.getElementById('realtime-tbody').innerHTML = '';
    document.getElementById('realtime-count').textContent = '检测数: 0';
    updateStatCards();
    syncAnalysisStats();
}

// ============================================================
// 统计更新
// ============================================================
function updateStatCards() {
    document.getElementById('stat-files').textContent = state.totalFiles;
    document.getElementById('stat-detections').textContent = state.totalDetections;
    document.getElementById('stat-types').textContent = Object.keys(state.detectionCounts).length;
    // 同步分析页卡片
    syncAnalysisStats();
}

function updateStatsTable() {
    const tbody = document.getElementById('stats-tbody');
    tbody.innerHTML = '';
    const total = Object.values(state.detectionCounts).reduce((a, b) => a + b, 0);
    Object.entries(state.detectionCounts)
        .sort((a, b) => b[1] - a[1])
        .forEach(([cls, cnt]) => {
            const tr = document.createElement('tr');
            const pct = total > 0 ? (cnt / total * 100).toFixed(1) : '0';
            tr.innerHTML = `<td>${esc(cn(cls))}</td><td>${cnt}</td><td>${pct}%</td>`;
            tbody.appendChild(tr);
        });
}

// ============================================================
// 停止处理 — 修复版：根据当前状态智能停止
// ============================================================
function stopAllProcessing() {
    // 停止视频
    if (state.videoPlaying || state.videoPaused || state.videoWs) {
        stopVideoProcessing();
    }
    // 停止摄像头
    if (state.cameraRunning) {
        stopCamera();
    }
    // 标记批量中断（批量是同步请求，只能等它自然结束）
    state.batchRunning = false;
}

// ============================================================
// 清空结果（仅 UI + 后端数据，不停线程）
// ============================================================
function clearResultsUI() {
    resetAnalysisPage();

    state.currentAnnotatedImage = null;
    state.currentFile = null;

    document.getElementById('current-file').textContent = '文件: --';
    document.getElementById('current-result').textContent = '结果: 等待中...';
    document.getElementById('current-time').textContent = '耗时: --';
    document.getElementById('stat-fps').textContent = '--';

    document.getElementById('seek-slider').value = 0;
    document.getElementById('video-time').textContent = '00:00';
    document.getElementById('video-duration').textContent = '00:00';

    document.getElementById('btn-save-result').disabled = true;

    document.getElementById('drop-area').classList.remove('hidden');
    document.getElementById('image-display').classList.add('hidden');
    document.getElementById('video-controls').classList.add('hidden');
    // 清空 canvas
    const canvas = document.getElementById('detection-canvas');
    const ctx = canvas.getContext('2d');
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    canvas.style.display = 'none';

    document.getElementById('loading-overlay').classList.add('hidden');
}

/** 清空视图：只清 UI，不删后端数据 */
function clearResults() {
    stopAllProcessing();
    clearResultsUI();
    setStatus('视图已清空');
}

/** 删除所有历史数据（不可逆操作，需二次确认） */
async function deleteAllData() {
    if (!confirm('确认要删除所有检测历史数据吗？此操作不可逆！')) return;
    if (!confirm('再次确认：所有检测记录将被永久删除，是否继续？')) return;
    try {
        await API.post('/api/clear', {});
        clearResultsUI();
        setStatus('所有历史数据已删除');
    } catch (e) {
        alert('删除失败');
    }
}

// ============================================================
// 保存结果图 — 用 Blob 下载，兼容所有浏览器
// ============================================================
function saveResult() {
    const canvas = document.getElementById('detection-canvas');
    if (!canvas || canvas.width === 0 || canvas.height === 0) {
        alert('没有可保存的检测结果。');
        return;
    }

    const baseName = state.currentFile
        ? state.currentFile.replace(/\.[^.]+$/, '')
        : `检测结果_${Date.now()}`;
    const filename = `${baseName}_检测结果.png`;

    // 从 Canvas 导出（包含检测框）
    canvas.toBlob(function(blob) {
        const blobUrl = URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = blobUrl;
        link.download = filename;
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
        setTimeout(() => URL.revokeObjectURL(blobUrl), 5000);
        setStatus('结果图已保存');
    }, 'image/png');
}

// ============================================================
// 导出报告 — 从后端 API 导出全量历史数据（自动翻译 class_name 为中文）
// ============================================================
function downloadReport(format) {
    const filename = `检测报告_${new Date().toISOString().slice(0, 10)}.${format}`;
    const url = `/api/history/export/${format}`;
    setStatus(`正在导出 ${format.toUpperCase()} 报告...`);

    fetch(url, {
        method: 'GET',
        headers: { 'Authorization': `Bearer ${AUTH.getToken()}` },
    })
    .then(resp => {
        if (!resp.ok) throw new Error('导出失败');
        return resp.text();
    })
    .then(text => {
        let content, mimeType;

        if (format === 'json') {
            // JSON: 解析后为每条记录添加 class_name_cn 字段
            const data = JSON.parse(text);
            if (data.results && Array.isArray(data.results)) {
                data.results.forEach(r => {
                    if (r.class_name) {
                        r.class_name_cn = cn(r.class_name);
                    }
                });
            }
            content = JSON.stringify(data, null, 2);
            mimeType = 'application/json';
        } else {
            // CSV: 翻译 class_name 列
            if (text.charCodeAt(0) === 0xFEFF) text = text.slice(1);
            const lines = text.split(/\r?\n/).filter(l => l.trim());
            if (lines.length > 1) {
                const headers = lines[0].split(',');
                const idx = headers.findIndex(h => h.trim() === 'class_name');
                if (idx >= 0) {
                    for (let i = 1; i < lines.length; i++) {
                        const cols = lines[i].split(',');
                        if (cols[idx]) {
                            cols[idx] = cn(cols[idx].trim());
                            lines[i] = cols.join(',');
                        }
                    }
                }
            }
            content = lines.join('\n');
            mimeType = 'text/csv;charset=utf-8-sig';
        }

        const blob = new Blob([content], { type: mimeType });
        const blobUrl = URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = blobUrl;
        link.download = filename;
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
        setTimeout(() => URL.revokeObjectURL(blobUrl), 5000);
        setStatus(`报告已导出: ${filename}`);
    })
    .catch(e => {
        alert(`导出失败: ${e.message}`);
        setStatus('导出失败');
    });
}

// ============================================================
// 关于对话框
// ============================================================
function showAbout() {
    document.getElementById('about-modal').classList.add('active');
}

function closeAbout() {
    document.getElementById('about-modal').classList.remove('active');
}

document.addEventListener('click', (e) => {
    if (e.target.classList.contains('modal-overlay')) {
        e.target.classList.remove('active');
    }
});

// ============================================================
// 初始统计数据加载 — 从后端恢复上次会话数据
// ============================================================
async function loadInitialStats() {
    try {
        const [statsResp, classResp] = await Promise.all([
            API.get('/api/history/stats'),
            API.get('/api/history/stats/by-class'),
        ]);
        const stats = await statsResp.json();
        const classData = await classResp.json();

        state.totalFiles = stats.total_files || 0;
        state.totalDetections = stats.total_detections || 0;
        state.detectionCounts = {};
        if (classData.items) {
            classData.items.forEach(item => {
                state.detectionCounts[item.class_name] = item.count;
            });
        }
        updateStatCards();
        updateStatsTable();
    } catch (e) {
        // 加载失败静默处理（可能是新用户无数据）
    }
}

// ============================================================
// 工具函数
// ============================================================
function frameToTime(frameIdx, fps) {
    if (!fps || fps <= 0) return '--:--';
    const secs = Math.floor(frameIdx / fps);
    return `${String(Math.floor(secs / 60)).padStart(2, '0')}:${String(secs % 60).padStart(2, '0')}`;
}

function countBy(arr) {
    const counts = {};
    arr.forEach(item => { counts[item] = (counts[item] || 0) + 1; });
    return counts;
}

function fmtTime(date) {
    return `${String(date.getHours()).padStart(2, '0')}:${String(date.getMinutes()).padStart(2, '0')}:${String(date.getSeconds()).padStart(2, '0')}`;
}

// switchTab 已由 switchPage 替代，保留兼容入口

// ============================================================
// 历史记录
// ============================================================
let historyPage = 1;

async function loadHistory(page) {
    historyPage = page || 1;
    const type = document.getElementById('hist-type').value;
    const start = document.getElementById('hist-start').value;
    const end = document.getElementById('hist-end').value;
    const params = new URLSearchParams({ page: historyPage, size: 10 });
    if (type) params.set('task_type', type);
    if (start) params.set('start_date', start);
    if (end) params.set('end_date', end + 'T23:59:59');

    try {
        const resp = await API.get(`/api/history/tasks?${params}`);
        const data = await resp.json();
        renderHistoryTable(data);
    } catch (e) {
        console.error('History load error:', e);
    }
}

function renderHistoryTable(data) {
    const tbody = document.getElementById('history-tbody');
    tbody.innerHTML = '';
    data.items.forEach(task => {
        const tr = document.createElement('tr');
        const time = task.created_at ? task.created_at.slice(0, 19).replace('T', ' ') : '-';
        const statusCls = task.status === 'failed' ? 'style="color:#e06060;"' : '';
        tr.innerHTML = `
            <td>${time}</td>
            <td>${task.task_type}</td>
            <td>${esc(task.filename || '-')}</td>
            <td ${statusCls}>${task.status}</td>
            <td>${task.total_detections}</td>
            <td>${task.elapsed != null ? task.elapsed.toFixed(1) : '-'}</td>
            <td>
                <button class="small-btn" onclick="viewTaskDetail(${task.id})">详情</button>
                <button class="small-btn" style="color:#e06060;" onclick="deleteHistoryTask(${task.id})">删</button>
            </td>`;
        tbody.appendChild(tr);
    });

    // 分页
    const pag = document.getElementById('history-pagination');
    const totalPages = Math.ceil(data.total / 10) || 1;
    let html = '';
    if (historyPage > 1) html += `<button onclick="loadHistory(${historyPage - 1})">上一页</button>`;
    for (let i = 1; i <= totalPages && i <= 10; i++) {
        html += `<button onclick="loadHistory(${i})" ${i === historyPage ? 'class="active"' : ''}>${i}</button>`;
    }
    if (historyPage < totalPages) html += `<button onclick="loadHistory(${historyPage + 1})">下一页</button>`;
    html += `<span>共 ${data.total} 条</span>`;
    pag.innerHTML = html;
}

async function viewTaskDetail(taskId) {
    // 移除已有详情面板
    document.querySelectorAll('.history-detail').forEach(d => d.remove());
    try {
        const resp = await API.get(`/api/history/tasks/${taskId}`);
        const task = await resp.json();
        if (!task.results || task.results.length === 0) return;

        const div = document.createElement('div');
        div.className = 'history-detail';
        const time = task.created_at ? task.created_at.slice(0, 19).replace('T', ' ') : '-';
        let html = `<div class="detail-header">
            <span class="detail-meta">任务 #${task.id} · ${task.task_type} · ${time}</span>
            <span class="detail-meta">检测数: ${task.total_detections} · 耗时: ${task.elapsed != null ? task.elapsed.toFixed(1) : '-'}s · 设备: ${task.device}</span>
            <div class="detail-actions">
                <button class="small-btn" onclick="exportTaskDetail(${task.id},'csv')">导出CSV</button>
                <button class="small-btn" onclick="exportTaskDetail(${task.id},'json')">导出JSON</button>
                <button class="small-btn" onclick="closeTaskDetail()">关闭</button>
            </div>
        </div>`;
        html += '<table class="data-table"><thead><tr><th>类别</th><th>置信度</th><th>帧号</th><th>坐标</th></tr></thead><tbody>';
        task.results.forEach(r => {
            const bbox = r.bbox ? `[${r.bbox.map(v => Math.round(v)).join(',')}]` : '-';
            html += `<tr>
                <td>${esc(cn(r.class_name))}</td>
                <td>${(r.confidence * 100).toFixed(1)}%</td>
                <td>${r.frame_index != null ? r.frame_index : '-'}</td>
                <td style="font-size:10px;">${bbox}</td>
            </tr>`;
        });
        html += '</tbody></table>';
        div.innerHTML = html;
        document.querySelector('#page-history .page-content').appendChild(div);
    } catch (e) {
        console.error(e);
    }
}

function closeTaskDetail() {
    document.querySelectorAll('.history-detail').forEach(d => d.remove());
}

async function exportTaskDetail(taskId, format) {
    try {
        const resp = await API.get(`/api/history/export/${format}?task_id=${taskId}`);
        if (!resp.ok) throw new Error('导出失败');
        const text = await resp.text();

        let content, mimeType, filename;

        if (format === 'json') {
            const data = JSON.parse(text);
            if (data.results && Array.isArray(data.results)) {
                data.results.forEach(r => {
                    if (r.class_name) {
                        r.class_name_cn = cn(r.class_name);
                    }
                });
            }
            content = JSON.stringify(data, null, 2);
            mimeType = 'application/json';
            filename = `task_${taskId}.json`;
        } else {
            if (text.charCodeAt(0) === 0xFEFF) text = text.slice(1);
            const lines = text.split(/\r?\n/).filter(l => l.trim());
            if (lines.length > 1) {
                const headers = lines[0].split(',');
                const idx = headers.findIndex(h => h.trim() === 'class_name');
                if (idx >= 0) {
                    for (let i = 1; i < lines.length; i++) {
                        const cols = lines[i].split(',');
                        if (cols[idx]) {
                            cols[idx] = cn(cols[idx].trim());
                            lines[i] = cols.join(',');
                        }
                    }
                }
            }
            content = lines.join('\n');
            mimeType = 'text/csv;charset=utf-8-sig';
            filename = `task_${taskId}.csv`;
        }

        const blob = new Blob([content], { type: mimeType });
        const blobUrl = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = blobUrl;
        a.download = filename;
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        setTimeout(() => URL.revokeObjectURL(blobUrl), 5000);
    } catch (e) {
        alert('导出失败: ' + (e.message || ''));
    }
}

async function deleteHistoryTask(taskId) {
    if (!confirm('确认删除此任务及其检测结果?')) return;
    try {
        await API.del(`/api/history/tasks/${taskId}`);
        loadHistory(historyPage);
    } catch (e) {
        alert('删除失败');
    }
}

async function exportHistory(format) {
    const type = document.getElementById('hist-type').value;
    const start = document.getElementById('hist-start').value;
    const end = document.getElementById('hist-end').value;
    const params = new URLSearchParams();
    if (type) params.set('task_type', type);
    if (start) params.set('start_date', start);
    if (end) params.set('end_date', end + 'T23:59:59');

    try {
        const resp = await API.get(`/api/history/export/${format}?${params}`);
        const blob = await resp.blob();
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `detections.${format}`;
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        setTimeout(() => URL.revokeObjectURL(url), 5000);
    } catch (e) {
        alert('导出失败: ' + (e.message || ''));
    }
}

// ============================================================
// 用户管理 (管理员)
// ============================================================
let userMgmtPage = 1;

function openUserManagement() {
    document.getElementById('user-mgmt-modal').classList.add('active');
    loadUserList(1);
}

async function loadUserList(page) {
    userMgmtPage = page || 1;
    try {
        const resp = await API.get(`/api/users?page=${userMgmtPage}&size=15`);
        const data = await resp.json();
        renderUserTable(data);
    } catch (e) {
        console.error(e);
    }
}

function renderUserTable(data) {
    const tbody = document.getElementById('user-mgmt-tbody');
    tbody.innerHTML = '';
    const currentUser = AUTH.getUserInfo();
    data.items.forEach(u => {
        const tr = document.createElement('tr');
        const regTime = u.created_at ? u.created_at.slice(0, 19).replace('T', ' ') : '-';
        const loginTime = u.last_login ? u.last_login.slice(0, 19).replace('T', ' ') : '-';
        tr.innerHTML = `
            <td>${esc(u.username)}</td>
            <td>${esc(u.email || '-')}</td>
            <td>
                <select onchange="updateUserRole(${u.id}, this.value)" ${u.id === currentUser?.id ? 'disabled' : ''}>
                    <option value="admin" ${u.role === 'admin' ? 'selected' : ''}>admin</option>
                    <option value="operator" ${u.role === 'operator' ? 'selected' : ''}>operator</option>
                    <option value="viewer" ${u.role === 'viewer' ? 'selected' : ''}>viewer</option>
                </select>
            </td>
            <td>
                <button class="small-btn" onclick="toggleUserActive(${u.id})" ${u.id === currentUser?.id ? 'disabled' : ''}>
                    ${u.is_active ? '● 启用' : '○ 禁用'}
                </button>
            </td>
            <td style="font-size:11px;">${regTime}</td>
            <td style="font-size:11px;">${loginTime}</td>
            <td>
                <button class="small-btn" style="color:#e06060;" onclick="deleteUser(${u.id})"
                    ${u.id === currentUser?.id ? 'disabled' : ''}>删除</button>
            </td>`;
        tbody.appendChild(tr);
    });

    const pag = document.getElementById('user-pagination');
    const totalPages = Math.ceil(data.total / 15) || 1;
    let html = '';
    if (userMgmtPage > 1) html += `<button onclick="loadUserList(${userMgmtPage - 1})">上一页</button>`;
    for (let i = 1; i <= totalPages && i <= 10; i++) {
        html += `<button onclick="loadUserList(${i})" ${i === userMgmtPage ? 'class="active"' : ''}>${i}</button>`;
    }
    if (userMgmtPage < totalPages) html += `<button onclick="loadUserList(${userMgmtPage + 1})">下一页</button>`;
    html += `<span>共 ${data.total} 人</span>`;
    pag.innerHTML = html;
}

async function updateUserRole(userId, role) {
    try {
        await API.put(`/api/users/${userId}`, { role });
    } catch (e) {
        alert('修改失败');
    }
}

async function toggleUserActive(userId) {
    // 获取当前状态
    const tbody = document.getElementById('user-mgmt-tbody');
    // 简单 toggle
    try {
        const resp = await API.get(`/api/users/${userId}`);
        const user = await resp.json();
        await API.put(`/api/users/${userId}`, { is_active: !user.is_active });
        loadUserList(userMgmtPage);
    } catch (e) {
        alert('操作失败');
    }
}

async function deleteUser(userId) {
    if (!confirm('确认删除此用户?')) return;
    try {
        await API.del(`/api/users/${userId}`);
        loadUserList(userMgmtPage);
    } catch (e) {
        alert('删除失败');
    }
}

// ============================================================
// 修改密码
// ============================================================
function changePasswordDialog() {
    document.getElementById('pw-old').value = '';
    document.getElementById('pw-new').value = '';
    document.getElementById('pw-new2').value = '';
    document.getElementById('pw-error').classList.remove('show');
    document.getElementById('change-pw-modal').classList.add('active');
    document.getElementById('pw-old').focus();
}

function closeChangePwModal() {
    document.getElementById('change-pw-modal').classList.remove('active');
}

async function submitChangePassword(e) {
    e.preventDefault();
    const oldPw = document.getElementById('pw-old').value;
    const newPw = document.getElementById('pw-new').value;
    const newPw2 = document.getElementById('pw-new2').value;
    const errEl = document.getElementById('pw-error');
    errEl.classList.remove('show');

    if (newPw !== newPw2) {
        errEl.textContent = '两次输入的新密码不一致';
        errEl.classList.add('show');
        return false;
    }
    if (newPw.length < 6) {
        errEl.textContent = '新密码至少6位';
        errEl.classList.add('show');
        return false;
    }

    try {
        await AUTH.changePassword(oldPw, newPw);
        closeChangePwModal();
        alert('密码修改成功, 请重新登录');
        AUTH.logout();
    } catch (e) {
        errEl.textContent = e.message || '修改失败';
        errEl.classList.add('show');
    }
    return false;
}

/** 简单 XSS 防护 */
function esc(str) {
    const div = document.createElement('div');
    div.textContent = str;
    return div.innerHTML;
}
