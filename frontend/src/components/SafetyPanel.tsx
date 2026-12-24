import { useEffect, useRef } from 'react';
import type { PublicTurn } from '../api/types';
import en from '../i18n/en.json';
import {
  formatUnverifiedClaim,
  getSafetyChecksForTurn,
  getWhyThisPriceLabel,
} from '../utils/whyThisPrice';

interface SafetyPanelProps {
  turns: PublicTurn[];
  openingAskPaise?: number | null;
}

export function SafetyPanel({ turns, openingAskPaise = null }: SafetyPanelProps) {
  const listRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (listRef.current) {
      listRef.current.scrollTop = listRef.current.scrollHeight;
    }
  }, [turns.length]);

  return (
    <aside className="card" aria-label={en.demo.safetyPanelTitle} data-testid="safety-panel">
      <h2 style={{ marginTop: 0, fontSize: '1.1rem' }}>{en.demo.safetyPanelTitle}</h2>
      {turns.length === 0 ? (
        <p className="muted" style={{ marginBottom: 0 }}>
          {en.demo.safetyPanelEmpty}
        </p>
      ) : (
        <div className="safety-panel-list" ref={listRef}>
          {turns.map((turn, idx) => {
            const previousAskPaise =
              idx === 0 ? openingAskPaise : turns[idx - 1].current_price_paise;
            const why = getWhyThisPriceLabel({
              action: turn.action,
              roundNumber: turn.round_number,
              buyerOfferPaise: turn.buyer_offer_paise,
              currentPricePaise: turn.current_price_paise,
              previousAskPaise,
            });
            const safetyChecks = getSafetyChecksForTurn(turn);
            const hasChanges = turn.xray.changes.length > 0;
            const hasClaims = turn.unverified_claims.length > 0;
            const nothingToShow = !hasChanges && !hasClaims && safetyChecks.length === 0;

            return (
              <div
                key={`${turn.round_number}-${idx}`}
                data-testid="safety-turn"
                style={{
                  borderTop: idx === 0 ? 'none' : '1px solid var(--border)',
                  paddingTop: idx === 0 ? 0 : '0.65rem',
                }}
              >
                <div
                  style={{
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'center',
                    gap: '0.5rem',
                  }}
                >
                  <strong>
                    {en.demo.round} {turn.round_number}
                  </strong>
                  <span className="badge">{turn.action}</span>
                </div>

                {/* 1. Why this price */}
                <p style={{ margin: '0.35rem 0 0', fontSize: '0.88rem' }}>
                  <strong>{en.demo.whyThisPrice}:</strong> {why}
                </p>

                {/* 2. Claims we did not trust */}
                {hasClaims && (
                  <div style={{ marginTop: '0.45rem' }}>
                    <span className="label" style={{ marginBottom: '0.2rem' }}>
                      {en.demo.unverifiedClaims}
                    </span>
                    <ul style={{ margin: 0, paddingLeft: '1.1rem', fontSize: '0.86rem' }}>
                      {turn.unverified_claims.map((tag, i) => (
                        <li key={`${tag}-${i}`} style={{ marginBottom: '0.25rem' }}>
                          <div>{formatUnverifiedClaim(tag, turn.buyer_message)}</div>
                          <code className="muted" style={{ fontSize: '0.76rem' }}>
                            {tag}
                          </code>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {/* 3. Safety checks */}
                {safetyChecks.length > 0 && (
                  <div style={{ marginTop: '0.45rem' }}>
                    <span className="label" style={{ marginBottom: '0.2rem' }}>
                      {en.demo.safetyChecks}
                    </span>
                    <ul style={{ margin: 0, paddingLeft: '1.1rem', fontSize: '0.86rem' }}>
                      {safetyChecks.map((line) => (
                        <li key={line}>{line}</li>
                      ))}
                    </ul>
                  </div>
                )}

                {hasChanges && (
                  <ul
                    style={{
                      margin: '0.35rem 0 0',
                      paddingLeft: '1.1rem',
                      fontSize: '0.84rem',
                    }}
                  >
                    {turn.xray.changes.map((c, cIdx) => (
                      <li key={`${c.reason_code}-${cIdx}`}>
                        <code>{c.reason_code}</code>: {c.description}
                      </li>
                    ))}
                  </ul>
                )}

                {nothingToShow && (
                  <p className="muted" style={{ fontSize: '0.88rem', margin: '0.35rem 0 0' }}>
                    {en.demo.noChanges}
                  </p>
                )}

                <div className="muted" style={{ fontSize: '0.78rem', marginTop: '0.3rem' }}>
                  {en.demo.wordingSource}: {turn.xray.wording_source}
                  {turn.xray.used_fallback ? ` · ${en.demo.fallbackUsed}` : ''}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </aside>
  );
}
