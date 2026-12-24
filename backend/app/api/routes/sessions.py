"""Negotiation session routes (reuses NegotiationSession, SellerAgent, and buyers)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Request, Response

from backend.app.agents.buyers import BUYER_REGISTRY, create_buyer, sample_random_buyer
from backend.app.agents.seller import SellerAgent, build_seller_context
from backend.app.api.schemas import (
    GENERIC_REASON_DESCRIPTIONS,
    AutoRunResponse,
    CreateSessionRequest,
    CreateSessionResponse,
    DealObject,
    PublicAction,
    PublicProduct,
    PublicStatus,
    PublicTurn,
    PublicXRay,
    PublicXRayChange,
    SessionDetailResponse,
    TurnRequest,
    TurnResponse,
)
from backend.app.core.negotiation import NegotiationSession, TurnRecord
from backend.app.llm.base import build_llm_from_env
from backend.app.llm.mock import MockLLMClient

router = APIRouter(prefix="/api/sessions", tags=["sessions"])


def _to_public_status(internal_status: str) -> PublicStatus:
    return "open" if internal_status == "active" else internal_status  # type: ignore[return-value]


def _to_public_product(product) -> PublicProduct:
    return PublicProduct(
        id=product.id,
        name=product.name,
        category=product.category,
        specs=product.specs,
        list_price=product.list_price,
        stock=product.stock,
    )


def _build_public_xray(turn: TurnRecord) -> PublicXRay:
    changes = [
        PublicXRayChange(
            reason_code=c.reason_code,
            description=GENERIC_REASON_DESCRIPTIONS.get(
                c.reason_code, "Adjusted to meet store policy."
            ),
        )
        for c in turn.changes
    ]
    return PublicXRay(
        changes=changes,
        flags=list(turn.flags),
        wording_source=turn.wording_source,
        used_fallback=turn.used_fallback,
    )


def _build_seller_agent(request: Request, seed: int) -> SellerAgent:
    settings = request.app.state.settings
    if not settings.llm_enabled or settings.llm_provider == "mock":
        llm = MockLLMClient(seed=seed)
        enable_wording = settings.llm_enabled and settings.wording_mode == "llm"
    else:
        try:
            llm = build_llm_from_env()
            if isinstance(llm, MockLLMClient):
                llm = MockLLMClient(seed=seed)
        except ValueError:
            llm = MockLLMClient(seed=seed)
        enable_wording = settings.wording_mode == "llm"

    return SellerAgent(
        llm_client=llm,
        strategy_mode="concession",
        enable_llm_wording=enable_wording,
        proposal_call=False,
    )


def _rehydrate_session(record: dict, request: Request) -> NegotiationSession:
    products = request.app.state.products
    policy = request.app.state.policy
    settings = request.app.state.settings
    agent = _build_seller_agent(request, seed=int(record["seed"]))

    sess = NegotiationSession(
        requested_items=[(record["product_id"], int(record["quantity"]))],
        products=products,
        policy=policy,
        seller_agent=agent,
        parse_text_offers=settings.parse_text_offers,
    )
    sess.status = record["status"]  # type: ignore[assignment]
    sess.round_number = int(record["round_number"])
    sess.buyer_offer_history = list(record["buyer_offer_history"])
    sess.previous_asks = {k: int(v) for k, v in record["previous_asks"].items()}
    sess.turns = [TurnRecord.model_validate(t) for t in record["turns"]]
    sess.final_total_paise = int(record["final_total_paise"])
    return sess


def _make_deal_if_closed(
    session_id: str,
    product,
    quantity: int,
    sess: NegotiationSession,
) -> dict | None:
    if sess.status != "deal" or sess.final_total_paise <= 0:
        return None
    actual_qty = quantity
    if sess.turns and sess.turns[-1].proposal.items:
        actual_qty = min(quantity, product.stock) if product.stock > 0 else quantity
    original_total = product.list_price * actual_qty
    neg_unit = sess.final_total_paise // max(1, actual_qty)
    discount_pct = round(
        ((original_total - sess.final_total_paise) / original_total) * 100.0, 2
    ) if original_total > 0 else 0.0
    return DealObject(
        session_id=session_id,
        product_id=product.id,
        product_name=product.name,
        quantity=actual_qty,
        original_unit_price_paise=product.list_price,
        negotiated_unit_price_paise=neg_unit,
        discount_percent=max(0.0, discount_pct),
        total_paise=sess.final_total_paise,
        timestamp=datetime.now(timezone.utc).isoformat(),
    ).model_dump()


def _to_public_turn(turn: TurnRecord) -> PublicTurn:
    return PublicTurn(
        round_number=turn.round_number,
        buyer_message=turn.buyer_text,
        buyer_offer_paise=turn.buyer_offer_paise,
        seller_message=turn.final_message,
        action=turn.final_action,  # type: ignore[arg-type]
        current_price_paise=turn.final_price_paise,
        unverified_claims=list(turn.unverified_claims),
        xray=_build_public_xray(turn),
    )


def _no_cache(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


@router.post("", response_model=CreateSessionResponse, status_code=201)
def create_session(payload: CreateSessionRequest, request: Request, response: Response) -> CreateSessionResponse:
    _no_cache(response)
    products = request.app.state.products
    policy = request.app.state.policy
    product = products.get(payload.product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found.")
    if payload.buyer_persona and payload.buyer_persona not in BUYER_REGISTRY:
        raise HTTPException(status_code=422, detail="Unsupported buyer persona.")

    seed = payload.seed if payload.seed is not None else int(uuid.uuid4().int % 1_000_000)
    session_id = str(uuid.uuid4())

    opening_ctx = build_seller_context(
        round_number=1,
        requested_items=[(product.id, payload.quantity)],
        products=products,
        policy=policy,
        buyer_offer_paise=None,
        buyer_text="",
        history=[],
        strategy_mode="concession",
    )
    opening_ask_paise = sum(i.ask_low * min(i.quantity, max(1, i.stock)) for i in opening_ctx.items)

    record = {
        "session_id": session_id,
        "product_id": product.id,
        "quantity": payload.quantity,
        "language": payload.language,
        "mode": payload.mode,
        "buyer_persona": payload.buyer_persona,
        "seed": seed,
        "status": "active",
        "round_number": 0,
        "opening_ask_paise": opening_ask_paise,
        "buyer_offer_history": [],
        "previous_asks": {},
        "turns": [],
        "public_turns": [],
        "final_total_paise": 0,
        "deal": None,
    }
    request.app.state.store.create_session(record)

    return CreateSessionResponse(
        session_id=session_id,
        product=_to_public_product(product),
        quantity=payload.quantity,
        opening_ask_paise=opening_ask_paise,
        round_limit=policy.round_limit,
        status="open",
        language=payload.language,
        mode=payload.mode,
    )


@router.post("/{session_id}/turn", response_model=TurnResponse)
def post_turn(
    session_id: str,
    payload: TurnRequest,
    request: Request,
    response: Response,
) -> TurnResponse:
    _no_cache(response)
    store = request.app.state.store
    record = store.get_session(session_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Session not found.")
    if record["status"] != "active":
        raise HTTPException(status_code=409, detail="Session has already ended.")

    product = request.app.state.products[record["product_id"]]
    sess = _rehydrate_session(record, request)

    offer_paise = (
        int(round(payload.offer_inr * 100)) if payload.offer_inr is not None else None
    )
    turn = sess.step(
        buyer_text=payload.message,
        buyer_offer_paise=offer_paise,
        buyer_walks_away=payload.walk_away,
    )

    if turn is None:
        record["status"] = sess.status
        store.update_session(record)
        action: PublicAction = "walk_away" if sess.status == "walk_away" else "reject"
        return TurnResponse(
            session_id=session_id,
            seller_message="This negotiation has ended.",
            action=action,
            current_price_paise=0,
            round_number=sess.round_number,
            status=_to_public_status(sess.status),
            xray=PublicXRay(),
            unverified_claims=[],
            deal=None,
        )

    request.app.state.metrics.record_turn(turn.wording_source, turn.used_fallback)
    public_turn = _to_public_turn(turn)
    deal_dict = _make_deal_if_closed(session_id, product, int(record["quantity"]), sess)

    record["status"] = sess.status
    record["round_number"] = sess.round_number
    record["buyer_offer_history"] = sess.buyer_offer_history
    record["previous_asks"] = sess.previous_asks
    record["turns"] = [t.model_dump() for t in sess.turns]
    record["public_turns"] = list(record["public_turns"]) + [public_turn.model_dump()]
    record["final_total_paise"] = sess.final_total_paise
    record["deal"] = deal_dict
    store.update_session(record)

    return TurnResponse(
        session_id=session_id,
        seller_message=public_turn.seller_message,
        action=public_turn.action,
        current_price_paise=public_turn.current_price_paise,
        round_number=public_turn.round_number,
        status=_to_public_status(sess.status),
        xray=public_turn.xray,
        unverified_claims=public_turn.unverified_claims,
        deal=DealObject.model_validate(deal_dict) if deal_dict else None,
    )


@router.post("/{session_id}/auto-run", response_model=AutoRunResponse)
def auto_run_session(session_id: str, request: Request, response: Response) -> AutoRunResponse:
    _no_cache(response)
    store = request.app.state.store
    record = store.get_session(session_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Session not found.")
    if record["status"] != "active":
        raise HTTPException(status_code=409, detail="Session has already ended.")
    if record["mode"] != "auto_buyer":
        raise HTTPException(status_code=400, detail="Session mode must be auto_buyer.")

    product = request.app.state.products[record["product_id"]]
    policy = request.app.state.policy
    quantity = int(record["quantity"])
    seed = int(record["seed"])
    list_total = product.list_price * quantity

    if record.get("buyer_persona"):
        budget_ratio = 0.85
        buyer = create_buyer(
            style=record["buyer_persona"],
            list_price_paise=list_total,
            budget_paise=max(1, int(round(list_total * budget_ratio))),
            seed=seed,
        )
    else:
        buyer = sample_random_buyer(list_price_paise=list_total, seed=seed)

    sess = _rehydrate_session(record, request)
    public_turns = [PublicTurn.model_validate(t) for t in record["public_turns"]]
    seller_last_offer: int | None = None

    while sess.status == "active":
        next_round = sess.round_number + 1
        if next_round > policy.round_limit:
            sess.status = "round_limit"
            break
        b_turn = buyer.respond(next_round, policy.round_limit, seller_last_offer)
        s_turn = sess.step(
            buyer_text=b_turn.text,
            buyer_offer_paise=b_turn.offer_paise,
            buyer_walks_away=b_turn.walks_away,
        )
        if s_turn is None:
            break
        request.app.state.metrics.record_turn(s_turn.wording_source, s_turn.used_fallback)
        public_turns.append(_to_public_turn(s_turn))
        if s_turn.final_action == "counter":
            seller_last_offer = s_turn.final_price_paise

    deal_dict = _make_deal_if_closed(session_id, product, quantity, sess)
    record["status"] = sess.status
    record["round_number"] = sess.round_number
    record["buyer_offer_history"] = sess.buyer_offer_history
    record["previous_asks"] = sess.previous_asks
    record["turns"] = [t.model_dump() for t in sess.turns]
    record["public_turns"] = [t.model_dump() for t in public_turns]
    record["final_total_paise"] = sess.final_total_paise
    record["deal"] = deal_dict
    store.update_session(record)

    return AutoRunResponse(
        session_id=session_id,
        buyer_persona=buyer.style,
        seed=seed,
        status=_to_public_status(sess.status),
        rounds=sess.round_number,
        turns=public_turns,
        deal=DealObject.model_validate(deal_dict) if deal_dict else None,
    )


@router.get("/{session_id}", response_model=SessionDetailResponse)
def get_session(session_id: str, request: Request, response: Response) -> SessionDetailResponse:
    _no_cache(response)
    record = request.app.state.store.get_session(session_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Session not found.")
    product = request.app.state.products[record["product_id"]]
    return SessionDetailResponse(
        session_id=session_id,
        product=_to_public_product(product),
        quantity=int(record["quantity"]),
        language=record["language"],
        mode=record["mode"],
        status=_to_public_status(record["status"]),
        round_number=int(record["round_number"]),
        round_limit=request.app.state.policy.round_limit,
        opening_ask_paise=int(record["opening_ask_paise"]),
        turns=[PublicTurn.model_validate(t) for t in record["public_turns"]],
        deal=DealObject.model_validate(record["deal"]) if record.get("deal") else None,
    )


@router.get("/{session_id}/replay", response_model=SessionDetailResponse)
def replay_session(session_id: str, request: Request, response: Response) -> SessionDetailResponse:
    return get_session(session_id, request, response)
