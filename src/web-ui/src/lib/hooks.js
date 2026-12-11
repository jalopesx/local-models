import { useEffect, useRef, useState } from "react";

/** Viewport size class of the selected design: wide >= 1440, large 1200-1439, medium 900-1199, small < 900. */
export function sizeFor(width) {
    if (width >= 1440) {
        return "wide";
    }
    if (width >= 1200) {
        return "large";
    }
    if (width >= 900) {
        return "medium";
    }
    return "small";
}

export function useViewportSize() {
    const [size, setSize] = useState(() => sizeFor(window.innerWidth));
    useEffect(() => {
        const onResize = () => setSize(sizeFor(window.innerWidth));
        window.addEventListener("resize", onResize);
        return () => window.removeEventListener("resize", onResize);
    }, []);
    return size;
}

/** Calls fn every `ms` milliseconds while `active` is true. */
export function useInterval(fn, ms, active = true) {
    const saved = useRef(fn);
    useEffect(() => {
        saved.current = fn;
    }, [fn]);
    useEffect(() => {
        if (!active) {
            return undefined;
        }
        const id = setInterval(() => saved.current(), ms);
        return () => clearInterval(id);
    }, [ms, active]);
}

/** Value kept in localStorage (per user, for the context panel choice). */
export function useStoredState(key, initial) {
    const [value, setValue] = useState(() => {
        try {
            const stored = window.localStorage.getItem(key);
            return stored === null ? initial : JSON.parse(stored);
        } catch {
            return initial;
        }
    });
    useEffect(() => {
        try {
            window.localStorage.setItem(key, JSON.stringify(value));
        } catch {
            // storage not available: the choice is kept for this page only
        }
    }, [key, value]);
    return [value, setValue];
}
