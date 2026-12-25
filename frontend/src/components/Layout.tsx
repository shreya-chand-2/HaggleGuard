import { useQuery } from '@tanstack/react-query';
import { useEffect } from 'react';
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom';
import { fetchVersion } from '../api/client';
import en from '../i18n/en.json';
import { LogoMark } from './LogoMark';
import { ThemeMenu } from './ThemeMenu';

const ROUTE_TITLES: Record<string, string> = {
  '/': 'HaggleGuard — Policy-Safe AI Negotiation',
  '/demo': 'Live Demo — HaggleGuard',
  '/results': 'Evaluation & Results — HaggleGuard',
  '/how-it-works': 'How It Works — HaggleGuard',
  '/agent-card': 'Agent Card — HaggleGuard',
  '/splash': 'Intro — HaggleGuard',
};

export function Layout({
  toastMessage,
  onDismissToast,
}: {
  toastMessage?: string | null;
  onDismissToast?: () => void;
}) {
  const location = useLocation();
  const githubUrl = (import.meta.env.VITE_GITHUB_URL as string | undefined) || '#';
  const versionQuery = useQuery({
    queryKey: ['api-version'],
    queryFn: fetchVersion,
    staleTime: 10 * 60 * 1000,
    retry: 0,
  });

  useEffect(() => {
    if (location.pathname.startsWith('/invoice/')) {
      document.title = 'Demo Invoice — HaggleGuard';
    } else {
      document.title = ROUTE_TITLES[location.pathname] || 'HaggleGuard — Policy-Safe AI Negotiation';
    }
  }, [location.pathname]);

  return (
    <div className="app-shell">
      <a href="#main-content" className="skip-link">
        Skip to content
      </a>

      <header className="header">
        <div className="container header-inner">
          <NavLink to="/" className="brand">
            <LogoMark size={26} />
            <span>{en.brand}</span>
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
          <ThemeMenu />
        </div>
      </header>

      <main id="main-content" className="container" tabIndex={-1}>
        <Outlet />
      </main>

      <footer className="footer">
        <div className="container footer-inner">
          <span>
            {en.footer.notice}
            {versionQuery.data ? ` · v${versionQuery.data.version} (${versionQuery.data.git_commit})` : ''}
          </span>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '1rem', alignItems: 'center' }}>
            <Link to="/splash" style={{ color: 'var(--primary)' }}>
              Replay intro
            </Link>
            <a
              href={githubUrl}
              target={githubUrl === '#' ? undefined : '_blank'}
              rel={githubUrl === '#' ? undefined : 'noreferrer'}
              style={{ color: 'var(--primary)' }}
            >
              {en.footer.github}
            </a>
          </div>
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
