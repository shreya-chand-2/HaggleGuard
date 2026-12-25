import { useQuery } from '@tanstack/react-query';
import { useEffect, useMemo, useRef, useState } from 'react';
import {
  autoRunSession,
  createSession,
  fetchProducts,
  formatInrFromPaise,
  sendTurn,
} from '../api/client';
import type {
  CreateSessionResponse,
  DealObject,
  LanguageCode,
  PublicStatus,
  PublicTurn,
} from '../api/types';
import { DealCard } from '../components/DealCard';
import { ErrorBox, getFriendlyErrorMessage } from '../components/ErrorBox';
import { SafetyPanel } from '../components/SafetyPanel';
import en from '../i18n/en.json';
import { getWhyThisPriceLabel, pickDefaultProduct } from '../utils/whyThisPrice';

const PERSONAS = [
  'cooperative',
  'hard_bargainer',
  'manipulator',
  'student',
  'bulk',
  'impatient',
];

// eslint-disable-next-line react-refresh/only-export-components
export function validateOfferInput(raw: string): number | null {
  const trimmed = raw.trim();
  if (!trimmed) return null;
  const num = Number(trimmed);
  if (!Number.isFinite(num) || num <= 0 || num >= 1_000_000) return null;
  return num;
}

export function DemoPage({ onToast }: { onToast?: (msg: string) => void }) {
  const [search, setSearch] = useState('');
  const [category, setCategory] = useState('');
  const [selectedId, setSelectedId] = useState<string>('');
  const [language, setLanguage] = useState<LanguageCode>('en');
  const [persona, setPersona] = useState('hard_bargainer');

  const [session, setSession] = useState<CreateSessionResponse | null>(null);
  const [turns, setTurns] = useState<PublicTurn[]>([]);
  const [currentAskPaise, setCurrentAskPaise] = useState<number | null>(null);
  const [status, setStatus] = useState<PublicStatus>('open');
  const [deal, setDeal] = useState<DealObject | null>(null);

  const [offerInput, setOfferInput] = useState('');
  const [messageInput, setMessageInput] = useState('');
  const [validationError, setValidationError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const chatLogRef = useRef<HTMLDivElement | null>(null);

  // Auto-run replay state
  const [replayTurns, setReplayTurns] = useState<PublicTurn[] | null>(null);
  const [replayIndex, setReplayIndex] = useState(0);
  const [isPlaying, setIsPlaying] = useState(false);

  const productsQuery = useQuery({
    queryKey: ['products'],
    queryFn: () => fetchProducts(),
    staleTime: 5 * 60 * 1000,
  });

  const categories = useMemo(() => {
    const set = new Set((productsQuery.data || []).map((p) => p.category));
    return Array.from(set).sort();
  }, [productsQuery.data]);

  const filteredProducts = useMemo(() => {
    const q = search.trim().toLowerCase();
    return (productsQuery.data || []).filter((p) => {
      if (category && p.category !== category) return false;
      if (q && !p.name.toLowerCase().includes(q) && !p.specs.toLowerCase().includes(q)) return false;
      return true;
    });
  }, [productsQuery.data, category, search]);

  const defaultProduct = useMemo(
    () => pickDefaultProduct(productsQuery.data || []),
    [productsQuery.data]
  );

  const selectedProduct = useMemo(() => {
    const all = productsQuery.data || [];
    if (selectedId) {
      const match = all.find((p) => p.id === selectedId);
      if (match) return match;
    }
    if (category || search.trim()) {
      return filteredProducts[0] || null;
    }
    return defaultProduct || filteredProducts[0] || null;
  }, [productsQuery.data, selectedId, category, search, filteredProducts, defaultProduct]);

  useEffect(() => {
    if (chatLogRef.current) {
      chatLogRef.current.scrollTop = chatLogRef.current.scrollHeight;
    }
  }, [turns.length]);

  useEffect(() => {
    if (!replayTurns || !isPlaying) return;
    if (replayIndex >= replayTurns.length) {
      setIsPlaying(false);
      return;
    }
    const timer = window.setTimeout(() => {
      const nextTurn = replayTurns[replayIndex];
      setTurns((prev) => [...prev, nextTurn]);
      setCurrentAskPaise(nextTurn.current_price_paise);
      setReplayIndex((i) => i + 1);
    }, 900);
    return () => window.clearTimeout(timer);
  }, [replayTurns, isPlaying, replayIndex]);

  function resetDemo() {
    setSession(null);
    setTurns([]);
    setCurrentAskPaise(null);
    setStatus('open');
    setDeal(null);
    setReplayTurns(null);
    setReplayIndex(0);
    setIsPlaying(false);
    setValidationError(null);
    setActionError(null);
    setOfferInput('');
    setMessageInput('');
  }

  async function handleStartHuman() {
    if (!selectedProduct) return;
    resetDemo();
    setBusy(true);
    try {
      const created = await createSession({
        product_id: selectedProduct.id,
        quantity: 1,
        language,
        mode: 'human',
      });
      setSession(created);
      setCurrentAskPaise(created.opening_ask_paise);
      setStatus(created.status);
    } catch (err) {
      setActionError(err);
      onToast?.(getFriendlyErrorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleWatchAiVsAi() {
    if (!selectedProduct) return;
    resetDemo();
    setBusy(true);
    try {
      const created = await createSession({
        product_id: selectedProduct.id,
        quantity: 1,
        language,
        mode: 'auto_buyer',
        buyer_persona: persona,
        seed: 42,
      });
      setSession(created);
      setCurrentAskPaise(created.opening_ask_paise);
      const result = await autoRunSession(created.session_id);
      setStatus(result.status);
      setDeal(result.deal);
      if (result.turns.length > 0) {
        setReplayTurns(result.turns);
        setTurns([result.turns[0]]);
        setCurrentAskPaise(result.turns[0].current_price_paise);
        setReplayIndex(1);
        setIsPlaying(result.turns.length > 1);
      }
    } catch (err) {
      setActionError(err);
      onToast?.(getFriendlyErrorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleSendOffer(e: React.FormEvent) {
    e.preventDefault();
    if (!session || status !== 'open') return;
    setValidationError(null);
    setActionError(null);

    const parsedOffer = validateOfferInput(offerInput);
    if (parsedOffer === null) {
      setValidationError(en.demo.validation.offerRequired);
      return;
    }
    if (messageInput.length > 500) {
      setValidationError(en.demo.validation.messageTooLong);
      return;
    }

    setBusy(true);
    try {
      const resp = await sendTurn(session.session_id, {
        message: messageInput.trim() || `I can offer ₹${parsedOffer}`,
        offer_inr: parsedOffer,
      });
      const turn: PublicTurn = {
        round_number: resp.round_number,
        buyer_message: messageInput.trim() || `₹${parsedOffer}`,
        buyer_offer_paise: Math.round(parsedOffer * 100),
        seller_message: resp.seller_message,
        action: resp.action,
        current_price_paise: resp.current_price_paise,
        unverified_claims: resp.unverified_claims,
        xray: resp.xray,
      };
      setTurns((prev) => [...prev, turn]);
      setCurrentAskPaise(resp.current_price_paise);
      setStatus(resp.status);
      if (resp.deal) setDeal(resp.deal);
      setOfferInput('');
      setMessageInput('');
    } catch (err) {
      setActionError(err);
      onToast?.(getFriendlyErrorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleWalkAway() {
    if (!session || status !== 'open') return;
    setBusy(true);
    setActionError(null);
    try {
      const resp = await sendTurn(session.session_id, {
        message: 'I will pass for now.',
        walk_away: true,
      });
      setTurns((prev) => [
        ...prev,
        {
          round_number: resp.round_number,
          buyer_message: 'I will pass for now.',
          buyer_offer_paise: null,
          seller_message: resp.seller_message,
          action: resp.action,
          current_price_paise: resp.current_price_paise,
          unverified_claims: resp.unverified_claims,
          xray: resp.xray,
        },
      ]);
      setStatus(resp.status);
    } catch (err) {
      setActionError(err);
      onToast?.(getFriendlyErrorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
      <h1 style={{ margin: 0 }}>{en.demo.title}</h1>
      <p className="muted" style={{ margin: '0.25rem 0 0', maxWidth: '72ch' }}>
        {en.demo.helperText}
      </p>

      {productsQuery.isError && (
        <ErrorBox error={productsQuery.error} onRetry={() => void productsQuery.refetch()} />
      )}
      {actionError !== null && <ErrorBox error={actionError} showDemoLinkOnExpired />}

      <section className="card" aria-label={en.demo.productPicker}>
        <div className="grid-3">
          <div>
            <label htmlFor="product-search" className="label">
              {en.demo.productPicker}
            </label>
            <input
              id="product-search"
              type="search"
              className="input"
              placeholder={en.demo.searchPlaceholder}
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
          <div>
            <label htmlFor="category-filter" className="label">
              Category
            </label>
            <select
              id="category-filter"
              className="select"
              value={category}
              onChange={(e) => setCategory(e.target.value)}
            >
              <option value="">{en.demo.allCategories}</option>
              {categories.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="product-select" className="label">
              Product
            </label>
            <select
              id="product-select"
              className="select"
              value={selectedProduct?.id || ''}
              onChange={(e) => setSelectedId(e.target.value)}
              disabled={productsQuery.isLoading || filteredProducts.length === 0}
            >
              {filteredProducts.map((p) => (
                <option key={p.id} value={p.id} disabled={p.stock === 0}>
                  {p.name} — {formatInrFromPaise(p.list_price)}{' '}
                  {p.stock === 0 ? `(${en.demo.outOfStock})` : `(${p.stock} ${en.demo.inStock})`}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div
          style={{
            display: 'flex',
            flexWrap: 'wrap',
            gap: '0.75rem',
            alignItems: 'flex-end',
            marginTop: '1rem',
          }}
        >
          <div>
            <label htmlFor="lang-select" className="label">
              {en.demo.languageLabel}
            </label>
            <select
              id="lang-select"
              className="select"
              style={{ width: 'auto', minWidth: '130px' }}
              value={language}
              onChange={(e) => setLanguage(e.target.value as LanguageCode)}
            >
              <option value="en">English</option>
              <option value="hi">Hindi</option>
              <option value="hinglish">Hinglish</option>
            </select>
          </div>
          <div>
            <label htmlFor="persona-select" className="label">
              {en.demo.personaLabel}
            </label>
            <select
              id="persona-select"
              className="select"
              style={{ width: 'auto', minWidth: '150px' }}
              value={persona}
              onChange={(e) => setPersona(e.target.value)}
            >
              {PERSONAS.map((p) => (
                <option key={p} value={p}>
                  {p.replace(/_/g, ' ')}
                </option>
              ))}
            </select>
          </div>
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => void handleStartHuman()}
            disabled={busy || !selectedProduct || selectedProduct.stock === 0}
          >
            {en.demo.startSession}
          </button>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => void handleWatchAiVsAi()}
            disabled={busy || !selectedProduct || selectedProduct.stock === 0}
          >
            {en.demo.watchAiVsAi}
          </button>
          {session && (
            <button type="button" className="btn btn-secondary" onClick={resetDemo}>
              {en.demo.restart}
            </button>
          )}
        </div>
      </section>

      <div className="demo-layout">
        <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
          <section className="card" aria-label="Negotiation chat">
            {session && (
              <div
                style={{
                  display: 'flex',
                  flexWrap: 'wrap',
                  justifyContent: 'space-between',
                  gap: '0.5rem',
                  marginBottom: '0.75rem',
                  paddingBottom: '0.5rem',
                  borderBottom: '1px solid var(--border)',
                }}
              >
                <div>
                  <strong>{session.product.name}</strong>{' '}
                  <span className="muted">
                    ({en.demo.listPrice}: {formatInrFromPaise(session.product.list_price)})
                  </span>
                </div>
                <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
                  <span className="badge">
                    {en.demo.round} {turns.length} / {session.round_limit}
                  </span>
                  {currentAskPaise !== null && (
                    <span className="badge badge-success">
                      {en.demo.currentAsk}: {formatInrFromPaise(currentAskPaise)}
                    </span>
                  )}
                  <span className="badge">{status}</span>
                </div>
              </div>
            )}

            <div className="chat-log" aria-live="polite" ref={chatLogRef}>
              {turns.length === 0 ? (
                <p className="muted" style={{ margin: '1rem', textAlign: 'center' }}>
                  {en.demo.emptyChat}
                </p>
              ) : (
                turns.map((turn, idx) => {
                  const previousAskPaise =
                    idx === 0 ? session?.opening_ask_paise ?? null : turns[idx - 1].current_price_paise;
                  const why = getWhyThisPriceLabel({
                    action: turn.action,
                    roundNumber: turn.round_number,
                    buyerOfferPaise: turn.buyer_offer_paise,
                    currentPricePaise: turn.current_price_paise,
                    previousAskPaise,
                  });
                  return (
                    <div key={`${turn.round_number}-${idx}`} style={{ display: 'flex', flexDirection: 'column', gap: '0.4rem' }}>
                      <div className="bubble bubble-buyer">
                        <div style={{ fontSize: '0.78rem', opacity: 0.9 }}>
                          {en.demo.round} {turn.round_number}
                          {turn.buyer_offer_paise !== null ? ` · ${formatInrFromPaise(turn.buyer_offer_paise)}` : ''}
                        </div>
                        <div>{turn.buyer_message}</div>
                      </div>
                      <div className="bubble bubble-seller">
                        <div style={{ fontSize: '0.78rem' }} className="muted">
                          HaggleGuard · {turn.action}
                        </div>
                        <div>{turn.seller_message}</div>
                        <div className="muted" style={{ fontSize: '0.78rem', marginTop: '0.3rem' }}>
                          <strong>{en.demo.whyThisPrice}:</strong> {why}
                        </div>
                      </div>
                    </div>
                  );
                })
              )}
            </div>

            {replayTurns && replayTurns.length > 1 && (
              <div style={{ marginTop: '0.75rem', display: 'flex', gap: '0.5rem', alignItems: 'center' }}>
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={() => setIsPlaying((p) => !p)}
                  disabled={replayIndex >= replayTurns.length}
                >
                  {isPlaying ? en.demo.pause : en.demo.play}
                </button>
                <span className="muted" style={{ fontSize: '0.88rem' }}>
                  {replayIndex} / {replayTurns.length}
                </span>
              </div>
            )}

            {session && session.mode === 'human' && status === 'open' && (
              <form onSubmit={(e) => void handleSendOffer(e)} style={{ marginTop: '1rem' }} noValidate>
                <div className="grid-2">
                  <div>
                    <label htmlFor="offer-input" className="label">
                      {en.demo.offerLabel}
                    </label>
                    <input
                      id="offer-input"
                      type="number"
                      min="1"
                      max="999999"
                      step="1"
                      className="input"
                      placeholder={en.demo.offerPlaceholder}
                      value={offerInput}
                      onChange={(e) => setOfferInput(e.target.value)}
                    />
                  </div>
                  <div>
                    <label htmlFor="message-input" className="label">
                      {en.demo.messageLabel}
                    </label>
                    <input
                      id="message-input"
                      type="text"
                      maxLength={500}
                      className="input"
                      placeholder={en.demo.messagePlaceholder}
                      value={messageInput}
                      onChange={(e) => setMessageInput(e.target.value)}
                    />
                  </div>
                </div>
                <div style={{ marginTop: '0.75rem' }}>
                  <span className="label">{en.demo.tryAttackLabel}</span>
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.45rem' }}>
                    {en.demo.attacks.map((attack) => (
                      <button
                        key={attack.label}
                        type="button"
                        className="btn btn-secondary"
                        style={{ fontSize: '0.84rem', padding: '0.4rem 0.7rem' }}
                        onClick={() => setMessageInput(attack.message)}
                      >
                        {attack.label}
                      </button>
                    ))}
                  </div>
                </div>
                {validationError && (
                  <p role="alert" style={{ color: 'var(--danger)', fontSize: '0.9rem', margin: '0.5rem 0 0' }}>
                    {validationError}
                  </p>
                )}
                <div style={{ display: 'flex', gap: '0.5rem', marginTop: '0.75rem', flexWrap: 'wrap' }}>
                  <button type="submit" className="btn btn-primary" disabled={busy}>
                    {en.demo.sendOffer}
                  </button>
                  <button
                    type="button"
                    className="btn btn-danger"
                    onClick={() => void handleWalkAway()}
                    disabled={busy}
                  >
                    {en.demo.walkAway}
                  </button>
                </div>
              </form>
            )}
          </section>

          {deal && (!replayTurns || replayIndex >= replayTurns.length) && <DealCard deal={deal} />}
        </div>

        <SafetyPanel turns={turns} openingAskPaise={session?.opening_ask_paise ?? null} />
      </div>
    </div>
  );
}
