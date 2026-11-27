/**
 * civic.js — Vocabularies shared with the backend.
 * Keep in sync with backend/layers/shared/python/civic_constants.py.
 */

export const CATEGORIES = {
    pothole: { label: 'Pothole', icon: 'construction', color: '#EA580C' },
    road_damage: { label: 'Road damage', icon: 'construction', color: '#C2410C' },
    garbage: { label: 'Garbage accumulation', icon: 'trash', color: '#65A30D' },
    waterlogging: { label: 'Waterlogging', icon: 'droplets', color: '#3B82F6' },
    drainage: { label: 'Drainage issue', icon: 'waves', color: '#0EA5E9' },
    streetlight: { label: 'Broken streetlight', icon: 'lightbulb', color: '#EAB308' },
    infrastructure: { label: 'Damaged public infrastructure', icon: 'building', color: '#8B5CF6' },
    other: { label: 'Other civic issue', icon: 'help', color: '#64748B' },
    unknown: { label: 'Unclassified', icon: 'help', color: '#94A3B8' },
};

export const STATUSES = ['Pending', 'Under Review', 'In Progress', 'Resolved', 'Rejected'];

export const STATUS_CONFIG = {
    Pending: { label: 'Pending', className: 'badge-pending', selectClass: 'status-pending' },
    'Under Review': { label: 'Under Review', className: 'badge-review', selectClass: 'status-review' },
    'In Progress': { label: 'In Progress', className: 'badge-in-progress', selectClass: 'status-progress' },
    Resolved: { label: 'Resolved', className: 'badge-resolved', selectClass: 'status-resolved' },
    Rejected: { label: 'Rejected', className: 'badge-rejected', selectClass: 'status-rejected' },
};

// Mirrors STATUS_TRANSITIONS in the backend (the backend enforces it).
export const STATUS_TRANSITIONS = {
    Pending: ['Under Review', 'In Progress', 'Rejected'],
    'Under Review': ['In Progress', 'Resolved', 'Rejected'],
    'In Progress': ['Under Review', 'Resolved', 'Rejected'],
    Resolved: ['Under Review'],
    Rejected: ['Under Review'],
};

export const SEVERITY_CONFIG = {
    Critical: { className: 'badge-critical' },
    High: { className: 'badge-high' },
    Medium: { className: 'badge-medium' },
    Low: { className: 'badge-low' },
    Unassessed: { className: 'badge-unassessed' },
};

export const SOURCE_LABELS = {
    ai_vision: 'AI (Amazon Nova Lite)',
    rekognition: 'AI (Amazon Rekognition)',
    yolo_model: 'AI (YOLOv8 model)',
    fallback: 'Fallback — not AI-analysed',
    rules: 'Rule-based',
    ai_text: 'AI-generated text',
    template: 'Template text',
};

export const DEPARTMENTS = [
    'Roads Department',
    'Sanitation Department',
    'Electrical Department',
    'Drainage Department',
    'Public Works Department',
    'Municipal Grievance Cell',
];

export const categoryLabel = (key) => CATEGORIES[key]?.label || key || 'Unclassified';
