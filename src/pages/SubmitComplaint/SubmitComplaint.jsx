import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { Upload, MapPin, Loader2, CheckCircle, ArrowLeft, Camera, Cpu, Copy, AlertTriangle, X } from 'lucide-react';
import { submitComplaint, uploadAndAnalyze } from '../../services/api';
import {
    CategoryTag, ErrorBanner, PriorityBar, SeverityBadge, SourceBadge,
} from '../../components/Shared/Shared';
import { categoryLabel } from '../../constants/civic';
import './SubmitComplaint.css';

const STEPS = ['Upload Photo', 'AI Analysis', 'Review & Submit', 'Confirmed'];

const STAGE_TEXT = {
    preparing: 'Preparing image…',
    uploading: 'Uploading to secure storage…',
    analyzing: 'Analysing the image…',
};

const SubmitComplaint = () => {
    const [step, setStep] = useState(0);
    const [file, setFile] = useState(null);
    const [preview, setPreview] = useState(null);
    const [stage, setStage] = useState(null);
    const [progress, setProgress] = useState(0);
    const [complaint, setComplaint] = useState(null);
    const [userNote, setUserNote] = useState('');
    const [address, setAddress] = useState('');
    const [coords, setCoords] = useState(null);
    const [locating, setLocating] = useState(false);
    const [submitting, setSubmitting] = useState(false);
    const [result, setResult] = useState(null);
    const [error, setError] = useState(null);
    const inputRef = useRef(null);

    // Free the preview object URL when it changes or on unmount.
    useEffect(() => () => preview && URL.revokeObjectURL(preview), [preview]);

    const reset = () => {
        setStep(0); setFile(null); setPreview(null); setComplaint(null); setResult(null);
        setUserNote(''); setAddress(''); setCoords(null); setError(null); setStage(null);
    };

    const handleFile = (selected) => {
        if (!selected) return;
        if (!selected.type.startsWith('image/')) {
            setError('Please choose an image file.');
            return;
        }
        setError(null);
        setFile(selected);
        setPreview(URL.createObjectURL(selected));
    };

    const handleAnalyze = async () => {
        setStep(1);
        setError(null);
        try {
            const record = await uploadAndAnalyze(file, (s, pct) => {
                setStage(s);
                if (pct !== undefined) setProgress(pct);
            });
            setComplaint(record);
            setStep(2);
        } catch (err) {
            setError(err.message || 'Analysis failed. Please try again.');
            setStep(0);
        } finally {
            setStage(null);
        }
    };

    const useMyLocation = () => {
        if (!navigator.geolocation) {
            setError('Location is not available in this browser.');
            return;
        }
        setLocating(true);
        navigator.geolocation.getCurrentPosition(
            (pos) => {
                setCoords({ latitude: pos.coords.latitude, longitude: pos.coords.longitude });
                setLocating(false);
            },
            () => {
                setError('Could not get your location. You can type the address instead.');
                setLocating(false);
            },
            { enableHighAccuracy: true, timeout: 10000 }
        );
    };

    const handleSubmit = async () => {
        setSubmitting(true);
        setError(null);
        try {
            const res = await submitComplaint({
                incidentId: complaint.incident_id,
                userNote,
                address,
                latitude: coords?.latitude,
                longitude: coords?.longitude,
            });
            setResult(res);
            setStep(3);
        } catch (err) {
            setError(err.message || 'Submission failed. Please try again.');
        } finally {
            setSubmitting(false);
        }
    };

    const rejected = complaint?.status === 'Rejected';

    return (
        <div className="submit-page">
            <div className="container">
                <div className="submit-container">
                    <div className="progress-bar" aria-label="Progress">
                        {STEPS.map((s, i) => (
                            <div key={s} className={`progress-step ${i <= step ? 'active' : ''} ${i < step ? 'done' : ''}`}>
                                <div className="progress-dot">
                                    {i < step ? <CheckCircle size={16} /> : <span>{i + 1}</span>}
                                </div>
                                <span className="progress-label hide-mobile">{s}</span>
                            </div>
                        ))}
                        <div className="progress-line">
                            <div className="progress-fill" style={{ width: `${(step / (STEPS.length - 1)) * 100}%` }} />
                        </div>
                    </div>

                    <ErrorBanner message={error} onDismiss={() => setError(null)} />

                    {step === 0 && (
                        <div className="step-content animate-fade-in">
                            <h2>Upload a photo</h2>
                            <p className="text-muted">One clear photo of the civic issue.</p>
                            {!preview ? (
                                <button
                                    type="button"
                                    className="upload-zone"
                                    onClick={() => inputRef.current?.click()}
                                    onDragOver={(e) => e.preventDefault()}
                                    onDrop={(e) => { e.preventDefault(); handleFile(e.dataTransfer.files[0]); }}
                                >
                                    <Upload size={36} strokeWidth={1.5} aria-hidden="true" />
                                    <p><strong>Click to upload</strong> or drag and drop</p>
                                    <span className="text-sm text-muted">JPG, PNG or WebP — resized automatically</span>
                                </button>
                            ) : (
                                <div className="image-previews">
                                    <div className="preview-item">
                                        <img src={preview} alt="Selected issue" />
                                        <button className="preview-remove" onClick={() => { setFile(null); setPreview(null); }} aria-label="Remove photo">
                                            <X size={14} />
                                        </button>
                                    </div>
                                </div>
                            )}
                            <input
                                ref={inputRef}
                                type="file"
                                accept="image/jpeg,image/png,image/webp,image/heic,image/heif"
                                capture="environment"
                                hidden
                                onChange={(e) => handleFile(e.target.files[0])}
                            />
                            <div className="step-actions">
                                <Link to="/" className="btn btn-secondary"><ArrowLeft size={16} /> Back</Link>
                                <button className="btn btn-primary" disabled={!file} onClick={handleAnalyze}>
                                    <Cpu size={16} /> Upload &amp; analyse
                                </button>
                            </div>
                        </div>
                    )}

                    {step === 1 && (
                        <div className="step-content animate-fade-in text-center" aria-live="polite">
                            <div className="analyzing-anim">
                                <div className="ai-ring" />
                                <Cpu size={28} className="ai-icon-svg" aria-hidden="true" />
                            </div>
                            <h2>{STAGE_TEXT[stage] || 'Working…'}</h2>
                            {stage === 'uploading' && (
                                <div className="upload-progress" aria-label={`Upload ${progress}%`}>
                                    <div style={{ width: `${progress}%` }} />
                                </div>
                            )}
                            <div className="analysis-steps">
                                {['preparing', 'uploading', 'analyzing'].map((s) => {
                                    const order = ['preparing', 'uploading', 'analyzing'];
                                    const done = order.indexOf(stage) > order.indexOf(s);
                                    return (
                                        <div key={s} className={`a-step ${done ? 'done' : stage === s ? 'active' : ''}`}>
                                            {done ? <CheckCircle size={14} /> : stage === s ? <Loader2 size={14} className="spin-icon" /> : null}
                                            {' '}{STAGE_TEXT[s]}
                                        </div>
                                    );
                                })}
                            </div>
                        </div>
                    )}

                    {step === 2 && complaint && (
                        <div className="step-content animate-fade-in">
                            <h2>{rejected ? 'Image could not be processed' : 'Review the analysis'}</h2>
                            {rejected ? (
                                <>
                                    <p className="text-muted"><AlertTriangle size={14} /> {complaint.rejection_reason}</p>
                                    <div className="step-actions">
                                        <button className="btn btn-primary" onClick={reset}>Try another photo</button>
                                    </div>
                                </>
                            ) : (
                                <>
                                    {complaint.needs_review && (
                                        <p className="text-sm" style={{ color: 'var(--warning)' }}>
                                            <AlertTriangle size={14} /> {complaint.classification_source === 'fallback'
                                                ? 'Automatic AI analysis was not available. An official will review the photo manually.'
                                                : complaint.suggested_category
                                                    ? `The AI was not confident enough to classify this issue (possible: ${categoryLabel(complaint.suggested_category)}). An official will review it.`
                                                    : 'The AI did not recognise a civic issue in this photo. You can still submit it — an official will review it manually.'}
                                        </p>
                                    )}
                                    <div className="analysis-card card">
                                        <div className="analysis-row">
                                            <span className="analysis-label">Category</span>
                                            <span><CategoryTag category={complaint.category} /> <SourceBadge source={complaint.classification_source} /></span>
                                        </div>
                                        <div className="analysis-row">
                                            <span className="analysis-label">Severity</span>
                                            <span><SeverityBadge severity={complaint.severity} /> <SourceBadge source="rules" /></span>
                                        </div>
                                        {complaint.confidence != null && (
                                            <div className="analysis-row">
                                                <span className="analysis-label">Model confidence</span>
                                                <span className="confidence-val">{Math.round(Number(complaint.confidence) * 100)}%</span>
                                            </div>
                                        )}
                                        <div className="analysis-row">
                                            <span className="analysis-label">Priority</span>
                                            <PriorityBar score={complaint.priorityScore} />
                                        </div>
                                        <div className="analysis-row">
                                            <span className="analysis-label">Department</span>
                                            <span className="font-medium">{complaint.department}</span>
                                        </div>
                                        {complaint.detected_labels?.length > 0 && (
                                            <div className="analysis-row">
                                                <span className="analysis-label">Labels detected</span>
                                                <span style={{ display: 'flex', flexWrap: 'wrap', gap: 4, justifyContent: 'flex-end' }}>
                                                    {complaint.detected_labels.slice(0, 6).map((l) => (
                                                        <span key={l.name} className="badge badge-source">
                                                            {l.name} {Math.round(Number(l.confidence) * 100)}%
                                                        </span>
                                                    ))}
                                                </span>
                                            </div>
                                        )}
                                        <div className="analysis-desc">
                                            <span className="analysis-label">Description <SourceBadge source={complaint.description_source} /></span>
                                            <p>{complaint.description}</p>
                                        </div>
                                    </div>

                                    <div className="input-group" style={{ marginTop: 'var(--space-md)' }}>
                                        <label htmlFor="note">Your notes (optional)</label>
                                        <textarea id="note" className="input" rows="3" maxLength={2000}
                                            placeholder="E.g. The pothole is next to the school gate."
                                            value={userNote} onChange={(e) => setUserNote(e.target.value)} />
                                    </div>
                                    <div className="input-group">
                                        <label htmlFor="address">Location / landmark (optional)</label>
                                        <input id="address" className="input" maxLength={500}
                                            placeholder="Street, area, landmark"
                                            value={address} onChange={(e) => setAddress(e.target.value)} />
                                    </div>
                                    <div className="location-card card">
                                        <MapPin size={18} className="loc-icon" aria-hidden="true" />
                                        <div>
                                            <p className="font-medium">GPS location</p>
                                            <p className="text-sm text-muted">
                                                {coords
                                                    ? `${coords.latitude.toFixed(5)}, ${coords.longitude.toFixed(5)}`
                                                    : 'Not shared'}
                                            </p>
                                        </div>
                                        {coords ? (
                                            <button className="btn btn-sm btn-secondary" onClick={() => setCoords(null)}>Remove</button>
                                        ) : (
                                            <button className="btn btn-sm btn-secondary" onClick={useMyLocation} disabled={locating}>
                                                {locating ? 'Locating…' : 'Use my location'}
                                            </button>
                                        )}
                                    </div>
                                    <div className="step-actions">
                                        <button className="btn btn-secondary" onClick={reset}><Camera size={16} /> Different photo</button>
                                        <button className="btn btn-success btn-lg" onClick={handleSubmit} disabled={submitting}>
                                            {submitting
                                                ? <><Loader2 size={16} className="spin-icon" /> Submitting…</>
                                                : <>Submit complaint <CheckCircle size={16} /></>}
                                        </button>
                                    </div>
                                </>
                            )}
                        </div>
                    )}

                    {step === 3 && result && (
                        <div className="step-content animate-fade-in text-center">
                            <div className="success-anim">
                                <CheckCircle size={56} color="var(--success)" aria-hidden="true" />
                            </div>
                            <h2>Complaint submitted</h2>
                            <p className="text-muted">Routed to the {result.department}.</p>
                            <div className="confirmation-card card">
                                <div className="conf-row">
                                    <span>Complaint ID</span>
                                    <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                                        <strong className="conf-id">{result.incident_id}</strong>
                                        <button className="btn btn-sm btn-secondary" title="Copy ID" aria-label="Copy complaint ID"
                                            onClick={() => navigator.clipboard?.writeText(result.incident_id)}
                                            style={{ padding: '2px 6px' }}>
                                            <Copy size={12} />
                                        </button>
                                    </div>
                                </div>
                                <div className="conf-row">
                                    <span>Status</span>
                                    <span className="badge badge-pending">{result.status}</span>
                                </div>
                            </div>
                            <div className="step-actions" style={{ justifyContent: 'center' }}>
                                <Link to={`/complaint/${result.incident_id}`} className="btn btn-primary">Track complaint</Link>
                                <button className="btn btn-secondary" onClick={reset}>Report another</button>
                            </div>
                        </div>
                    )}
                </div>
            </div>
        </div>
    );
};

export default SubmitComplaint;
