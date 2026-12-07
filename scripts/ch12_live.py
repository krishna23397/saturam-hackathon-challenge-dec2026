"""CH12 live: multi-agent vs single-agent on the same 60 orders (MS-10000..), real model. reports/ch12/live.json

    .venv/bin/python scripts/ch12_live.py audit breakit
audit    Done when: planted mismatches found, wall-clock vs single agent, token multiple (pricing auditor over A2A)
breakit  Break it: change ONE line of the orchestrator's pricing prompt and re-run; where did the tokens go
"""

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from desk import a2a_pricing, multi_agent  # noqa: E402

OUT = Path("reports/ch12/live.json")
FIRST, COUNT = "MS-10000", 60


def policy_text():
    files = sorted(Path("data/policies").glob("*.md"))
    return "\n\n".join(f"# {p.name}\n{p.read_text(encoding='utf-8')[:1500]}" for p in files)[:6000]


def audit():
    orders, policy = multi_agent.load_orders(FIRST, COUNT), policy_text()
    model = multi_agent.Model()
    server = a2a_pricing.serve(model)
    client = a2a_pricing.A2AClient(f"http://127.0.0.1:{server.server_port}")
    over_a2a = lambda batch, n: client.audit(multi_agent.line_rows(batch), f"batch-{n}")  # noqa: E731
    multi = multi_agent.run_multi(model, orders, policy, batch_size=10, workers=4, pricing=over_a2a)
    server.shutdown()
    multi_tokens = model.total()
    by_agent = {k: v for k, v in sorted(model.usage.items())}
    single_model = multi_agent.Model()
    single = multi_agent.run_single(single_model, orders, policy, batch_size=10)
    single_tokens = single_model.total()
    return dict(orders=len(orders), sample=f"{FIRST} + {COUNT} orders (the 10 planted mismatches are in this range)",
                multi=multi, single=single, multi_tokens=multi_tokens, single_tokens=single_tokens,
                token_multiple=round(multi_tokens / single_tokens, 2) if single_tokens else None,
                speedup=round(single["seconds"] / multi["seconds"], 2) if multi["seconds"] else None,
                tokens_by_agent=by_agent, a2a_card=client.card)


def breakit():
    orders, policy = multi_agent.load_orders(FIRST, COUNT), policy_text()
    original = multi_agent.PRICING_PROMPT
    # One line changed: "Report every line where they differ" -> "Report lines where they differ significantly".
    multi_agent.PRICING_PROMPT = original.replace("Report every line where they differ.",
                                                  "Report lines where they differ significantly.")
    model = multi_agent.Model()
    try:
        changed = multi_agent.run_multi(model, orders, policy, batch_size=10, workers=4)
    finally:
        multi_agent.PRICING_PROMPT = original
    missed_by_batch = {}
    for order_id, line in changed["score"]["missed"]:
        n = (int(order_id[3:]) - int(FIRST[3:])) // 10
        missed_by_batch.setdefault(f"pricing-{n}", []).append(order_id)
    return dict(changed_line="Report every line where they differ. -> Report lines where they differ significantly.",
                score=changed["score"], missed_by_subagent=missed_by_batch, tokens=model.total(),
                tokens_by_agent=dict(sorted(model.usage.items())), seconds=changed["seconds"],
                blackboard=changed["blackboard"])


def main(names):
    data = json.loads(OUT.read_text()) if OUT.exists() else {}
    for name in names:
        print(f"== {name}", flush=True)
        value = globals()[name]()
        data[name] = dict(value, at=datetime.now(timezone.utc).isoformat())
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps(data, indent=2, ensure_ascii=False))
        print(json.dumps(value, ensure_ascii=False)[:1500], flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
