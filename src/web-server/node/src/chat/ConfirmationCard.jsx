import { useEffect, useId, useState } from "react";
import { countdown } from "../lib/format.js";

/** Content of the confirmation of a tool that changes something: for write_file the file and its full content. */
function Details({ tool, args }) {
    if (tool === "write_file") {
        const content = typeof args.content === "string" ? args.content : "";
        const lines = content === "" ? 0 : content.split("\n").length;
        return (
            <>
                <p className="small">
                    File <span className="mono">{args.filename || args.path || "(no name)"}</span> · {lines} {lines === 1 ? "line" : "lines"} · in the code folder
                </p>
                <pre className="code-block" tabIndex={0} aria-label="Full content of the file">
                    {content}
                </pre>
            </>
        );
    }
    return (
        <>
            <p className="small">
                Tool <span className="mono">{tool}</span> with these arguments:
            </p>
            <pre className="code-block" tabIndex={0} aria-label="Arguments of the tool">
                {JSON.stringify(args, null, 2)}
            </pre>
        </>
    );
}

/**
 * The assistant asks to run a tool that changes something (today write_file). Shown in the message flow with the full
 * content; only the owner of the conversation can answer, before it expires.
 */
export function ConfirmationCard({ confirmation, onAnswer, readOnly, busy }) {
    const titleId = useId();
    const [now, setNow] = useState(() => Date.now());
    useEffect(() => {
        const id = setInterval(() => setNow(Date.now()), 1000);
        return () => clearInterval(id);
    }, []);
    const expired = new Date(confirmation.expiresAt).getTime() <= now;
    const args = confirmation.arguments || {};
    const title = confirmation.tool === "write_file" ? "The assistant wants to write a file" : "The assistant wants to run " + confirmation.tool;
    return (
        <section className="confirm-card" aria-labelledby={titleId}>
            <div className="confirm-head">
                <h2 id={titleId}>{title}</h2>
                <span className="mono">{expired ? "expired" : "expires in " + countdown(confirmation.expiresAt, now)}</span>
            </div>
            <div className="confirm-body">
                <Details tool={confirmation.tool} args={args} />
                {readOnly && <p className="small muted">Waiting for the owner of the conversation to confirm or reject.</p>}
                {expired && !readOnly && <p className="small">This request has expired: nothing was written. Ask again if you still need it.</p>}
            </div>
            {!readOnly && (
                <div className="confirm-actions">
                    <button type="button" className="btn btn-secondary" disabled={busy || expired} onClick={() => onAnswer(false)}>
                        Reject
                    </button>
                    <button type="button" className="btn btn-primary" disabled={busy || expired} onClick={() => onAnswer(true)}>
                        {confirmation.tool === "write_file" ? "Write file" : "Run"}
                    </button>
                </div>
            )}
        </section>
    );
}
