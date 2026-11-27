import { User, Landmark } from 'lucide-react';
import './TopBar.css';

// The old marquee/search/bell were decorative and non-functional; removed.
// The marquee CSS height variable is set to 0 in index.css.
const TopBar = ({ user }) => (
    <header className="topbar-wrapper">
        <div className="topbar">
            <div className="topbar__left">
                <Landmark size={26} aria-hidden="true" className="topbar__emblem" />
                <div className="topbar__gov-text">
                    <span className="topbar__gov-title">CivicAI — Civic Issue Reporting &amp; Management</span>
                    <span className="topbar__gov-sub">Report · Track · Resolve</span>
                </div>
            </div>
            <div className="topbar__right">
                <div className="topbar__user">
                    <div className="topbar__user-avatar" aria-hidden="true">
                        <User size={14} />
                    </div>
                    <div>
                        <div className="topbar__user-name">{user?.name || 'User'}</div>
                        <div className="topbar__user-role">
                            {user?.role === 'admin' ? 'Administrator' : 'Citizen'}
                        </div>
                    </div>
                </div>
            </div>
        </div>
    </header>
);

export default TopBar;
