import { useCallback, useEffect, useState } from "react";
import { api } from "../lib/api.js";
import { dateTime, time } from "../lib/format.js";
import { useInterval } from "../lib/hooks.js";
import { Link, useRouter } from "../lib/router.js";
import { useApp } from "../context.js";
import { BackupStatus, DocumentStatus } from "../components/StatusBadge.jsx";

/** Administration overview (screen AC4): knowledge base, backups, housekeeping, usage and recent activity. */
export function OverviewPage() {
    const { setTitle } = useApp();
    const { navigate } = useRouter();
    const [overview, setOverview] = useState(null);
    const [themes, setThemes] = useState(null);
    const [documents, setDocuments] = useState(null);
    const [backups, setBackups] = useState(null);
    const [activity, setActivity] = useState(null);
    const [housekeeping, setHousekeeping] = useState(null);
    const [errors, setErrors] = useState({});
    const [message, setMessage] = useState(null);
    const [working, setWorking] = useState(false);

    useEffect(() => setTitle("Overview"), [setTitle]);

    const load = useCallback(() => {
        const part = (key, promise, set) =>
            promise.then(
                (value) => {
                    set(value);
                    setErrors((e) => ({ ...e, [key]: null }));
                },
                (e) => setErrors((all) => ({ ...all, [key]: e.message })),
            );
        part("overview", api("/api/admin/overview"), setOverview);
        part("knowledge", api("/api/knowledge/themes"), setThemes);
        part("knowledge", api("/api/knowledge/documents"), setDocuments);
        part("backups", api("/api/admin/backups"), setBackups);
        part("activity", api("/api/admin/audit?limit=8"), setActivity);
        part("activity", api("/api/admin/audit?action=housekeeping&limit=1"), (list) => setHousekeeping(list[0] || null));
    }, []);

    useEffect(load, [load]);
    useInterval(load, 15000);

    const queue = (documents || []).filter((d) => d.status !== "ready");
    const processing = queue.filter((d) => d.status === "processing").length;
    const failed = queue.filter((d) => d.status === "error").length;
    const completed = (backups || []).filter((b) => b.status === "completed");
    const lastBackup = (backups || []).find((b) => b.kind === "manual");
    const running = (backups || []).some((b) => b.status === "running");

    const createBackup = async () => {
        setWorking(true);
        setMessage(null);
        try {
            await api("/api/admin/backups", { method: "POST" });
            setMessage("Backup started. It appears in Backups when it ends.");
            load();
        } catch (e) {
            setMessage(e.message);
        }
        setWorking(false);
    };

    const runHousekeeping = async () => {
        setWorking(true);
        setMessage(null);
        try {
            const result = await api("/api/admin/housekeeping", { method: "POST" });
            setMessage("Housekeeping done: " + result.conversations + " conversations and " + result.auditRecords + " audit records deleted.");
            load();
        } catch (e) {
            setMessage(e.message);
        }
        setWorking(false);
    };

    return (
        <section className="content" aria-labelledby="overview-title" style={{ flex: 1 }}>
            <div className="content-header">
                <h1 id="overview-title">Overview</h1>
                {message && (
                    <p className="small" role="status">
                        {message}
                    </p>
                )}
            </div>
            <div className="control">
                <section className="block" aria-labelledby="kb-title">
                    <div className="block-head">
                        <h2 id="kb-title">Knowledge base</h2>
                        <button type="button" className="btn btn-primary" onClick={() => navigate("/knowledge")}>
                            Upload documents
                        </button>
                    </div>
                    {errors.knowledge ? (
                        <p className="inline-error" role="alert">
                            {errors.knowledge}
                        </p>
                    ) : (
                        <>
                            <div className="figure-row">
                                <div>
                                    <div className="figure">{documents ? documents.length : "–"}</div>
                                    <div className="small muted">documents in {themes ? themes.length : "–"} themes</div>
                                </div>
                                <div>
                                    <div className="figure">{documents ? processing : "–"}</div>
                                    <div className="small muted">processing</div>
                                </div>
                                <div>
                                    <div className={"figure" + (failed > 0 ? " figure-alert" : "")}>{documents ? failed : "–"}</div>
                                    <div className="small muted">with errors</div>
                                </div>
                            </div>
                            {queue.length > 0 && (
                                <ul style={{ listStyle: "none", padding: 0, margin: "16px 0 0" }}>
                                    {queue.slice(0, 6).map((d) => (
                                        <li key={d.id} className="queue-item">
                                            <span>
                                                {d.file_name} <span className="muted small">· {d.theme}</span>
                                            </span>
                                            <DocumentStatus document={d} />
                                        </li>
                                    ))}
                                </ul>
                            )}
                        </>
                    )}
                </section>
                <section className="block" aria-labelledby="backups-title">
                    <div className="block-head">
                        <h2 id="backups-title">Backups</h2>
                        <button type="button" className="btn btn-secondary" onClick={createBackup} disabled={working || running}>
                            Create backup
                        </button>
                    </div>
                    {errors.backups ? (
                        <p className="inline-error" role="alert">
                            {errors.backups}
                        </p>
                    ) : lastBackup ? (
                        <p>
                            Last backup <strong>{dateTime(lastBackup.requestedAt)}</strong> · <BackupStatus backup={lastBackup} />
                        </p>
                    ) : (
                        <p className="muted">{backups ? "No backups yet." : "Loading…"}</p>
                    )}
                    <p className="small muted" style={{ marginTop: 8 }}>
                        {completed.length} backups stored · <Link to="/admin/backups">Open backups →</Link>
                    </p>
                    <hr className="signal-line" style={{ margin: "20px 0" }} />
                    <div className="block-head">
                        <h2 style={{ fontSize: 18 }}>Housekeeping</h2>
                        <button type="button" className="btn btn-ghost btn-small" onClick={runHousekeeping} disabled={working}>
                            Run now
                        </button>
                    </div>
                    <p className="small">
                        {housekeeping
                            ? "Last run " + dateTime(housekeeping.timestamp) + " · " + housekeeping.result + "."
                            : "Not run yet. It runs every day and deletes conversations and audit records older than the retention period."}
                    </p>
                </section>
                <section className="block control-wide" aria-labelledby="usage-title">
                    <div className="block-head">
                        <h2 id="usage-title">Usage</h2>
                    </div>
                    {errors.overview ? (
                        <p className="inline-error" role="alert">
                            {errors.overview}
                        </p>
                    ) : (
                        <div className="figure-row">
                            <div>
                                <div className="figure">{overview ? overview.messagesLast24h : "–"}</div>
                                <div className="small muted">questions in the last 24 hours</div>
                            </div>
                            <div>
                                <div className="figure">{overview ? overview.conversations : "–"}</div>
                                <div className="small muted">conversations stored</div>
                            </div>
                            <div>
                                <div className="figure">{overview ? overview.activeUsersLast7d : "–"}</div>
                                <div className="small muted">users signed in (7 days)</div>
                            </div>
                            <div>
                                <div className="figure">{overview ? overview.pendingConfirmations : "–"}</div>
                                <div className="small muted">confirmations waiting</div>
                            </div>
                            <div>
                                <div className={"figure" + (overview && overview.blockedAddressesLast7d > 0 ? " figure-alert" : "")}>{overview ? overview.blockedAddressesLast7d : "–"}</div>
                                <div className="small muted">blocked addresses (7 days)</div>
                            </div>
                        </div>
                    )}
                </section>
                <section className="block control-wide" aria-labelledby="activity-title">
                    <div className="block-head">
                        <h2 id="activity-title">Recent activity</h2>
                        <Link to="/admin/audit" className="btn btn-ghost">
                            Open audit log →
                        </Link>
                    </div>
                    {errors.activity ? (
                        <p className="inline-error" role="alert">
                            {errors.activity}
                        </p>
                    ) : (
                        <ul className="audit-lines">
                            {(activity || []).map((record) => (
                                <li key={record.id}>
                                    {time(record.timestamp)} · {record.userName || "system"} · <span className="audit-action">{record.action}</span>
                                    {record.target ? " · " + record.target : ""} · {record.result}
                                </li>
                            ))}
                            {activity && activity.length === 0 && <li className="muted">No activity yet.</li>}
                        </ul>
                    )}
                </section>
            </div>
        </section>
    );
}
