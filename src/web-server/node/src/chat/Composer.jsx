import { forwardRef } from "react";

/** Message box: Enter sends, Shift+Enter adds a line. */
export const Composer = forwardRef(function Composer({ value, onChange, onSend, disabled, waiting, maxLength }, ref) {
    const send = () => {
        if (!disabled && value.trim()) {
            onSend(value.trim());
        }
    };
    const onKeyDown = (event) => {
        if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
            event.preventDefault();
            send();
        }
    };
    return (
        <form
            className="composer"
            onSubmit={(event) => {
                event.preventDefault();
                send();
            }}
        >
            <div className="composer-box">
                <label className="visually-hidden" htmlFor="composer-input">
                    Message
                </label>
                <textarea
                    id="composer-input"
                    ref={ref}
                    data-draft
                    className="composer-input"
                    rows={2}
                    value={value}
                    maxLength={maxLength}
                    placeholder={waiting ? "Answer the confirmation above to continue…" : "Ask a question, or paste web page addresses to read…"}
                    disabled={waiting}
                    onChange={(event) => onChange(event.target.value)}
                    onKeyDown={onKeyDown}
                    aria-describedby="composer-hint"
                />
                <button type="submit" className={value.trim() && !disabled ? "btn btn-primary" : "btn btn-secondary"} disabled={disabled || !value.trim()}>
                    Send
                </button>
            </div>
            <p id="composer-hint" className="composer-hint">
                Enter to send · Shift+Enter for a new line · only web pages whose address you write are read
            </p>
        </form>
    );
});
