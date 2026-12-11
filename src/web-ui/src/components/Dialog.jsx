import { useEffect, useId, useRef } from "react";

const FOCUSABLE = 'button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

/**
 * Modal dialog: focus moves into it and stays there (Tab cycles), Escape closes it, and the focus goes back to the
 * element that opened it. role "alertdialog" for confirmations of irreversible actions.
 */
export function Dialog({ title, onClose, children, actions, role = "dialog", initialFocus }) {
    const titleId = useId();
    const ref = useRef(null);
    useEffect(() => {
        const opener = document.activeElement;
        const node = ref.current;
        const first = initialFocus && initialFocus.current ? initialFocus.current : node.querySelector(FOCUSABLE);
        (first || node).focus();
        return () => {
            if (opener && typeof opener.focus === "function") {
                opener.focus();
            }
        };
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, []);
    const onKeyDown = (event) => {
        if (event.key === "Escape") {
            event.stopPropagation();
            onClose();
            return;
        }
        if (event.key !== "Tab") {
            return;
        }
        const items = Array.from(ref.current.querySelectorAll(FOCUSABLE));
        if (items.length === 0) {
            return;
        }
        const first = items[0];
        const last = items[items.length - 1];
        if (event.shiftKey && document.activeElement === first) {
            event.preventDefault();
            last.focus();
        } else if (!event.shiftKey && document.activeElement === last) {
            event.preventDefault();
            first.focus();
        }
    };
    return (
        <div className="overlay" onMouseDown={(event) => event.target === event.currentTarget && onClose()}>
            <div className="dialog" role={role} aria-modal="true" aria-labelledby={titleId} ref={ref} tabIndex={-1} onKeyDown={onKeyDown}>
                <h2 id={titleId}>{title}</h2>
                {children}
                {actions && <div className="dialog-actions">{actions}</div>}
            </div>
        </div>
    );
}
