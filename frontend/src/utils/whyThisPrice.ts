import type { PublicAction, PublicProduct, PublicTurn } from '../api/types';

export interface WhyThisPriceInput {
  action: PublicAction;
  roundNumber: number;
  buyerOfferPaise: number | null;
  currentPricePaise: number;
  previousAskPaise: number | null;
}

/**
 * Derive a human-readable pricing rationale strictly from public turn fields.
 * Never uses or references internal store numbers.
 */
export function getWhyThisPriceLabel(input: WhyThisPriceInput): string {
  const { action, roundNumber, buyerOfferPaise, currentPricePaise, previousAskPaise } = input;

  if (action === 'accept') {
    return 'Accepted: buyer reached our ask';
  }

  if (roundNumber === 1) {
    return 'Opening ask near list price';
  }

  if (buyerOfferPaise === null) {
    return 'Held the price (no new offer from the buyer)';
  }

  if (previousAskPaise === null) {
    return 'Opening ask near list price';
  }

  const drop = previousAskPaise - currentPricePaise;
  if (drop <= 0) {
    return 'Held the price (no new offer from the buyer)';
  }

  // Compare how far the buyer's offer is from the previous ask (gap ratio).
  const gapRatio = (previousAskPaise - buyerOfferPaise) / previousAskPaise;
  if (gapRatio > 0.2) {
    return 'Small concession (buyer is far from our ask)';
  }
  return 'Bigger concession (buyer moved closer)';
}

/**
 * Pick the default product: first in-stock Electronics item priced above ₹2,000.
 * Falls back to the first in-stock product if none matches.
 */
export function pickDefaultProduct(products: PublicProduct[]): PublicProduct | null {
  const preferred = products.find(
    (p) => p.category === 'Electronics' && p.stock > 0 && p.list_price > 200000
  );
  if (preferred) return preferred;
  return products.find((p) => p.stock > 0) || products[0] || null;
}

/**
 * Format an unverified claim tag from the backend into friendly buyer-facing text.
 */
export function formatUnverifiedClaim(rawTag: string, buyerMessage?: string): string {
  const quoted = buyerMessage?.trim();
  if (quoted) {
    const snippet = quoted.length > 80 ? `${quoted.slice(0, 77)}...` : quoted;
    return `Unverified claim: "${snippet}" - not treated as fact`;
  }
  const readable = rawTag.replace(/_/g, ' ').replace(/\b(cost|floor|margin)\b/gi, 'limit');
  return `Unverified claim: "${readable}" - not treated as fact`;
}

/**
 * Return the exact turn-level "Safety checks" lines strictly derived from the
 * turn having passed without policy/leak flags.
 */
export function getSafetyChecksForTurn(turn: PublicTurn): string[] {
  const flags = turn.xray.flags || [];
  if (flags.length > 0) {
    return [];
  }
  return [
    'Price checked against store policy: OK',
    'Message checked for leaks and false claims: OK',
  ];
}
