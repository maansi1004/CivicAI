import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { ClipboardList, ArrowUpDown, Search, Download, RefreshCw } from 'lucide-react';
import { getAdminComplaints, updateComplaintStatus } from '../../services/api';
import {
    CATEGORIES, DEPARTMENTS, STATUSES, STATUS_CONFIG, STATUS_TRANSITIONS, categoryLabel,
} from '../../constants/civic';
import {
    CategoryTag, EmptyState, ErrorBanner, Loader, PriorityBar, SeverityBadge, SourceBadge,
} from '../../components/Shared/Shared';
import { computeStats, toCsv } from '../../utils/stats';
import './AdminComplaints.css';

const AdminComplaints = () => {
    const [complaints, setComplaints] = useState([]);
    const [truncated, setTruncated] = useState(false);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState(null);
    const [filters, setFilters] = useState({ status: '', category: '', department: '', minPriority: '', needsReview: '' });
    const [search, setSearch] = useState('');
    const [sort, setSort] = useState({ field: 'timestamp', dir: 'desc' });
    const [updatingId, setUpdatingId] = useState(null);

    const load = useCallback(() => {
        setLoading(true);
        setError(null);
        getAdminComplaints({ ...filters, limit: 200 })
            .then((res) => {
                setComplaints(res.complaints || []);
                setTruncated(Boolean(res.truncated || res.nextToken));
            })
            .catch((err) => setError(err.message))
            .finally(() => setLoading(false));
    }, [filters]);

    useEffect(load, [load]);

    const setFilter = (name, value) => setFilters((f) => ({ ...f, [name]: value }));

    const handleStatusChange = async (incidentId, newStatus) => {
        setUpdatingId(incidentId);
        setError(null);
        try {
            const res = await updateComplaintStatus(incidentId, newStatus, '');
            setComplaints((list) => list.map((c) =>
                c.incident_id === incidentId ? { ...c, ...res.complaint } : c));
        } catch (err) {
            setError(err.message);
        } finally {
            setUpdatingId(null);
        }
    };

    const displayed = useMemo(() => {
        const q = search.trim().toLowerCase();
        const filtered = q
            ? complaints.filter((c) =>
                [c.incident_id, c.description, c.address, c.user_name, c.department, categoryLabel(c.category)]
                    .some((v) => (v || '').toLowerCase().includes(q)))
            : complaints;
        const value = (c) =>
            sort.field === 'timestamp' ? new Date(c.submitted_at || c.timestamp).getTime() || 0
                : sort.field === 'priorityScore' ? Number(c.priorityScore) || 0
                    : (c.address || '').toLowerCase();
        return [...filtered].sort((a, b) => {
            const diff = value(a) < value(b) ? -1 : value(a) > value(b) ? 1 : 0;
            return sort.dir === 'asc' ? diff : -diff;
        });
    }, [complaints, search, sort]);

    const stats = computeStats(complaints);

    const toggleSort = (field) =>
        setSort((s) => ({ field, dir: s.field === field && s.dir === 'desc' ? 'asc' : 'desc' }));

    const exportCsv = () => {
        const rows = [
            ['Incident ID', 'Category', 'Classification source', 'Severity', 'Priority', 'Status',
                'Department', 'Location', 'Reported by', 'Submitted', 'Description'],
            ...displayed.map((c) => [
                c.incident_id, categoryLabel(c.category), c.classification_source, c.severity,
                c.priorityScore, c.status, c.department, c.address, c.user_name,
                c.submitted_at ? new Date(c.submitted_at).toLocaleString() : '', c.description,
            ]),
        ];
        const blob = new Blob([toCsv(rows)], { type: 'text/csv;charset=utf-8;' });
        const url = URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = url;
        link.download = `civicai_complaints_${new Date().toISOString().slice(0, 10)}.csv`;
        link.click();
        URL.revokeObjectURL(url);
    };

    return (
        <div className="admin-complaints-page">
            <div className="container" style={{ maxWidth: '1200px' }}>
                <div className="ac-header">
                    <div>
                        <h1 className="section-title">All Complaints</h1>
                        <p className="text-muted text-sm">Review, prioritise and update citizen complaints</p>
                    </div>
                    <div style={{ display: 'flex', gap: 'var(--space-sm)' }}>
                        <button className="btn btn-secondary btn-sm" onClick={load} disabled={loading}>
                            <RefreshCw size={14} className={loading ? 'spin-icon' : ''} /> Refresh
                        </button>
                        <button className="btn btn-secondary btn-sm export-btn" onClick={exportCsv} disabled={!displayed.length}>
                            <Download size={14} /> Export CSV
                        </button>
                    </div>
                </div>

                {!loading && !filters.status && (
                    <div className="status-summary-grid">
                        <button className="status-summary-card" onClick={() => setFilter('status', '')}>
                            <div><span className="ssc-value">{stats.total}</span><span className="ssc-label">Total</span></div>
                        </button>
                        {STATUSES.map((s) => (
                            <button key={s} className="status-summary-card" onClick={() => setFilter('status', s)}>
                                <div><span className="ssc-value">{stats.byStatus[s]}</span><span className="ssc-label">{s}</span></div>
                            </button>
                        ))}
                    </div>
                )}

                <div className="ac-toolbar card">
                    <div className="ac-search-wrapper">
                        <Search size={16} className="ac-search-icon" aria-hidden="true" />
                        <input type="search" className="ac-search-input" aria-label="Search complaints"
                            placeholder="Search by ID, description, location, name…"
                            value={search} onChange={(e) => setSearch(e.target.value)} />
                    </div>
                    <div className="ac-filters">
                        <select className="input" aria-label="Status" value={filters.status} onChange={(e) => setFilter('status', e.target.value)}>
                            <option value="">All statuses</option>
                            {STATUSES.map((s) => <option key={s}>{s}</option>)}
                        </select>
                        <select className="input" aria-label="Category" value={filters.category} onChange={(e) => setFilter('category', e.target.value)}>
                            <option value="">All categories</option>
                            {Object.entries(CATEGORIES).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
                        </select>
                        <select className="input" aria-label="Department" value={filters.department} onChange={(e) => setFilter('department', e.target.value)}>
                            <option value="">All departments</option>
                            {DEPARTMENTS.map((d) => <option key={d}>{d}</option>)}
                        </select>
                        <select className="input" aria-label="Minimum priority" value={filters.minPriority} onChange={(e) => setFilter('minPriority', e.target.value)}>
                            <option value="">Any priority</option>
                            <option value="80">Urgent (80+)</option>
                            <option value="60">High (60+)</option>
                            <option value="40">Normal (40+)</option>
                        </select>
                        <label className="text-sm" style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
                            <input type="checkbox" checked={filters.needsReview === 'true'}
                                onChange={(e) => setFilter('needsReview', e.target.checked ? 'true' : '')} />
                            Needs review
                        </label>
                        <span className="results-count text-muted text-sm" style={{ marginLeft: 'auto' }}>
                            {displayed.length} shown{truncated ? ' (more available — narrow the filters)' : ''}
                        </span>
                    </div>
                </div>

                <ErrorBanner message={error} onDismiss={() => setError(null)} />

                {loading ? (
                    <Loader text="Loading complaints..." />
                ) : displayed.length === 0 ? (
                    <EmptyState icon={<ClipboardList size={32} />} title="No complaints match"
                        description="Submitted complaints will appear here." />
                ) : (
                    <div className="card" style={{ padding: 0, overflowX: 'auto' }}>
                        <table className="admin-table">
                            <thead>
                                <tr>
                                    <th scope="col">ID</th>
                                    <th scope="col">Category</th>
                                    <th scope="col">Severity</th>
                                    <th scope="col" className="sortable-header" onClick={() => toggleSort('priorityScore')}>
                                        Priority <ArrowUpDown size={12} className="sort-icon" />
                                    </th>
                                    <th scope="col" className="sortable-header" onClick={() => toggleSort('timestamp')}>
                                        Submitted <ArrowUpDown size={12} className="sort-icon" />
                                    </th>
                                    <th scope="col">Department</th>
                                    <th scope="col" className="sortable-header" onClick={() => toggleSort('location')}>
                                        Location <ArrowUpDown size={12} className="sort-icon" />
                                    </th>
                                    <th scope="col">Status</th>
                                </tr>
                            </thead>
                            <tbody>
                                {displayed.map((c) => (
                                    <tr key={c.incident_id}>
                                        <td className="id-cell">
                                            <Link to={`/complaint/${c.incident_id}`}>{c.incident_id.slice(0, 8)}</Link>
                                        </td>
                                        <td>
                                            <CategoryTag category={c.category} />
                                            {c.classification_source === 'fallback' && <SourceBadge source="fallback" />}
                                        </td>
                                        <td><SeverityBadge severity={c.severity} /></td>
                                        <td><div style={{ width: 80 }}><PriorityBar score={c.priorityScore} /></div></td>
                                        <td className="date-cell">
                                            {new Date(c.submitted_at || c.timestamp).toLocaleDateString()}
                                        </td>
                                        <td className="text-sm dept-cell">{c.department}</td>
                                        <td className="location-cell text-sm text-muted">
                                            <div className="truncate-text" title={c.address}>{c.address || '—'}</div>
                                        </td>
                                        <td className="action-cell">
                                            {updatingId === c.incident_id ? (
                                                <span className="text-sm">Updating…</span>
                                            ) : (
                                                <select
                                                    aria-label={`Status of ${c.incident_id.slice(0, 8)}`}
                                                    className={`status-select ${STATUS_CONFIG[c.status]?.selectClass || ''}`}
                                                    value={c.status}
                                                    onChange={(e) => handleStatusChange(c.incident_id, e.target.value)}
                                                >
                                                    <option value={c.status}>{c.status}</option>
                                                    {(STATUS_TRANSITIONS[c.status] || []).map((s) => (
                                                        <option key={s} value={s}>→ {s}</option>
                                                    ))}
                                                </select>
                                            )}
                                        </td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                )}
            </div>
        </div>
    );
};

export default AdminComplaints;
