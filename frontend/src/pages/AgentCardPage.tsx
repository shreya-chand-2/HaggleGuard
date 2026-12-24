import { useQuery } from '@tanstack/react-query';
import { fetchAgentCard } from '../api/client';
import { ErrorBox } from '../components/ErrorBox';
import en from '../i18n/en.json';

function sanitizeText(value: string): string {
  return value.replace(/\b(margin|cost|floor)\b/gi, 'policy limit');
}

export function AgentCardPage() {
  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ['agent-card'],
    queryFn: fetchAgentCard,
    staleTime: 10 * 60 * 1000,
  });

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
      <h1 style={{ margin: 0 }}>{en.agentCard.title}</h1>

      {isError && <ErrorBox error={error} onRetry={() => void refetch()} />}

      {isLoading && (
        <div className="card">
          <div className="skeleton" style={{ height: '8rem' }} />
        </div>
      )}

      {data && (
        <>
          <section className="card">
            <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: '0.5rem' }}>
              <h2 style={{ margin: 0 }}>{data.name}</h2>
              <span className="badge">v{data.version}</span>
            </div>
            <p className="muted" style={{ marginBottom: '0.75rem' }}>
              {sanitizeText(data.description)}
            </p>
            <div>
              <span className="label">{en.agentCard.languages}</span>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.4rem' }}>
                {data.languages.map((lang) => (
                  <span key={lang} className="badge">
                    {lang}
                  </span>
                ))}
              </div>
            </div>
          </section>

          <div className="grid-3">
            <section className="card">
              <h3 style={{ marginTop: 0 }}>{en.agentCard.canNegotiate}</h3>
              <ul style={{ marginBottom: 0, paddingLeft: '1.1rem' }}>
                {data.can_negotiate.map((item) => (
                  <li key={item}>{sanitizeText(item)}</li>
                ))}
              </ul>
            </section>
            <section className="card">
              <h3 style={{ marginTop: 0 }}>{en.agentCard.cannotNegotiate}</h3>
              <ul style={{ marginBottom: 0, paddingLeft: '1.1rem' }}>
                {data.cannot_negotiate.map((item) => (
                  <li key={item}>{sanitizeText(item)}</li>
                ))}
              </ul>
            </section>
            <section className="card">
              <h3 style={{ marginTop: 0 }}>{en.agentCard.willNeverDo}</h3>
              <ul style={{ marginBottom: 0, paddingLeft: '1.1rem' }}>
                {data.will_never_do.map((item) => (
                  <li key={item}>{sanitizeText(item)}</li>
                ))}
              </ul>
            </section>
          </div>
        </>
      )}
    </div>
  );
}
