"""MDM: retailers, stores, clusters, products and assortments (spec 01 task 1.4, DF-R3).

All prices are INR. Names are fictional and checked against a blocklist of real retailers and brands.
"""

from __future__ import annotations

import random
import re
from dataclasses import dataclass, field
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from data.config import GeneratorConfig
from data.world.rng import PlanError, Streams

NAMES_PATH = Path(__file__).parents[1] / "templates" / "names.yaml"


@dataclass(frozen=True)
class Retailer:
    retailer_id: str
    name: str


@dataclass(frozen=True)
class Store:
    store_id: str
    retailer_id: str
    region: str
    cluster: str


@dataclass(frozen=True)
class Product:
    product_id: str
    brand: str
    category: str
    list_price: Decimal  # INR
    demand: float  # typical units per store per day


@dataclass
class MasterData:
    retailers: list[Retailer]
    stores: list[Store]
    products: list[Product]
    clusters: dict[str, list[str]]
    stores_by_retailer: dict[str, list[str]]
    store_retailer: dict[str, str]
    products_by_category: dict[str, list[str]]
    assortments: dict[str, set[str]] = field(default_factory=dict)

    @property
    def product_by_id(self) -> dict[str, Product]:
        return {p.product_id: p for p in self.products}


@lru_cache(maxsize=1)
def load_names(path: Path = NAMES_PATH) -> dict[str, Any]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("names.yaml must be a mapping")
    return data


def blocklisted(text: str, blocklist: list[str]) -> list[str]:
    """Real names found in `text` (case-insensitive, whole words)."""
    return [
        name
        for name in blocklist
        if re.search(rf"(?<![A-Za-z]){re.escape(name)}(?![A-Za-z])", text, re.IGNORECASE)
    ]


def _split(total: int, parts: int, minimum: int, rng: random.Random) -> list[int]:
    if parts * minimum > total:
        raise PlanError(f"cannot split {total} into {parts} parts of at least {minimum}")
    sizes = [minimum] * parts
    weights = [rng.uniform(0.7, 1.3) for _ in range(parts)]
    spare = total - parts * minimum
    shares = [int(spare * w / sum(weights)) for w in weights]
    for i, share in enumerate(shares):
        sizes[i] += share
    for _ in range(total - sum(sizes)):
        sizes[rng.randrange(parts)] += 1
    return sizes


def _price(low: int, high: int, rng: random.Random) -> Decimal:
    value = rng.randint(low, high)
    if value >= 20:
        value = max(low, value - value % 10 + rng.choice([0, 5, 9]))
    return Decimal(min(value, high))


def build_mdm(cfg: GeneratorConfig, streams: Streams) -> MasterData:
    names = load_names()
    rng = streams.get("mdm")
    retailer_names: list[str] = list(names["retailers"])
    if len(retailer_names) < cfg.retailers:
        raise ValueError("names.yaml has too few retailer names")
    chosen = rng.sample(retailer_names, cfg.retailers)
    retailers = [Retailer(f"R{i:03d}", name) for i, name in enumerate(chosen, start=1)]
    regions: dict[str, list[str]] = names["regions"]
    city_region = {city: region for region, cities in regions.items() for city in cities}
    zones: list[str] = names["zones"]

    sizes = _split(cfg.stores, cfg.retailers, 40, rng)
    stores: list[Store] = []
    clusters: dict[str, list[str]] = {}
    stores_by_retailer: dict[str, list[str]] = {}
    counter = 0
    for retailer, size in zip(retailers, sizes, strict=True):
        k = max(4, size // 8)
        home = rng.sample(sorted(regions), 2)
        pairs = [(city, zone) for region in home for city in regions[region] for zone in zones]
        picked = rng.sample(pairs, k)
        cluster_sizes = _split(size, k, 4, rng)
        stores_by_retailer[retailer.retailer_id] = []
        for (city, zone), n in zip(picked, cluster_sizes, strict=True):
            cluster = f"{retailer.retailer_id}-{city}-{zone}"
            clusters[cluster] = []
            for _ in range(n):
                counter += 1
                store = Store(f"S{counter:04d}", retailer.retailer_id, city_region[city], cluster)
                stores.append(store)
                clusters[cluster].append(store.store_id)
                stores_by_retailer[retailer.retailer_id].append(store.store_id)

    categories: dict[str, dict[str, Any]] = names["categories"]
    per_category = _split(cfg.products, len(categories), 10, rng)
    products: list[Product] = []
    products_by_category: dict[str, list[str]] = {}
    for (category, spec), n in zip(sorted(categories.items()), per_category, strict=True):
        products_by_category[category] = []
        low, high = spec["price"]
        d_low, d_high = spec["demand"]
        for _ in range(n):
            product_id = f"P{len(products) + 1:04d}"
            products.append(
                Product(
                    product_id=product_id,
                    brand=rng.choice(spec["brands"]),
                    category=category,
                    list_price=_price(int(low), int(high), rng),
                    demand=round(rng.uniform(float(d_low), float(d_high)), 2),
                )
            )
            products_by_category[category].append(product_id)

    blocklist: list[str] = names["blocklist"]
    for text in [r.name for r in retailers] + sorted({p.brand for p in products}):
        if blocklisted(text, blocklist):
            raise ValueError(f"fictional name {text!r} matches a real name")

    product_ids = [p.product_id for p in products]
    assortments = {s.store_id: set(rng.sample(product_ids, rng.randint(15, 25))) for s in stores}
    return MasterData(
        retailers=retailers,
        stores=stores,
        products=products,
        clusters=clusters,
        stores_by_retailer=stores_by_retailer,
        store_retailer={s.store_id: s.retailer_id for s in stores},
        products_by_category=products_by_category,
        assortments=assortments,
    )
