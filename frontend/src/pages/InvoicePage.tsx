import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { fetchInvoice, formatInrFromPaise, verifyInvoice } from '../api/client';
import type { InvoiceData, InvoiceVerifyResponse } from '../api/types';
import { ErrorBox } from '../components/ErrorBox';
import en from '../i18n/en.json';
import { downloadInvoicePdf } from '../utils/invoicePdf';

export function InvoiceView({
  invoice,
  onVerify,
  verifyResult,
  verifying,
  onDownloadPdf,
}: {
  invoice: InvoiceData;
  onVerify?: () => void;
  verifyResult?: InvoiceVerifyResponse | null;
  verifying?: boolean;
  onDownloadPdf?: (inv: InvoiceData) => void | Promise<unknown>;
}) {
  return (
    <article className="card invoice-sheet" data-testid="invoice-sheet">
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          flexWrap: 'wrap',
          gap: '0.75rem',
          borderBottom: '1px solid var(--border)',
          paddingBottom: '1rem',
        }}
      >
        <div>
          <h1 style={{ margin: 0, fontSize: '1.5rem' }}>{en.demo.invoice.title}</h1>
          <div className="muted" style={{ fontSize: '0.9rem' }}>
            {invoice.invoice_number}
          </div>
        </div>
        <div style={{ textAlign: 'right' }}>
          <div className="label">{en.demo.invoice.date}</div>
          <div>{invoice.issued_date}</div>
        </div>
      </div>

      <div className="grid-3" style={{ margin: '1rem 0' }}>
        <div>
          <div className="label">{en.demo.invoice.seller}</div>
          <div>
            <strong>{invoice.seller.name}</strong>
          </div>
          <div className="muted" style={{ fontSize: '0.88rem' }}>
            {invoice.seller.note}
          </div>
        </div>
        <div>
          <div className="label">{en.demo.invoice.buyer}</div>
          <div>
            <strong>{invoice.buyer.name}</strong>
          </div>
          {invoice.buyer.note && (
            <div className="muted" style={{ fontSize: '0.88rem' }}>
              {invoice.buyer.note}
            </div>
          )}
        </div>
        <div>
          <div className="label">{en.demo.invoice.reference}</div>
          <div style={{ fontSize: '0.9rem' }}>
            {en.demo.invoice.session}: <code>{invoice.reference.session_id_short}</code>
          </div>
          <div style={{ fontSize: '0.9rem' }}>
            {en.demo.invoice.rounds}: {invoice.reference.rounds}
          </div>
        </div>
      </div>

      <div className="table-wrap" style={{ marginTop: '0.75rem' }}>
        <table>
          <thead>
            <tr>
              <th>{en.demo.invoice.item}</th>
              <th>{en.demo.invoice.qty}</th>
              <th>{en.demo.invoice.originalPrice}</th>
              <th>{en.demo.invoice.negotiatedPrice}</th>
              <th>{en.demo.invoice.discount}</th>
              <th>{en.demo.invoice.lineTotal}</th>
            </tr>
          </thead>
          <tbody>
            {invoice.items.map((item) => (
              <tr key={item.product_id}>
                <td>
                  <strong>{item.product_name}</strong>
                  <div className="muted" style={{ fontSize: '0.8rem' }}>
                    {item.product_id}
                  </div>
                </td>
                <td>{item.quantity}</td>
                <td>{formatInrFromPaise(item.original_unit_price_paise)}</td>
                <td>{formatInrFromPaise(item.negotiated_unit_price_paise)}</td>
                <td>{item.discount_percent.toFixed(2)}%</td>
                <td>{formatInrFromPaise(item.line_total_paise)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div
        style={{
          display: 'flex',
          flexDirection: 'column',
          gap: '0.35rem',
          alignItems: 'flex-end',
          marginTop: '1rem',
        }}
      >
        <div>
          {en.demo.invoice.subtotalList}: {formatInrFromPaise(invoice.subtotal_list_paise)}
        </div>
        <div>
          {en.demo.invoice.totalDiscount}: -{formatInrFromPaise(invoice.total_discount_paise)}
        </div>
        <div className="badge badge-success" data-testid="invoice-saved">
          {en.demo.invoice.youSaved} {formatInrFromPaise(invoice.you_saved_paise)} (
          {invoice.you_saved_percent.toFixed(2)}%)
        </div>
        <div className="muted" style={{ fontSize: '0.9rem', marginTop: '0.25rem' }}>
          {invoice.tax.label}
          {invoice.tax.tax_amount_paise > 0
            ? ` (${formatInrFromPaise(invoice.tax.tax_amount_paise)})`
            : ''}
        </div>
        <div style={{ fontSize: '1.2rem', fontWeight: 800, marginTop: '0.25rem' }}>
          {en.demo.invoice.totalPayable}: {formatInrFromPaise(invoice.tax.grand_total_paise)}
        </div>
      </div>

      <div
        style={{
          marginTop: '1.25rem',
          paddingTop: '0.75rem',
          borderTop: '1px solid var(--border)',
          fontSize: '0.85rem',
        }}
      >
        <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '0.5rem' }}>
          <span className="muted">{en.demo.invoice.contentHash}:</span>
          <code style={{ wordBreak: 'break-all' }}>{invoice.content_hash}</code>
          {onVerify && (
            <button
              type="button"
              className="btn btn-secondary no-print"
              onClick={onVerify}
              disabled={verifying}
            >
              {verifying ? en.demo.invoice.verifying : en.demo.invoice.verify}
            </button>
          )}
        </div>
        {verifyResult && (
          <p
            style={{
              margin: '0.4rem 0 0',
              fontWeight: 600,
              color: verifyResult.valid ? 'var(--success)' : 'var(--danger)',
            }}
          >
            {verifyResult.valid ? en.demo.invoice.verifiedOk : en.demo.invoice.verifiedFail}
          </p>
        )}
      </div>

      <p className="muted" style={{ margin: '1rem 0 0', fontSize: '0.86rem' }}>
        {invoice.footer}
      </p>

      <div className="no-print" style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', marginTop: '1rem' }}>
        <button
          type="button"
          className="btn btn-primary"
          onClick={() => void (onDownloadPdf ? onDownloadPdf(invoice) : downloadInvoicePdf(invoice))}
        >
          {en.demo.invoice.downloadPdf}
        </button>
        <button type="button" className="btn btn-secondary" onClick={() => window.print()}>
          {en.demo.invoice.print}
        </button>
        <Link to="/demo" className="btn btn-secondary">
          {en.demo.invoice.backToDemo}
        </Link>
      </div>
    </article>
  );
}

export function InvoicePage() {
  const { invoiceNumber = '' } = useParams();
  const [verifyResult, setVerifyResult] = useState<InvoiceVerifyResponse | null>(null);
  const [verifying, setVerifying] = useState(false);

  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ['invoice', invoiceNumber],
    queryFn: () => fetchInvoice(invoiceNumber),
    enabled: Boolean(invoiceNumber),
    gcTime: 0,
    staleTime: 0,
  });

  async function handleVerify() {
    if (!invoiceNumber) return;
    setVerifying(true);
    try {
      const res = await verifyInvoice(invoiceNumber);
      setVerifyResult(res);
    } finally {
      setVerifying(false);
    }
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
      {isError && <ErrorBox error={error} onRetry={() => void refetch()} showDemoLinkOnExpired />}
      {isLoading && (
        <div className="card">
          <div className="skeleton" style={{ height: '14rem' }} />
        </div>
      )}
      {data && (
        <InvoiceView
          invoice={data}
          onVerify={() => void handleVerify()}
          verifyResult={verifyResult}
          verifying={verifying}
        />
      )}
    </div>
  );
}
