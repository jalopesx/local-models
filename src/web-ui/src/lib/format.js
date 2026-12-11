// Formatting of dates, sizes and names for the en-GB front end.

const LOCALE = "en-GB";

function toDate(value) {
    if (!value) {
        return null;
    }
    const date = value instanceof Date ? value : new Date(value);
    return Number.isNaN(date.getTime()) ? null : date;
}

function sameDay(a, b) {
    return a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate();
}

/** "11 Dec 2026 09:00" */
export function dateTime(value) {
    const date = toDate(value);
    if (!date) {
        return "—";
    }
    return date.toLocaleDateString(LOCALE, { day: "numeric", month: "short", year: "numeric" }) + " " + time(date);
}

/** "11 Dec 2026" */
export function dateOnly(value) {
    const date = toDate(value);
    return date ? date.toLocaleDateString(LOCALE, { day: "numeric", month: "short", year: "numeric" }) : "—";
}

export function time(value) {
    const date = toDate(value);
    return date ? date.toLocaleTimeString(LOCALE, { hour: "2-digit", minute: "2-digit" }) : "";
}

/** "Today 10:42", "Tue 16:05", "3 Dec" */
export function relative(value, now = new Date()) {
    const date = toDate(value);
    if (!date) {
        return "—";
    }
    if (sameDay(date, now)) {
        return "Today " + time(date);
    }
    const days = (now - date) / 86400000;
    if (days < 7 && days > 0) {
        return date.toLocaleDateString(LOCALE, { weekday: "short" }) + " " + time(date);
    }
    return date.toLocaleDateString(LOCALE, { day: "numeric", month: "short" });
}

/** Groups of the conversation list. */
export function ageGroup(value, now = new Date()) {
    const date = toDate(value);
    if (!date || sameDay(date, now)) {
        return "Today";
    }
    const days = (now - date) / 86400000;
    return days < 7 ? "Previous 7 days" : "Older";
}

export function size(bytes) {
    if (bytes === null || bytes === undefined) {
        return "—";
    }
    if (bytes < 1024) {
        return bytes + " B";
    }
    if (bytes < 1024 * 1024) {
        return Math.round(bytes / 1024) + " KB";
    }
    if (bytes < 1024 * 1024 * 1024) {
        return (bytes / (1024 * 1024)).toFixed(1) + " MB";
    }
    return (bytes / (1024 * 1024 * 1024)).toFixed(1) + " GB";
}

export function initials(name) {
    const parts = (name || "?").split(/[\s._@-]+/).filter(Boolean);
    const letters = parts.length > 1 ? parts[0][0] + parts[1][0] : (parts[0] || "?").substring(0, 2);
    return letters.toUpperCase();
}

/** mm:ss until a moment. */
export function countdown(until, now = Date.now()) {
    const ms = Math.max(0, toDate(until) - now);
    const minutes = Math.floor(ms / 60000);
    const seconds = Math.floor((ms % 60000) / 1000);
    return String(minutes).padStart(2, "0") + ":" + String(seconds).padStart(2, "0");
}
