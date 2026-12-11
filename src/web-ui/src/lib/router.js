// Minimal client-side router (history API): the web-server sends the same page for every front-end route.
import { createContext, createElement, useCallback, useContext, useEffect, useMemo, useState } from "react";

const RouterContext = createContext({ path: "/", navigate: () => {} });

export function Router({ children, initialPath }) {
    const [path, setPath] = useState(initialPath || window.location.pathname);
    useEffect(() => {
        const onPop = () => setPath(window.location.pathname);
        window.addEventListener("popstate", onPop);
        return () => window.removeEventListener("popstate", onPop);
    }, []);
    const navigate = useCallback((to, { replace = false } = {}) => {
        if (to === window.location.pathname && to === path) {
            return;
        }
        if (replace) {
            window.history.replaceState(null, "", to);
        } else {
            window.history.pushState(null, "", to);
        }
        setPath(to);
    }, [path]);
    const value = useMemo(() => ({ path, navigate }), [path, navigate]);
    return createElement(RouterContext.Provider, { value }, children);
}

export function useRouter() {
    return useContext(RouterContext);
}

/** Matches a pattern like "/chat/:id" against a path; returns the parameters or null. */
export function match(pattern, path) {
    const p = pattern.split("/").filter(Boolean);
    const s = path.split("/").filter(Boolean);
    if (p.length !== s.length) {
        return null;
    }
    const params = {};
    for (let i = 0; i < p.length; i++) {
        if (p[i].startsWith(":")) {
            params[p[i].substring(1)] = decodeURIComponent(s[i]);
        } else if (p[i] !== s[i]) {
            return null;
        }
    }
    return params;
}

/** Link that navigates without reloading the page (and still works with a middle click). */
export function Link({ to, children, onClick, ...rest }) {
    const { navigate } = useRouter();
    const handle = (event) => {
        if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) {
            return;
        }
        event.preventDefault();
        navigate(to);
        if (onClick) {
            onClick(event);
        }
    };
    return createElement("a", { href: to, onClick: handle, ...rest }, children);
}
