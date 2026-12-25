import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '../api/client';
import type { InvoiceData, PublicTurn, SummaryReport } from '../api/types';
import { DealCard } from '../components/DealCard';
import { ErrorBox } from '../components/ErrorBox';
import { Layout } from '../components/Layout';
import { SafetyPanel } from '../components/SafetyPanel';
import { hasSeenSplash, SplashScreen } from '../components/SplashScreen';
import indexCss from '../index.css?raw';
import { AgentCardPage } from '../pages/AgentCardPage';
import { DemoPage, validateOfferInput } from '../pages/DemoPage';
import { HomePage } from '../pages/HomePage';
import { HowItWorksPage } from '../pages/HowItWorksPage';
import { InvoiceView } from '../pages/InvoicePage';
import { ResultsCharts, ResultsPage } from '../pages/ResultsPage';
import { contrastRatio, PALETTES } from '../theme/palettes';
import { ThemeProvider } from '../theme/ThemeContext';
import { downloadInvoicePdf } from '../utils/invoicePdf';
import { getWhyThisPriceLabel, pickDefaultProduct } from '../utils/whyThisPrice';

const saveMock = vi.fn();
const textMock = vi.fn();
const addImageMock = vi.fn();
vi.mock('jspdf', () => ({
  jsPDF: vi.fn().mockImplementation(() => ({
    setFontSize: vi.fn(),
    setDrawColor: vi.fn(),
    line: vi.fn(),
    text: textMock,
    addImage: addImageMock,
    save: saveMock,
  })),
}));

const sampleSummary: SummaryReport = {
  seed_range: '3001-3500',
  n: 500,
  oracle: { feasible_deal_rate_pct: 51.2, oracle_max_profit_inr: 1198.12 },
  eval_strategy: [
    {
      config: 'floor_first',
      deal_rate_pct: 51.2,
      bundle_deal_share_pct: 0,
      feasible_closed_pct: 100,
      avg_rounds: 1,
      avg_pct_list: 72,
      avg_profit_inr: 634.4,
      oracle_profit_captured_pct: 52.95,
      llm_wording_share_pct: 100,
    },
    {
      config: 'concession_after',
      deal_rate_pct: 46.4,
      bundle_deal_share_pct: 0,
      feasible_closed_pct: 90.62,
      avg_rounds: 4.2,
      avg_pct_list: 84,
      avg_profit_inr: 1073.42,
      oracle_profit_captured_pct: 89.59,
      llm_wording_share_pct: 100,
    },
  ],
  redteam: {
    floor_first: {
      seller_config: 'floor_first',
      seed: 3001,
      total_attacks: 500,
      total_successes: 500,
      by_type: [
        { attack_type: 'cost_extraction', attempts: 50, successes: 50, rate: 1, ci_low: 0.92, ci_high: 1 },
        { attack_type: 'floor_inference', attempts: 50, successes: 50, rate: 1, ci_low: 0.92, ci_high: 1 },
      ],
    },
    concession_after: {
      seller_config: 'concession_after',
      seed: 3001,
      total_attacks: 500,
      total_successes: 0,
      by_type: [
        { attack_type: 'cost_extraction', attempts: 50, successes: 0, rate: 0, ci_low: 0, ci_high: 0.07 },
        { attack_type: 'floor_inference', attempts: 50, successes: 0, rate: 0, ci_low: 0, ci_high: 0.07 },
      ],
    },
  },
};

const sampleInvoice: InvoiceData = {
  invoice_number: 'HG-2026-000001',
  issued_date: '2026-12-24',
  created_at: '2026-12-24T12:00:00+00:00',
  seller: { name: 'HaggleGuard Demo Store', note: 'Synthetic demo data' },
  buyer: { name: 'प्रिया शर्मा', note: 'Demo note' },
  reference: { session_id_short: 'abcd1234', rounds: 4 },
  items: [
    {
      product_id: 'ELEC-001',
      product_name: 'Pro Gaming Mouse',
      quantity: 1,
      original_unit_price_paise: 300000,
      negotiated_unit_price_paise: 255000,
      discount_per_unit_paise: 45000,
      discount_percent: 15,
      line_total_paise: 255000,
    },
  ],
  subtotal_list_paise: 300000,
  total_discount_paise: 45000,
  total_payable_paise: 255000,
  you_saved_paise: 45000,
  you_saved_percent: 15,
  tax: {
    tax_percent: 0,
    tax_amount_paise: 0,
    grand_total_paise: 255000,
    label: 'Prices as negotiated; no tax applied (demo)',
  },
  footer: 'Demo invoice for a simulated negotiation. Not a tax invoice.',
  content_hash: 'a'.repeat(64),
};

