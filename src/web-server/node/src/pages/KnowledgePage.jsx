import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../lib/api.js";
import { relative, size as formatSize } from "../lib/format.js";
import { useInterval } from "../lib/hooks.js";
import { Link, useRouter } from "../lib/router.js";
import { useApp } from "../context.js";
import { Dialog } from "../components/Dialog.jsx";
import { DocumentStatus } from "../components/StatusBadge.jsx";

const FORMATS = [".pdf", ".docx", ".txt", ".md", ".html", ".htm"];
const STATUS_FILTERS = [
    { value: "all", label: "All statuses" },
    { value: "ready", label: "Ready" },
    { value: "processing", label: "Processing" },
    { value: "error", label: "Error" },
];

function ThemeDialog({ theme, onClose, onSaved, onDeleted }) {
    const [name, setName] = useState(theme ? theme.name : "");
    const [description, setDescription] = useState(theme ? theme.description || "" : "");
    const [error, setError] = useState(null);
    const [saving, setSaving] = useState(false);
    const save = async (event) => {
        event.preventDefault();
        setSaving(true);
        setError(null);
        try {
            const saved = theme
                ? await api("/api/knowledge/themes/" + theme.id, { method: "PUT", body: { name, description } })
                : await api("/api/knowledge/themes", { method: "POST", body: { name, description } });
            onSaved(saved);
        } catch (e) {
            setError(e.message);
            setSaving(false);
        }
    };
    const remove = async () => {
        setSaving(true);
        setError(null);
        try {
            await api("/api/knowledge/themes/" + theme.id, { method: "DELETE" });
            onDeleted();
        } catch (e) {
            setError(e.message);
            setSaving(false);
        }
    };
    return (
        <Dialog title={theme ? "Edit theme" : "New theme"} onClose={onClose}>
            <form onSubmit={save}>
                <div className="field">
                    <label className="field-label" htmlFor="theme-name">
                        Name
                    </label>
                    <input id="theme-name" className="input" value={name} onChange={(e) => setName(e.target.value)} required maxLength={200} />
                </div>
                <div className="field">
                    <label className="field-label" htmlFor="theme-description">
                        Description
                    </label>
                    <textarea id="theme-description" className="textarea" rows={3} value={description} onChange={(e) => setDescription(e.target.value)} />
                </div>
                {error && (
                    <p className="field-error" role="alert" style={{ marginTop: 12 }}>
                        {error}
                    </p>
                )}
                <div className="dialog-actions">
                    {theme && (
                        <button type="button" className="btn btn-danger-outline" onClick={remove} disabled={saving} style={{ marginRight: "auto" }}>
                            Delete theme
                        </button>
                    )}
                    <button type="button" className="btn btn-secondary" onClick={onClose}>
                        Cancel
                    </button>
                    <button type="submit" className="btn btn-primary" disabled={saving || !name.trim()}>
                        {theme ? "Save" : "Create theme"}
                    </button>
                </div>
            </form>
        </Dialog>
    );
}

/** Upload area: drag and drop or browse; each file is checked here first, then by the mcp-server. */
function UploadArea({ theme, maxUploadMb, onUploaded, inputRef }) {
    const [over, setOver] = useState(false);
    const [results, setResults] = useState([]);
    const upload = async (files) => {
        for (const file of Array.from(files)) {
            const key = file.name + "-" + Date.now() + "-" + Math.random();
            const extension = file.name.includes(".") ? file.name.substring(file.name.lastIndexOf(".")).toLowerCase() : "";
            let refused = null;
            if (!FORMATS.includes(extension)) {
                refused = "unsupported format (PDF, DOCX, TXT, MD or HTML only)";
            } else if (file.size > maxUploadMb * 1024 * 1024) {
                refused = "larger than " + maxUploadMb + " MB";
            } else if (file.size === 0) {
                refused = "the file is empty";
            }
            if (refused) {
                setResults((r) => [...r, { key, name: file.name, state: "error", message: refused }]);
                continue;
            }
            setResults((r) => [...r, { key, name: file.name, state: "uploading" }]);
            const form = new FormData();
            form.append("theme", String(theme.id));
            form.append("file", file);
            try {
                await api("/api/knowledge/documents", { method: "POST", body: form });
                setResults((r) => r.map((x) => (x.key === key ? { ...x, state: "accepted" } : x)));
                onUploaded();
            } catch (e) {
                setResults((r) => r.map((x) => (x.key === key ? { ...x, state: "error", message: e.message } : x)));
            }
        }
    };
    return (
        <div
            className={"drop-zone" + (over ? " drop-zone-active" : "")}
            onDragOver={(event) => {
                event.preventDefault();
                setOver(true);
            }}
            onDragLeave={() => setOver(false)}
            onDrop={(event) => {
                event.preventDefault();
                setOver(false);
                upload(event.dataTransfer.files);
            }}
        >
            <strong>Drop files here</strong> or{" "}
            <button type="button" className="link-button" onClick={() => inputRef.current && inputRef.current.click()}>
                browse
            </button>
            <input
                ref={inputRef}
                type="file"
                multiple
                accept={FORMATS.join(",")}
                hidden
                aria-label={"Upload documents to " + theme.name}
                onChange={(event) => {
                    upload(event.target.files);
                    event.target.value = "";
                }}
            />
            <br />
            <span className="small muted">
                Into <strong>{theme.name}</strong> · PDF, DOCX, TXT, MD, HTML · up to {maxUploadMb} MB each · scanned PDFs are read with OCR (Portuguese, English)
            </span>
            {results.length > 0 && (
                <ul className="upload-results" aria-live="polite" style={{ listStyle: "none", padding: 0 }}>
                    {results.map((result) =>
                        result.state === "error" ? (
                            <li key={result.key} className="inline-error">
                                <strong>
                                    <span aria-hidden="true">✕ </span>Not uploaded
                                </strong>{" "}
                                {result.name} · {result.message}
                            </li>
                        ) : (
                            <li key={result.key} className="small">
                                <span aria-hidden="true">{result.state === "accepted" ? "✓ " : "◌ "}</span>
                                {result.name} · {result.state === "accepted" ? "uploaded, now processing" : "uploading…"}
                            </li>
                        ),
                    )}
                </ul>
            )}
        </div>
    );
}

