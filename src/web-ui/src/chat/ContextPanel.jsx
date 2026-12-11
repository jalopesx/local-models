import { useEffect, useId, useRef } from "react";
import { searchedThemes, sourceLabel } from "../lib/conversation.js";

/**
 * Context of one answer: the themes searched (the others struck through), the passages used with their relevance and the
 * web pages read. The selected source is highlighted.
 */
export function ContextPanel({ answer, allThemes, selectedSource, onClose }) {
    const titleId = useId();
    const selectedRef = useRef(null);
    useEffect(() => {
        if (selectedRef.current && typeof selectedRef.current.scrollIntoView === "function") {
            selectedRef.current.scrollIntoView({ block: "nearest" });
        }
    }, [selectedSource, answer]);
    const onKeyDown = (event) => {
        if (event.key === "Escape") {
            onClose();
        }
    };
    return (
        <aside className="context-panel" aria-labelledby={titleId} onKeyDown={onKeyDown}>
            <span className="sheet-handle" aria-hidden="true" />
            <div className="panel-head">
                <h2 id={titleId}>Context of this answer</h2>
                <button type="button" className="btn btn-ghost" aria-label="Close context panel" onClick={onClose}>
                    ✕
                </button>
            </div>
            {!answer ? (
                <p className="small muted">The themes, passages and web pages used by an answer appear here after the assistant answers.</p>
            ) : (
                <AnswerContext answer={answer} allThemes={allThemes} selectedSource={selectedSource} selectedRef={selectedRef} />
            )}
        </aside>
    );
}

function AnswerContext({ answer, allThemes, selectedSource, selectedRef }) {
    const sources = answer.sources || [];
    const knowledge = sources.map((source, index) => ({ source, number: index + 1 })).filter((s) => s.source.kind !== "web");
    const web = sources.map((source, index) => ({ source, number: index + 1 })).filter((s) => s.source.kind === "web");
    const searched = searchedThemes(answer.tools);
    return (
        <>
            <section className="panel-section">
                <h3>THEMES SEARCHED</h3>
                {!searched.searched ? (
                    <p className="small muted">The knowledge base was not searched for this answer.</p>
                ) : searched.themes === null ? (
                    <div className="chips">
                        <span className="chip chip-active">All themes</span>
                    </div>
                ) : (
                    <>
                        <ul className="chips" style={{ listStyle: "none", margin: 0, padding: 0 }}>
                            {searched.themes.map((theme) => (
                                <li key={theme} className="chip chip-active">
                                    {theme}
                                </li>
                            ))}
                            {(allThemes || [])
                                .filter((theme) => !searched.themes.includes(theme))
                                .map((theme) => (
                                    <li key={theme} className="chip chip-excluded">
                                        {theme}
                                        <span className="visually-hidden"> (not searched)</span>
                                    </li>
                                ))}
                        </ul>
                        <p className="small muted" style={{ marginTop: 6 }}>
                            Restricted to {searched.themes.length === 1 ? "this theme" : "these themes"}.
                        </p>
                    </>
                )}
            </section>
            <section className="panel-section">
                <h3>PASSAGES USED</h3>
                {knowledge.length === 0 ? (
                    <p className="small muted">No passages of the knowledge base were used.</p>
                ) : (
                    knowledge.map(({ source, number }) => {
                        const selected = selectedSource === number - 1;
                        return (
                            <div key={number} className={"passage" + (selected ? " passage-selected" : "")} ref={selected ? selectedRef : undefined} aria-current={selected ? "true" : undefined}>
                                <div className="passage-head">
                                    <span>
                                        <span className="citation">{number}</span> {sourceLabel(source)}
                                    </span>
                                    {source.score !== null && source.score !== undefined && (
                                        <span className="passage-score" title="Relevance">
                                            <span className="visually-hidden">relevance </span>
                                            {Number(source.score).toFixed(2)}
                                        </span>
                                    )}
                                </div>
                                {source.theme && <div className="small muted">{source.theme}</div>}
                                {source.excerpt && <div>“{source.excerpt}”</div>}
                            </div>
                        );
                    })
                )}
            </section>
            <section className="panel-section">
                <h3>WEB PAGES READ</h3>
                {web.length === 0 ? (
                    <p className="small muted">No web pages were read.</p>
                ) : (
                    web.map(({ source, number }) => {
                        const selected = selectedSource === number - 1;
                        return (
                            <div key={number} className={"passage" + (selected ? " passage-selected" : "")} ref={selected ? selectedRef : undefined} aria-current={selected ? "true" : undefined}>
                                <div className="passage-head">
                                    <span>
                                        <span className="citation">{number}</span> {source.title || source.url}
                                    </span>
                                </div>
                                <a className="mono" href={source.url} target="_blank" rel="noopener noreferrer">
                                    {source.url} ↗<span className="visually-hidden"> (opens in a new tab)</span>
                                </a>
                            </div>
                        );
                    })
                )}
            </section>
        </>
    );
}
