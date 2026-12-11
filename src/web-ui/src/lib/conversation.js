// Turns the stored messages of a conversation (user, tool, assistant) into what the chat shows:
// each answer with the tool calls made for it and the sources it used.

const KNOWN = {
    search_knowledge: "Searched knowledge base",
    list_themes: "Listed the knowledge-base themes",
    read_url: "Read web page",
    list_files: "Listed files",
    read_file: "Read file",
    write_file: "Wrote file",
};

function parseJson(text) {
    if (!text) {
        return null;
    }
    try {
        return JSON.parse(text);
    } catch {
        return null;
    }
}

/** Splits "name {json arguments}" (how the web-server describes a tool call). */
function splitCall(text, fallbackName) {
    const line = (text || "").trim();
    const space = line.indexOf(" ");
    const name = space > 0 ? line.substring(0, space) : line || fallbackName;
    const args = space > 0 ? parseJson(line.substring(space + 1)) : null;
    return { name: name || fallbackName, args: args && typeof args === "object" ? args : {} };
}

/** Main argument shown next to the tool line: the address, the file or the themes. */
export function toolTarget(name, args) {
    if (!args) {
        return "";
    }
    switch (name) {
        case "read_url":
            return args.url || "";
        case "read_file":
        case "write_file":
            return args.filename || args.path || "";
        case "list_files":
            return args.subfolder || "";
        case "search_knowledge":
            return Array.isArray(args.themes) && args.themes.length > 0 ? args.themes.join(", ") : "all themes";
        default:
            return "";
    }
}

/** A tool call as stored by the web-server (message role "tool"). */
export function storedTool(message) {
    const content = message.content || "";
    const blocked = "blocked address (not written by the user): ";
    const rejected = "rejected by the user: ";
    if (content.startsWith(blocked)) {
        const url = content.substring(blocked.length).trim();
        return { name: "read_url", status: "blocked", args: { url }, target: url };
    }
    if (content.startsWith(rejected)) {
        const call = splitCall(content.substring(rejected.length), message.toolName);
        return { name: call.name, status: "rejected", args: call.args, target: toolTarget(call.name, call.args) };
    }
    const newline = content.indexOf("\n");
    const call = splitCall(newline >= 0 ? content.substring(0, newline) : content, message.toolName);
    const result = newline >= 0 ? content.substring(newline + 1).trim() : "";
    const failed = /^error\b/i.test(result) || /^\{"error"/.test(result);
    let detail = "";
    if (failed) {
        const parsed = parseJson(result);
        detail = (parsed && parsed.error) || result.replace(/^error:?\s*/i, "").split("\n")[0];
    }
    return { name: call.name, status: failed ? "error" : "ok", args: call.args, target: toolTarget(call.name, call.args), detail };
}

/** The same shape for a live "tool" event of a chat turn. Returns the updated list. */
export function applyToolEvent(tools, event) {
    const next = tools.slice();
    const status = event.status;
    if (status === "started") {
        next.push({ name: event.name, status: "running", args: event.arguments || {}, target: toolTarget(event.name, event.arguments || {}) });
        return next;
    }
    if (status === "blocked") {
        next.push({ name: event.name, status: "blocked", args: { url: event.url }, target: event.url || "" });
        return next;
    }
    if (status === "approved" || status === "rejected") {
        next.push({ name: event.name, status: status === "approved" ? "running" : "rejected", args: {}, target: "" });
        return next;
    }
    // ok / error: the last running call of this tool ends.
    for (let i = next.length - 1; i >= 0; i--) {
        if (next[i].name === event.name && next[i].status === "running") {
            next[i] = { ...next[i], status: status === "error" ? "error" : "ok" };
            return next;
        }
    }
    next.push({ name: event.name, status: status === "error" ? "error" : "ok", args: {}, target: "" });
    return next;
}

export function toolLabel(tool) {
    const base = KNOWN[tool.name] || "Used " + tool.name;
    switch (tool.status) {
        case "running":
            return base.replace(/^(Searched|Listed|Read|Wrote)/, (word) => ({ Searched: "Searching", Listed: "Listing", Read: "Reading", Wrote: "Writing" })[word]) + "…";
        case "blocked":
            return "Not allowed";
        case "rejected":
            return tool.name === "write_file" ? "You rejected writing the file" : "You rejected " + tool.name;
        case "error":
            return tool.name === "read_url" ? "Could not read" : base + " failed";
        default:
            return base;
    }
}

/**
 * Display items of a conversation: { type: "user" | "assistant" | "tools", ... }.
 * Tool calls are attached to the answer that follows them; sources (by message id) to their answer.
 */
export function buildItems(messages, sources) {
    const byMessage = new Map();
    (sources || []).forEach((source) => {
        const list = byMessage.get(source.messageId) || [];
        list.push(source);
        byMessage.set(source.messageId, list);
    });
    const items = [];
    let tools = [];
    for (const message of messages || []) {
        if (message.role === "user") {
            if (tools.length > 0) {
                items.push({ type: "tools", id: "tools-" + message.id, tools });
                tools = [];
            }
            items.push({ type: "user", id: message.id, content: message.content, createdAt: message.createdAt });
        } else if (message.role === "tool") {
            tools.push(storedTool(message));
        } else if (message.role === "assistant") {
            items.push({ type: "assistant", id: message.id, content: message.content, createdAt: message.createdAt, tools, sources: byMessage.get(message.id) || [] });
            tools = [];
        }
    }
    if (tools.length > 0) {
        items.push({ type: "tools", id: "tools-end", tools });
    }
    return items;
}

/** Themes searched by the tool calls of an answer (null: all themes). */
export function searchedThemes(tools) {
    const searches = (tools || []).filter((tool) => tool.name === "search_knowledge" && tool.status !== "rejected");
    if (searches.length === 0) {
        return { searched: false, themes: null };
    }
    const names = new Set();
    let all = false;
    searches.forEach((search) => {
        const themes = search.args && search.args.themes;
        if (Array.isArray(themes) && themes.length > 0) {
            themes.forEach((theme) => names.add(theme));
        } else {
            all = true;
        }
    });
    return { searched: true, themes: all ? null : Array.from(names) };
}

export function sourceLabel(source) {
    if (source.kind === "web") {
        return source.title || source.url;
    }
    const where = source.page ? " · p. " + source.page : source.section ? " · " + source.section : "";
    return (source.title || "Document") + where;
}
