import { useEffect, useMemo, useState } from "react";
import { Link, Route, Routes, useLocation } from "react-router-dom";
import { getDocument } from "./api";
import InboxPage from "./pages/InboxPage";
import ReviewPage from "./pages/ReviewPage";
import TracePage from "./pages/TracePage";
import SettingsPage from "./pages/SettingsPage";

function ProfileBlob() {
  return (
    <div className="profile-blob" aria-hidden="true">
      <span className="profile-avatar">DU</span>
      <span className="profile-meta">
        <strong>Demo User</strong>
        <small>Authenticated</small>
      </span>
    </div>
  );
}

function NavLink({ to, children }) {
  const location = useLocation();
  const active = location.pathname === to;
  return (
    <Link className={active ? "nav-link active" : "nav-link"} to={to}>
      {children}
    </Link>
  );
}

function trimMiddle(value, startChars = 20, endChars = 15) {
  if (!value) return "";
  if (value.length <= startChars + endChars + 3) return value;
  return `${value.slice(0, startChars)}...${value.slice(-endChars)}`;
}

export default function App() {
  const location = useLocation();
  const [activeDocumentTitle, setActiveDocumentTitle] = useState(null);

  const documentRouteMatch = useMemo(
    () => location.pathname.match(/^\/documents\/([^/]+)(?:\/trace)?$/),
    [location.pathname],
  );
  const activeDocumentId = documentRouteMatch?.[1] || null;

  useEffect(() => {
    let cancelled = false;

    async function loadDocumentTitle() {
      if (!activeDocumentId) {
        setActiveDocumentTitle(null);
        return;
      }
      try {
        const doc = await getDocument(activeDocumentId);
        if (!cancelled) {
          setActiveDocumentTitle({
            filename: doc.filename || activeDocumentId,
            documentId: doc.document_id || activeDocumentId,
          });
        }
      } catch {
        if (!cancelled) {
          setActiveDocumentTitle({
            filename: activeDocumentId,
            documentId: activeDocumentId,
          });
        }
      }
    }

    loadDocumentTitle();
    return () => {
      cancelled = true;
    };
  }, [activeDocumentId]);

  const headerTitle = activeDocumentId
    ? activeDocumentTitle?.filename || "Loading document..."
    : "Invoice Data Extractor";
  const headerSubtitle = activeDocumentId
    ? activeDocumentTitle?.documentId || activeDocumentId
    : "Invoice and purchase order intake with review and export controls";
  const trimmedHeaderTitle = activeDocumentId ? trimMiddle(headerTitle, 10, 10) : headerTitle;

  return (
    <div className={`app-shell ${activeDocumentId ? "is-document-page" : ""}`}>
      <header className={`topbar ${activeDocumentId ? "topbar-document" : ""}`}>
        {activeDocumentId ? (
          <>
            <div className="topbar-document-main">
              <Link className="nav-link back-link" to="/">
                Go back to list
              </Link>
              <h1 title={headerTitle}>{trimmedHeaderTitle}</h1>
            </div>
            <div className="topbar-document-side">
              <p className="topbar-docid mono">{headerSubtitle}</p>
              <div className="topbar-actions">
                <nav>
                  <NavLink to="/">Inbox</NavLink>
                  <NavLink to="/settings">Settings</NavLink>
                </nav>
                <ProfileBlob />
              </div>
            </div>
          </>
        ) : (
          <>
            <div className="topbar-brand">
              <h1>{headerTitle}</h1>
              <p>{headerSubtitle}</p>
            </div>
            <div className="topbar-actions">
              <nav>
                <NavLink to="/">Inbox</NavLink>
                <NavLink to="/settings">Settings</NavLink>
              </nav>
              <ProfileBlob />
            </div>
          </>
        )}
      </header>

      <main className="main-content">
        <Routes>
          <Route path="/" element={<InboxPage />} />
          <Route path="/documents/:documentId" element={<ReviewPage />} />
          <Route path="/documents/:documentId/trace" element={<TracePage />} />
          <Route path="/settings" element={<SettingsPage />} />
        </Routes>
      </main>
    </div>
  );
}
