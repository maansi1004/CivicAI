import { useState } from 'react';
import { HashRouter, Routes, Route, Navigate, Link } from 'react-router-dom';
import { Landmark } from 'lucide-react';
import AppLayout from './components/Layout/AppLayout';
import Home from './pages/Home/Home';
import SubmitComplaint from './pages/SubmitComplaint/SubmitComplaint';
import MyComplaints from './pages/MyComplaints/MyComplaints';
import ComplaintDetail from './pages/ComplaintDetail/ComplaintDetail';
import Dashboard from './pages/Dashboard/Dashboard';
import Analytics from './pages/Analytics/Analytics';
import AdminComplaints from './pages/AdminComplaints/AdminComplaints';
import Login from './pages/Login/Login';
import { getCurrentUser, signOut } from './services/auth';

const Footer = ({ links }) => (
    <footer className="app-footer">
        <div className="container footer-inner">
            <div className="footer-brand">
                <Landmark size={16} aria-hidden="true" />
                <span>CivicAI</span>
                <span style={{ color: 'var(--text-muted)', fontWeight: 400 }}>
                    — AI-powered civic issue reporting
                </span>
            </div>
            <nav className="footer-links" aria-label="Footer">
                {links.map(([to, label]) => <Link key={to} to={to}>{label}</Link>)}
            </nav>
        </div>
    </footer>
);

function App() {
    // Role comes from the Cognito "admin" group in the ID token.
    // The backend independently enforces it on every admin API.
    const [user, setUser] = useState(() => getCurrentUser());

    const handleLogout = () => {
        signOut();
        setUser(null);
    };

    if (!user) {
        return (
            <HashRouter>
                <Routes>
                    <Route path="*" element={<Login onLogin={setUser} />} />
                </Routes>
            </HashRouter>
        );
    }

    const isAdmin = user.role === 'admin';

    return (
        <HashRouter>
            <AppLayout role={user.role} user={user} onLogout={handleLogout}>
                {isAdmin ? (
                    <Routes>
                        <Route path="/dashboard" element={<Dashboard />} />
                        <Route path="/complaints" element={<AdminComplaints />} />
                        <Route path="/analytics" element={<Analytics />} />
                        <Route path="/complaint/:id" element={<ComplaintDetail isAdmin />} />
                        <Route path="*" element={<Navigate to="/dashboard" replace />} />
                    </Routes>
                ) : (
                    <Routes>
                        <Route path="/" element={<Home user={user} />} />
                        <Route path="/submit" element={<SubmitComplaint />} />
                        <Route path="/my-complaints" element={<MyComplaints />} />
                        <Route path="/complaint/:id" element={<ComplaintDetail />} />
                        <Route path="*" element={<Navigate to="/" replace />} />
                    </Routes>
                )}
                <Footer
                    links={isAdmin
                        ? [['/dashboard', 'Dashboard'], ['/complaints', 'Complaints'], ['/analytics', 'Analytics']]
                        : [['/', 'Home'], ['/submit', 'Report Issue'], ['/my-complaints', 'My Complaints']]}
                />
            </AppLayout>
        </HashRouter>
    );
}

export default App;
