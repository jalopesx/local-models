// Status shown with text and a shape, never with colour alone.
const KINDS = {
    ready: "badge-ready",
    completed: "badge-ready",
    processing: "badge-processing",
    running: "badge-processing",
    error: "badge-error",
    failed: "badge-error",
    waiting: "badge-waiting",
};

export function StatusBadge({ kind, children }) {
    return (
        <span className={"badge " + (KINDS[kind] || "")}>
            <span className="badge-icon" aria-hidden="true" />
            {children}
        </span>
    );
}

export function RoleBadge({ profile }) {
    return <span className="badge badge-role">{profile}</span>;
}

/** Status of a knowledge-base document. */
export function DocumentStatus({ document }) {
    if (document.status === "ready") {
        return <StatusBadge kind="ready">Ready</StatusBadge>;
    }
    if (document.status === "error") {
        return <StatusBadge kind="error">{"Error" + (document.error_message ? " · " + document.error_message : "")}</StatusBadge>;
    }
    return <StatusBadge kind="processing">Processing</StatusBadge>;
}

/** Status of a backup. */
export function BackupStatus({ backup }) {
    if (backup.status === "completed") {
        return <StatusBadge kind="completed">Completed</StatusBadge>;
    }
    if (backup.status === "failed") {
        return <StatusBadge kind="failed">{"Failed" + (backup.errorMessage ? " · " + shorten(backup.errorMessage) : "")}</StatusBadge>;
    }
    return <StatusBadge kind="running">Running</StatusBadge>;
}

function shorten(text) {
    const line = String(text).split("\n").filter(Boolean).pop() || "";
    return line.length > 60 ? line.substring(0, 60) + "…" : line;
}
