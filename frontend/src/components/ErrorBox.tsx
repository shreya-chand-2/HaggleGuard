import { Link } from 'react-router-dom';
import { ApiError } from '../api/client';
import en from '../i18n/en.json';

interface ErrorBoxProps {
  error: unknown;
  onRetry?: () => void;
  showDemoLinkOnExpired?: boolean;
}

// eslint-disable-next-line react-refresh/only-export-components
export function getFriendlyErrorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 429) return en.errors.rateLimited;
    if (error.status === 404 || error.status === 410) {
      return 'This demo data has expired because the free server restarted. Start a new negotiation.';
    }
    if (error.status === 409) return en.errors.sessionExpired;
    return error.message || en.errors.generic;
  }
  if (error instanceof TypeError) {
    return en.errors.apiDown;
  }
  if (error instanceof Error && error.message) {
    return error.message;
  }
  return en.errors.generic;
}

export function ErrorBox({ error, onRetry, showDemoLinkOnExpired = false }: ErrorBoxProps) {
  const message = getFriendlyErrorMessage(error);
  const isExpired = error instanceof ApiError && (error.status === 404 || error.status === 410);

  return (
    <div className="error-box" role="alert">
      <span>{message}</span>
      <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
        {showDemoLinkOnExpired && isExpired && (
          <Link to="/demo" className="btn btn-primary">
            Start a new negotiation
          </Link>
        )}
        {onRetry && (
          <button type="button" className="btn btn-secondary" onClick={onRetry}>
            {en.errors.retry}
          </button>
        )}
      </div>
    </div>
  );
}
