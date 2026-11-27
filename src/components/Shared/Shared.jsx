import { Construction, Lightbulb, Trash2, Droplets, Building, Waves, HelpCircle, X } from 'lucide-react';
import {
    CATEGORIES,
    SEVERITY_CONFIG,
    SOURCE_LABELS,
    STATUS_CONFIG,
} from '../../constants/civic';
import './Shared.css';

const CATEGORY_ICONS = {
    construction: Construction,
    lightbulb: Lightbulb,
    trash: Trash2,
    droplets: Droplets,
    waves: Waves,
    building: Building,
    help: HelpCircle,
};

export const StatusBadge = ({ status }) => {
    const config = STATUS_CONFIG[status];
    return <span className={`badge ${config?.className || ''}`}>{config?.label || status || 'Unknown'}</span>;
};

export const SeverityBadge = ({ severity }) => {
    const config = SEVERITY_CONFIG[severity];
    return (
        <span className={`badge ${config?.className || 'badge-unassessed'}`}>
            {severity || 'Unassessed'}
        </span>
    );
};

export const CategoryTag = ({ category }) => {
    const cat = CATEGORIES[category] || CATEGORIES.unknown;
    const Icon = CATEGORY_ICONS[cat.icon];
    return (
        <span className="category-tag" style={{ '--cat-color': cat.color }}>
            {Icon && <Icon size={12} aria-hidden="true" />} {cat.label}
        </span>
    );
};

export const SourceBadge = ({ source }) =>
    source ? (
        <span className="badge badge-source" title="How this result was produced">
            {SOURCE_LABELS[source] || source}
        </span>
    ) : null;

export const StatsCard = ({ icon, label, value, hint }) => (
    <div className="stats-card card card-glow">
        <div className="stats-card-icon" aria-hidden="true">{icon}</div>
        <div className="stats-card-info">
            <span className="stats-card-value">{value}</span>
            <span className="stats-card-label">{label}</span>
        </div>
        {hint && <span className="stats-change">{hint}</span>}
    </div>
);

export const Loader = ({ size = 'md', text }) => (
    <div className={`loader-wrapper loader-${size}`} role="status">
        <div className="loader-spinner" />
        {text ? <p className="loader-text">{text}</p> : <span className="sr-only">Loading</span>}
    </div>
);

export const EmptyState = ({ icon, title, description, action }) => (
    <div className="empty-state">
        <div className="empty-icon" aria-hidden="true">{icon}</div>
        <h3>{title}</h3>
        <p>{description}</p>
        {action}
    </div>
);

export const ErrorBanner = ({ message, onDismiss }) =>
    message ? (
        <div className="error-banner" role="alert">
            <X size={16} aria-hidden="true" />
            <span>{message}</span>
            {onDismiss && <button onClick={onDismiss}>Dismiss</button>}
        </div>
    ) : null;

export const PriorityBar = ({ score }) => {
    const value = Number.isFinite(Number(score)) ? Number(score) : 0;
    const color =
        value >= 80 ? 'var(--severity-critical)'
            : value >= 60 ? 'var(--severity-high)'
                : value >= 40 ? 'var(--severity-medium)'
                    : 'var(--severity-low)';
    return (
        <div className="priority-bar-wrapper" aria-label={`Priority ${value} of 100`}>
            <div className="priority-bar">
                <div className="priority-bar-fill" style={{ width: `${value}%`, background: color }} />
            </div>
            <span className="priority-score" style={{ color }}>{value}</span>
        </div>
    );
};

export const TimeAgo = ({ date }) => {
    if (!date) return null;
    const past = new Date(date);
    if (Number.isNaN(past.getTime())) return null;
    const mins = Math.floor((Date.now() - past.getTime()) / 60000);
    let text;
    if (mins < 1) text = 'Just now';
    else if (mins < 60) text = `${mins}m ago`;
    else if (mins < 1440) text = `${Math.floor(mins / 60)}h ago`;
    else text = `${Math.floor(mins / 1440)}d ago`;
    return <time className="time-ago" dateTime={past.toISOString()} title={past.toLocaleString()}>{text}</time>;
};

export const StatusTimeline = ({ history = [] }) => {
    if (!history.length) return <p className="text-sm text-muted">No status updates yet.</p>;
    return (
        <ol className="timeline">
            {[...history].reverse().map((entry, i) => (
                <li key={`${entry.timestamp}-${i}`}>
                    <StatusBadge status={entry.status} />
                    {entry.note && <p className="text-sm" style={{ marginTop: 4 }}>{entry.note}</p>}
                    <span className="timeline-meta">
                        {new Date(entry.timestamp).toLocaleString()} · {entry.by}
                    </span>
                </li>
            ))}
        </ol>
    );
};
