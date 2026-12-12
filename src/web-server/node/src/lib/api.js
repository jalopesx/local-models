// Calls to the web-server REST API. The session is a cookie; changes carry the CSRF token
// (cookie XSRF-TOKEN, header X-XSRF-TOKEN). Chat answers are Server-Sent Events read from a POST.

export class ApiError extends Error {
    constructor(status, message, body) {
        super(message);
        this.name = "ApiError";
        this.status = status;
        this.body = body;
    }
}

const handlers = {
    unauthorized: () => {},
    maintenance: () => {},
};

/** The application decides what to do when the session has expired (401) or a restore runs (503). */
export function setApiHandlers(next) {
    Object.assign(handlers, next);
}

export function csrfToken() {
    const match = document.cookie.split("; ").find((part) => part.startsWith("XSRF-TOKEN="));
    return match ? decodeURIComponent(match.substring("XSRF-TOKEN=".length)) : "";
}

function headersFor(method, body, accept) {
    const headers = { Accept: accept };
    if (method !== "GET" && method !== "HEAD") {
        headers["X-XSRF-TOKEN"] = csrfToken();
    }
    if (body !== undefined && !(body instanceof FormData)) {
        headers["Content-Type"] = "application/json";
    }
    return headers;
}

async function errorFrom(response) {
    let body = null;
    try {
        body = await response.json();
    } catch {
        // not JSON
    }
    const message = (body && (body.message || body.error)) || defaultMessage(response.status);
    if (response.status === 401) {
        handlers.unauthorized();
    } else if (response.status === 503 && body && body.error === "maintenance") {
        handlers.maintenance();
    }
    return new ApiError(response.status, message, body);
}

function defaultMessage(status) {
    switch (status) {
        case 401:
            return "Your session has expired. Sign in again.";
        case 403:
            return "You do not have permission to do this.";
        case 404:
            return "Not found.";
        case 413:
            return "The file is too large.";
        case 502:
        case 503:
        case 504:
            return "The server is not available right now. Try again in a moment.";
        default:
            return "The request failed (" + status + ").";
    }
}

/** JSON request; returns the parsed answer (null when there is no body). */
export async function api(path, { method = "GET", body, signal } = {}) {
    let response;
    try {
        response = await fetch(path, {
            method,
            headers: headersFor(method, body, "application/json"),
            body: body === undefined ? undefined : body instanceof FormData ? body : JSON.stringify(body),
            credentials: "same-origin",
            signal,
        });
    } catch (error) {
        if (error.name === "AbortError") {
            throw error;
        }
        throw new ApiError(0, "The server cannot be reached. Check your connection and try again.");
    }
    if (!response.ok) {
        throw await errorFrom(response);
    }
    if (response.status === 204) {
        return null;
    }
    const text = await response.text();
    return text ? JSON.parse(text) : null;
}

/** Parses a Server-Sent Events text; returns the complete events and the incomplete rest. */
export function parseEvents(buffer) {
    const events = [];
    const blocks = buffer.replace(/\r\n/g, "\n").split("\n\n");
    const rest = blocks.pop();
    for (const block of blocks) {
        let name = "message";
        const data = [];
        for (const line of block.split("\n")) {
            if (line.startsWith("event:")) {
                name = line.substring(6).trim();
            } else if (line.startsWith("data:")) {
                data.push(line.substring(5).replace(/^ /, ""));
            }
        }
        if (data.length > 0) {
            let value = data.join("\n");
            try {
                value = JSON.parse(value);
            } catch {
                // plain text event
            }
            events.push({ name, data: value });
        }
    }
    return { events, rest };
}

/** POST whose answer is a stream of Server-Sent Events; onEvent(name, data) is called for each. */
export async function stream(path, body, onEvent, { signal } = {}) {
    let response;
    try {
        response = await fetch(path, {
            method: "POST",
            headers: headersFor("POST", body, "text/event-stream, application/json"),
            body: JSON.stringify(body),
            credentials: "same-origin",
            signal,
        });
    } catch (error) {
        if (error.name === "AbortError") {
            throw error;
        }
        throw new ApiError(0, "The server cannot be reached. Check your connection and try again.");
    }
    if (!response.ok) {
        throw await errorFrom(response);
    }
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    for (;;) {
        const { value, done } = await reader.read();
        if (done) {
            break;
        }
        buffer += decoder.decode(value, { stream: true });
        const parsed = parseEvents(buffer);
        buffer = parsed.rest;
        parsed.events.forEach((event) => onEvent(event.name, event.data));
    }
    const last = parseEvents(buffer + "\n\n");
    last.events.forEach((event) => onEvent(event.name, event.data));
}

/** Ends the session on the web-server, then signs out of the auth-server. */
export async function signOut() {
    const response = await fetch("/logout", {
        method: "POST",
        headers: { Accept: "application/json", "X-XSRF-TOKEN": csrfToken() },
        credentials: "same-origin",
    });
    let target = "/";
    if (response.ok) {
        try {
            target = (await response.json()).redirectUrl || "/";
        } catch {
            target = "/";
        }
    }
    window.location.assign(target);
}
