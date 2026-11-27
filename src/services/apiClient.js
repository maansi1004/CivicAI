/**
 * apiClient.js — HTTP client for the CivicAI API Gateway.
 *
 * - Adds the Cognito ID token as "Authorization: Bearer <token>"
 * - Refreshes the token when it is about to expire
 * - Throws errors carrying the backend's { error } message and HTTP status
 */

import { API_BASE_URL } from '../config';
import { getIdToken, signOut } from './auth';

export class ApiError extends Error {
    constructor(message, status, data) {
        super(message);
        this.status = status;
        this.data = data;
    }
}

export async function apiRequest(endpoint, { method = 'GET', body, query } = {}) {
    const token = await getIdToken();
    if (!token) {
        signOut();
        throw new ApiError('Your session has expired. Please sign in again.', 401);
    }

    const params = query
        ? new URLSearchParams(
            Object.entries(query).filter(([, v]) => v !== undefined && v !== null && v !== '')
        ).toString()
        : '';
    const url = `${API_BASE_URL}${endpoint}${params ? `?${params}` : ''}`;

    let response;
    try {
        response = await fetch(url, {
            method,
            cache: 'no-store',
            headers: {
                Authorization: `Bearer ${token}`,
                ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}),
            },
            body: body !== undefined ? JSON.stringify(body) : undefined,
        });
    } catch {
        throw new ApiError('Network error — check your connection and API URL.', 0);
    }

    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
        if (response.status === 401) signOut();
        throw new ApiError(
            data.error || data.message || `Request failed (${response.status})`,
            response.status,
            data
        );
    }
    return data;
}

export const api = {
    get: (endpoint, query) => apiRequest(endpoint, { method: 'GET', query }),
    post: (endpoint, body) => apiRequest(endpoint, { method: 'POST', body }),
    patch: (endpoint, body) => apiRequest(endpoint, { method: 'PATCH', body }),
};

/**
 * PUT a file to a presigned S3 URL with upload progress.
 * The Content-Type must match the one the URL was signed with.
 */
export function uploadToS3(url, blob, contentType, onProgress) {
    return new Promise((resolve, reject) => {
        const xhr = new XMLHttpRequest();
        xhr.open('PUT', url);
        xhr.setRequestHeader('Content-Type', contentType);
        xhr.upload.onprogress = (e) => {
            if (e.lengthComputable && onProgress) onProgress(Math.round((e.loaded / e.total) * 100));
        };
        xhr.onload = () =>
            xhr.status >= 200 && xhr.status < 300
                ? resolve()
                : reject(new ApiError(`Image upload failed (${xhr.status})`, xhr.status));
        xhr.onerror = () => reject(new ApiError('Image upload failed — check the S3 bucket CORS settings.', 0));
        xhr.send(blob);
    });
}
