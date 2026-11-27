/**
 * api.js — CivicAI API calls. No mock data: errors reach the UI.
 *
 * Routes (API Gateway HTTP API, Cognito JWT authorizer on all):
 *   POST  /upload-url                              generate_upload_url
 *   POST  /complaints                              submit_complaint
 *   GET   /complaints/my                           get_my_complaints
 *   GET   /complaints/{incident_id}                get_complaint
 *   GET   /admin/complaints                        admin_list_complaints
 *   PATCH /admin/complaints/{incident_id}/status   update_complaint_status
 */

import { api, ApiError, uploadToS3 } from './apiClient';
import { prepareImage } from './image';

// ---------------- Citizen ----------------

export const getMyComplaints = (filters = {}) => api.get('/complaints/my', filters);

export const getComplaint = (incidentId) =>
    api.get(`/complaints/${encodeURIComponent(incidentId)}`);

/**
 * Upload an image and wait for the S3-triggered process_image Lambda.
 *
 * @param {File} file
 * @param {(stage: string, percent?: number) => void} onStage
 * @returns {Promise<object>} the processed complaint record
 */
export async function uploadAndAnalyze(file, onStage = () => {}) {
    onStage('preparing');
    const image = await prepareImage(file);

    const presign = await api.post('/upload-url', {
        fileType: image.type,
        fileSize: image.blob.size,
    });

    onStage('uploading', 0);
    await uploadToS3(presign.upload_url, image.blob, presign.content_type, (p) =>
        onStage('uploading', p)
    );

    onStage('analyzing');
    return pollForComplaint(presign.incident_id);
}

async function pollForComplaint(incidentId, { attempts = 30, delayMs = 2000 } = {}) {
    for (let i = 0; i < attempts; i++) {
        await new Promise((resolve) => setTimeout(resolve, delayMs));
        try {
            const res = await getComplaint(incidentId);
            if (res.complaint) return res.complaint;
        } catch (err) {
            // 404 = still processing. Anything else is a real error.
            if (!(err instanceof ApiError) || err.status !== 404) throw err;
        }
    }
    throw new ApiError(
        'Image processing is taking longer than expected. Check "My Complaints" in a minute.',
        504
    );
}

export const submitComplaint = ({ incidentId, userNote, address, latitude, longitude }) =>
    api.post('/complaints', {
        incident_id: incidentId,
        userNote,
        address,
        latitude: latitude ?? undefined,
        longitude: longitude ?? undefined,
    });

// ---------------- Admin ----------------

export const getAdminComplaints = (filters = {}) => api.get('/admin/complaints', filters);

export const updateComplaintStatus = (incidentId, status, note) =>
    api.patch(`/admin/complaints/${encodeURIComponent(incidentId)}/status`, { status, note });
