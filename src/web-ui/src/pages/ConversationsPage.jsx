import { useEffect, useState } from "react";
import { api } from "../lib/api.js";
import { dateOnly, relative } from "../lib/format.js";
import { useRouter } from "../lib/router.js";
import { useApp } from "../context.js";

function Tools({ conversation }) {
    if (conversation.tools.length === 0) {
        return <span className="muted">none</span>;
    }
    return (
        <span>
            {conversation.tools.map((tool, index) => (
                <span key={tool}>
                    {index > 0 && ", "}
                    <span className="mono">{tool}</span>
                    {tool === "write_file" && conversation.writeApproved && " ✓ approved"}
                    {tool === "write_file" && conversation.writeRejected && " ✕ rejected"}
                </span>
            ))}
        </span>
    );
}

/** Conversations of all users (administrators): opening one shows it read-only with its context panel. */
export function ConversationsPage() {
    const { setTitle, me } = useApp();
    const { navigate } = useRouter();
    const [conversations, setConversations] = useState(null);
    const [error, setError] = useState(null);
    const [text, setText] = useState("");
    const [user, setUser] = useState("");
    const [web, setWeb] = useState(false);
    const [files, setFiles] = useState(false);

    useEffect(() => setTitle("Conversations"), [setTitle]);
    useEffect(() => {
        api("/api/admin/conversations")
            .then(setConversations)
            .catch((e) => setError(e.message));
    }, []);

    const users = Array.from(new Set((conversations || []).map((c) => c.userName))).sort();
    const shown = (conversations || []).filter(
        (c) =>
            (!user || c.userName === user) &&
            (!web || c.tools.includes("read_url")) &&
            (!files || c.tools.includes("write_file")) &&
            (!text.trim() || c.title.toLowerCase().includes(text.trim().toLowerCase()) || c.userName.toLowerCase().includes(text.trim().toLowerCase())),
    );

    return (
        <section className="content" aria-labelledby="conversations-title" style={{ flex: 1 }}>
            <div className="content-header">
                <h1 id="conversations-title">Conversations of all users</h1>
            </div>
            <div className="page">
                <div className="filters">
                    <label className="visually-hidden" htmlFor="conversation-search">
                        Search conversations
                    </label>
                    <input id="conversation-search" className="input" type="search" placeholder="Search title or user…" value={text} onChange={(e) => setText(e.target.value)} />
                    <label className="visually-hidden" htmlFor="conversation-user">
                        User
                    </label>
                    <select id="conversation-user" className="select" value={user} onChange={(e) => setUser(e.target.value)}>
                        <option value="">All users</option>
                        {users.map((name) => (
                            <option key={name} value={name}>
                                {name}
                            </option>
                        ))}
                    </select>
                    <button type="button" className="chip" aria-pressed={web} onClick={() => setWeb(!web)}>
                        Used web pages
                    </button>
                    <button type="button" className="chip" aria-pressed={files} onClick={() => setFiles(!files)}>
                        Wrote files
                    </button>
                </div>
                {error && (
                    <p className="inline-error" role="alert">
                        {error}
                    </p>
                )}
                {conversations === null && !error ? (
                    <p className="muted" role="status">
                        Loading conversations…
                    </p>
                ) : (
                    <div className="table-wrap">
                        <table className="table">
                            <caption className="visually-hidden">Conversations of all users</caption>
                            <thead>
                                <tr>
                                    <th scope="col">Conversation</th>
                                    <th scope="col">User</th>
                                    <th scope="col">Messages</th>
                                    <th scope="col">Tools used</th>
                                    <th scope="col">Last message</th>
                                    <th scope="col">Deleted on</th>
                                </tr>
                            </thead>
                            <tbody>
                                {shown.map((c) => (
                                    <tr key={c.id}>
                                        <td>
                                            <button type="button" className="table-link" onClick={() => navigate(c.userName === me.name ? "/chat/" + c.id : "/admin/conversations/" + c.id)}>
                                                {c.title}
                                            </button>
                                        </td>
                                        <td>{c.userName}</td>
                                        <td>{c.messageCount}</td>
                                        <td>
                                            <Tools conversation={c} />
                                        </td>
                                        <td>{relative(c.lastMessageAt)}</td>
                                        <td>{dateOnly(c.deleteOn)}</td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                        {conversations && shown.length === 0 && <p className="empty-small">{conversations.length === 0 ? "No conversations yet." : "No conversations match the filter."}</p>}
                    </div>
                )}
                <p className="small muted">Read-only. Opening a conversation shows it with its context panel, as the user saw it.</p>
            </div>
        </section>
    );
}
