import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { FileText, Flame, CheckCircle, Clock, AlertTriangle, Loader2 } from 'lucide-react';
import { getAdminComplaints } from '../../services/api';
import {
    CategoryTag, ErrorBanner, Loader, SeverityBadge, StatsCard, StatusBadge, TimeAgo,
} from '../../components/Shared/Shared';
import { computeStats } from '../../utils/stats';
import './Dashboard.css';

/** Admin dashboard — every number is computed from real complaint data. */
const Dashboard = () => {
    const [complaints, setComplaints] = useState([]);
    const [truncated, setTruncated] = useState(false);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState(null);

    useEffect(() => {
        getAdminComplaints({ limit: 200 })
            .then((res) => {
                setComplaints(res.complaints || []);
                setTruncated(Boolean(res.truncated));
            })
            .catch((err) => setError(err.message))
            .finally(() => setLoading(false));
    }, []);

    if (loading) return <div className="dash-page"><Loader size="lg" text="Loading dashboard..." /></div>;

    const stats = computeStats(complaints);
    const urgent = complaints
        .filter((c) => !['Resolved', 'Rejected'].includes(c.status))
        .sort((a, b) => (Number(b.priorityScore) || 0) - (Number(a.priorityScore) || 0))
        .slice(0, 8);

    return (
        <div className="dash-page">
            <div className="container">
                <div className="dash-header">
                    <div>
                        <h1 className="section-title">Dashboard</h1>
                        <p className="text-muted text-sm">
                            Complaint overview{truncated ? ' (most recent 500 complaints)' : ''}
                        </p>
                    </div>
                </div>
                <ErrorBanner message={error} />
                <div className="stats-grid">
                    <StatsCard icon={<FileText size={20} />} label="Total complaints" value={stats.total} />
                    <StatsCard icon={<Clock size={20} />} label="Pending" value={stats.byStatus.Pending} />
                    <StatsCard icon={<Loader2 size={20} />} label="In progress" value={stats.byStatus['In Progress']} />
                    <StatsCard icon={<CheckCircle size={20} />} label="Resolved" value={stats.byStatus.Resolved}
                        hint={`${stats.resolutionRate}% of total`} />
                </div>
                <div className="stats-grid" style={{ marginTop: 'var(--space-lg)' }}>
                    <StatsCard icon={<Flame size={20} />} label="Open high-priority (60+)" value={stats.highPriority} />
                    <StatsCard icon={<AlertTriangle size={20} />} label="Awaiting manual review" value={stats.needsReview} />
                    <StatsCard icon={<Clock size={20} />} label="Avg. time to resolve"
                        value={stats.avgResolutionHours == null ? '—' : `${stats.avgResolutionHours} h`} />
                </div>

                <div className="card" style={{ marginTop: 'var(--space-lg)' }}>
                    <h3 style={{ marginBottom: 'var(--space-md)' }}>Highest-priority open complaints</h3>
                    {urgent.length === 0 ? (
                        <p className="text-muted text-sm" style={{ padding: 'var(--space-lg)', textAlign: 'center' }}>
                            No open complaints.
                        </p>
                    ) : (
                        <div className="table-wrapper">
                            <table className="table">
                                <thead>
                                    <tr>
                                        <th scope="col">ID</th><th scope="col">Category</th><th scope="col">Severity</th>
                                        <th scope="col">Priority</th><th scope="col">Status</th>
                                        <th scope="col">Department</th><th scope="col">Submitted</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {urgent.map((c) => (
                                        <tr key={c.incident_id}>
                                            <td><Link to={`/complaint/${c.incident_id}`}><code>{c.incident_id.slice(0, 8)}</code></Link></td>
                                            <td><CategoryTag category={c.category} /></td>
                                            <td><SeverityBadge severity={c.severity} /></td>
                                            <td>{c.priorityScore}</td>
                                            <td><StatusBadge status={c.status} /></td>
                                            <td className="text-sm">{c.department}</td>
                                            <td><TimeAgo date={c.submitted_at || c.timestamp} /></td>
                                        </tr>
                                    ))}
                                </tbody>
                            </table>
                        </div>
                    )}
                </div>
            </div>
        </div>
    );
};

export default Dashboard;
