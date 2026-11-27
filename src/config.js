/**
 * config.js — Frontend configuration from Vite environment variables.
 * Copy .env.example to .env (development) or .env.production (build).
 */

function required(name) {
    const value = import.meta.env[name];
    if (!value) {
        console.error(`[CivicAI] Missing ${name}. Copy .env.example to .env and fill it in.`);
    }
    return value || '';
}

export const API_BASE_URL = required('VITE_API_BASE_URL').replace(/\/+$/, '');
export const COGNITO_REGION = import.meta.env.VITE_COGNITO_REGION || 'ap-southeast-2';
export const COGNITO_CLIENT_ID = required('VITE_COGNITO_CLIENT_ID');
export const ADMIN_GROUP = import.meta.env.VITE_ADMIN_GROUP || 'admin';
