import { Link } from "../lib/router.js";
import { initials } from "../lib/format.js";
import { RoleBadge } from "./StatusBadge.jsx";
import { signOut } from "../lib/api.js";

/** Section of the current route, for aria-current on the navigation. */
export function sectionOf(path) {
    if (path.startsWith("/knowledge")) {
        return "knowledge";
    }
    if (path.startsWith("/admin/conversations")) {
        return "admin-conversations";
    }
    if (path.startsWith("/admin/backups")) {
        return "admin-backups";
    }
    if (path.startsWith("/admin/audit")) {
        return "admin-audit";
    }
    if (path.startsWith("/admin")) {
        return "admin-overview";
    }
    return "chat";
}

function NavLink({ to, icon, label, current, onNavigate }) {
    return (
        <Link to={to} className="nav-item" aria-current={current ? "page" : undefined} title={label} onClick={onNavigate}>
            <span className="nav-icon" aria-hidden="true">
                {icon}
            </span>
            <span className="nav-label">{label}</span>
        </Link>
    );
}

/** Navigation rail (full, compact with icons only, or inside the drawer on small screens). */
export function Rail({ me, path, onNavigate }) {
    const section = sectionOf(path);
    const usersUrl = me.settings && me.settings.usersConsoleUrl;
    return (
        <nav className="rail" aria-label="Main navigation">
            <img className="logo-full" src="/logo-brainplaysolutions.png" alt="BrainPlay Solutions" />
            <img className="logo-symbol" src="/logo-brainplaysolutions-image.png" alt="BrainPlay Solutions" />
            <NavLink to="/chat" icon="◆" label="Chat" current={section === "chat"} onNavigate={onNavigate} />
            <NavLink to="/knowledge" icon="▤" label="Knowledge base" current={section === "knowledge"} onNavigate={onNavigate} />
            {me.administrator && (
                <>
                    <div className="rail-section" aria-hidden="true">
                        ADMINISTRATION
                    </div>
                    <NavLink to="/admin" icon="◎" label="Overview" current={section === "admin-overview" || section === "admin-audit"} onNavigate={onNavigate} />
                    <NavLink to="/admin/conversations" icon="☰" label="Conversations" current={section === "admin-conversations"} onNavigate={onNavigate} />
                    <NavLink to="/admin/backups" icon="⟲" label="Backups" current={section === "admin-backups"} onNavigate={onNavigate} />
                    {usersUrl && (
                        <a className="nav-item" href={usersUrl} target="_blank" rel="noopener noreferrer" title="Users (opens in a new tab)">
                            <span className="nav-icon" aria-hidden="true">
                                ☺
                            </span>
                            <span className="nav-label">
                                Users ↗<span className="visually-hidden"> (opens in a new tab)</span>
                            </span>
                        </a>
                    )}
                </>
            )}
            <div className="rail-user">
                <span className="avatar" aria-hidden="true">
                    {initials(me.name)}
                </span>
                <div className="rail-user-name">
                    {me.name}
                    <br />
                    <RoleBadge profile={me.profile} />
                </div>
                <button type="button" className="nav-item" onClick={() => signOut()} title="Sign out">
                    <span className="nav-icon" aria-hidden="true">
                        ⎋
                    </span>
                    <span className="nav-label">Sign out</span>
                </button>
            </div>
        </nav>
    );
}
