import { formatInrFromPaise } from '../api/client';
import type { DealObject } from '../api/types';
import en from '../i18n/en.json';

interface DealCardProps {
  deal: DealObject;
}

export function DealCard({ deal }: DealCardProps) {
  return (
    <section className="card" aria-label={en.demo.deal.title} data-testid="deal-card">
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap' }}>
        <h3 style={{ margin: 0 }}>{en.demo.deal.title}</h3>
        <span className="badge badge-success">{deal.product_name}</span>
      </div>
      <dl
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(140px, 1fr))',
          gap: '0.75rem',
          margin: '1rem 0',
        }}
      >
        <div>
          <dt className="label">{en.demo.deal.originalPrice}</dt>
          <dd style={{ margin: 0, fontWeight: 600 }}>{formatInrFromPaise(deal.original_unit_price_paise)}</dd>
        </div>
        <div>
          <dt className="label">{en.demo.deal.negotiatedPrice}</dt>
          <dd style={{ margin: 0, fontWeight: 700 }}>{formatInrFromPaise(deal.negotiated_unit_price_paise)}</dd>
        </div>
        <div>
          <dt className="label">{en.demo.deal.discount}</dt>
          <dd style={{ margin: 0, fontWeight: 700 }} data-testid="deal-discount">
            {deal.discount_percent.toFixed(1)}%
          </dd>
        </div>
        <div>
          <dt className="label">{en.demo.deal.total}</dt>
          <dd style={{ margin: 0, fontWeight: 700 }}>
            {formatInrFromPaise(deal.total_paise)} (×{deal.quantity})
          </dd>
        </div>
      </dl>
      <button
        type="button"
        className="btn btn-secondary"
        disabled
        title={en.demo.deal.comingSoon}
        aria-label={`${en.demo.deal.downloadInvoice} (${en.demo.deal.comingSoon})`}
      >
        {en.demo.deal.downloadInvoice}
      </button>
    </section>
  );
}
