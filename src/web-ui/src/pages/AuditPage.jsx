import { useCallback, useEffect, useState } from "react";
import { api } from "../lib/api.js";
import { dateTime } from "../lib/format.js";
import { useApp } from "../context.js";

const PAGE = 100;

/** Audit log of the web-server (administrators): who did what, when, with which result. */
export function AuditPage() {
    const { setTitle } = useApp();
    const [records, setRecords] = useState(null);
    const [error, setError] = useState(null);
    const [user, setUser] = useState("");
    const [action, setAction] = useState("");
    const [more, setMore] = useState(false);

    useEffect(() => setTitle("Audit log"), [setTitle]);

    const query = useCallback(
        (offset) => {
            const params = new URLSearchParams({ limit: String(PAGE), offset: String(offset) });
            if (user.trim()) {
                params.set("user", user.trim());
            }
            if (action.trim()) {
                params.set("action", action.trim());
            }
            return api("/api/admin/audit?" + params.toString());
        },
        [user, action],
    );

    const search = useCallback(() => {
        query(0)
            .then((list) => {
                setRecords(list);
                setMore(list.length === PAGE);
                setError(null);
            })
            .catch((e) => setError(e.message));
    }, [query]);

    useEffect(() => {
        search();
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, []);

    const loadMore = () => {
        query(records.length)
            .then((list) => {
                setRecords([...records, ...list]);
                setMore(list.length === PAGE);
            })
            .catch((e) => setError(e.message));
    };

    return (
        <section className="content" aria-labelledby="audit-title" style={{ flex: 1 }}>
            <div className="content-header">
                <h1 id="audit-title">Audit log</h1>
            </div>
            <div className="page">
                <form
                    className="filters"
                    onSubmit={(event) => {
                        event.preventDefault();
                        search();
                    }}
                >
                    <label className="visually-hidden" htmlFor="audit-user">
                        User
                    </label>
                    <input id="audit-user" className="input" placeholder="User" value={user} onChange={(e) => setUser(e.target.value)} />
                    <label className="visually-hidden" htmlFor="audit-action">
                        Action
                    </label>
                    <input id="audit-action" className="input" placeholder="Action (for example login, restore)" value={action} onChange={(e) => setAction(e.target.value)} />
                    <button type="submit" className="btn btn-secondary">
                        Search
                    </button>
                </form>
                {error && (
                    <p className="inline-error" role="alert">
                        {error}
                    </p>
                )}
                <div className="table-wrap">
                    <table className="table">
                        <caption className="visually-hidden">Audit records, newest first</caption>
                        <thead>
                            <tr>
                                <th scope="col">When</th>
                                <th scope="col">User</th>
                                <th scope="col">Action</th>
                                <th scope="col">Target</th>
                                <th scope="col">Result</th>
                                <th scope="col">Address</th>
                            </tr>
                        </thead>
                        <tbody>
                            {(records || []).map((r) => (
                                <tr key={r.id}>
                                    <td>{dateTime(r.timestamp)}</td>
                                    <td>{r.userName || "system"}</td>
                                    <td className="mono">{r.action}</td>
                                    <td className="mono" style={{ overflowWrap: "anywhere" }}>
                                        {r.target}
                                    </td>
                                    <td>{r.result}</td>
                                    <td className="mono">{r.clientIp}</td>
                                </tr>
                            ))}
                        </tbody>
                    </table>
                    {records && records.length === 0 && <p className="empty-small">No records found.</p>}
                </div>
                {more && (
                    <button type="button" className="btn btn-secondary" onClick={loadMore} style={{ alignSelf: "flex-start" }}>
                        Load more
                    </button>
                )}
            </div>
        </section>
    );
}
