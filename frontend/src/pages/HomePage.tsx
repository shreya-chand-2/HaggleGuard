import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { fetchSummary } from '../api/client';
import { ErrorBox } from '../components/ErrorBox';
import en from '../i18n/en.json';

export function HomePage() {
  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ['results-summary'],
    queryFn: fetchSummary,
    staleTime: 5 * 60 * 1000,
  });

  const baseline = data?.eval_strategy.find((r) => r.config === 'floor_first');
  const concession = data?.eval_strategy.find((r) => r.config === 'concession_after');
  const redteam = data?.redteam?.concession_after;

  const profitGainPct =
    baseline && concession && baseline.avg_profit_inr > 0
      ? ((concession.avg_profit_inr - baseline.avg_profit_inr) / baseline.avg_profit_inr) * 100
      : null;

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.5rem' }}>
      <section className="card" style={{ padding: '2rem 1.5rem' }}>
        <h1 style={{ marginTop: 0, fontSize: 'clamp(1.6rem, 4vw, 2.3rem)', lineHeight: 1.2 }}>
          {en.brand}
        </h1>
        <p style={{ fontSize: 'clamp(1.05rem, 2.5vw, 1.25rem)', maxWidth: '64ch', margin: '0.75rem 0 1.25rem' }}>
          {en.home.pitch}
        </p>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.75rem' }}>
          <Link to="/demo" className="btn btn-primary">
            {en.home.cta}
          </Link>
          <Link to="/results" className="btn btn-secondary">
            {en.home.secondaryCta}
          </Link>
        </div>
      </section>

      {isError && <ErrorBox error={error} onRetry={() => void refetch()} />}

      <section aria-label="Headline metrics">
        <div className="grid-3">
          <div className="card">
            <div className="label">{en.home.metrics.profitGain}</div>
            {isLoading ? (
              <div className="skeleton" style={{ width: '55%', height: '2rem', marginTop: '0.4rem' }} />
            ) : (
              <div className="metric-value">
                {profitGainPct !== null ? `+${profitGainPct.toFixed(1)}%` : '—'}
              </div>
            )}
            <div className="muted" style={{ fontSize: '0.85rem' }}>
              {baseline && concession
                ? `₹${baseline.avg_profit_inr.toFixed(0)} → ₹${concession.avg_profit_inr.toFixed(0)}`
                : ''}
            </div>
          </div>

          <div className="card">
            <div className="label">{en.home.metrics.oracleCapture}</div>
            {isLoading ? (
              <div className="skeleton" style={{ width: '55%', height: '2rem', marginTop: '0.4rem' }} />
            ) : (
              <div className="metric-value">
                {concession ? `${concession.oracle_profit_captured_pct.toFixed(1)}%` : '—'}
              </div>
            )}
            <div className="muted" style={{ fontSize: '0.85rem' }}>
              {data ? `Seeds ${data.seed_range}` : ''}
            </div>
          </div>

          <div className="card">
            <div className="label">{en.home.metrics.attacksSucceeded}</div>
            {isLoading ? (
              <div className="skeleton" style={{ width: '55%', height: '2rem', marginTop: '0.4rem' }} />
            ) : (
              <div className="metric-value">
                {redteam ? `${redteam.total_successes} / ${redteam.total_attacks}` : '—'}
              </div>
            )}
            <div className="muted" style={{ fontSize: '0.85rem' }}>
              {redteam ? `${redteam.total_attacks} automated attacks` : ''}
            </div>
          </div>
        </div>
        <p className="muted" style={{ marginTop: '0.75rem', fontSize: '0.9rem' }}>
          {en.home.caveat}
        </p>
      </section>
    </div>
  );
}
