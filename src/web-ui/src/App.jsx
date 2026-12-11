import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, setApiHandlers } from "./lib/api.js";
import { match, useRouter } from "./lib/router.js";
import { useInterval, useStoredState, useViewportSize } from "./lib/hooks.js";
import { AppContext } from "./context.js";
import { Rail } from "./components/Rail.jsx";
import { ChatPage } from "./pages/ChatPage.jsx";
import { KnowledgePage } from "./pages/KnowledgePage.jsx";
import { OverviewPage } from "./pages/OverviewPage.jsx";
import { ConversationsPage } from "./pages/ConversationsPage.jsx";
import { BackupsPage } from "./pages/BackupsPage.jsx";
import { AuditPage } from "./pages/AuditPage.jsx";
import { MaintenancePage } from "./pages/MaintenancePage.jsx";

const DRAFT_KEY = "lm.draft";

/** Session expired: keep the unsent message and go through the login page again. */
function signInAgain() {
    const draft = document.querySelector("textarea[data-draft]");
    if (draft && draft.value) {
        try {
            window.sessionStorage.setItem(DRAFT_KEY, draft.value);
        } catch {
            // nothing to keep
        }
    }
    window.location.assign("/oauth2/authorization/keycloak");
}

function NotFound() {
    return (
        <section className="content" aria-labelledby="not-found-title" style={{ flex: 1 }}>
            <div className="content-header">
                <h1 id="not-found-title">Page not found</h1>
            </div>
            <div className="page">
                <p>This page does not exist, or you do not have access to it.</p>
            </div>
        </section>
    );
}

function Page({ me, path }) {
    let params = match("/chat/:id", path);
    if (path === "/" || path === "/chat") {
        return <ChatPage key="chat" conversationId={null} />;
    }
    if (params) {
        return <ChatPage key="chat" conversationId={Number(params.id)} />;
    }
    if (path === "/knowledge") {
        return <KnowledgePage themeId={null} />;
    }
    params = match("/knowledge/:id", path);
    if (params) {
        return <KnowledgePage themeId={Number(params.id)} />;
    }
    if (!me.administrator) {
        return <NotFound />;
    }
    if (path === "/admin") {
        return <OverviewPage />;
    }
    if (path === "/admin/conversations") {
        return <ConversationsPage />;
    }
    params = match("/admin/conversations/:id", path);
    if (params) {
        return <ChatPage key="admin-chat" conversationId={Number(params.id)} adminView />;
    }
    if (path === "/admin/backups") {
        return <BackupsPage />;
    }
    if (path === "/admin/audit") {
        return <AuditPage />;
    }
    return <NotFound />;
}

export function App() {
    const { path } = useRouter();
    const size = useViewportSize();
    const [me, setMe] = useState(null);
    const [status, setStatus] = useState({ maintenance: false });
    const [error, setError] = useState(null);
    const [drawerOpen, setDrawerOpen] = useState(false);
    const [title, setTitle] = useState("Local Models");
    const drawerSlot = useRef(null);
    const [drawerSlotNode, setDrawerSlotNode] = useState(null);

    const refreshStatus = useCallback(async () => {
        try {
            const next = await api("/api/status");
            setStatus((previous) => {
                if (previous.maintenance && !next.maintenance) {
                    // The restore has ended: everything may have changed (data, users), start again.
                    window.location.reload();
                }
                return next;
            });
        } catch {
            // the next poll tries again
        }
    }, []);

    useEffect(() => {
        setApiHandlers({ unauthorized: signInAgain, maintenance: () => setStatus((s) => ({ ...s, maintenance: true })) });
        api("/api/me")
            .then(setMe)
            .catch((e) => setError(e.message));
        refreshStatus();
    }, [refreshStatus]);

    useInterval(refreshStatus, status.maintenance ? 3000 : 30000, Boolean(me));

    useEffect(() => {
        document.title = title + " · Local Models";
    }, [title]);

    useEffect(() => {
        setDrawerOpen(false);
    }, [path, size]);

    const [panelOpen, setPanelOpen] = useStoredState("lm.contextPanel." + (me ? me.name : "-"), false);

    const onChat = path === "/" || path.startsWith("/chat") || /^\/admin\/conversations\/\d+/.test(path);
    const compact = size === "large" || size === "medium" || (size === "wide" && onChat && panelOpen);

    const context = useMemo(
        () => ({ me, size, panelOpen, setPanelOpen, setTitle, drawerOpen, setDrawerOpen, drawerSlot: drawerSlotNode, refreshStatus, draftKey: DRAFT_KEY }),
        [me, size, panelOpen, setPanelOpen, drawerOpen, drawerSlotNode, refreshStatus],
    );

    if (error) {
        return (
            <div className="maintenance">
                <div className="maintenance-body" role="alert">
                    <h1>The application cannot be loaded</h1>
                    <p className="muted">{error}</p>
                    <button type="button" className="btn btn-primary" onClick={() => window.location.reload()}>
                        Try again
                    </button>
                </div>
            </div>
        );
    }
    if (!me) {
        return (
            <div className="maintenance">
                <div className="maintenance-body">
                    <p className="muted" role="status">
                        Loading…
                    </p>
                </div>
            </div>
        );
    }
    if (status.maintenance) {
        return <MaintenancePage status={status} me={me} onRestoreStarted={refreshStatus} />;
    }

    const classes = ["app", "size-" + size, compact ? "rail-compact" : ""].filter(Boolean).join(" ");
    return (
        <AppContext.Provider value={context}>
            <a className="skip-link" href="#main">
                Skip to content
            </a>
            <div className={classes}>
                {size === "small" ? (
                    <header className="topbar">
                        <button type="button" className="btn btn-ghost" aria-label="Open navigation" aria-expanded={drawerOpen} onClick={() => setDrawerOpen(true)}>
                            ☰
                        </button>
                        <img className="logo-symbol" src="/logo-brainplaysolutions-image.png" alt="BrainPlay Solutions" />
                        <span className="topbar-title">{title}</span>
                    </header>
                ) : (
                    <Rail me={me} path={path} />
                )}
                <main id="main" className="app-main" tabIndex={-1}>
                    <Page me={me} path={path} />
                </main>
            </div>
            {size === "small" && (
                <div hidden={!drawerOpen}>
                    <button type="button" className="shade" aria-label="Close navigation" onClick={() => setDrawerOpen(false)} />
                    <div className="drawer" role="dialog" aria-modal="true" aria-label="Navigation">
                        <Rail me={me} path={path} onNavigate={() => setDrawerOpen(false)} />
                        <div
                            className="drawer-list"
                            ref={(node) => {
                                drawerSlot.current = node;
                                if (node !== drawerSlotNode) {
                                    setDrawerSlotNode(node);
                                }
                            }}
                        />
                    </div>
                </div>
            )}
        </AppContext.Provider>
    );
}
