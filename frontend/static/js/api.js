/**
 * 统一请求封装 — 自动注入 Token, 401 拦截
 */

const API = {
    /**
     * 通用请求
     */
    async request(url, options = {}) {
        const token = AUTH.getToken();
        const headers = { ...options.headers };

        if (token) {
            headers['Authorization'] = `Bearer ${token}`;
        }

        const resp = await fetch(url, { ...options, headers });

        // 401 拦截 — 清除 token 并跳转登录
        if (resp.status === 401) {
            AUTH.clearToken();
            if (window.location.pathname !== '/login') {
                window.location.href = '/login';
            }
            const data = await resp.json().catch(() => ({}));
            throw new Error(data.detail || '认证失败, 请重新登录');
        }

        return resp;
    },

    async get(url) {
        return this.request(url);
    },

    async post(url, body) {
        return this.request(url, {
            method: 'POST',
            headers: body instanceof FormData ? {} : { 'Content-Type': 'application/json' },
            body: body instanceof FormData ? body : JSON.stringify(body),
        });
    },

    async put(url, body) {
        return this.request(url, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(body),
        });
    },

    async del(url) {
        return this.request(url, { method: 'DELETE' });
    },

    /**
     * 创建 WebSocket, URL 自动附带 ?token=xxx
     */
    createWebSocket(path) {
        const token = AUTH.getToken();
        const protocol = location.protocol === 'https:' ? 'wss:' : 'ws:';
        const sep = path.includes('?') ? '&' : '?';
        return new WebSocket(`${protocol}//${location.host}${path}${sep}token=${encodeURIComponent(token || '')}`);
    },
};
