import { ageGroup, relative } from "../lib/format.js";
import { Link } from "../lib/router.js";

/** The user's own conversations, newest first, grouped by age. */
export function ConversationList({ conversations, currentId, retentionDays, error, onNew }) {
    const groups = [];
    (conversations || []).forEach((conversation) => {
        const group = ageGroup(conversation.lastMessageAt);
        let last = groups[groups.length - 1];
        if (!last || last.name !== group) {
            last = { name: group, items: [] };
            groups.push(last);
        }
        last.items.push(conversation);
    });
    return (
        <nav className="list-column" aria-label="Conversations">
            <h2>Conversations</h2>
            <button type="button" className="btn btn-primary" onClick={onNew}>
                + New conversation
            </button>
            {error && (
                <p className="inline-error" role="alert">
                    {error}
                </p>
            )}
            {conversations && conversations.length === 0 && !error && (
                <p className="empty-small">
                    No conversations yet.
                    <br />
                    Your conversations are kept for {retentionDays} days.
                </p>
            )}
            {groups.map((group) => (
                <div key={group.name}>
                    <h3 className="list-group">{group.name}</h3>
                    <ul style={{ listStyle: "none", margin: 0, padding: 0 }}>
                        {group.items.map((conversation) => (
                            <li key={conversation.id}>
                                <Link to={"/chat/" + conversation.id} className="list-item" aria-current={conversation.id === currentId ? "true" : undefined} style={{ textDecoration: "none" }}>
                                    {conversation.title}
                                    <span className="list-item-meta">{relative(conversation.lastMessageAt)}</span>
                                </Link>
                            </li>
                        ))}
                    </ul>
                </div>
            ))}
            {conversations && conversations.length > 0 && (
                <p className="small muted list-footer">Conversations are deleted after {retentionDays} days without new messages.</p>
            )}
        </nav>
    );
}
