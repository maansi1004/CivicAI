import { useEffect, useState } from 'react';
import { useParams, Link } from 'react-router-dom';
import { ArrowLeft, MapPin, Clock, User, AlertTriangle } from 'lucide-react';
import { getComplaint, updateComplaintStatus } from '../../services/api';
import { STATUS_TRANSITIONS, categoryLabel } from '../../constants/civic';
import {
    CategoryTag, ErrorBanner, Loader, PriorityBar, SeverityBadge, SourceBadge, StatusBadge,
    StatusTimeline, TimeAgo,
} from '../../components/Shared/Shared';
import './ComplaintDetail.css';

const StatusControl = ({ complaint, onUpdated }) => {
    const [status, setStatus] = useState('');
    const [note, setNote] = useState('');
    const [saving, setSaving] = useState(false);
    const [error, setError] = useState(null);
    const options = STATUS_TRANSITIONS[complaint.status] || [];

    const save = async () => {
        setSaving(true);
        setError(null);
        try {
            const res = await updateComplaintStatus(complaint.incident_id, status, note);
            onUpdated(res.complaint);
            setStatus('');
            setNote('');
        } catch (err) {
            setError(err.message);
        } finally {
            setSaving(false);
        }
    };

    if (!complaint.submitted_at) {
        return <p className="text-sm text-muted">Not yet submitted by the citizen.</p>;
    }
    return (
        <div>
            <ErrorBanner message={error} onDismiss={() => setError(null)} />
            <div className="input-group">
                <label htmlFor="new-status">Change status</label>
                <select id="new-status" className="input" value={status} onChange={(e) => setStatus(e.target.value)}>
                    <option value="">Select…</option>
                    {options.map((s) => <option key={s} value={s}>{s}</option>)}
                </select>
            </div>
            <div className="input-group">
                <label htmlFor="status-note">Note for the citizen (optional)</label>
                <textarea id="status-note" className="input" rows="2" maxLength={1000}
                    value={note} onChange={(e) => setNote(e.target.value)} />
            </div>
            <button className="btn btn-primary btn-sm" disabled={!status || saving} onClick={save}>
                {saving ? 'Saving…' : 'Update status'}
            </button>
        </div>
    );
};

