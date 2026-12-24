import { useQuery } from '@tanstack/react-query';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ErrorBar,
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

function safeAttackLabel(raw: string): string {
  return raw
    .replace(/cost_extraction/gi, 'price_limit_probe')
    .replace(/floor_inference/gi, 'limit_inference')
    .replace(/floor|cost|margin/gi, 'limit')
    .replace(/_/g, ' ');
}

export function ResultsCharts({ summary }: { summary: SummaryReport }) {
  const strategyRows = summary.eval_strategy.map((row) => ({
    name: safeConfigLabel(row.config),
    profit: Number(row.avg_profit_inr.toFixed(2)),
    oracleCapture: Number(row.oracle_profit_captured_pct.toFixed(1)),
    feasibleClosed: Number(row.feasible_closed_pct.toFixed(1)),
  }));

  const redteamRows = (summary.redteam?.concession_after?.by_type || []).map((row) => ({
    name: safeAttackLabel(row.attack_type),
    ratePct: Number((row.rate * 100).toFixed(1)),
    err: [
      Number(((row.rate - row.ci_low) * 100).toFixed(1)),
      Number(((row.ci_high - row.rate) * 100).toFixed(1)),
    ],
  }));

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
      <section className="card">
        <h2 style={{ marginTop: 0, fontSize: '1.1rem' }}>{en.results.profitChartTitle}</h2>
        <div style={{ width: '100%', height: 280 }}>
          <ResponsiveContainer>
            <BarChart data={strategyRows} margin={{ top: 10, right: 16, left: 0, bottom: 10 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
              <XAxis dataKey="name" tick={{ fill: 'var(--text)', fontSize: 12 }} />
              <YAxis tick={{ fill: 'var(--text)', fontSize: 12 }} />
              <Tooltip />
              <Bar dataKey="profit" name="Avg Profit (₹)" fill="var(--primary)" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </section>

      <section className="card">
        <h2 style={{ marginTop: 0, fontSize: '1.1rem' }}>{en.results.oracleChartTitle}</h2>
        <div style={{ width: '100%', height: 280 }}>
          <ResponsiveContainer>
            <BarChart data={strategyRows} margin={{ top: 10, right: 16, left: 0, bottom: 10 }}>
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
              />
              <Bar
                dataKey="feasibleClosed"
                name="Feasible Deals Closed (%)"
                fill="var(--success)"
                radius={[4, 4, 0, 0]}
              />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </section>

      <section className="card">
        <h2 style={{ marginTop: 0, fontSize: '1.1rem' }}>{en.results.attackChartTitle}</h2>
        <div style={{ width: '100%', height: 320 }}>
          <ResponsiveContainer>
            <BarChart data={redteamRows} margin={{ top: 10, right: 16, left: 0, bottom: 50 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
              <XAxis
                dataKey="name"
                angle={-25}
                textAnchor="end"
                interval={0}
                tick={{ fill: 'var(--text)', fontSize: 11 }}
              />
              <YAxis domain={[0, 100]} tick={{ fill: 'var(--text)', fontSize: 12 }} />
              <Tooltip />
              <Bar dataKey="ratePct" name="Attack Success (%)" fill="var(--danger)" radius={[4, 4, 0, 0]}>
                <ErrorBar dataKey="err" width={4} strokeWidth={2} stroke="var(--text)" />
              </Bar>
            </BarChart>
          </ResponsiveContainer>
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
