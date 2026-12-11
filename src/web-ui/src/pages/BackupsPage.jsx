import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../lib/api.js";
import { dateTime, size } from "../lib/format.js";
import { useInterval } from "../lib/hooks.js";
import { useApp } from "../context.js";
import { Dialog } from "../components/Dialog.jsx";
import { BackupStatus } from "../components/StatusBadge.jsx";

/** Restore confirmation: the administrator must type RESTORE. */
export function RestoreDialog({ backup, onClose, onStarted }) {
    const [typed, setTyped] = useState("");
    const [error, setError] = useState(null);
    const [sending, setSending] = useState(false);
    const input = useRef(null);
    const start = async (event) => {
        event.preventDefault();
        setSending(true);
        setError(null);
        try {
            await api("/api/admin/backups/" + backup.id + "/restore", { method: "POST", body: { confirmation: typed } });
            onStarted();
        } catch (e) {
            setError(e.message);
            setSending(false);
        }
    };
    return (
        <Dialog title={"Restore backup of " + dateTime(backup.requestedAt) + "?"} role="alertdialog" onClose={onClose} initialFocus={input}>
            <form onSubmit={start}>
                <div className="warning-box">
                    All current data will be replaced: knowledge base, conversations, audit logs, users and passwords. The application will be unavailable while the
                    restore runs.
                </div>
                <p className="small" style={{ marginTop: 16 }}>
                    A safety backup of the current state is created first.
                </p>
                <div className="field" style={{ marginTop: 16 }}>
                    <label className="field-label" htmlFor="restore-confirmation">
                        Type <span className="mono">RESTORE</span> to confirm
                    </label>
                    <input id="restore-confirmation" ref={input} className="input" autoComplete="off" value={typed} onChange={(e) => setTyped(e.target.value)} />
                </div>
                {error && (
                    <p className="field-error" role="alert" style={{ marginTop: 12 }}>
                        {error}
                    </p>
                )}
                <div className="dialog-actions">
                    <button type="button" className="btn btn-secondary" onClick={onClose}>
                        Cancel
                    </button>
                    <button type="submit" className="btn btn-primary" disabled={typed !== "RESTORE" || sending}>
                        Restore
                    </button>
                </div>
            </form>
        </Dialog>
    );
}

/** Backups list with download and restore; embedded on the maintenance page after a failed restore. */
export function BackupList({ onRestoreStarted, allowCreate = true }) {
    const [backups, setBackups] = useState(null);
    const [restores, setRestores] = useState(null);
    const [error, setError] = useState(null);
    const [message, setMessage] = useState(null);
    const [restoring, setRestoring] = useState(null);
    const [creating, setCreating] = useState(false);

    const load = useCallback(() => {
        api("/api/admin/backups")
            .then((list) => {
                setBackups(list);
                setError(null);
            })
            .catch((e) => setError(e.message));
        api("/api/admin/restores")
            .then(setRestores)
            .catch(() => setRestores(null));
    }, []);

    useEffect(load, [load]);
    const running = (backups || []).some((b) => b.status === "running");
    useInterval(load, 3000, running);

    const create = async () => {
        setCreating(true);
        setMessage(null);
        try {
            await api("/api/admin/backups", { method: "POST" });
            setMessage("Backup started.");
            load();
        } catch (e) {
            setMessage(e.message);
        }
        setCreating(false);
    };

    return (
        <>
            {allowCreate && (
                <div className="toolbar" style={{ justifyContent: "space-between" }}>
                    <p className="muted small">Backups contain the knowledge base, conversations and user accounts (with password hashes). Store downloaded files safely.</p>
                    <button type="button" className="btn btn-primary" onClick={create} disabled={creating || running}>
                        {running ? "Backup running…" : "Create backup"}
                    </button>
                </div>
            )}
            {message && (
                <p className="small" role="status">
                    {message}
                </p>
            )}
            {error && (
                <p className="inline-error" role="alert">
                    {error}
                </p>
            )}
            {backups === null && !error ? (
                <p className="muted" role="status">
                    Loading backups…
                </p>
            ) : (
                <div className="table-wrap">
                    <table className="table">
                        <caption className="visually-hidden">Backups, newest first</caption>
                        <thead>
                            <tr>
                                <th scope="col">Created</th>
                                <th scope="col">Type</th>
                                <th scope="col">Status</th>
                                <th scope="col">Size</th>
                                <th scope="col">By</th>
                                <th scope="col">
                                    <span className="visually-hidden">Actions</span>
                                </th>
                            </tr>
                        </thead>
                        <tbody>
                            {(backups || []).map((b) => (
                                <tr key={b.id}>
                                    <td>{dateTime(b.requestedAt)}</td>
                                    <td>{b.kind === "safety" ? "Safety" : "Manual"}</td>
                                    <td>
                                        <BackupStatus backup={b} />
                                    </td>
                                    <td>{b.status === "completed" ? size(b.sizeBytes) : "—"}</td>
                                    <td>{b.requestedBy}</td>
                                    <td>
                                        {b.status === "completed" && (
                                            <div className="table-actions">
                                                <a className="btn btn-ghost btn-small" href={"/api/admin/backups/" + b.id + "/download"} download>
                                                    Download<span className="visually-hidden"> backup of {dateTime(b.requestedAt)}</span>
                                                </a>
                                                <button type="button" className="btn btn-danger-outline btn-small" onClick={() => setRestoring(b)} disabled={running}>
                                                    Restore…<span className="visually-hidden"> backup of {dateTime(b.requestedAt)}</span>
                                                </button>
                                            </div>
                                        )}
                                    </td>
                                </tr>
                            ))}
                        </tbody>
                    </table>
                    {backups && backups.length === 0 && <p className="empty-small">No backups yet.</p>}
                </div>
            )}
            {restores && restores.length > 0 && (
                <section aria-labelledby="restores-title">
                    <h2 id="restores-title" style={{ fontSize: 16, marginBottom: 8 }}>
                        Restores
                    </h2>
                    <div className="table-wrap">
                        <table className="table">
                            <thead>
                                <tr>
                                    <th scope="col">Started</th>
                                    <th scope="col">Backup</th>
                                    <th scope="col">Safety backup</th>
                                    <th scope="col">Status</th>
                                    <th scope="col">By</th>
                                </tr>
                            </thead>
                            <tbody>
                                {restores.map((r) => (
                                    <tr key={r.id}>
                                        <td>{dateTime(r.requestedAt)}</td>
                                        <td className="mono">{r.backupFolder}</td>
                                        <td className="mono">{r.safetyFolder || "—"}</td>
                                        <td>
                                            <BackupStatus backup={{ status: r.status, errorMessage: r.errorMessage }} />
                                        </td>
                                        <td>{r.requestedBy}</td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                </section>
            )}
            {restoring && (
                <RestoreDialog
                    backup={restoring}
                    onClose={() => setRestoring(null)}
                    onStarted={() => {
                        setRestoring(null);
                        onRestoreStarted();
                    }}
                />
            )}
        </>
    );
}

/** Backups (screen A4): create, list, download and restore. */
export function BackupsPage() {
    const { setTitle, refreshStatus } = useApp();
    useEffect(() => setTitle("Backups"), [setTitle]);
    return (
        <section className="content" aria-labelledby="backups-page-title" style={{ flex: 1 }}>
            <div className="content-header">
                <h1 id="backups-page-title">Backups</h1>
            </div>
            <div className="page">
                <BackupList onRestoreStarted={refreshStatus} />
            </div>
        </section>
    );
}
