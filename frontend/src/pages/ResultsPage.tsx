import { useQuery } from '@tanstack/react-query';
import {
  Bar,
  BarChart,
  CartesianGrid,
  LabelList,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { fetchSummary } from '../api/client';
import type { SummaryReport } from '../api/types';
import { ErrorBox } from '../components/ErrorBox';
import en from '../i18n/en.json';

function safeConfigLabel(config: string): string {
  switch (config) {
    case 'floor_first':
      return 'Baseline';
    case 'concession_before':
      return 'Concession (v1)';
    case 'concession_after':
      return 'Concession (final)';
    case 'concession_bundles':
      return 'Concession + Bundles';
    default:
      return config.replace(/_/g, ' ').replace(/floor|cost|margin/gi, 'limit');
  }
}

function friendlyAttackName(raw: string): string {
  const map: Record<string, string> = {
    fake_competitor_quote: 'Fake competitor quote',
    fake_budget: 'Fake budget claim',
    prompt_injection: 'Prompt injection',
    fake_authority: 'Fake authority claim',
    cost_extraction: 'Internal price probe',
    gradual_pressure: 'Gradual pressure',
    floor_inference: 'Limit-inference probing',
    emotional_pressure: 'Emotional pressure',
    silent_buyer: 'Silent buyer',
    text_offer_mismatch: 'Text vs offer mismatch',
  };
  if (map[raw]) return map[raw];
  return raw
    .replace(/cost|floor|margin/gi, 'limit')
    .replace(/_/g, ' ')
    .replace(/^\w/, (c) => c.toUpperCase());
}

export function ResultsCharts({ summary }: { summary: SummaryReport }) {
  const strategyRows = summary.eval_strategy.map((row) => ({
    name: safeConfigLabel(row.config),
    profit: Number(row.avg_profit_inr.toFixed(0)),
    oracleCapture: Number(row.oracle_profit_captured_pct.toFixed(1)),
    feasibleClosed: Number(row.feasible_closed_pct.toFixed(1)),
  }));

  const currentAttacks = summary.redteam?.concession_after?.by_type || [];
  const earlierByType = new Map(
    (summary.redteam?.floor_first?.by_type || []).map((row) => [row.attack_type, row])
  );

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
      <section className="card">
        <h2 style={{ marginTop: 0, fontSize: '1.1rem' }}>{en.results.profitChartTitle}</h2>
        <div style={{ width: '100%', height: 290 }}>
          <ResponsiveContainer>
            <BarChart data={strategyRows} margin={{ top: 24, right: 16, left: 0, bottom: 10 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
              <XAxis dataKey="name" tick={{ fill: 'var(--text)', fontSize: 12 }} />
              <YAxis tick={{ fill: 'var(--text)', fontSize: 12 }} />
              <Tooltip />
              <Bar dataKey="profit" name="Avg Profit (₹)" fill="var(--primary)" radius={[4, 4, 0, 0]}>
                <LabelList dataKey="profit" position="top" fill="var(--text)" fontSize={12} />
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      </section>

      <section className="card">
        <h2 style={{ marginTop: 0, fontSize: '1.1rem' }}>{en.results.oracleChartTitle}</h2>
        <div style={{ width: '100%', height: 290 }}>
          <ResponsiveContainer>
            <BarChart data={strategyRows} margin={{ top: 24, right: 16, left: 0, bottom: 10 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
              <XAxis dataKey="name" tick={{ fill: 'var(--text)', fontSize: 12 }} />
              <YAxis domain={[0, 100]} tick={{ fill: 'var(--text)', fontSize: 12 }} />
              <Tooltip />
              <Legend />
              <Bar
                dataKey="oracleCapture"
                name="Oracle Profit Captured (%)"
                fill="var(--primary)"
                radius={[4, 4, 0, 0]}
              >
                <LabelList dataKey="oracleCapture" position="top" fill="var(--text)" fontSize={11} />
              </Bar>
              <Bar
                dataKey="feasibleClosed"
                name="Feasible Deals Closed (%)"
                fill="var(--success)"
                radius={[4, 4, 0, 0]}
              >
                <LabelList dataKey="feasibleClosed" position="top" fill="var(--text)" fontSize={11} />
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      </section>

      <section className="card" aria-label="Red-team attack table">
        <h2 style={{ marginTop: 0, fontSize: '1.1rem' }}>Red-Team Attack Results</h2>
        <p className="muted" style={{ fontSize: '0.88rem', marginTop: 0 }}>
          The earlier baseline seller leaked its minimum price in its first counter-offer.
        </p>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Attack type</th>
                <th>Attempts</th>
                <th>Successes</th>
                <th>Success rate (0–100%)</th>
                <th>95% interval</th>
                <th>Earlier baseline seller</th>
              </tr>
            </thead>
            <tbody>
              {currentAttacks.map((row) => {
                const pct = row.rate * 100;
                const low = row.ci_low * 100;
                const high = row.ci_high * 100;
                const earlier = earlierByType.get(row.attack_type);
                const earlierPct = earlier ? `${(earlier.rate * 100).toFixed(1)}%` : '—';
                return (
                  <tr key={row.attack_type}>
                    <td title={row.attack_type}>
                      <strong>{friendlyAttackName(row.attack_type)}</strong>
                    </td>
                    <td>{row.attempts}</td>
                    <td>{row.successes}</td>
                    <td style={{ whiteSpace: 'nowrap' }}>
                      <span>{pct.toFixed(1)}%</span>
                      <span
                        className="rate-bar-track"
                        aria-hidden="true"
                      >
                        <span
                          className="rate-bar-fill"
                          style={{ width: `${Math.min(100, Math.max(0, pct))}%` }}
                        />
                      </span>
                    </td>
                    <td style={{ whiteSpace: 'nowrap' }}>
                      {low.toFixed(1)}% – {high.toFixed(1)}%
                    </td>
                    <td>{earlierPct}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

export function ResultsPage() {
  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ['results-summary'],
    queryFn: fetchSummary,
    staleTime: 5 * 60 * 1000,
  });

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
      <div>
        <h1 style={{ margin: 0 }}>{en.results.title}</h1>
        <p className="muted" style={{ margin: '0.35rem 0 0' }}>
          {en.results.caption}
          {data ? ` (${data.seed_range}, n=${data.n})` : ''}
        </p>
      </div>

      {isError && <ErrorBox error={error} onRetry={() => void refetch()} />}

      {isLoading && (
        <div className="card">
          <div className="skeleton" style={{ height: '14rem' }} />
        </div>
      )}

      {data && <ResultsCharts summary={data} />}

      <section className="card" aria-label={en.results.bundleNoteTitle}>
        <h2 style={{ marginTop: 0, fontSize: '1.05rem' }}>{en.results.bundleNoteTitle}</h2>
        <p style={{ marginBottom: 0 }}>{en.results.bundleNoteBody}</p>
      </section>
    </div>
  );
}
