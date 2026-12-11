import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { api, ApiError, stream } from "../lib/api.js";
import { applyToolEvent, buildItems, sourceLabel } from "../lib/conversation.js";
import { initials } from "../lib/format.js";
import { Markdown } from "../lib/markdown.jsx";
import { Link, useRouter } from "../lib/router.js";
import { useApp } from "../context.js";
import { Dialog } from "../components/Dialog.jsx";
import { StatusBadge } from "../components/StatusBadge.jsx";
import { ToolLines } from "../chat/ToolLines.jsx";
import { ConfirmationCard } from "../chat/ConfirmationCard.jsx";
import { ContextPanel } from "../chat/ContextPanel.jsx";
import { Composer } from "../chat/Composer.jsx";
import { ChatEmpty } from "../chat/ChatEmpty.jsx";
import { ConversationList } from "../chat/ConversationList.jsx";

const NETWORK_ERRORS = { llm_unavailable: true, tools_unavailable: true };

/** Sources of an answer: numbered citations that open the context panel on that source. */
function AnswerSources({ answer, onOpen }) {
    const sources = answer.sources || [];
    if (sources.length === 0) {
        return null;
    }
    return (
        <div className="msg-sources">
            {sources.map((source, index) => (
                <button key={index} type="button" className="citation" title={sourceLabel(source)} aria-label={"Source " + (index + 1) + ": " + sourceLabel(source)} onClick={() => onOpen(answer.id, index)}>
                    {index + 1}
                </button>
            ))}
            <button type="button" className="btn btn-ghost btn-small" onClick={() => onOpen(answer.id, null)}>
                Sources ({sources.length}) →
            </button>
        </div>
    );
}

function UserMessage({ owner, content }) {
    return (
        <div className="msg msg-user">
            <span className="avatar" aria-hidden="true">
                {initials(owner)}
            </span>
            <div className="msg-body">
                <span className="visually-hidden">{owner} wrote:</span>
                <div className="bubble">{content}</div>
            </div>
        </div>
    );
}

function AssistantMessage({ tools, children }) {
    return (
        <div className="msg">
            <img className="assistant-mark" src="/logo-brainplaysolutions-image.png" alt="" />
            <div className="msg-body">
                <span className="visually-hidden">The assistant answered:</span>
                <ToolLines tools={tools} />
                {children}
            </div>
        </div>
    );
}

/**
 * Chat (screens AC1, AC2, AC3, A2): conversation list, messages with tool lines and sources, the confirmation card, the
 * composer and the optional context panel. An administrator opening another user's conversation sees it read-only.
 */
