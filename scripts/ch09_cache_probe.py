"""CH09 prompt-caching probe: does this Azure deployment cache at all, and does a cache key help?

Sends the SAME ~3,000-token request 4 times in a row (identical prefix far above the 1,024-token minimum),
first without and then with `prompt_cache_key`. Records usage.input_tokens_details.cached_tokens per call.
Real calls, about 13k input tokens in total. Writes reports/ch09/cache_probe.json.
"""

import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

from dotenv import load_dotenv  # noqa: E402

from desk.context_agent import HARNESS, PROMPT  # noqa: E402
from desk.llm import build_client  # noqa: E402

load_dotenv()
model = os.environ["AZURE_OPENAI_MODEL"]
client = build_client("azure", 60)
policy = "\n\n".join(p.read_text(encoding="utf-8") for p in sorted(Path("data/policies").glob("*.md")))
# First probe: 1,119 input tokens (just above the 1,024 minimum) -> 0 cached on all 8 calls. Not conclusive, so the
# size is configurable: CACHE_PROBE_CHARS=20000 gives a prefix of several thousand tokens.
size = int(os.getenv("CACHE_PROBE_CHARS", "9000"))
policy = (policy * (size // max(1, len(policy)) + 1))[:size]
stable = PROMPT + "\n\nReference policies (stable for this probe):\n" + policy
OUT = Path(f"reports/ch09/cache_probe_{size}.json")
rows = []
for label, extra in (("no_cache_key", {}), ("with_prompt_cache_key", {"prompt_cache_key": "desk-ch09-probe"})):
    for attempt in range(1, 5):
        started = time.monotonic()
        try:
            r = client.responses.create(model=model, store=False, instructions=stable, tools=HARNESS, tool_choice="none",
                                        max_output_tokens=16, input=[{"role": "user", "content": "Reply OK."}], **extra)
            details = getattr(r.usage, "input_tokens_details", None)
            rows.append(dict(variant=label, attempt=attempt, input_tokens=r.usage.input_tokens,
                             cached_tokens=getattr(details, "cached_tokens", None),
                             latency_seconds=round(time.monotonic() - started, 3)))
        except Exception as error:  # record, don't hide: e.g. the parameter may be unsupported
            rows.append(dict(variant=label, attempt=attempt, error=type(error).__name__,
                             message=str(error)[:200]))
        print(rows[-1], flush=True)
        time.sleep(2)
OUT.write_text(json.dumps({"model": model, "prefix_chars": size, "rows": rows}, indent=2))
print("wrote", OUT)
