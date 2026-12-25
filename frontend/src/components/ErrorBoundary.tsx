import { Component, type ReactNode } from 'react';
import { Link } from 'react-router-dom';

interface State {
  hasError: boolean;
}

export class ErrorBoundary extends Component<{ children: ReactNode }, State> {
  state: State = { hasError: false };

  static getDerivedStateFromError(): State {
    return { hasError: true };
  }

  componentDidCatch() {
    // intentionally avoid leaking internal error details to console in production
  }

  render() {
    if (this.state.hasError) {
      return (
        <section className="card" role="alert">
          <h1 style={{ marginTop: 0 }}>Something went wrong</h1>
          <p className="muted">This page encountered an unexpected error.</p>
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => this.setState({ hasError: false })}
          >
            Try again
          </button>
        </section>
      );
    }
    return this.props.children;
  }
}

export function NotFoundPage() {
  return (
    <section className="card" style={{ textAlign: 'center', padding: '2.5rem 1.25rem' }}>
      <h1 style={{ marginTop: 0 }}>404 — Page not found</h1>
      <p className="muted">The page you requested does not exist.</p>
      <Link to="/" className="btn btn-primary">
        Go home
      </Link>
    </section>
  );
}
