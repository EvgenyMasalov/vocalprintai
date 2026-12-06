const API_URL = '/api';

export const SESSION_EXPIRED_EVENT = 'vocalprint:session-expired';

export interface User {
    id: number;
    username: string;
    email: string;
}

export const authService = {
    async register(username: string, email: string, password: string, adminSecret?: string) {
        const response = await fetch(`${API_URL}/register`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ username, email, password, admin_secret: adminSecret }),
        });
        if (!response.ok) {
            const error = await response.json();
            throw new Error(error.detail || 'Registration failed');
        }
        const data = await response.json();
        if (data.is_admin) {
            localStorage.setItem('isAdmin', 'true');
        }
        return data;
    },

    async login(username: string, password: string) {
        const formData = new URLSearchParams();
        formData.append('username', username);
        formData.append('password', password);

        const response = await fetch(`${API_URL}/token`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
            body: formData,
        });

        if (!response.ok) {
            const error = await response.json();
            throw new Error(error.detail || 'Login failed');
        }

        const data = await response.json();
        localStorage.setItem('token', data.access_token);
        localStorage.setItem('username', username);
        if (data.is_admin) {
            localStorage.setItem('isAdmin', 'true');
        }
        return data;
    },

    logout() {
        localStorage.removeItem('token');
        localStorage.removeItem('username');
        localStorage.removeItem('isAdmin');
    },

    /**
     * Called when the API answers 401: the stored JWT is expired or invalid.
     * Clears the session and notifies the UI so the login form can reopen.
     */
    handleUnauthorized() {
        this.logout();
        window.dispatchEvent(new Event(SESSION_EXPIRED_EVENT));
    },

    isAdmin(): boolean {
        return localStorage.getItem('isAdmin') === 'true';
    },

    getCurrentUser(): string | null {
        return localStorage.getItem('username');
    },

    getToken(): string | null {
        return localStorage.getItem('token');
    },

    isAuthenticated(): boolean {
        return !!localStorage.getItem('token');
    }
};
