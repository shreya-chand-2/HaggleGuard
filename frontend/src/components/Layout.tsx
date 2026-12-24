import { NavLink, Outlet } from 'react-router-dom';
import en from '../i18n/en.json';
import { useTheme, type ThemeMode } from '../theme/ThemeContext';

export function Layout({ toastMessage, onDismissToast }: { toastMessage?: string | null; onDismissToast?: () => void }) {
  const { theme, setTheme } = useTheme();

  return (
    <div className="app-shell">
      <header className="header">
        <div className="container header-inner">
          <NavLink to="/" className="brand">
            {en.brand}
          </NavLink>
          <nav className="nav" aria-label="Main navigation">
            <NavLink to="/" end>
              {en.nav.home}
            </NavLink>
            <NavLink to="/demo">{en.nav.demo}</NavLink>
            <NavLink to="/results">{en.nav.results}</NavLink>
            <NavLink to="/how-it-works">{en.nav.howItWorks}</NavLink>
            <NavLink to="/agent-card">{en.nav.agentCard}</NavLink>
          </nav>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
            <label htmlFor="theme-select" className="muted" style={{ fontSize: '0.85rem' }}>
              {en.theme.label}
            </label>
            <select
              id="theme-select"
              aria-label={en.theme.label}
              className="select"
              style={{ width: 'auto', padding: '0.3rem 0.5rem', fontSize: '0.85rem' }}
              value={theme}
              onChange={(e) => setTheme(e.target.value as ThemeMode)}
            >
              <option value="system">{en.theme.system}</option>
              <option value="light">{en.theme.light}</option>
              <option value="dark">{en.theme.dark}</option>
            </select>
          </div>
        </div>
      </header>

      <main className="container">
        <Outlet />
      </main>

      <footer className="footer">
        <div className="container footer-inner">
          <span>{en.footer.notice}</span>
          <a
            href="https://github.com/your-username/haggleguard"
            target="_blank"
            rel="noreferrer"
            style={{ color: 'var(--primary)' }}
          >
            {en.footer.github}
          </a>
        </div>
      </footer>

      {toastMessage && (
        <div className="toast" role="status" aria-live="polite">
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '0.75rem' }}>
            <span>{toastMessage}</span>
            {onDismissToast && (
              <button
                type="button"
                className="btn btn-secondary"
                style={{ padding: '0.2rem 0.5rem', fontSize: '0.8rem' }}
                onClick={onDismissToast}
                aria-label="Dismiss notification"
              >
                ×
              </button>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
