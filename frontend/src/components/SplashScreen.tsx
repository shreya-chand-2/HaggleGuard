import { useEffect, useRef, useState } from 'react';
import { fetchHealth } from '../api/client';
import en from '../i18n/en.json';
import { LogoMark } from './LogoMark';

const SPLASH_KEY = 'haggleguard-splash-seen';

// eslint-disable-next-line react-refresh/only-export-components
export function hasSeenSplash(): boolean {
  try {
    return window.sessionStorage.getItem(SPLASH_KEY) === '1';
  } catch {
    return false;
  }
}

// eslint-disable-next-line react-refresh/only-export-components
export function markSplashSeen(): void {
  try {
    window.sessionStorage.setItem(SPLASH_KEY, '1');
  } catch {
    // ignore storage errors
  }
}

type ServerState = 'connecting' | 'waking' | 'ready' | 'offline';

export function SplashScreen({
  onDone,
  autoAdvance = true,
}: {
  onDone: () => void;
  autoAdvance?: boolean;
}) {
  const [serverState, setServerState] = useState<ServerState>('connecting');
  const [retryToken, setRetryToken] = useState(0);
  const enterRef = useRef<HTMLButtonElement | null>(null);

  useEffect(() => {
    enterRef.current?.focus();
  }, []);

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.key === 'Escape') {
        markSplashSeen();
        onDone();
      }
    }
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onDone]);

  useEffect(() => {
    let cancelled = false;
    const startedAt = Date.now();
    let timerId: number | undefined;
    const wakingId = window.setTimeout(() => {
      if (!cancelled) {
        setServerState((prev) => (prev === 'ready' || prev === 'offline' ? prev : 'waking'));
      }
    }, 3000);

    async function probe() {
      if (cancelled) return;
      try {
        await fetchHealth();
        if (cancelled) return;
        window.clearTimeout(wakingId);
        setServerState('ready');
      } catch {
        if (cancelled) return;
        if (Date.now() - startedAt >= 90_000) {
          window.clearTimeout(wakingId);
          setServerState('offline');
          return;
        }
        timerId = window.setTimeout(() => {
          void probe();
        }, 3000);
      }
    }

    void probe();

    return () => {
      cancelled = true;
      window.clearTimeout(timerId);
      window.clearTimeout(wakingId);
    };
  }, [retryToken]);

  useEffect(() => {
    if (!autoAdvance || serverState !== 'ready') return;
    const id = window.setTimeout(() => {
      markSplashSeen();
      onDone();
    }, 2500);
    return () => window.clearTimeout(id);
  }, [autoAdvance, serverState, onDone]);

  const statusText =
    serverState === 'ready'
      ? 'Demo server ready'
      : serverState === 'waking'
      ? 'Waking up the demo server, this can take up to 60 seconds'
      : serverState === 'offline'
      ? 'Demo server is currently offline. You can retry or enter to view cached content.'
      : 'Connecting to the demo server...';

  function handleEnter() {
    markSplashSeen();
    onDone();
  }

  return (
    <div
      className="splash-overlay"
      role="dialog"
      aria-modal="true"
      aria-label="Welcome to HaggleGuard"
      data-testid="splash-screen"
    >
      <div className="splash-card">
        <LogoMark size={64} />
        <h1 style={{ margin: 0, fontSize: 'clamp(1.8rem, 5vw, 2.5rem)' }}>
          {en.brand}
        </h1>
        <p className="muted" style={{ margin: 0, maxWidth: '42ch' }}>
          {en.home.pitch}
        </p>

        <div className="splash-progress" aria-hidden="true">
          <div className="splash-progress-bar" />
        </div>

        <p
          aria-live="polite"
          data-testid="splash-status"
          style={{ margin: 0, fontSize: '0.92rem', minHeight: '1.5rem' }}
        >
          {statusText}
        </p>

        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.75rem', justifyContent: 'center' }}>
          <button
            ref={enterRef}
            type="button"
            className="btn btn-primary"
            onClick={handleEnter}
          >
            Enter
          </button>
          {serverState === 'offline' && (
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => {
                setServerState('connecting');
                setRetryToken((n) => n + 1);
              }}
            >
              Retry
            </button>
          )}
        </div>

        <button
          type="button"
          className="btn btn-secondary"
          onClick={handleEnter}
          style={{ background: 'transparent', borderColor: 'transparent', textDecoration: 'underline' }}
        >
          Skip
        </button>
      </div>
    </div>
  );
}
