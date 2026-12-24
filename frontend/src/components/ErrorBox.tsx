import { ApiError } from '../api/client';
import en from '../i18n/en.json';

interface ErrorBoxProps {
  error: unknown;
  onRetry?: () => void;
}

// eslint-disable-next-line react-refresh/only-export-components
export function getFriendlyErrorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 429) return en.errors.rateLimited;
    if (error.status === 409 || error.status === 404) return en.errors.sessionExpired;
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

export function ErrorBox({ error, onRetry }: ErrorBoxProps) {
  const message = getFriendlyErrorMessage(error);
  return (
    <div className="error-box" role="alert">
      <span>{message}</span>
      {onRetry && (
        <button type="button" className="btn btn-secondary" onClick={onRetry}>
          {en.errors.retry}
        </button>
      )}
    </div>
  );
}
