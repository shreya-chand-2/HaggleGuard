import { useEffect, useState } from 'react';

interface SampleRound {
  round: number;
  buyerOffer: string;
  sellerAsk: string;
  why: string;
  deal?: boolean;
}

const SAMPLE_ROUNDS: SampleRound[] = [
  {
    round: 1,
    buyerOffer: '₹2,100',
    sellerAsk: '₹2,950',
    why: 'Opening ask near list price',
  },
  {
    round: 2,
    buyerOffer: '₹2,300',
    sellerAsk: '₹2,880',
    why: 'Small concession (buyer is far from our ask)',
  },
  {
    round: 3,
    buyerOffer: '₹2,500',
    sellerAsk: '₹2,760',
    why: 'Bigger concession (buyer moved closer)',
  },
  {
    round: 4,
    buyerOffer: '₹2,620',
    sellerAsk: '₹2,680',
    why: 'Bigger concession (buyer moved closer)',
  },
  {
    round: 5,
    buyerOffer: '₹2,680',
    sellerAsk: '₹2,680',
    why: 'Accepted: buyer reached our ask',
    deal: true,
  },
];

function prefersReducedMotion(): boolean {
  if (typeof window === 'undefined' || !window.matchMedia) return false;
  return window.matchMedia('(prefers-reduced-motion: reduce)').matches;
}

export function SampleNegotiationCard() {
  const reduced = prefersReducedMotion();
  const [step, setStep] = useState(reduced ? SAMPLE_ROUNDS.length : 1);
  const [playing, setPlaying] = useState(!reduced);
  const [pausedByInteraction, setPausedByInteraction] = useState(false);

  useEffect(() => {
    if (!playing || pausedByInteraction || reduced) return;
    const id = window.setInterval(() => {
      setStep((prev) => (prev >= SAMPLE_ROUNDS.length ? 1 : prev + 1));
    }, 1800);
    return () => window.clearInterval(id);
  }, [playing, pausedByInteraction, reduced]);

  const visible = SAMPLE_ROUNDS.slice(0, step);

  return (
    <section
      id="sample-negotiation"
      className="card"
      aria-label="Sample negotiation preview"
      onMouseEnter={() => setPausedByInteraction(true)}
      onMouseLeave={() => setPausedByInteraction(false)}
      onFocus={() => setPausedByInteraction(true)}
      onBlur={() => setPausedByInteraction(false)}
    >
      <div
        style={{
          display: 'flex',
          flexWrap: 'wrap',
          justifyContent: 'space-between',
          alignItems: 'center',
          gap: '0.5rem',
          marginBottom: '0.75rem',
        }}
      >
        <div>
          <h2 style={{ margin: 0, fontSize: '1.1rem' }}>Sample negotiation (scripted illustration)</h2>
          <p className="muted" style={{ margin: 0, fontSize: '0.85rem' }}>
            Scripted 5-round example showing how deterministic concessions protect store policy.
          </p>
        </div>
        <button
          type="button"
          className="btn btn-secondary"
          onClick={() => setPlaying((p) => !p)}
          aria-pressed={!playing}
          style={{ padding: '0.35rem 0.75rem', fontSize: '0.85rem' }}
        >
          {playing ? 'Pause' : 'Play'}
        </button>
      </div>

      <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
        {visible.map((item) => (
          <div
            key={item.round}
            style={{
              display: 'flex',
              flexWrap: 'wrap',
              justifyContent: 'space-between',
              alignItems: 'center',
              gap: '0.5rem',
              padding: '0.55rem 0.75rem',
              borderRadius: '8px',
              background: item.deal ? 'var(--success-bg)' : 'var(--surface-alt)',
              border: `1px solid ${item.deal ? 'var(--success)' : 'var(--border)'}`,
            }}
          >
            <div style={{ fontSize: '0.9rem' }}>
              <strong>Round {item.round}:</strong> Buyer {item.buyerOffer} → Seller{' '}
              <strong>{item.sellerAsk}</strong>
              {item.deal && (
                <span className="badge badge-success" style={{ marginLeft: '0.5rem' }}>
                  Deal
                </span>
              )}
            </div>
            <span className="muted" style={{ fontSize: '0.82rem' }}>
              Why this price: {item.why}
            </span>
          </div>
        ))}
      </div>
    </section>
  );
}
