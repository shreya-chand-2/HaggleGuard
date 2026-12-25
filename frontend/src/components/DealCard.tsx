import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { createInvoice, formatInrFromPaise } from '../api/client';
import type { DealObject } from '../api/types';
import en from '../i18n/en.json';
import { getFriendlyErrorMessage } from './ErrorBox';

interface DealCardProps {
  deal: DealObject | null;
}

export function DealCard({ deal }: DealCardProps) {
  const navigate = useNavigate();
  const [showForm, setShowForm] = useState(false);
  const [buyerName, setBuyerName] = useState('');
  const [buyerNote, setBuyerNote] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  if (!deal) {
    return (
      <section className="card" aria-label={en.demo.deal.title}>
        <button
          type="button"
          className="btn btn-secondary"
          disabled
          title={en.demo.deal.comingSoon}
        >
          {en.demo.deal.downloadInvoice}
        </button>
      </section>
    );
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!deal) return;
    setErrorMsg(null);
    setSubmitting(true);
    try {
      const inv = await createInvoice(deal.session_id, {
        buyer_name: buyerName.trim() || undefined,
        buyer_note: buyerNote.trim() || undefined,
      });
      navigate(`/invoice/${inv.invoice_number}`);
    } catch (err) {
      setErrorMsg(getFriendlyErrorMessage(err));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <section className="card" aria-label={en.demo.deal.title} data-testid="deal-card">
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          gap: '0.5rem',
          flexWrap: 'wrap',
        }}
      >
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
          <dd style={{ margin: 0, fontWeight: 600 }}>
            {formatInrFromPaise(deal.original_unit_price_paise)}
          </dd>
        </div>
        <div>
          <dt className="label">{en.demo.deal.negotiatedPrice}</dt>
          <dd style={{ margin: 0, fontWeight: 700 }}>
            {formatInrFromPaise(deal.negotiated_unit_price_paise)}
          </dd>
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

      {!showForm ? (
        <button
          type="button"
          className="btn btn-primary"
          onClick={() => setShowForm(true)}
        >
          {en.demo.deal.downloadInvoice}
        </button>
      ) : (
        <form onSubmit={(e) => void handleSubmit(e)} style={{ marginTop: '0.75rem' }}>
          <div className="grid-2">
            <div>
              <label htmlFor="invoice-buyer-name" className="label">
                {en.demo.deal.buyerName}
              </label>
              <input
                id="invoice-buyer-name"
                type="text"
                maxLength={60}
                className="input"
                value={buyerName}
                onChange={(e) => setBuyerName(e.target.value)}
              />
            </div>
            <div>
              <label htmlFor="invoice-buyer-note" className="label">
                {en.demo.deal.buyerNote}
              </label>
              <input
                id="invoice-buyer-note"
                type="text"
                maxLength={120}
                className="input"
                value={buyerNote}
                onChange={(e) => setBuyerNote(e.target.value)}
              />
            </div>
          </div>
          <p className="muted" style={{ fontSize: '0.82rem', margin: '0.4rem 0 0.75rem' }}>
            {en.demo.deal.privacyNote}
          </p>
          {errorMsg && (
            <p role="alert" style={{ color: 'var(--danger)', fontSize: '0.9rem', margin: '0 0 0.5rem' }}>
              {errorMsg}
            </p>
          )}
          <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
            <button type="submit" className="btn btn-primary" disabled={submitting}>
              {en.demo.deal.createInvoice}
            </button>
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => setShowForm(false)}
              disabled={submitting}
            >
              {en.demo.deal.cancel}
            </button>
          </div>
        </form>
      )}
    </section>
  );
}
