/**
 * stats.js — Aggregate complaint lists for dashboards (computed from real
 * API data; no separate stats endpoint is needed).
 */

import { CATEGORIES, STATUSES } from '../constants/civic';

export function computeStats(complaints = []) {
    const byStatus = Object.fromEntries(STATUSES.map((s) => [s, 0]));
    const byCategory = {};
    const byDepartment = {};
    const byMonth = {};
    let resolutionHours = 0;
    let resolvedWithTime = 0;

    for (const c of complaints) {
        byStatus[c.status] = (byStatus[c.status] || 0) + 1;
        byCategory[c.category] = (byCategory[c.category] || 0) + 1;

        const dept = c.department || 'Unassigned';
        byDepartment[dept] = byDepartment[dept] || { dept, open: 0, resolved: 0 };
        if (c.status === 'Resolved') byDepartment[dept].resolved += 1;
        else if (c.status !== 'Rejected') byDepartment[dept].open += 1;

        const created = new Date(c.submitted_at || c.timestamp);
        if (!Number.isNaN(created.getTime())) {
            const month = created.toISOString().slice(0, 7);
            byMonth[month] = byMonth[month] || { month, complaints: 0, resolved: 0 };
            byMonth[month].complaints += 1;
            if (c.status === 'Resolved') byMonth[month].resolved += 1;
        }

        if (c.status === 'Resolved' && c.resolved_at && c.submitted_at) {
            const hours = (new Date(c.resolved_at) - new Date(c.submitted_at)) / 3_600_000;
            if (hours >= 0) {
                resolutionHours += hours;
                resolvedWithTime += 1;
            }
        }
    }

    const total = complaints.length;
    const closed = byStatus.Resolved + byStatus.Rejected;
    return {
        total,
        byStatus,
        open: total - closed,
        highPriority: complaints.filter(
            (c) => Number(c.priorityScore) >= 60 && !['Resolved', 'Rejected'].includes(c.status)
        ).length,
        needsReview: complaints.filter((c) => c.needs_review && c.status === 'Pending').length,
        resolutionRate: total ? Math.round((byStatus.Resolved / total) * 100) : 0,
        avgResolutionHours: resolvedWithTime ? Math.round(resolutionHours / resolvedWithTime) : null,
        categoryBreakdown: Object.entries(byCategory).map(([key, value]) => ({
            name: CATEGORIES[key]?.label || key,
            value,
            color: CATEGORIES[key]?.color || '#94A3B8',
        })),
        departmentBreakdown: Object.values(byDepartment),
        monthlyTrend: Object.values(byMonth).sort((a, b) => a.month.localeCompare(b.month)),
    };
}

/** CSV with proper quoting and spreadsheet formula-injection protection. */
export function toCsv(rows) {
    const cell = (value) => {
        let text = value === null || value === undefined ? '' : String(value);
        if (/^[=+\-@\t\r]/.test(text)) text = `'${text}`;
        return `"${text.replace(/"/g, '""')}"`;
    };
    return rows.map((row) => row.map(cell).join(',')).join('\r\n');
}
