import { authService } from './authService';

const API_URL = '/api';

export interface AdminClient {
    id: number;
    username: string;
    email: string;
    is_admin: boolean;
    balance: number;
    created_at: string;
}

export interface AdminGeneration {
    filename: string;
    artist: string;
    timestamp: number;
}

export interface RagFile {
    filename: string;
    size: number;
    last_modified: number;
}

export const adminService = {
    async getClients(signal?: AbortSignal): Promise<AdminClient[]> {
        const token = localStorage.getItem('token');
        const response = await fetch(`${API_URL}/admin/clients`, {
            headers: { 'Authorization': `Bearer ${token}` },
            signal
        });
        if (response.status === 401) authService.handleUnauthorized();
        if (!response.ok) throw new Error('Failed to fetch clients');
        return response.json();
    },

    async getGenerations(signal?: AbortSignal): Promise<AdminGeneration[]> {
        const token = localStorage.getItem('token');
        const response = await fetch(`${API_URL}/admin/generations`, {
            headers: { 'Authorization': `Bearer ${token}` },
            signal
        });
        if (!response.ok) throw new Error('Failed to fetch generations');
        return response.json();
    },

    async deleteUser(userId: number) {
        const token = localStorage.getItem('token');
        const response = await fetch(`${API_URL}/admin/users/${userId}`, {
            method: 'DELETE',
            headers: { 'Authorization': `Bearer ${token}` }
        });
        if (!response.ok) throw new Error('Failed to delete user');
        return response.json();
    },

    async deleteZeroBalanceUsers() {
        const token = localStorage.getItem('token');
        const response = await fetch(`${API_URL}/admin/users/delete-zero-balance`, {
            method: 'DELETE',
            headers: { 'Authorization': `Bearer ${token}` }
        });
        if (!response.ok) throw new Error('Failed to delete zero balance users');
        return response.json();
    },

    async uploadRagFile(file: File) {
        const token = localStorage.getItem('token');
        const formData = new FormData();
        formData.append('file', file);

        const response = await fetch(`${API_URL}/admin/rag/upload`, {
            method: 'POST',
            headers: { 'Authorization': `Bearer ${token}` },
            body: formData
        });
        if (!response.ok) throw new Error('Failed to upload RAG file');
        return response.json();
    },

    async getRagFiles(signal?: AbortSignal): Promise<RagFile[]> {
        const token = localStorage.getItem('token');
        const response = await fetch(`${API_URL}/admin/rag/files`, {
            headers: { 'Authorization': `Bearer ${token}` },
            signal
        });
        if (!response.ok) throw new Error('Failed to fetch RAG files');
        return response.json();
    }
};
