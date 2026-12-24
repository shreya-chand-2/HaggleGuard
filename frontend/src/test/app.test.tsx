import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '../api/client';
import type { PublicTurn, SummaryReport } from '../api/types';
import { DealCard } from '../components/DealCard';
import { ErrorBox } from '../components/ErrorBox';
import { Layout } from '../components/Layout';
import { SafetyPanel } from '../components/SafetyPanel';
import indexCss from '../index.css?raw';
import { validateOfferInput } from '../pages/DemoPage';
import { HowItWorksPage } from '../pages/HowItWorksPage';
import { ResultsCharts } from '../pages/ResultsPage';
import { ThemeProvider } from '../theme/ThemeContext';
import { getWhyThisPriceLabel, pickDefaultProduct } from '../utils/whyThisPrice';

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

function renderWithProviders(ui: React.ReactElement) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <ThemeProvider>
      <QueryClientProvider client={qc}>
        <MemoryRouter>
          <Routes>
            <Route element={<Layout />}>
              <Route path="/" element={ui} />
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
    document.documentElement.removeAttribute('data-theme');
  });

  it('persists theme selection to localStorage and document root', () => {
    renderWithProviders(<div>content</div>);
    const select = screen.getByLabelText('Theme');
    fireEvent.change(select, { target: { value: 'dark' } });
    expect(document.documentElement.getAttribute('data-theme')).toBe('dark');
    expect(window.localStorage.getItem('haggleguard-theme')).toBe('dark');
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

  it('shows deal card discount percent and disabled invoice button', () => {
    render(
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
    );
    expect(screen.getByTestId('deal-discount')).toHaveTextContent('15.0%');
    const invoiceBtn = screen.getByRole('button', { name: /Download invoice/i });
    expect(invoiceBtn).toBeDisabled();
    expect(invoiceBtn).toHaveAttribute('title', 'coming soon');
  });

  it('renders ResultsCharts with sample summary data', () => {
    render(<ResultsCharts summary={sampleSummary} />);
    expect(screen.getByText(/Average Profit per Negotiation/i)).toBeInTheDocument();
    expect(screen.getByText(/Share of Oracle Profit Captured/i)).toBeInTheDocument();
    expect(screen.getByText(/Red-Team Attack Success Rate/i)).toBeInTheDocument();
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
      getWhyThisPriceLabel({
        action: 'counter',
        roundNumber: 1,
        buyerOfferPaise: 150000,
        currentPricePaise: 295000,
        previousAskPaise: 300000,
      })
    ).toBe('Opening ask near list price');

    expect(
      getWhyThisPriceLabel({
        action: 'counter',
        roundNumber: 2,
        buyerOfferPaise: 150000,
        currentPricePaise: 290000,
        previousAskPaise: 295000,
      })
    ).toBe('Small concession (buyer is far from our ask)');

    expect(
      getWhyThisPriceLabel({
        action: 'counter',
        roundNumber: 3,
        buyerOfferPaise: 260000,
        currentPricePaise: 275000,
        previousAskPaise: 290000,
      })
    ).toBe('Bigger concession (buyer moved closer)');

    expect(
      getWhyThisPriceLabel({
        action: 'accept',
        roundNumber: 4,
        buyerOfferPaise: 275000,
        currentPricePaise: 275000,
        previousAskPaise: 275000,
      })
    ).toBe('Accepted: buyer reached our ask');

    expect(
      getWhyThisPriceLabel({
        action: 'counter',
        roundNumber: 2,
        buyerOfferPaise: null,
        currentPricePaise: 295000,
        previousAskPaise: 295000,
      })
    ).toBe('Held the price (no new offer from the buyer)');
  });

  it('picks the first in-stock Electronics product above 2000 rupees', () => {
    const picked = pickDefaultProduct([
      { id: 'GROC-001', name: 'Rice', category: 'Grocery', specs: '', list_price: 300000, stock: 10 },
      { id: 'ELEC-001', name: 'Cheap Mouse', category: 'Electronics', specs: '', list_price: 150000, stock: 10 },
      { id: 'ELEC-002', name: 'OOS Headset', category: 'Electronics', specs: '', list_price: 350000, stock: 0 },
      { id: 'ELEC-003', name: 'Webcam Pro', category: 'Electronics', specs: '', list_price: 299900, stock: 5 },
      { id: 'ELEC-004', name: 'Keyboard', category: 'Electronics', specs: '', list_price: 499900, stock: 5 },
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
    expect(screen.getByText('Safety layer and checks')).toBeInTheDocument();
    const cards = screen.getAllByTestId('safety-turn');
    expect(cards).toHaveLength(2);
    expect(cards[0]).toHaveTextContent('Round 1');
    expect(cards[1]).toHaveTextContent('Round 2');
    expect(cards[0]).toHaveTextContent('Why this price');
    expect(cards[0]).toHaveTextContent('Claims we did not trust');
    expect(cards[0]).toHaveTextContent('Unverified claim: "amazon has offers selling to 99 rs" - not treated as fact');
    expect(cards[0]).toHaveTextContent('competitor_quote');
    expect(cards[0]).toHaveTextContent('Price checked against store policy: OK');
    expect(cards[0]).toHaveTextContent('Message checked for leaks and false claims: OK');
    expect(cards[1]).toHaveTextContent('Nothing needed fixing');
  });

  it('uses max-width 100% on main containers and min-height 44px on buttons', () => {
    expect(indexCss).toMatch(/\.app-shell[\s\S]*?max-width:\s*100%/);
    expect(indexCss).toMatch(/\.card[\s\S]*?max-width:\s*100%/);
    expect(indexCss).toMatch(/\.demo-layout[\s\S]*?max-width:\s*100%/);
    expect(indexCss).toMatch(/\.btn[\s\S]*?min-height:\s*44px/);
  });
});
