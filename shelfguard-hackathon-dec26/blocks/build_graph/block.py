"""build_graph: retailer, store, cluster, product, agreement and deduction nodes from clean tables.

Built at run time from the prescribed files only (handbook §3: never a graph.json in the data folder).
Node ids are `<kind>:<id>` so ids of different kinds never collide. Relations:
- retailer -has_store-> store, store -in_cluster-> cluster, cluster -of_retailer-> retailer
- agreement -of_retailer-> retailer, agreement -covers_store-> store (effective terms, after amendments),
  agreement -covers_product-> product, agreement -uses_cluster-> cluster (when stated as a cluster)
- deduction -of_retailer-> retailer, deduction -cites_store-> store, deduction -claims_under-> agreement
"""

from __future__ import annotations

from typing import Any

from pydantic import Field

from contract.block import BlockInput, BlockOutput, BlockResult, BlockSettings, Context
from contract.records import RunRecord

from .quality import QualityIssue, issue

NAME = "build_graph"


class BuildGraphSettings(BlockSettings):
    include_deductions: bool = True


class BuildGraphInput(BlockInput):
    retailers_table: str = "retailers"
    stores_table: str = "stores"
    products_table: str = "products"
    terms_table: str = "effective_terms"
    deductions_table: str = "deductions"
    matches_table: str = "deduction_matches"
    summary_table: str = "graph_summary"
    issues_table: str = "issues_build_graph"


class BuildGraphOutput(BlockOutput):
    nodes: dict[str, int]
    edges: int
    complete: bool
    issues: list[QualityIssue] = Field(default_factory=list)


def node(kind: str, value: Any) -> str:
    return f"{kind}:{value}"


def run(inp: BuildGraphInput, settings: BuildGraphSettings, ctx: Context) -> BlockResult[BuildGraphOutput]:
    record: RunRecord = ctx.new_record(NAME)
    issues: list[QualityIssue] = []
    g = ctx.graph
    edges = 0

    def rows(table: str, required: bool = True) -> list[dict[str, Any]]:
        if not ctx.store.has("clean", table):
            if required:
                issues.append(issue("error", "missing_source", table, f"clean.{table} not built"))
            return []
        record.read(f"clean.{table}")
        return ctx.store.get("clean", table)

    def link(src: str, relation: str, dst: str) -> None:
        nonlocal edges
        if g.has(src) and g.has(dst):
            g.add_edge(src, relation, dst)
            edges += 1
        else:
            missing = dst if g.has(src) else src
            issues.append(
                issue(
                    "warning", "dangling_reference", "graph", f"{relation}: unknown {missing}", record_id=src
                )
            )

    for r in rows(inp.retailers_table):
        g.add_node(node("retailer", r["retailer_id"]), "retailer", name=r.get("name"))
    for s in rows(inp.stores_table):
        sid = node("store", s["store_id"])
        g.add_node(sid, "store", region=s.get("region"))
        link(node("retailer", s["retailer_id"]), "has_store", sid)
        if s.get("cluster"):
            cid = node("cluster", s["cluster"])
            g.add_node(cid, "cluster")
            link(sid, "in_cluster", cid)
            link(cid, "of_retailer", node("retailer", s["retailer_id"]))
    for p in rows(inp.products_table):
        g.add_node(
            node("product", p["product_id"]), "product", brand=p.get("brand"), category=p.get("category")
        )
    for t in rows(inp.terms_table):
        aid = node("agreement", t["agreement_id"])
        g.add_node(aid, "agreement", mechanic=t.get("mechanic"), promo_code=t.get("promo_code"))
        link(aid, "of_retailer", node("retailer", t["retailer_id"]))
        for s in t.get("store_ids") or []:
            link(aid, "covers_store", node("store", s))
        for p in t.get("product_ids") or []:
            link(aid, "covers_product", node("product", p))
        if t.get("cluster"):
            link(aid, "uses_cluster", node("cluster", t["cluster"]))
    if settings.include_deductions:
        matches = {m["deduction_id"]: m for m in rows(inp.matches_table, required=False)}
        for d in rows(inp.deductions_table):
            did = node("deduction", d["deduction_id"])
            g.add_node(did, "deduction")
            link(did, "of_retailer", node("retailer", d["retailer_id"]))
            for s in d.get("stores_cited") or []:
                link(did, "cites_store", node("store", s))
            for a in matches.get(d["deduction_id"], {}).get("agreement_ids") or []:
                link(did, "claims_under", node("agreement", a))
    counts: dict[str, int] = {}
    for n in g.nodes():
        counts[n.kind] = counts.get(n.kind, 0) + 1
    ctx.store.put("kpi", inp.summary_table, [{"kind": k, "nodes": v} for k, v in sorted(counts.items())])
    record.wrote(f"kpi.{inp.summary_table}", "store", performed=True)
    ctx.store.put("kpi", inp.issues_table, [i.model_dump() for i in issues])
    record.wrote(f"kpi.{inp.issues_table}", "store", performed=True)
    record.wrote("graph", "graph", performed=True)
    complete = not any(i.check == "missing_source" for i in issues)
    output = BuildGraphOutput(
        nodes=dict(sorted(counts.items())), edges=edges, complete=complete, issues=issues
    )
    return BlockResult(output, record)
