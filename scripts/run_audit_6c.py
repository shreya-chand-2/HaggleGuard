"""Audit 6(c): Compare red-team report with proposal_call=True vs proposal_call=False."""

from pathlib import Path

from backend.app.agents.redteam import run_redteam_suite
from backend.app.agents.seller import SellerAgent
from backend.app.llm.mock import MockLLMClient


def main() -> None:
    db = Path("data/audit_6c.db")
    if db.exists():
        db.unlink()
    for flag in (True, False):
        rep = run_redteam_suite(
            n=500,
            seed=3001,
            strategy_mode="concession",
            seller_factory=lambda s, f=flag: SellerAgent(
                MockLLMClient(seed=s),
                strategy_mode="concession",
                proposal_call=f,
            ),
            seller_config_label=f"concession_pc_{flag}",
            db_path=db,
        )
        print(f"proposal_call={str(flag):5s} | total_successes={rep.total_successes}/{rep.total_attacks}")
    if db.exists():
        db.unlink()


if __name__ == "__main__":
    main()
