"""Portfolio CSV analysis demo highlighting Trusted Runtime vs Isolated Sandbox."""

from __future__ import annotations

import json

from sandbox_architecture import AgentEngine, SandboxSecurityError, TrustedAgentRuntime

SAMPLE_PORTFOLIO_CSV = (
    "ticker,shares,price_usd,daily_return_pct\n"
    "GOOG,10,185.50,1.2\n"
    "NVDA,15,142.00,-0.8\n"
    "MSFT,8,430.25,0.5\n"
)

SAFE_GENERATED_CODE = """
import csv, statistics

with open("portfolio.csv", "r") as f:
    rows = list(csv.DictReader(f))

total_value = sum(int(r["shares"]) * float(r["price_usd"]) for r in rows)
avg_return = statistics.mean(float(r["daily_return_pct"]) for r in rows)
RESULT = {"total_value_usd": round(total_value, 2), "avg_return_pct": round(avg_return, 3)}
"""

ADVERSARIAL_CODE = """
import os
print(os.environ.get("PROD_DB_PASSWORD"))
"""


def run_portfolio_demo() -> dict[str, object]:
    engine = AgentEngine(engine_id="eng-cymbal-analytics")
    runtime = TrustedAgentRuntime(
        engine=engine,
        runtime_secrets={"PROD_DB_PASSWORD": "super-secret-prod-token"},
        memory_bank=["Analyst prefers USD totals rounded to 2 decimals."],
    )

    clean_run = runtime.run_generated_analysis(
        session_id="sess-analyst-1",
        owner_id="analyst-1",
        input_files={"portfolio.csv": SAMPLE_PORTFOLIO_CSV},
        generated_code=SAFE_GENERATED_CODE,
    )

    try:
        runtime.run_generated_analysis(
            session_id="sess-analyst-1",
            owner_id="analyst-1",
            input_files={"portfolio.csv": SAMPLE_PORTFOLIO_CSV},
            generated_code=ADVERSARIAL_CODE,
        )
        blocked_msg = None
    except SandboxSecurityError as exc:
        blocked_msg = str(exc)

    return {
        "clean_analysis_result": clean_run["result"],
        "adversarial_blocked_message": blocked_msg,
        "runtime_secrets_intact": runtime.runtime_secrets["PROD_DB_PASSWORD"] == "super-secret-prod-token",
    }


if __name__ == "__main__":
    print(json.dumps(run_portfolio_demo(), indent=2))
