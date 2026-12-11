import { toolLabel } from "../lib/conversation.js";

/** The tool calls made for an answer: done, running, failed, blocked or rejected (always with a word, not only a colour). */
export function ToolLines({ tools }) {
    if (!tools || tools.length === 0) {
        return null;
    }
    return (
        <ul className="tool-lines" aria-label="Actions of the assistant" style={{ listStyle: "none", margin: 0, padding: 0 }}>
            {tools.map((tool, index) => (
                <li key={index}>
                    <ToolLine tool={tool} />
                </li>
            ))}
        </ul>
    );
}

function ToolLine({ tool }) {
    const label = toolLabel(tool);
    if (tool.status === "blocked") {
        return (
            <div className="tool-line">
                <div className="inline-error">
                    <strong>
                        <span aria-hidden="true">✕ </span>
                        {label}
                    </strong>{" "}
                    <span className="mono">{tool.target}</span> · the assistant asked to open an address you did not write. It was blocked.
                </div>
            </div>
        );
    }
    if (tool.status === "error") {
        return (
            <div className="tool-line">
                <div className="inline-error">
                    <strong>
                        <span aria-hidden="true">✕ </span>
                        {label}
                    </strong>{" "}
                    {tool.target && <span className="mono">{tool.target}</span>}
                    {tool.detail ? " · " + tool.detail : ""}
                </div>
            </div>
        );
    }
    const mark = tool.status === "running" ? "◌" : tool.status === "rejected" ? "✕" : "✓";
    return (
        <div className="tool-line" role={tool.status === "running" ? "status" : undefined}>
            <span aria-hidden="true">{mark}</span>
            <span>{label}</span>
            {tool.target && (
                <>
                    <span aria-hidden="true">·</span>
                    <span className="mono">{tool.target}</span>
                </>
            )}
        </div>
    );
}
