import { useEffect, useState } from 'react';
import {
    PieChart, Pie, Cell, LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip,
    ResponsiveContainer, BarChart, Bar, Legend,
} from 'recharts';
import { getAdminComplaints } from '../../services/api';
import { EmptyState, ErrorBanner, Loader } from '../../components/Shared/Shared';
import { computeStats } from '../../utils/stats';
import './Analytics.css';

const tooltipStyle = {
    background: 'var(--bg-secondary)', border: '1px solid var(--border)',
    borderRadius: '8px', color: 'var(--text-primary)',
};

const Analytics = () => {
    const [complaints, setComplaints] = useState([]);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState(null);

    useEffect(() => {
        getAdminComplaints({ limit: 200 })
            .then((res) => setComplaints(res.complaints || []))
            .catch((err) => setError(err.message))
            .finally(() => setLoading(false));
    }, []);

    if (loading) return <div className="analytics-page"><Loader size="lg" text="Loading analytics..." /></div>;

    const stats = computeStats(complaints);

    return (
        <div className="analytics-page">
            <div className="container">
                <div className="analytics-header">
                    <div>
                        <h1 className="section-title">Analytics</h1>
                        <p className="text-muted text-sm">Computed from submitted complaints</p>
                    </div>
                </div>
                <ErrorBanner message={error} />
                {!error && stats.total === 0 ? (
                    <EmptyState title="No data yet" description="Charts appear once complaints are submitted." />
                ) : (
                    <>
                        <div className="analytics-kpi-row">
                            {[
                                [`${stats.resolutionRate}%`, 'Resolution rate'],
                                [stats.avgResolutionHours == null ? '—' : `${stats.avgResolutionHours} h`, 'Avg. time to resolve'],
                                [stats.open, 'Open complaints'],
                                [stats.needsReview, 'Awaiting review'],
                            ].map(([value, label]) => (
                                <div key={label} className="analytics-kpi-card">
                                    <span className="analytics-kpi-value">{value}</span>
                                    <span className="analytics-kpi-label">{label}</span>
                                </div>
                            ))}
                        </div>
                        <div className="charts-row">
                            <div className="chart-card card">
                                <h3>Category distribution</h3>
                                <ResponsiveContainer width="100%" height={260}>
                                    <PieChart>
                                        <Pie data={stats.categoryBreakdown} cx="50%" cy="50%" innerRadius={55} outerRadius={90}
                                            paddingAngle={3} dataKey="value"
                                            label={({ name, percent }) => `${name} ${(percent * 100).toFixed(0)}%`}>
                                            {stats.categoryBreakdown.map((entry) => <Cell key={entry.name} fill={entry.color} />)}
                                        </Pie>
                                        <Tooltip contentStyle={tooltipStyle} />
                                    </PieChart>
                                </ResponsiveContainer>
                            </div>
                            <div className="chart-card card">
                                <h3>Monthly trend</h3>
                                <ResponsiveContainer width="100%" height={260}>
                                    <LineChart data={stats.monthlyTrend}>
                                        <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                                        <XAxis dataKey="month" tick={{ fill: 'var(--text-muted)', fontSize: 12 }} />
                                        <YAxis allowDecimals={false} tick={{ fill: 'var(--text-muted)', fontSize: 12 }} />
                                        <Tooltip contentStyle={tooltipStyle} />
                                        <Line type="monotone" dataKey="complaints" name="Submitted" stroke="var(--primary-light)" strokeWidth={2.5} />
                                        <Line type="monotone" dataKey="resolved" name="Resolved" stroke="var(--success)" strokeWidth={2.5} />
                                        <Legend />
                                    </LineChart>
                                </ResponsiveContainer>
                            </div>
                        </div>
                        <div className="chart-card card" style={{ marginTop: 'var(--space-lg)' }}>
                            <h3>By department</h3>
                            <ResponsiveContainer width="100%" height={280}>
                                <BarChart data={stats.departmentBreakdown} layout="vertical">
                                    <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                                    <XAxis type="number" allowDecimals={false} tick={{ fill: 'var(--text-muted)', fontSize: 12 }} />
                                    <YAxis type="category" dataKey="dept" tick={{ fill: 'var(--text-secondary)', fontSize: 12 }} width={170} />
                                    <Tooltip contentStyle={tooltipStyle} />
                                    <Bar dataKey="resolved" fill="var(--success)" name="Resolved" />
                                    <Bar dataKey="open" fill="var(--warning)" name="Open" />
                                    <Legend />
                                </BarChart>
                            </ResponsiveContainer>
                        </div>
                    </>
                )}
            </div>
        </div>
    );
};

export default Analytics;