/** Knowledge base (screen A3): themes and documents. Changes for administrators only; users see it read-only. */
export function KnowledgePage({ themeId }) {
    const { me, size, setTitle } = useApp();
    const { navigate } = useRouter();
    const admin = me.administrator;
    const [themes, setThemes] = useState(null);
    const [documents, setDocuments] = useState(null);
    const [error, setError] = useState(null);
    const [search, setSearch] = useState("");
    const [statusFilter, setStatusFilter] = useState("all");
    const [themeDialog, setThemeDialog] = useState(null);
    const [deleting, setDeleting] = useState(null);
    const uploadInput = useRef(null);

    const theme = themes && themeId !== null ? themes.find((t) => t.id === themeId) || null : null;

    const load = useCallback(async () => {
        try {
            const [themeList, documentList] = await Promise.all([
                api("/api/knowledge/themes"),
                api("/api/knowledge/documents" + (themeId !== null ? "?theme=" + themeId : "")),
            ]);
            setThemes(themeList);
            setDocuments(documentList);
            setError(null);
        } catch (e) {
            setError(e.message);
        }
    }, [themeId]);

    useEffect(() => {
        setDocuments(null);
        load();
    }, [load]);

    useEffect(() => {
        setTitle(theme ? theme.name : "Knowledge base");
    }, [theme, setTitle]);

    const processing = (documents || []).some((d) => d.status === "processing");
    useInterval(load, 4000, processing);

    const total = (themes || []).reduce((sum, t) => sum + t.documents, 0);
    const shown = (documents || []).filter(
        (d) => (statusFilter === "all" || d.status === statusFilter) && (!search.trim() || d.file_name.toLowerCase().includes(search.trim().toLowerCase())),
    );

    const removeDocument = async () => {
        const document = deleting;
        setDeleting(null);
        try {
            await api("/api/knowledge/documents/" + document.id, { method: "DELETE" });
            load();
        } catch (e) {
            setError(e.message);
        }
    };

    const themeList = (
        <nav className="list-column" aria-label="Themes">
            <h2>Themes</h2>
            {admin && (
                <button type="button" className="btn btn-secondary" onClick={() => setThemeDialog({ theme: null })}>
                    + New theme
                </button>
            )}
            <ul style={{ listStyle: "none", margin: 0, padding: 0 }}>
                <li>
                    <Link to="/knowledge" className="list-item" aria-current={themeId === null ? "true" : undefined} style={{ textDecoration: "none" }}>
                        All themes
                        <span className="list-item-meta">{total} documents</span>
                    </Link>
                </li>
                {(themes || []).map((t) => (
                    <li key={t.id}>
                        <Link to={"/knowledge/" + t.id} className="list-item" aria-current={t.id === themeId ? "true" : undefined} style={{ textDecoration: "none" }}>
                            {t.name}
                            <span className="list-item-meta">
                                {t.documents} {t.documents === 1 ? "document" : "documents"}
                            </span>
                        </Link>
                    </li>
                ))}
            </ul>
            {themes && themes.length === 0 && <p className="empty-small">{admin ? "No themes yet. Create the first one." : "No themes yet."}</p>}
        </nav>
    );

    const narrow = size === "small";
    return (
        <div className={"workspace" + (narrow ? " no-list" : "")}>
            {!narrow && themeList}
            <section className="content" aria-labelledby="knowledge-title">
                <div className="content-header">
                    <div>
                        <h1 id="knowledge-title">{theme ? theme.name : themeId !== null ? "Theme" : "All themes"}</h1>
                        {theme && theme.description && <p className="small muted">{theme.description}</p>}
                    </div>
                    {admin && (
                        <div className="header-actions">
                            {theme && (
                                <button type="button" className="btn btn-ghost" onClick={() => setThemeDialog({ theme })}>
                                    Edit theme
                                </button>
                            )}
                            <button
                                type="button"
                                className="btn btn-primary"
                                disabled={!theme}
                                title={theme ? undefined : "Choose a theme first"}
                                onClick={() => uploadInput.current && uploadInput.current.click()}
                            >
                                Upload documents
                            </button>
                        </div>
                    )}
                </div>
                <div className="page">
                    {narrow && themes && (
                        <div className="field">
                            <label className="field-label" htmlFor="theme-select">
                                Theme
                            </label>
                            <select id="theme-select" className="select" value={themeId === null ? "" : String(themeId)} onChange={(e) => navigate(e.target.value ? "/knowledge/" + e.target.value : "/knowledge")}>
                                <option value="">All themes</option>
                                {themes.map((t) => (
                                    <option key={t.id} value={t.id}>
                                        {t.name}
                                    </option>
                                ))}
                            </select>
                        </div>
                    )}
                    {error && (
                        <p className="inline-error" role="alert">
                            {error}
                        </p>
                    )}
                    {admin && theme && <UploadArea theme={theme} maxUploadMb={me.settings.maxUploadMb} onUploaded={load} inputRef={uploadInput} />}
                    {admin && !theme && themeId === null && <p className="small muted">Choose a theme to upload documents into it.</p>}
                    {!admin && <p className="small muted">Only administrators can add or remove documents. Ask an administrator to add documents.</p>}
                    <div className="toolbar">
                        <label className="visually-hidden" htmlFor="document-search">
                            Search documents
                        </label>
                        <input id="document-search" className="input" type="search" placeholder="Search documents…" value={search} onChange={(e) => setSearch(e.target.value)} />
                        <div className="chips" role="group" aria-label="Filter by status">
                            {STATUS_FILTERS.map((filter) => (
                                <button key={filter.value} type="button" className="chip" aria-pressed={statusFilter === filter.value} onClick={() => setStatusFilter(filter.value)}>
                                    {filter.label}
                                </button>
                            ))}
                        </div>
                    </div>
                    {documents === null && !error ? (
                        <p className="muted" role="status">
                            Loading documents…
                        </p>
                    ) : documents && documents.length === 0 ? (
                        <p className="empty-small">{theme ? "No documents in this theme yet." : "No documents yet."}</p>
                    ) : (
                        <div className="table-wrap">
                            <table className="table">
                                <caption className="visually-hidden">Documents</caption>
                                <thead>
                                    <tr>
                                        <th scope="col">Document</th>
                                        <th scope="col">Status</th>
                                        {themeId === null && <th scope="col">Theme</th>}
                                        <th scope="col">Size</th>
                                        <th scope="col">Uploaded</th>
                                        <th scope="col">By</th>
                                        {admin && (
                                            <th scope="col">
                                                <span className="visually-hidden">Actions</span>
                                            </th>
                                        )}
                                    </tr>
                                </thead>
                                <tbody>
                                    {shown.map((d) => (
                                        <tr key={d.id}>
                                            <td>{d.file_name}</td>
                                            <td>
                                                <DocumentStatus document={d} />
                                            </td>
                                            {themeId === null && <td>{d.theme}</td>}
                                            <td>{formatSize(d.size_bytes)}</td>
                                            <td>{relative(d.uploaded_at)}</td>
                                            <td>{d.uploaded_by}</td>
                                            {admin && (
                                                <td>
                                                    <div className="table-actions">
                                                        <button type="button" className="btn btn-ghost btn-small" onClick={() => setDeleting(d)} aria-label={"Remove " + d.file_name}>
                                                            Remove
                                                        </button>
                                                    </div>
                                                </td>
                                            )}
                                        </tr>
                                    ))}
                                </tbody>
                            </table>
                            {shown.length === 0 && <p className="empty-small">No documents match the filter.</p>}
                        </div>
                    )}
                </div>
            </section>
            {themeDialog && (
                <ThemeDialog
                    theme={themeDialog.theme}
                    onClose={() => setThemeDialog(null)}
                    onSaved={(saved) => {
                        setThemeDialog(null);
                        load();
                        if (!themeDialog.theme && saved && saved.id) {
                            navigate("/knowledge/" + saved.id);
                        }
                    }}
                    onDeleted={() => {
                        setThemeDialog(null);
                        navigate("/knowledge");
                    }}
                />
            )}
            {deleting && (
                <Dialog
                    title={"Remove " + deleting.file_name + "?"}
                    role="alertdialog"
                    onClose={() => setDeleting(null)}
                    actions={
                        <>
                            <button type="button" className="btn btn-secondary" onClick={() => setDeleting(null)}>
                                Cancel
                            </button>
                            <button type="button" className="btn btn-primary" onClick={removeDocument}>
                                Remove
                            </button>
                        </>
                    }
                >
                    <p>The document and all its passages are removed from the knowledge base. Answers already given keep their source name.</p>
                </Dialog>
            )}
        </div>
    );
}
