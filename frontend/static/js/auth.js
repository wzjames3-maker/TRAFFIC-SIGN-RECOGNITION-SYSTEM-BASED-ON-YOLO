/**
 * 认证模块 — 登录/注册/Token 管理
 */

const AUTH = {
    _refreshTimer: null,

    /**
     * 获取当前 Token
     */
    getToken() {
        return sessionStorage.getItem('access_token');
    },

    /**
     * 保存 Token
     */
    setToken(token) {
        sessionStorage.setItem('access_token', token);
    },

    /**
     * 清除 Token
     */
    clearToken() {
        sessionStorage.removeItem('access_token');
        sessionStorage.removeItem('user_info');
        if (this._refreshTimer) {
            clearInterval(this._refreshTimer);
            this._refreshTimer = null;
        }
    },

    /**
     * 获取缓存的用户信息
     */
    getUserInfo() {
        try {
            const raw = sessionStorage.getItem('user_info');
            return raw ? JSON.parse(raw) : null;
        } catch {
            return null;
        }
    },

    setUserInfo(info) {
        sessionStorage.setItem('user_info', JSON.stringify(info));
    },

    /**
     * 获取 Token 过期时间 (Unix 秒)
     */
    getTokenExp() {
        const token = this.getToken();
        if (!token) return 0;
        try {
            const payload = JSON.parse(atob(token.split('.')[1]));
            return payload.exp || 0;
        } catch {
            return 0;
        }
    },

    /**
     * 检查是否已认证 (token 存在且未过期)
     */
    isAuthenticated() {
        const token = this.getToken();
        if (!token) return false;
        const exp = this.getTokenExp();
        if (!exp) return false;
        const now = Math.floor(Date.now() / 1000);
        return exp > now;
    },

    /**
     * 要求认证 — 未登录跳转登录页
     */
    requireAuth() {
        if (!this.isAuthenticated()) {
            window.location.href = '/login';
        }
    },

    /**
     * 刷新 Token — 在过期前调用后端 refresh 接口获取新 Token
     */
    async _doRefresh() {
        const token = this.getToken();
        if (!token) return;
        try {
            const resp = await fetch('/api/auth/refresh', {
                method: 'POST',
                headers: { 'Authorization': `Bearer ${token}` },
            });
            if (resp.ok) {
                const data = await resp.json();
                this.setToken(data.access_token);
                if (data.user_info) this.setUserInfo(data.user_info);
            }
        } catch (e) {
            // 刷新失败不处理，让下次请求的 401 拦截来踢出
        }
    },

    /**
     * 启动 Token 自动续期定时器
     * 在 Token 剩余有效期不足 15 分钟时自动刷新
     */
    startTokenRefresh() {
        if (this._refreshTimer) clearInterval(this._refreshTimer);
        // 每 5 分钟检查一次
        this._refreshTimer = setInterval(() => {
            if (!this.isAuthenticated()) return;
            const exp = this.getTokenExp();
            const now = Math.floor(Date.now() / 1000);
            const remaining = exp - now;
            // 剩余不足 15 分钟 (900秒) 时刷新
            if (remaining < 900 && remaining > 0) {
                this._doRefresh();
            }
        }, 5 * 60 * 1000);
    },

    /**
     * 退出登录
     */
    async logout() {
        const token = this.getToken();
        if (token) {
            try {
                await fetch('/api/auth/logout', {
                    method: 'POST',
                    headers: { 'Authorization': `Bearer ${token}` },
                });
            } catch (e) {}
        }
        this.clearToken();
        window.location.href = '/login';
    },

    /**
     * 修改密码
     */
    async changePassword(oldPw, newPw) {
        const token = this.getToken();
        const resp = await fetch('/api/auth/password', {
            method: 'PUT',
            headers: {
                'Content-Type': 'application/json',
                'Authorization': `Bearer ${token}`,
            },
            body: JSON.stringify({ old_password: oldPw, new_password: newPw }),
        });
        const data = await resp.json();
        if (!resp.ok) throw new Error(data.detail || '修改失败');
        return data;
    },
};


