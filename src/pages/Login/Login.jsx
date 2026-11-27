import { useState } from 'react';
import { Mail, Shield, Loader2, Landmark } from 'lucide-react';
import { answerChallenge, startSignIn } from '../../services/auth';
import './Login.css';

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

/**
 * Passwordless sign-in: email -> one-time code (sent by the Cognito
 * custom-auth Lambda through Amazon SES) -> signed in.
 * There is no role picker: administrators are members of the Cognito
 * "admin" group, assigned in the AWS console.
 */
const Login = ({ onLogin }) => {
    const [name, setName] = useState('');
    const [email, setEmail] = useState('');
    const [code, setCode] = useState('');
    const [challenge, setChallenge] = useState(null);
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState(null);

    const handleSendCode = async (e) => {
        e.preventDefault();
        setError(null);
        setLoading(true);
        try {
            setChallenge(await startSignIn(email, name));
        } catch (err) {
            setError(err.message);
        } finally {
            setLoading(false);
        }
    };

    const handleVerify = async (e) => {
        e.preventDefault();
        setError(null);
        setLoading(true);
        try {
            const { user } = await answerChallenge(challenge, code);
            onLogin(user);
        } catch (err) {
            if (err.nextSession) {
                setChallenge({ ...challenge, session: err.nextSession });
            } else {
                // Session ended (too many attempts or expired): start again.
                setChallenge(null);
            }
            setCode('');
            setError(err.message);
        } finally {
            setLoading(false);
        }
    };

    return (
        <main className="login-page">
            <div className="login-card card animate-fade-in">
                <div className="login-brand">
                    <Landmark size={48} aria-hidden="true" style={{ color: 'var(--primary)' }} />
                    <h1>CivicAI</h1>
                    <p className="text-muted">AI-powered civic issue reporting &amp; management</p>
                </div>

                {error && <div className="login-error" role="alert">{error}</div>}

                {!challenge ? (
                    <form onSubmit={handleSendCode}>
                        <div className="input-group">
                            <label htmlFor="login-name">Full name</label>
                            <input
                                id="login-name"
                                type="text"
                                className="input"
                                autoComplete="name"
                                placeholder="Used on new accounts only"
                                value={name}
                                maxLength={100}
                                onChange={(e) => setName(e.target.value)}
                            />
                        </div>
                        <div className="input-group">
                            <label htmlFor="login-email">Email</label>
                            <input
                                id="login-email"
                                type="email"
                                className="input"
                                autoComplete="email"
                                placeholder="you@example.com"
                                value={email}
                                onChange={(e) => setEmail(e.target.value)}
                                required
                            />
                        </div>
                        <button
                            type="submit"
                            className="btn btn-primary login-btn"
                            disabled={!EMAIL_PATTERN.test(email.trim()) || loading}
                        >
                            {loading ? <Loader2 size={16} className="spin-icon" /> : <><Mail size={16} /> Send code</>}
                        </button>
                    </form>
                ) : (
                    <form onSubmit={handleVerify}>
                        <p className="otp-msg text-sm">
                            We sent a 6-digit code to <strong>{challenge.destination}</strong>.
                        </p>
                        <div className="input-group">
                            <label htmlFor="login-code">Verification code</label>
                            <input
                                id="login-code"
                                type="text"
                                inputMode="numeric"
                                autoComplete="one-time-code"
                                className="input otp-input"
                                value={code}
                                onChange={(e) => setCode(e.target.value.replace(/\D/g, '').slice(0, 6))}
                                maxLength={6}
                                autoFocus
                            />
                        </div>
                        <button type="submit" className="btn btn-primary login-btn" disabled={code.length !== 6 || loading}>
                            {loading ? <Loader2 size={16} className="spin-icon" /> : <><Shield size={16} /> Verify &amp; sign in</>}
                        </button>
                        <button
                            type="button"
                            className="btn btn-secondary login-btn"
                            onClick={() => { setChallenge(null); setCode(''); setError(null); }}
                        >
                            Use a different email
                        </button>
                    </form>
                )}
                <p className="login-demo text-sm text-muted">
                    New users are registered automatically on first sign-in.
                </p>
            </div>
        </main>
    );
};

export default Login;
