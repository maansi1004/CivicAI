import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ClipboardList, MapPin } from 'lucide-react';
import { getMyComplaints } from '../../services/api';
import { STATUSES } from '../../constants/civic';
import {
    CategoryTag, EmptyState, ErrorBanner, Loader, PriorityBar, SeverityBadge, StatusBadge, TimeAgo,
} from '../../components/Shared/Shared';
import './MyComplaints.css';

const MyComplaints = () => {
    const [complaints, setComplaints] = useState([]);
    const [nextToken, setNextToken] = useState(null);
    const [loading, setLoading] = useState(true);
    const [loadingMore, setLoadingMore] = useState(false);
    const [error, setError] = useState(null);
    const [status, setStatus] = useState('');

    useEffect(() => {
        setLoading(true);
        setError(null);
        getMyComplaints({ status, limit: 25 })
            .then((res) => {
                setComplaints(res.complaints || []);
                setNextToken(res.nextToken);
            })
            .catch((err) => setError(err.message))
            .finally(() => setLoading(false));
    }, [status]);

    const loadMore = async () => {
        setLoadingMore(true);
        try {
            const res = await getMyComplaints({ status, limit: 25, nextToken });
            setComplaints((prev) => [...prev, ...(res.complaints || [])]);
            setNextToken(res.nextToken);
        } catch (err) {
            setError(err.message);
        } finally {
            setLoadingMore(false);
        }
    };

    return (
        <div className="my-complaints-page">
            <div className="container">
                <div className="mc-header">
                    <h1 className="section-title">My Complaints</h1>
                    <Link to="/submit" className="btn btn-primary btn-sm">+ Report New</Link>
                </div>

                <div className="mc-filters" role="group" aria-label="Filter by status" style={{ flexWrap: 'wrap', marginBottom: '1.5rem' }}>
                    {['', ...STATUSES].map((s) => (
                        <button key={s || 'all'} className={`filter-chip ${status === s ? 'active' : ''}`}
                            aria-pressed={status === s} onClick={() => setStatus(s)}>
                            {s || 'All'}
                        </button>
                    ))}
                </div>

                <ErrorBanner message={error} onDismiss={() => setError(null)} />

                {loading ? (
                    <Loader text="Loading complaints..." />
                ) : complaints.length === 0 ? (
                    !error && (
                        <EmptyState
                            icon={<ClipboardList size={32} />}
                            title="No complaints found"
                            description={status ? `You have no ${status} complaints.` : "You haven't submitted any complaints yet."}
                            action={<Link to="/submit" className="btn btn-primary">Report an Issue</Link>}
                        />
                    )
                ) : (
                    <>
                        <div className="mc-list">
                            {complaints.map((c) => (
                                <Link key={c.incident_id} to={`/complaint/${c.incident_id}`} className="mc-card card card-glow">
                                    <div className="mc-card-top">
                                        <code className="mc-id">{c.incident_id.slice(0, 8)}</code>
                                        <StatusBadge status={c.status} />
                                    </div>
                                    <div className="mc-card-body">
                                        <CategoryTag category={c.category} />
                                        <p className="mc-desc">{c.description}</p>
                                        {c.address && (
                                            <p className="text-sm text-muted" style={{ display: 'flex', alignItems: 'center', gap: '4px', marginTop: '8px' }}>
                                                <MapPin size={14} aria-hidden="true" />
                                                <span className="truncate-text" title={c.address}>{c.address}</span>
                                            </p>
                                        )}
                                    </div>
                                    <div className="mc-card-meta">
                                        <div className="mc-prio">
                                            <span className="text-sm text-muted">Priority</span>
                                            <PriorityBar score={c.priorityScore} />
                                        </div>
                                        <div className="mc-info">
                                            <SeverityBadge severity={c.severity} />
                                            <TimeAgo date={c.submitted_at || c.timestamp} />
                                        </div>
                                    </div>
                                </Link>
                            ))}
                        </div>
                        {nextToken && (
                            <div style={{ textAlign: 'center', marginTop: 'var(--space-lg)' }}>
                                <button className="btn btn-secondary" onClick={loadMore} disabled={loadingMore}>
                                    {loadingMore ? 'Loading…' : 'Load more'}
                                </button>
                            </div>
                        )}
                    </>
                )}
            </div>
        </div>
    );
};

export default MyComplaints;
