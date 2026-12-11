// Small Markdown renderer for the model's answers: paragraphs, headings, lists, code blocks, inline code, bold, italic
// and links. Everything is rendered as React text, never as HTML, so an answer cannot inject markup.

function inline(text, keyBase) {
    const parts = [];
    const pattern = /(`[^`]+`)|(\*\*[^*]+\*\*)|(\*[^*\s][^*]*\*)|(\[[^\]]+\]\((https?:\/\/[^\s)]+)\))/g;
    let last = 0;
    let match;
    let index = 0;
    while ((match = pattern.exec(text)) !== null) {
        if (match.index > last) {
            parts.push(text.substring(last, match.index));
        }
        const key = keyBase + "-" + index++;
        const token = match[0];
        if (match[1]) {
            parts.push(<code key={key}>{token.slice(1, -1)}</code>);
        } else if (match[2]) {
            parts.push(<strong key={key}>{token.slice(2, -2)}</strong>);
        } else if (match[3]) {
            parts.push(<em key={key}>{token.slice(1, -1)}</em>);
        } else {
            const label = token.substring(1, token.indexOf("]"));
            parts.push(
                <a key={key} href={match[5]} target="_blank" rel="noopener noreferrer">
                    {label}
                </a>,
            );
        }
        last = match.index + token.length;
    }
    if (last < text.length) {
        parts.push(text.substring(last));
    }
    return parts;
}

export function Markdown({ text }) {
    const lines = (text || "").replace(/\r\n/g, "\n").split("\n");
    const blocks = [];
    let i = 0;
    let key = 0;
    while (i < lines.length) {
        const line = lines[i];
        if (line.trim().startsWith("```")) {
            const code = [];
            i++;
            while (i < lines.length && !lines[i].trim().startsWith("```")) {
                code.push(lines[i]);
                i++;
            }
            i++;
            blocks.push(
                <pre key={key++} className="code-block">
                    <code>{code.join("\n")}</code>
                </pre>,
            );
            continue;
        }
        const heading = /^(#{1,4})\s+(.*)$/.exec(line);
        if (heading) {
            const Tag = heading[1].length <= 2 ? "h3" : "h4";
            blocks.push(<Tag key={key++}>{inline(heading[2], "h" + key)}</Tag>);
            i++;
            continue;
        }
        if (/^\s*([-*]|\d+[.)])\s+/.test(line)) {
            const ordered = /^\s*\d+[.)]\s+/.test(line);
            const items = [];
            while (i < lines.length && /^\s*([-*]|\d+[.)])\s+/.test(lines[i])) {
                items.push(lines[i].replace(/^\s*([-*]|\d+[.)])\s+/, ""));
                i++;
            }
            const ListTag = ordered ? "ol" : "ul";
            blocks.push(
                <ListTag key={key++}>
                    {items.map((item, n) => (
                        <li key={n}>{inline(item, "li" + key + "-" + n)}</li>
                    ))}
                </ListTag>,
            );
            continue;
        }
        if (line.trim() === "") {
            i++;
            continue;
        }
        const paragraph = [];
        while (i < lines.length && lines[i].trim() !== "" && !lines[i].trim().startsWith("```") && !/^(#{1,4})\s+/.test(lines[i]) && !/^\s*([-*]|\d+[.)])\s+/.test(lines[i])) {
            paragraph.push(lines[i]);
            i++;
        }
        blocks.push(<p key={key++}>{inline(paragraph.join(" "), "p" + key)}</p>);
    }
    return <>{blocks}</>;
}
