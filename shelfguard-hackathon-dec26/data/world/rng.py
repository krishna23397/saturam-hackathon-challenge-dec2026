"""Named, seeded random streams (spec 01 design step 1).

Each part of the generator draws from its own stream, derived from (seed, attempt, name). Adding a draw in
one part never changes another part's numbers, and the same seed always gives the same world.
"""

from __future__ import annotations

import hashlib
import random


class Streams:
    def __init__(self, seed: int, attempt: int = 0) -> None:
        self.seed = seed
        self.attempt = attempt

    def get(self, name: str) -> random.Random:
        digest = hashlib.sha256(f"{self.seed}|{self.attempt}|{name}".encode()).digest()
        return random.Random(int.from_bytes(digest[:8], "big"))


class PlanError(RuntimeError):
    """The seeded world cannot satisfy a planting constraint; the generator retries with a new attempt."""
