const SUGGESTIONS = [
    { title: "Ask the knowledge base", text: "What is the procedure for equipment calibration?" },
    { title: "Limit to some themes", text: "Using only Human Resources, how many holiday days do we have?" },
    { title: "Read a web page", text: "Summarise https://www.example.org/report" },
    { title: "Write a file", text: "Create tools/convert.py that converts CSV to JSON" },
];

/** First conversation: what the assistant can do, with examples that fill the message box. */
export function ChatEmpty({ name, themeCount, onPick }) {
    const first = (name || "").split(/[\s._@-]+/)[0] || "";
    const greeting = first ? "How can I help, " + first.charAt(0).toUpperCase() + first.substring(1) + "?" : "How can I help?";
    const themes = themeCount === null ? "the company knowledge base" : "the company knowledge base (" + themeCount + (themeCount === 1 ? " theme)" : " themes)");
    return (
        <div className="chat-empty">
            <hr className="signal-line" style={{ width: 160 }} />
            <h2>{greeting}</h2>
            <p className="muted">
                I answer using {themes} and any web page whose address you write in your message. I can also write files in the code folder, always after you
                confirm.
            </p>
            <div className="suggestions">
                {SUGGESTIONS.map((suggestion) => (
                    <button key={suggestion.title} type="button" className="suggestion" onClick={() => onPick(suggestion.text)}>
                        <strong>{suggestion.title}</strong>
                        <span className="muted">“{suggestion.text}”</span>
                    </button>
                ))}
            </div>
        </div>
    );
}