const ComplaintDetail = ({ isAdmin = false }) => {
    const { id } = useParams();
    const [complaint, setComplaint] = useState(null);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState(null);

    useEffect(() => {
        setLoading(true);
        getComplaint(id)
            .then((res) => setComplaint(res.complaint))
            .catch((err) => setError(err.status === 404 ? 'Complaint not found.' : err.message))
            .finally(() => setLoading(false));
    }, [id]);

    const backLink = isAdmin ? '/complaints' : '/my-complaints';

    if (loading) return <div className="detail-page"><Loader size="lg" text="Loading complaint..." /></div>;
    if (error || !complaint) {
        return (
            <div className="detail-page"><div className="container">
                <Link to={backLink} className="back-link"><ArrowLeft size={16} /> Back</Link>
                <ErrorBanner message={error || 'Complaint not found.'} />
            </div></div>
        );
    }

    const c = complaint;
    return (
        <div className="detail-page">
            <div className="container">
                <Link to={backLink} className="back-link"><ArrowLeft size={16} /> Back to complaints</Link>
                <div className="detail-grid">
                    <div className="detail-main">
                        <div className="card">
                            <div className="detail-top">
                                <code className="detail-id">{c.incident_id}</code>
                                <StatusBadge status={c.status} />
                            </div>
                            <div className="detail-meta-row">
                                <CategoryTag category={c.category} />
                                <SourceBadge source={c.classification_source} />
                                <SeverityBadge severity={c.severity} />
                            </div>
                            {c.needs_review && (
                                <p className="text-sm" style={{ color: 'var(--warning)', marginTop: 8 }}>
                                    <AlertTriangle size={14} aria-hidden="true" /> Needs manual review
                                    {c.needs_review_reason ? `: ${c.needs_review_reason}` : ''}
                                    {c.suggested_category ? ` (AI suggestion: ${categoryLabel(c.suggested_category)})` : ''}
                                </p>
                            )}
                            {c.status === 'Rejected' && c.rejection_reason && (
                                <p className="text-sm" style={{ color: 'var(--danger)', marginTop: 8 }}>{c.rejection_reason}</p>
                            )}
                            {c.image_url && (
                                <div style={{ margin: 'var(--space-md) 0' }}>
                                    <img src={c.image_url} alt={`Photo of reported ${categoryLabel(c.category).toLowerCase()}`}
                                        style={{ width: '100%', maxHeight: '420px', objectFit: 'cover', borderRadius: '12px' }} />
                                </div>
                            )}
                            <p className="detail-desc">{c.description}</p>
                            <p className="text-sm text-muted"><SourceBadge source={c.description_source} /></p>
                            {c.visual_description && isAdmin && (
                                <p className="text-sm text-muted" style={{ marginTop: 8 }}>
                                    <strong>AI observation:</strong> {c.visual_description}
                                </p>
                            )}
                            {isAdmin && c.detected_labels?.length > 0 && (
                                <div className="text-sm" style={{ marginTop: 8, display: 'flex', flexWrap: 'wrap', gap: 6, alignItems: 'center' }}>
                                    <strong>Labels detected:</strong>
                                    {c.detected_labels.map((l) => (
                                        <span key={l.name} className="badge badge-source">
                                            {l.name} {Math.round(Number(l.confidence) * 100)}%
                                        </span>
                                    ))}
                                </div>
                            )}
                            {isAdmin && c.observed_issue && (
                                <p className="text-sm text-muted" style={{ marginTop: 8 }}>
                                    <strong>Finding:</strong> {c.observed_issue}
                                </p>
                            )}
                            {(c.address || c.latitude) && (
                                <div className="detail-location">
                                    <MapPin size={16} aria-hidden="true" />
                                    <span>
                                        {c.address}
                                        {c.latitude && (
                                            <> {c.address ? '· ' : ''}
                                                <a href={`https://www.openstreetmap.org/?mlat=${c.latitude}&mlon=${c.longitude}#map=18/${c.latitude}/${c.longitude}`}
                                                    target="_blank" rel="noreferrer">
                                                    {Number(c.latitude).toFixed(5)}, {Number(c.longitude).toFixed(5)}
                                                </a>
                                            </>
                                        )}
                                    </span>
                                </div>
                            )}
                            <div className="detail-stats-row">
                                <div className="detail-stat">
                                    <span className="detail-stat-label">Department</span>
                                    <span className="detail-stat-val">{c.department}</span>
                                </div>
                                <div className="detail-stat">
                                    <span className="detail-stat-label">Priority</span>
                                    <PriorityBar score={c.priorityScore} />
                                </div>
                                {c.confidence != null && (
                                    <div className="detail-stat">
                                        <span className="detail-stat-label">Model confidence</span>
                                        <span className="detail-stat-val">{Math.round(Number(c.confidence) * 100)}%</span>
                                    </div>
                                )}
                            </div>
                            {isAdmin && c.severity_reasons?.length > 0 && (
                                <div style={{ marginTop: 'var(--space-sm)' }}>
                                    <span className="detail-stat-label">Severity rules applied</span>
                                    <ul className="text-sm">{c.severity_reasons.map((r) => <li key={r}>{r}</li>)}</ul>
                                </div>
                            )}
                            {c.user_note && (
                                <div style={{ marginTop: 'var(--space-sm)' }}>
                                    <span className="detail-stat-label">Citizen notes</span>
                                    <p className="detail-desc">{c.user_note}</p>
                                </div>
                            )}
                        </div>
                    </div>
                    <div className="detail-sidebar">
                        <div className="card">
                            <h3 className="sidebar-title"><Clock size={16} aria-hidden="true" /> Info</h3>
                            <p className="text-sm text-muted">Reported: <TimeAgo date={c.submitted_at || c.timestamp} /></p>
                            <p className="text-sm text-muted">Last update: <TimeAgo date={c.updated_at} /></p>
                            {isAdmin && c.user_name && (
                                <p className="text-sm" style={{ marginTop: 8 }}>
                                    <User size={14} aria-hidden="true" style={{ marginRight: 4, verticalAlign: 'middle' }} />
                                    {c.user_name}{c.user_email ? ` · ${c.user_email}` : ''}
                                </p>
                            )}
                        </div>
                        {isAdmin && (
                            <div className="card" style={{ marginTop: 'var(--space-md)' }}>
                                <h3 className="sidebar-title">Manage</h3>
                                <StatusControl complaint={c} onUpdated={(updated) => setComplaint({ ...c, ...updated })} />
                            </div>
                        )}
                        <div className="card" style={{ marginTop: 'var(--space-md)' }}>
                            <h3 className="sidebar-title">Status timeline</h3>
                            <StatusTimeline history={c.status_history} />
                        </div>
                    </div>
                </div>
            </div>
        </div>
    );
};

export default ComplaintDetail;
