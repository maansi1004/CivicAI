import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Camera, Cpu, Send, ArrowRight, MapPin } from 'lucide-react';
import { getMyComplaints } from '../../services/api';
import {
    CategoryTag, EmptyState, ErrorBanner, Loader, SeverityBadge, StatusBadge, TimeAgo,
} from '../../components/Shared/Shared';
import { computeStats } from '../../utils/stats';
import heroImage from '../../assets/hero-image.jpeg';
import './Home.css';

/** Citizen dashboard: welcome, report action, personal stats, recent complaints. */
const Home = ({ user }) => {
    const [complaints, setComplaints] = useState([]);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState(null);

    useEffect(() => {
        getMyComplaints({ limit: 100 })
            .then((res) => setComplaints(res.complaints || []))
            .catch((err) => setError(err.message))
            .finally(() => setLoading(false));
    }, []);

    const stats = computeStats(complaints);
    const firstName = (user?.name || '').split(' ')[0];

    return (
        <div className="home-page">
            <section className="hero">
                <div className="container">
                    <div className="hero-inner">
                        <div className="hero-text animate-fade-in">
                            <h1>Welcome{firstName ? `, ${firstName}` : ''}</h1>
                            <p className="hero-desc">
                                Report potholes, garbage, broken streetlights, waterlogging and other civic
                                issues with a photo. CivicAI identifies the issue, estimates its severity and
                                routes it to the responsible municipal department.
                            </p>
                            <div className="hero-actions">
                                <Link to="/submit" className="btn btn-primary btn-lg">
                                    <Camera size={16} /> Report an Issue
                                </Link>
                                <Link to="/my-complaints" className="btn btn-outline btn-lg">
                                    Track My Complaints <ArrowRight size={14} />
                                </Link>
                            </div>
                        </div>
                        <div className="hero-image animate-fade-in">
                            <img src={heroImage} alt="City street" className="hero-img" />
                        </div>
                    </div>
                    {!loading && !error && (
                        <div className="hero-stats animate-fade-in">
                            {[
                                [stats.total, 'My complaints'],
                                [stats.open, 'Open'],
                                [stats.byStatus['In Progress'], 'In progress'],
                                [stats.byStatus.Resolved, 'Resolved'],
                            ].map(([value, label]) => (
                                <div key={label} className="hero-stat">
                                    <span className="hero-stat-value">{value}</span>
                                    <span className="hero-stat-label">{label}</span>
                                </div>
                            ))}
                        </div>
                    )}
                </div>
            </section>

            <section className="nearby-section">
                <div className="container">
                    <div className="section-header-row">
                        <div>
                            <h2>Recent complaints</h2>
                            <p>Your latest reports and their status</p>
                        </div>
                        <Link to="/my-complaints" className="btn btn-secondary btn-sm">
                            View all <ArrowRight size={12} />
                        </Link>
                    </div>
                    <ErrorBanner message={error} />
                    {loading ? (
                        <Loader text="Loading your complaints..." />
                    ) : complaints.length === 0 && !error ? (
                        <EmptyState
                            icon={<Camera size={32} />}
                            title="No complaints yet"
                            description="Report your first civic issue with a photo."
                            action={<Link to="/submit" className="btn btn-primary">Report an Issue</Link>}
                        />
                    ) : (
                        <div className="nearby-grid">
                            {complaints.slice(0, 6).map((c) => (
                                <Link key={c.incident_id} to={`/complaint/${c.incident_id}`} className="complaint-card card card-glow">
                                    <div className="cc-header">
                                        <CategoryTag category={c.category} />
                                        <StatusBadge status={c.status} />
                                    </div>
                                    <p className="cc-desc">{c.description}</p>
                                    <div className="cc-meta">
                                        {c.address && (
                                            <span className="cc-meta-item"><MapPin size={13} /> {c.address.split(',')[0]}</span>
                                        )}
                                        <TimeAgo date={c.submitted_at || c.timestamp} />
                                    </div>
                                    <div className="cc-footer">
                                        <SeverityBadge severity={c.severity} />
                                        <span className="cc-priority">{c.department}</span>
                                    </div>
                                </Link>
                            ))}
                        </div>
                    )}
                </div>
            </section>

            <section className="how-section">
                <div className="container">
                    <div className="section-header">
                        <h2>How it works</h2>
                        <p>From photo to resolution</p>
                    </div>
                    <div className="steps-grid">
                        {[
                            { icon: <Camera size={24} />, num: '01', title: 'Upload a photo', desc: 'Take or choose a photo of the issue. Adding your location is optional.' },
                            { icon: <Cpu size={24} />, num: '02', title: 'AI analysis', desc: 'Amazon Nova or Amazon Rekognition identifies the issue; rules estimate severity and priority. Results that are not AI-analysed are clearly labelled.' },
                            { icon: <Send size={24} />, num: '03', title: 'Routed & tracked', desc: 'The complaint goes to the responsible department and you can follow every status update.' },
                        ].map((s) => (
                            <div key={s.num} className="step-card">
                                <div className="step-num">{s.num}</div>
                                <div className="step-icon" aria-hidden="true">{s.icon}</div>
                                <h3>{s.title}</h3>
                                <p>{s.desc}</p>
                            </div>
                        ))}
                    </div>
                </div>
            </section>
        </div>
    );
};

export default Home;
