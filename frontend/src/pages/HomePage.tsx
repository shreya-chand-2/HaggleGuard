import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { fetchSummary } from '../api/client';
import { ErrorBox } from '../components/ErrorBox';
import { SampleNegotiationCard } from '../components/SampleNegotiationCard';
import en from '../i18n/en.json';

const THREE_STEPS = [
  {
    title: '1. Buyer makes an offer',
    desc: 'Shoppers type a rupee offer and message in English, Hindi, or Hinglish.',
    icon: (
      <svg width="24" height="24" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="var(--primary)" strokeWidth="2">
        <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
      </svg>
    ),
  },
  {
    title: '2. Strategy code decides the price',
    desc: 'Deterministic concession math sets the counter-offer, accept, or walk-away action.',
    icon: (
      <svg width="24" height="24" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="var(--primary)" strokeWidth="2">
        <polyline points="22 12 18 12 15 21 9 3 6 12 2 12" />
      </svg>
    ),
  },
  {
    title: '3. Safety layer checks everything',
    desc: 'Policy limits, stock checks, and leak filters run before any message is sent.',
    icon: (
      <svg width="24" height="24" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="var(--primary)" strokeWidth="2">
        <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
        <path d="M9 12l2 2 4-4" />
      </svg>
    ),
  },
];

const FEATURES = [
  { title: 'Never sells below policy', desc: 'Exact integer-paise checks block below-limit deals on every turn.' },
  { title: 'Never invents facts', desc: 'Product specs, prices, and stock come directly from the catalog.' },
  { title: 'Resists manipulation', desc: 'Fake competitor quotes, pressure, and prompt injections are tagged and ignored.' },
  { title: 'Explains every price', desc: 'Every turn shows a plain-language reason derived from public offer data.' },
  { title: 'English, Hindi and Hinglish', desc: 'Offer parsing and buyer-facing messaging support all three languages.' },
  { title: 'Verifiable invoices', desc: 'Closed deals generate printable, PDF-ready demo invoices with SHA-256 verification.' },
];

const STACK = ['Python', 'FastAPI', 'SQLite', 'React', 'TypeScript', 'Vite'];

export function HomePage() {
  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ['results-summary'],
    queryFn: fetchSummary,
    staleTime: 5 * 60 * 1000,
  });

  const baseline = data?.eval_strategy.find((r) => r.config === 'floor_first');
  const concession = data?.eval_strategy.find((r) => r.config === 'concession_after');
  const redteam = data?.redteam?.concession_after;
  const totalViolations =
    data?.eval_strategy.reduce(
      (acc, r) => acc + ((r as unknown as { violations?: number }).violations ?? 0),
      0
    ) ?? null;
  const hasViolationField = Boolean(
    data?.eval_strategy.some((r) => 'violations' in (r as unknown as Record<string, unknown>))
  );

  const profitGainPct =
    baseline && concession && baseline.avg_profit_inr > 0
      ? ((concession.avg_profit_inr - baseline.avg_profit_inr) / baseline.avg_profit_inr) * 100
      : null;

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.5rem' }}>
      {/* Hero */}
      <section className="card" style={{ padding: '2rem 1.5rem' }}>
        <h1 style={{ marginTop: 0, fontSize: 'clamp(1.7rem, 4.5vw, 2.5rem)', lineHeight: 1.15 }}>
          {en.brand}
        </h1>
        <p style={{ fontSize: 'clamp(1.05rem, 2.5vw, 1.25rem)', maxWidth: '64ch', margin: '0.75rem 0 1.25rem' }}>
          {en.home.pitch}
        </p>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.75rem', alignItems: 'center' }}>
          <Link to="/demo" className="btn btn-primary">
            Try the live demo
          </Link>
          <Link to="/how-it-works" className="btn btn-secondary">
            How it works
          </Link>
          <a href="#sample-negotiation" className="btn btn-secondary" style={{ fontSize: '0.88rem' }}>
            Watch a sample negotiation
          </a>
        </div>
      </section>

      {isError && <ErrorBox error={error} onRetry={() => void refetch()} />}

      {/* Headline Metrics */}
      <section aria-label="Headline metrics">
        <div className={hasViolationField ? 'grid-4' : 'grid-3'}>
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

          {hasViolationField && totalViolations !== null && (
            <div className="card">
              <div className="label">Policy violations</div>
              <div className="metric-value">{totalViolations}</div>
              <div className="muted" style={{ fontSize: '0.85rem' }}>
                across the evaluation runs
              </div>
            </div>
          )}
        </div>
        <p className="muted" style={{ marginTop: '0.6rem', fontSize: '0.9rem' }}>
          {en.home.caveat}
        </p>
      </section>

      {/* Looping sample negotiation */}
      <SampleNegotiationCard />

      {/* 3 steps */}
      <section aria-label="How it works in 3 steps">
        <h2 style={{ marginTop: 0 }}>How it works in 3 steps</h2>
        <div className="grid-3">
          {THREE_STEPS.map((s) => (
            <div key={s.title} className="card">
              <div style={{ marginBottom: '0.5rem' }}>{s.icon}</div>
              <h3 style={{ margin: '0 0 0.35rem', fontSize: '1.02rem' }}>{s.title}</h3>
              <p className="muted" style={{ margin: 0, fontSize: '0.92rem' }}>
                {s.desc}
              </p>
            </div>
          ))}
        </div>
      </section>

      {/* Features */}
      <section aria-label="Key capabilities">
        <h2 style={{ marginTop: 0 }}>Key features</h2>
        <div className="grid-3">
          {FEATURES.map((f) => (
            <div key={f.title} className="card">
              <h3 style={{ margin: '0 0 0.3rem', fontSize: '1rem' }}>{f.title}</h3>
              <p className="muted" style={{ margin: 0, fontSize: '0.9rem' }}>
                {f.desc}
              </p>
            </div>
          ))}
        </div>
      </section>

      {/* Honest limits */}
      <section className="card" aria-label="Honest limits">
        <h2 style={{ marginTop: 0, fontSize: '1.15rem' }}>Honest limits</h2>
        <ul style={{ marginBottom: 0, paddingLeft: '1.2rem' }}>
          <li>Evaluated on simulated buyers only, not live shopper traffic.</li>
          <li>All products, prices, and invoices use synthetic demo data.</li>
          <li>Bundles were tested on fresh seeds, hurt deal rate, and are kept off by default.</li>
          <li>The language model only writes short opening and closing lines; deterministic code sets every price.</li>
        </ul>
      </section>

      {/* Built with + Final CTA */}
      <section className="card" style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: '1rem' }}>
        <div>
          <div className="label" style={{ marginBottom: '0.4rem' }}>
            Built with
          </div>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.4rem' }}>
            {STACK.map((tech) => (
              <span key={tech} className="badge">
                {tech}
              </span>
            ))}
          </div>
        </div>
        <Link to="/demo" className="btn btn-primary">
          Try the live demo
        </Link>
      </section>
    </div>
  );
}
