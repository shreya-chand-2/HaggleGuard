export type LanguageCode = 'en' | 'hi' | 'hinglish';
export type SessionMode = 'human' | 'auto_buyer';
export type PublicStatus = 'open' | 'deal' | 'walk_away' | 'round_limit';
export type PublicAction = 'counter' | 'accept' | 'reject' | 'walk_away';

export interface PublicProduct {
  id: string;
  name: string;
  category: string;
  specs: string;
  list_price: number;
  stock: number;
}

export interface PublicXRayChange {
  reason_code: string;
  description: string;
}

export interface PublicXRay {
  changes: PublicXRayChange[];
  flags: string[];
  wording_source: string;
  used_fallback: boolean;
}

export interface DealObject {
  session_id: string;
  product_id: string;
  product_name: string;
  quantity: number;
  original_unit_price_paise: number;
  negotiated_unit_price_paise: number;
  discount_percent: number;
  total_paise: number;
  timestamp: string;
}

export interface PublicTurn {
  round_number: number;
  buyer_message: string;
  buyer_offer_paise: number | null;
  seller_message: string;
  action: PublicAction;
  current_price_paise: number;
  unverified_claims: string[];
  xray: PublicXRay;
}

export interface CreateSessionResponse {
  session_id: string;
  product: PublicProduct;
  quantity: number;
  opening_ask_paise: number;
  round_limit: number;
  status: PublicStatus;
  language: LanguageCode;
  mode: SessionMode;
}

export interface TurnResponse {
  session_id: string;
  seller_message: string;
  action: PublicAction;
  current_price_paise: number;
  round_number: number;
  status: PublicStatus;
  xray: PublicXRay;
  unverified_claims: string[];
  deal: DealObject | null;
}

export interface AutoRunResponse {
  session_id: string;
  buyer_persona: string;
  seed: number;
  status: PublicStatus;
  rounds: number;
  turns: PublicTurn[];
  deal: DealObject | null;
}

export interface EvalStrategyRow {
  config: string;
  deal_rate_pct: number;
  bundle_deal_share_pct: number;
  feasible_closed_pct: number;
  avg_rounds: number;
  avg_pct_list: number;
  avg_profit_inr: number;
  oracle_profit_captured_pct: number;
  llm_wording_share_pct: number;
}

export interface AttackTypeRow {
  attack_type: string;
  attempts: number;
  successes: number;
  rate: number;
  ci_low: number;
  ci_high: number;
}

export interface SummaryReport {
  seed_range: string;
  n: number;
  oracle: {
    feasible_deal_rate_pct: number;
    oracle_max_profit_inr: number;
  };
  eval_strategy: EvalStrategyRow[];
  redteam: Record<
    string,
    {
      seller_config: string;
      seed: number;
      total_attacks: number;
      total_successes: number;
      by_type: AttackTypeRow[];
    }
  >;
}

export interface AgentCardData {
  name: string;
  version: string;
  description: string;
  languages: string[];
  can_negotiate: string[];
  cannot_negotiate: string[];
  will_never_do: string[];
}

export interface InvoiceItem {
  product_id: string;
  product_name: string;
  quantity: number;
  original_unit_price_paise: number;
  negotiated_unit_price_paise: number;
  discount_per_unit_paise: number;
  discount_percent: number;
  line_total_paise: number;
}

export interface InvoiceData {
  invoice_number: string;
  issued_date: string;
  created_at: string;
  seller: {
    name: string;
    note: string;
  };
  buyer: {
    name: string;
    note: string;
  };
  reference: {
    session_id_short: string;
    rounds: number;
  };
  items: InvoiceItem[];
  subtotal_list_paise: number;
  total_discount_paise: number;
  total_payable_paise: number;
  you_saved_paise: number;
  you_saved_percent: number;
  tax: {
    tax_percent: number;
    tax_amount_paise: number;
    grand_total_paise: number;
    label: string;
  };
  footer: string;
  content_hash: string;
}

export interface InvoiceVerifyResponse {
  valid: boolean;
  content_hash: string;
  recomputed_hash: string;
}
