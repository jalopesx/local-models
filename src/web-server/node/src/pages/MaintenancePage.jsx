import { dateTime } from "../lib/format.js";
import { BackupList } from "./BackupsPage.jsx";

const STEPS = [
    { key: "safety-backup", label: "Safety backup of the current data" },
    { key: "restore", label: "Restoring the knowledge base, conversations, audit logs and user accounts" },
    { key: "restart", label: "Restarting the services" },
];

/** Shown to every user while a restore runs (screen B4); the application reloads by itself when it ends. */
export function MaintenancePage({ status, me, onRestoreStarted }) {
    const failed = status.step === "failed";
    const current = STEPS.findIndex((step) => step.key === status.step);
    const progress = failed ? 100 : current < 0 ? 5 : Math.round(((current + 0.5) / STEPS.length) * 100);
    return (
        <div className="maintenance">
            <header className="maintenance-top">
                <img className="logo-full" src="/logo-brainplaysolutions.png" alt="BrainPlay Solutions" />
            </header>
            <main className="maintenance-body" id="main">
                <h1>{failed ? "The restore failed" : "Restoring data"}</h1>
                <p className="muted" style={{ maxWidth: "60ch" }}>
                    {failed
                        ? status.message
                        : "The application is unavailable while a backup is restored. This page updates by itself; you may have to sign in again if your account changed."}
                </p>
                <div className="progress" role="progressbar" aria-label="Restore progress" aria-valuenow={progress} aria-valuemin={0} aria-valuemax={100}>
                    <span className="progress-bar" style={{ width: progress + "%" }} />
                </div>
                {!failed && (
                    <ol className="steps">
                        {STEPS.map((step, index) => {
                            const state = current < 0 ? "todo" : index < current ? "done" : index === current ? "running" : "todo";
                            return (
                                <li key={step.key} className={state === "todo" ? "muted" : undefined} aria-current={state === "running" ? "step" : undefined}>
                                    <span aria-hidden="true">{state === "done" ? "✓ " : state === "running" ? "◌ " : "○ "}</span>
                                    {step.label}
                                    <span className="visually-hidden">{state === "done" ? " (done)" : state === "running" ? " (in progress)" : " (waiting)"}</span>
                                </li>
                            );
                        })}
                    </ol>
                )}
                <hr className="signal-line" style={{ width: "min(420px, 90%)" }} />
                {(status.startedBy || status.backup) && (
                    <p className="small muted">
                        {status.startedBy && "Started by " + status.startedBy}
                        {status.startedBy && status.backup && " · "}
                        {status.backup && "backup of " + dateTime(status.backup)}
                    </p>
                )}
                <p className="small muted" role="status">
                    {failed ? "An administrator must restore again (for example the safety backup)." : status.message}
                </p>
                {failed && me && me.administrator && (
                    <section className="block" aria-label="Backups" style={{ width: "min(1100px, 100%)", textAlign: "left" }}>
                        <BackupList onRestoreStarted={onRestoreStarted} allowCreate={false} />
                    </section>
                )}
            </main>
        </div>
    );
}