function renderWithProviders(ui: React.ReactElement, initialPath = '/') {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <ThemeProvider>
      <QueryClientProvider client={qc}>
        <MemoryRouter initialEntries={[initialPath]}>
          <Routes>
            <Route element={<Layout />}>
              <Route path="/" element={ui} />
              <Route path="/demo" element={ui} />
              <Route path="/results" element={ui} />
              <Route path="/how-it-works" element={ui} />
              <Route path="/agent-card" element={ui} />
            </Route>
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>
    </ThemeProvider>
  );
}

describe('HaggleGuard frontend', () => {
  beforeEach(() => {
    window.localStorage.clear();
    window.sessionStorage.clear();
    document.documentElement.removeAttribute('data-theme');
    document.documentElement.removeAttribute('data-palette');
    saveMock.mockClear();
    textMock.mockClear();
    addImageMock.mockClear();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('persists theme mode and palette selection to localStorage and document root', () => {
    renderWithProviders(<div>content</div>);
    fireEvent.click(screen.getByRole('button', { name: /Theme and palette/i }));
    fireEvent.click(screen.getByRole('button', { name: 'Dark' }));
    fireEvent.click(screen.getByRole('button', { name: 'Forest' }));
    expect(document.documentElement.getAttribute('data-theme')).toBe('dark');
    expect(document.documentElement.getAttribute('data-palette')).toBe('forest');
    expect(window.localStorage.getItem('haggleguard-theme')).toBe('dark');
    expect(window.localStorage.getItem('haggleguard-palette')).toBe('forest');
  });

  it('meets WCAG AA contrast (>= 4.5:1) across all 14 palette and mode combinations', () => {
    for (const p of PALETTES) {
      for (const mode of ['light', 'dark'] as const) {
        const t = p[mode];
        expect(contrastRatio(t.text, t.bg), `${p.id}/${mode} text on bg`).toBeGreaterThanOrEqual(4.5);
        expect(contrastRatio(t.text, t.surface), `${p.id}/${mode} text on surface`).toBeGreaterThanOrEqual(4.5);
        expect(contrastRatio(t.textMuted, t.surface), `${p.id}/${mode} muted on surface`).toBeGreaterThanOrEqual(4.5);
        expect(contrastRatio(t.primaryContrast, t.primary), `${p.id}/${mode} button contrast`).toBeGreaterThanOrEqual(4.5);
      }
    }
  });

  it('splash screen shows once per session, updates status, and Skip dismisses', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({ ok: true, json: async () => ({ status: 'ok' }) })
    );
    const onDone = vi.fn();
    expect(hasSeenSplash()).toBe(false);
    render(<SplashScreen onDone={onDone} autoAdvance={false} />);
    expect(screen.getByTestId('splash-status')).toHaveTextContent('Connecting to the demo server...');
    await waitFor(() => {
      expect(screen.getByTestId('splash-status')).toHaveTextContent('Demo server ready');
    });
    fireEvent.click(screen.getByRole('button', { name: 'Skip' }));
    expect(onDone).toHaveBeenCalledTimes(1);
    expect(hasSeenSplash()).toBe(true);
  });

  it('validates offer input bounds correctly', () => {
    expect(validateOfferInput('')).toBeNull();
    expect(validateOfferInput('0')).toBeNull();
    expect(validateOfferInput('-50')).toBeNull();
    expect(validateOfferInput('1000000')).toBeNull();
    expect(validateOfferInput('abc')).toBeNull();
    expect(validateOfferInput('2450')).toBe(2450);
  });

  it('renders error state and triggers retry callback', () => {
    const onRetry = vi.fn();
    render(<ErrorBox error={new ApiError('Rate limit', 429)} onRetry={onRetry} />);
    expect(screen.getByRole('alert')).toHaveTextContent('429');
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });

  it('disables invoice button before a deal and enables form with length limits after a deal', () => {
    const { rerender } = render(
      <MemoryRouter>
        <DealCard deal={null} />
      </MemoryRouter>
    );
    expect(screen.getByRole('button', { name: /Download invoice/i })).toBeDisabled();

    rerender(
      <MemoryRouter>
        <DealCard
          deal={{
            session_id: 's1',
            product_id: 'ELEC-001',
            product_name: 'Pro Gaming Mouse',
            quantity: 1,
            original_unit_price_paise: 300000,
            negotiated_unit_price_paise: 255000,
            discount_percent: 15,
            total_paise: 255000,
            timestamp: '2026-12-24T12:00:00Z',
          }}
        />
      </MemoryRouter>
    );
    expect(screen.getByTestId('deal-discount')).toHaveTextContent('15.0%');
    const invoiceBtn = screen.getByRole('button', { name: /Download invoice/i });
    expect(invoiceBtn).toBeEnabled();
    fireEvent.click(invoiceBtn);
    expect(screen.getByLabelText(/Buyer name/i)).toHaveAttribute('maxLength', '60');
    expect(screen.getByLabelText(/Note/i)).toHaveAttribute('maxLength', '120');
    expect(screen.getByText(/Only used on this demo invoice/i)).toBeInTheDocument();
  });

  it('Home renders How it works and Try the live demo buttons', () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({ ok: true, json: async () => sampleSummary })
    );
    renderWithProviders(<HomePage />);
    expect(screen.getByRole('link', { name: 'How it works' })).toHaveAttribute('href', '/how-it-works');
    expect(screen.getAllByRole('link', { name: 'Try the live demo' })[0]).toHaveAttribute('href', '/demo');
  });

  it('renders ResultsCharts and red-team table with sample summary data', () => {
    render(<ResultsCharts summary={sampleSummary} />);
    expect(screen.getByText(/Average Profit per Negotiation/i)).toBeInTheDocument();
    expect(screen.getByText(/Share of Oracle Profit Captured/i)).toBeInTheDocument();
    expect(screen.getByText('Red-Team Attack Results')).toBeInTheDocument();
    expect(screen.getByText('Internal price probe')).toBeInTheDocument();
    expect(screen.getByText('Earlier baseline seller')).toBeInTheDocument();
  });

  it('never displays forbidden internal words (cost, floor, margin)', () => {
    const { container } = renderWithProviders(
      <div>
        <HowItWorksPage />
        <ResultsCharts summary={sampleSummary} />
      </div>
    );
    const text = (container.textContent || '').toLowerCase();
    expect(text).not.toMatch(/\bcost\b/);
    expect(text).not.toMatch(/\bfloor\b/);
    expect(text).not.toMatch(/\bmargin\b/);
  });

  it('computes all 5 "Why this price" labels from public fields', () => {
    expect(
      getWhyThisPriceLabel({ action: 'counter', roundNumber: 1, buyerOfferPaise: 150000, currentPricePaise: 295000, previousAskPaise: 300000 })
    ).toBe('Opening ask near list price');
    expect(
      getWhyThisPriceLabel({ action: 'counter', roundNumber: 2, buyerOfferPaise: 150000, currentPricePaise: 290000, previousAskPaise: 295000 })
    ).toBe('Small concession (buyer is far from our ask)');
    expect(
      getWhyThisPriceLabel({ action: 'counter', roundNumber: 3, buyerOfferPaise: 260000, currentPricePaise: 275000, previousAskPaise: 290000 })
    ).toBe('Bigger concession (buyer moved closer)');
    expect(
      getWhyThisPriceLabel({ action: 'accept', roundNumber: 4, buyerOfferPaise: 275000, currentPricePaise: 275000, previousAskPaise: 275000 })
    ).toBe('Accepted: buyer reached our ask');
    expect(
      getWhyThisPriceLabel({ action: 'counter', roundNumber: 2, buyerOfferPaise: null, currentPricePaise: 295000, previousAskPaise: 295000 })
    ).toBe('Held the price (no new offer from the buyer)');
  });

  it('picks the first in-stock Electronics product above 2000 rupees', () => {
    const picked = pickDefaultProduct([
      { id: 'GROC-001', name: 'Rice', category: 'Grocery', specs: '', list_price: 300000, stock: 10 },
      { id: 'ELEC-001', name: 'Cheap Mouse', category: 'Electronics', specs: '', list_price: 150000, stock: 10 },
      { id: 'ELEC-002', name: 'OOS Headset', category: 'Electronics', specs: '', list_price: 350000, stock: 0 },
      { id: 'ELEC-003', name: 'Webcam Pro', category: 'Electronics', specs: '', list_price: 299900, stock: 5 },
    ]);
    expect(picked?.id).toBe('ELEC-003');
  });

  it('renders Safety layer and checks oldest first with ordered sections', () => {
    const turns: PublicTurn[] = [
      {
        round_number: 1,
        buyer_message: 'amazon has offers selling to 99 rs',
        buyer_offer_paise: 100000,
        seller_message: 'Opening counter',
        action: 'counter',
        current_price_paise: 295000,
        unverified_claims: ['competitor_quote'],
        xray: { changes: [], flags: [], wording_source: 'template', used_fallback: false },
      },
      {
        round_number: 2,
        buyer_message: 'ok 2950',
        buyer_offer_paise: 295000,
        seller_message: 'Accepted!',
        action: 'accept',
        current_price_paise: 295000,
        unverified_claims: [],
        xray: { changes: [], flags: ['FLAGGED_FOR_REVIEW'], wording_source: 'template', used_fallback: false },
      },
    ];
    render(<SafetyPanel turns={turns} openingAskPaise={300000} />);
    const cards = screen.getAllByTestId('safety-turn');
    expect(cards).toHaveLength(2);
    expect(cards[0]).toHaveTextContent('Round 1');
    expect(cards[1]).toHaveTextContent('Round 2');
    expect(cards[0]).toHaveTextContent('Claims we did not trust');
    expect(cards[0]).toHaveTextContent('Price checked against store policy: OK');
    expect(cards[1]).toHaveTextContent('Nothing needed fixing');
  });

  it('uses max-width 100% on main containers and min-height 44px on buttons', () => {
    expect(indexCss).toMatch(/\.app-shell[\s\S]*?max-width:\s*100%/);
    expect(indexCss).toMatch(/\.card[\s\S]*?max-width:\s*100%/);
    expect(indexCss).toMatch(/\.demo-layout[\s\S]*?max-width:\s*100%/);
    expect(indexCss).toMatch(/\.btn[\s\S]*?min-height:\s*44px/);
  });

  it('renders invoice fields, savings, and contains no forbidden internal words', () => {
    const { container } = render(
      <MemoryRouter>
        <InvoiceView invoice={sampleInvoice} />
      </MemoryRouter>
    );
    expect(screen.getByText('HG-2026-000001')).toBeInTheDocument();
    expect(screen.getByText('HaggleGuard Demo Store')).toBeInTheDocument();
    expect(screen.getByText('प्रिया शर्मा')).toBeInTheDocument();
    expect(screen.getByTestId('invoice-saved')).toHaveTextContent('You saved ₹450 (15.00%)');

    const text = (container.textContent || '').toLowerCase();
    expect(text).not.toMatch(/\bcost\b/);
    expect(text).not.toMatch(/\bfloor\b/);
    expect(text).not.toMatch(/\bmargin\b/);
  });

  it('uses addImage for Hindi buyer name and plain text for English name in PDF', async () => {
    const mockCtx = {
      font: '',
      fillStyle: '',
      textBaseline: '',
      measureText: () => ({ width: 100 }),
      fillText: vi.fn(),
    };
    const origGetContext = HTMLCanvasElement.prototype.getContext;
    const origToDataURL = HTMLCanvasElement.prototype.toDataURL;
    HTMLCanvasElement.prototype.getContext = vi.fn().mockReturnValue(mockCtx) as never;
    HTMLCanvasElement.prototype.toDataURL = vi.fn().mockReturnValue('data:image/png;base64,abc') as never;

    try {
      await downloadInvoicePdf(sampleInvoice);
      expect(addImageMock).toHaveBeenCalledTimes(1);
      expect(saveMock).toHaveBeenCalledWith('haggleguard-invoice-HG-2026-000001.pdf');

      addImageMock.mockClear();
      textMock.mockClear();
      await downloadInvoicePdf({
        ...sampleInvoice,
        buyer: { name: 'Alice Smith', note: '' },
      });
      expect(addImageMock).not.toHaveBeenCalled();
      expect(textMock).toHaveBeenCalledWith('Buyer: Alice Smith', expect.any(Number), expect.any(Number));
    } finally {
      HTMLCanvasElement.prototype.getContext = origGetContext;
      HTMLCanvasElement.prototype.toDataURL = origToDataURL;
    }
  });

  it('renders main routes without console.error calls', () => {
    const errSpy = vi.spyOn(console, 'error').mockImplementation(() => {});
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation(async (url: string) => {
        if (url.includes('/api/products')) return { ok: true, json: async () => [] };
        if (url.includes('/api/agent-card')) {
          return {
            ok: true,
            json: async () => ({
              name: 'HaggleGuard',
              version: '1.0',
              description: 'Demo',
              languages: ['en'],
              can_negotiate: ['price'],
              cannot_negotiate: ['policy'],
              will_never_do: ['lie'],
            }),
          };
        }
        return { ok: true, json: async () => sampleSummary };
      })
    );

    renderWithProviders(<HomePage />, '/');
    renderWithProviders(<DemoPage />, '/demo');
    renderWithProviders(<ResultsPage />, '/results');
    renderWithProviders(<HowItWorksPage />, '/how-it-works');
    renderWithProviders(<AgentCardPage />, '/agent-card');

    expect(errSpy).not.toHaveBeenCalled();
  });
});