export function ChatPage({ conversationId, adminView = false }) {
    const { me, size, panelOpen, setPanelOpen, setTitle, drawerSlot, draftKey } = useApp();
    const { navigate } = useRouter();
    const [conversations, setConversations] = useState(null);
    const [listError, setListError] = useState(null);
    const [detail, setDetail] = useState(null);
    const [loadError, setLoadError] = useState(null);
    const [themes, setThemes] = useState(null);
    const [live, setLive] = useState(null);
    const [pending, setPending] = useState(null);
    const [banner, setBanner] = useState(null);
    const [busy, setBusy] = useState(false);
    const [selection, setSelection] = useState({ messageId: null, source: null });
    const [listHidden, setListHidden] = useState(false);
    const [confirmDelete, setConfirmDelete] = useState(false);
    const [draft, setDraft] = useState(() => {
        try {
            const kept = window.sessionStorage.getItem(draftKey);
            window.sessionStorage.removeItem(draftKey);
            return kept || "";
        } catch {
            return "";
        }
    });
    const composerRef = useRef(null);
    const messagesRef = useRef(null);
    const skipLoad = useRef(null);
    const currentConversationId = useRef(conversationId);
    const activeTurn = useRef(null);
    currentConversationId.current = conversationId;
    const settings = me.settings || {};

    const loadList = useCallback(() => {
        if (adminView) {
            return;
        }
        api("/api/conversations")
            .then((list) => {
                setConversations(list);
                setListError(null);
            })
            .catch((e) => setListError(e.message));
    }, [adminView]);

    const loadDetail = useCallback(async (id) => {
        const body = await api("/api/conversations/" + id);
        if (currentConversationId.current === id) {
            setDetail(body);
            setPending(body.pendingConfirmation || null);
            setLoadError(null);
        }
        return body;
    }, []);

    useEffect(() => {
        loadList();
        api("/api/knowledge/themes")
            .then((list) => setThemes(list.map((theme) => theme.name)))
            .catch(() => setThemes(null));
    }, [loadList]);

    useEffect(() => {
        const justCreated = skipLoad.current !== null && skipLoad.current === conversationId;
        const continuingTurn = activeTurn.current && activeTurn.current.conversationId === conversationId;
        if (activeTurn.current && !continuingTurn) {
            activeTurn.current = null;
        }
        if (!continuingTurn && !justCreated) {
            setLive(null);
            setBusy(false);
            setBanner(null);
            setPending(null);
        }
        setLoadError(null);
        setSelection({ messageId: null, source: null });
        if (conversationId === null) {
            setDetail(null);
            return;
        }
        if (justCreated) {
            // Just created by this page for the message being sent: nothing to load yet.
            skipLoad.current = null;
            return;
        }
        setDetail(null);
        loadDetail(conversationId).catch((e) => {
            if (currentConversationId.current === conversationId) {
                setLoadError(e instanceof ApiError && e.status === 404 ? "This conversation does not exist or was deleted." : e.message);
            }
        });
    }, [conversationId, loadDetail]);

    const conversation = detail ? detail.conversation : null;
    const readOnly = Boolean(detail && detail.readOnly);
    const owner = conversation ? conversation.userName : me.name;

    useEffect(() => {
        setTitle(conversation ? conversation.title : conversationId === null ? "New conversation" : "Conversation");
    }, [conversation, conversationId, setTitle]);

    const items = useMemo(() => (detail ? buildItems(detail.messages, detail.sources) : []), [detail]);
    const answers = items.filter((item) => item.type === "assistant");
    const panelAnswer = answers.find((answer) => answer.id === selection.messageId) || answers[answers.length - 1] || null;

    useEffect(() => {
        const node = messagesRef.current;
        if (node) {
            node.scrollTop = node.scrollHeight;
        }
    }, [items.length, live, pending]);

    useEffect(() => {
        if (!pending) {
            return undefined;
        }
        const pendingId = pending.id;
        const expiresAt = new Date(pending.expiresAt).getTime();
        if (!Number.isFinite(expiresAt)) {
            return undefined;
        }
        let timer;
        const expire = () => {
            const remaining = expiresAt - Date.now();
            if (remaining > 0) {
                // Timers may fire slightly early; keep waiting until the server-provided instant is actually reached.
                timer = window.setTimeout(expire, remaining);
                return;
            }
            setPending((current) => (current && current.id === pendingId ? null : current));
        };
        timer = window.setTimeout(expire, Math.max(0, expiresAt - Date.now()));
        return () => window.clearTimeout(timer);
    }, [pending]);

    const openSources = (messageId, source) => {
        setSelection({ messageId, source });
        setPanelOpen(true);
    };

    const onEvent = (name, data) => {
        if (name === "token") {
            setLive((current) => (current ? { ...current, text: current.text + (data.text || "") } : current));
        } else if (name === "tool") {
            setLive((current) => (current ? { ...current, tools: applyToolEvent(current.tools, data) } : current));
        } else if (name === "confirmation") {
            setPending(data);
        } else if (name === "error") {
            setLive((current) => (current ? { ...current, failed: data } : current));
        }
    };

    /** Runs one streamed request (a message or a confirmation answer) and reloads the conversation afterwards. */
    const runTurn = async (id, path, body, userText) => {
        const turn = { conversationId: id };
        activeTurn.current = turn;
        const isActive = () => activeTurn.current === turn && currentConversationId.current === id;
        setBusy(true);
        setBanner(null);
        setLive({ userText, tools: [], text: "", failed: null });
        let failed = null;
        try {
            await stream(path, body, (name, data) => {
                if (!isActive()) {
                    return;
                }
                if (name === "error") {
                    failed = data;
                }
                onEvent(name, data);
            });
        } catch (e) {
            if (isActive()) {
                failed = { code: e instanceof ApiError ? "http_" + e.status : "network", message: e.message };
            }
        }
        if (!isActive()) {
            return;
        }
        if (failed) {
            setBanner({ message: failed.message || "The answer could not be completed.", retry: userText && NETWORK_ERRORS[failed.code] ? userText : null, unavailable: Boolean(NETWORK_ERRORS[failed.code]) });
            if (userText && !NETWORK_ERRORS[failed.code] && failed.code !== "internal") {
                // Not sent (for example a conflict): give the text back.
                setDraft(userText);
            }
        }
        try {
            await loadDetail(id);
        } catch (e) {
            if (isActive()) {
                setLoadError(e.message);
            }
        }
        if (!isActive()) {
            return;
        }
        activeTurn.current = null;
        setLive(null);
        setBusy(false);
        loadList();
    };

    const send = async (text) => {
        if (busy) {
            return;
        }
        setDraft("");
        let id = conversationId;
        if (id === null) {
            const startingConversationId = currentConversationId.current;
            try {
                const created = await api("/api/conversations", { method: "POST", body: { title: text } });
                if (currentConversationId.current !== startingConversationId) {
                    return;
                }
                id = created.id;
                skipLoad.current = id;
                currentConversationId.current = id;
                navigate("/chat/" + id);
                setDetail({ conversation: created, messages: [], sources: [], readOnly: false });
            } catch (e) {
                setDraft(text);
                setBanner({ message: e.message });
                return;
            }
        }
        await runTurn(id, "/api/conversations/" + id + "/messages", { content: text }, text);
    };

    const answer = async (approved) => {
        if (!pending || busy) {
            return;
        }
        const expiresAt = new Date(pending.expiresAt).getTime();
        if (Number.isFinite(expiresAt) && expiresAt <= Date.now()) {
            setPending(null);
            return;
        }
        const confirmation = pending;
        setPending(null);
        await runTurn(conversation.id, "/api/confirmations/" + confirmation.id, { approved }, null);
    };

    const remove = async () => {
        const id = conversation.id;
        setConfirmDelete(false);
        try {
            await api("/api/conversations/" + id, { method: "DELETE" });
            loadList();
            if (currentConversationId.current === id) {
                navigate("/chat");
            }
        } catch (e) {
            if (currentConversationId.current === id) {
                setBanner({ message: e.message });
            }
        }
    };

    const pick = (text) => {
        setDraft(text);
        if (composerRef.current) {
            composerRef.current.focus();
        }
    };

    const list = adminView ? null : (
        <ConversationList conversations={conversations} currentId={conversationId} retentionDays={settings.conversationRetentionDays} error={listError} onNew={() => navigate("/chat")} />
    );
    const showPanel = panelOpen && !loadError;
    const empty = !loadError && items.length === 0 && !live && (conversationId === null || (detail && detail.messages.length === 0));
    const workspaceClasses = ["workspace", adminView || size === "small" ? "no-list" : "", showPanel ? "with-panel" : "", listHidden && size === "medium" ? "list-hidden" : ""]
        .filter(Boolean)
        .join(" ");

    return (
        <div className={workspaceClasses}>
            {list && size !== "small" && list}
            {list && size === "small" && drawerSlot && createPortal(list, drawerSlot)}
            <section className="content" aria-labelledby="chat-title">
                {banner && (
                    <div className="banner" role="alert">
                        <span>
                            {banner.unavailable ? <strong>The assistant is not available right now. </strong> : null}
                            {banner.message}
                        </span>
                        {banner.retry ? (
                            <button type="button" className="btn btn-secondary" onClick={() => send(banner.retry)} disabled={busy}>
                                Try again
                            </button>
                        ) : (
                            <button type="button" className="btn btn-ghost" onClick={() => setBanner(null)} aria-label="Dismiss message">
                                ✕
                            </button>
                        )}
                    </div>
                )}
                <div className="content-header">
                    <h1 id="chat-title">{conversation ? conversation.title : conversationId === null ? "New conversation" : "Conversation"}</h1>
                    <div className="header-actions">
                        {pending && !readOnly && <StatusBadge kind="waiting">Waiting for your confirmation</StatusBadge>}
                        {readOnly && <StatusBadge kind="waiting">{"Read-only · " + owner}</StatusBadge>}
                        {adminView && (
                            <Link to="/admin/conversations" className="btn btn-ghost">
                                ← All conversations
                            </Link>
                        )}
                        {size === "medium" && !adminView && (
                            <button type="button" className="btn btn-secondary" aria-expanded={!listHidden} onClick={() => setListHidden(!listHidden)}>
                                ☰ Conversations
                            </button>
                        )}
                        <button
                            type="button"
                            className={"btn " + (panelOpen ? "btn-toggle-on" : "btn-secondary")}
                            aria-pressed={panelOpen}
                            onClick={() => setPanelOpen(!panelOpen)}
                        >
                            <span aria-hidden="true">◧</span> Context
                        </button>
                        {conversation && !readOnly && (
                            <button type="button" className="btn btn-ghost" onClick={() => setConfirmDelete(true)} disabled={busy}>
                                Delete
                            </button>
                        )}
                    </div>
                </div>
                {loadError ? (
                    <div className="page">
                        <p className="inline-error" role="alert">
                            {loadError}
                        </p>
                    </div>
                ) : empty ? (
                    <ChatEmpty name={me.name} themeCount={themes ? themes.length : null} onPick={pick} />
                ) : (
                    <div className="messages" ref={messagesRef} aria-live="polite" aria-busy={busy}>
                        {conversationId !== null && !detail && (
                            <p className="muted" role="status">
                                Loading the conversation…
                            </p>
                        )}
                        {items.map((item) =>
                            item.type === "user" ? (
                                <UserMessage key={"u" + item.id} owner={owner} content={item.content} />
                            ) : item.type === "assistant" ? (
                                <AssistantMessage key={"a" + item.id} tools={item.tools}>
                                    <div className="bubble">
                                        <Markdown text={item.content} />
                                    </div>
                                    <AnswerSources answer={item} onOpen={openSources} />
                                </AssistantMessage>
                            ) : (
                                <AssistantMessage key={item.id} tools={item.tools} />
                            ),
                        )}
                        {pending && <ConfirmationCard confirmation={pending} onAnswer={answer} readOnly={readOnly} busy={busy} />}
                        {live && live.userText && <UserMessage owner={owner} content={live.userText} />}
                        {live && (
                            <AssistantMessage tools={live.tools}>
                                {live.text ? (
                                    <div className="bubble">
                                        <Markdown text={live.text} />
                                    </div>
                                ) : (
                                    !live.failed && (
                                        <p className="typing" role="status">
                                            The assistant is working…
                                        </p>
                                    )
                                )}
                            </AssistantMessage>
                        )}
                    </div>
                )}
                {readOnly ? (
                    <p className="readonly-note">Read-only: this is a conversation of {owner}. Administrators can read it but not write in it.</p>
                ) : (
                    !loadError && (
                        <Composer ref={composerRef} value={draft} onChange={setDraft} onSend={send} disabled={busy || Boolean(pending)} waiting={Boolean(pending)} maxLength={settings.maxMessageChars} />
                    )
                )}
            </section>
            {showPanel && (
                <>
                    {size === "small" && <button type="button" className="shade" aria-label="Close context panel" onClick={() => setPanelOpen(false)} />}
                    <ContextPanel answer={panelAnswer} allThemes={themes} selectedSource={panelAnswer && panelAnswer.id === selection.messageId ? selection.source : null} onClose={() => setPanelOpen(false)} />
                </>
            )}
            {confirmDelete && (
                <Dialog
                    title="Delete this conversation?"
                    role="alertdialog"
                    onClose={() => setConfirmDelete(false)}
                    actions={
                        <>
                            <button type="button" className="btn btn-secondary" onClick={() => setConfirmDelete(false)}>
                                Cancel
                            </button>
                            <button type="button" className="btn btn-primary" onClick={remove}>
                                Delete
                            </button>
                        </>
                    }
                >
                    <p>“{conversation.title}” and all its messages are deleted. This cannot be undone.</p>
                </Dialog>
            )}
        </div>
    );
}