/**
 * 切换登录/注册 Tab
 */
function switchForm(type) {
    document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
    document.querySelectorAll('.form').forEach(f => f.classList.remove('active'));

    if (type === 'login') {
        document.querySelector('.tab-btn:nth-child(1)').classList.add('active');
        document.getElementById('login-form').classList.add('active');
    } else {
        document.querySelector('.tab-btn:nth-child(2)').classList.add('active');
        document.getElementById('register-form').classList.add('active');
    }

    // 清除消息
    document.getElementById('login-error').classList.remove('show');
    document.getElementById('register-error').classList.remove('show');
    document.getElementById('register-success').classList.remove('show');
}


/**
 * 登录页初始化 — 检查注册开关
 */
document.addEventListener('DOMContentLoaded', async () => {
    const registerTab = document.getElementById('register-tab');
    if (!registerTab) return;  // 不在登录页

    try {
        const resp = await fetch('/api/auth/config');
        if (resp.ok) {
            const data = await resp.json();
            if (data.allow_registration) {
                registerTab.style.display = '';
            }
        }
    } catch (e) {
        // 获取配置失败，默认隐藏注册
    }
});

/**
 * 登录
 */
async function handleLogin(e) {
    e.preventDefault();
    const btn = document.getElementById('login-submit');
    const errEl = document.getElementById('login-error');
    errEl.classList.remove('show');

    btn.disabled = true;
    btn.textContent = '登录中...';

    try {
        const resp = await fetch('/api/auth/login', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                username: document.getElementById('login-username').value.trim(),
                password: document.getElementById('login-password').value,
            }),
        });

        const data = await resp.json();

        if (!resp.ok) {
            errEl.textContent = data.detail || '登录失败';
            errEl.classList.add('show');
            btn.disabled = false;
            btn.textContent = '登 录';
            return;
        }

        AUTH.setToken(data.access_token);
        AUTH.setUserInfo(data.user_info);
        window.location.href = '/';
    } catch (e) {
        errEl.textContent = '网络错误, 请稍后重试';
        errEl.classList.add('show');
    }

    btn.disabled = false;
    btn.textContent = '登 录';
    return false;
}

/**
 * 注册
 */
async function handleRegister(e) {
    e.preventDefault();
    const btn = document.getElementById('register-submit');
    const errEl = document.getElementById('register-error');
    const successEl = document.getElementById('register-success');
    errEl.classList.remove('show');
    successEl.classList.remove('show');

    const password = document.getElementById('reg-password').value;
    const password2 = document.getElementById('reg-password2').value;

    if (password !== password2) {
        errEl.textContent = '两次密码输入不一致';
        errEl.classList.add('show');
        return false;
    }

    btn.disabled = true;
    btn.textContent = '注册中...';

    try {
        const body = {
            username: document.getElementById('reg-username').value.trim(),
            password: password,
        };
        const email = document.getElementById('reg-email').value.trim();
        if (email) body.email = email;

        const resp = await fetch('/api/auth/register', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(body),
        });

        const data = await resp.json();

        if (!resp.ok) {
            const detail = typeof data.detail === 'string' ? data.detail
                : (Array.isArray(data.detail) ? data.detail[0].msg : '注册失败');
            errEl.textContent = detail;
            errEl.classList.add('show');
            btn.disabled = false;
            btn.textContent = '注 册';
            return;
        }

        successEl.textContent = '注册成功! 请登录';
        successEl.classList.add('show');

        // 自动切换到登录
        setTimeout(() => switchForm('login'), 1500);
    } catch (e) {
        errEl.textContent = '网络错误, 请稍后重试';
        errEl.classList.add('show');
    }

    btn.disabled = false;
    btn.textContent = '注 册';
    return false;
}
