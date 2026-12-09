"""Collection-level claim graph (JSON) + summary."""
import json, re
from . import prompts as P
from .llm import STRONG

ENT = re.compile(r"\b([A-Z][A-Z0-9]{2,}(?:-?[0-9]+)?|APOE\s?[εe]?4?)\b")


def build_graph(reviews: list[dict]) -> dict:
    nodes, edges, ents = [], [], {}
    for r in reviews:
        for f in r["data_files"]:
            edges.append({"from": r["paper_id"], "to": f"data:{f.split('/')[-1]}", "type": "uses_data"})
        for c in r["claims"]:
            nid = f"{r['paper_id']}:{c['id']}"
            nodes.append({"id": nid, "claim": c["claim"], "verdict": c["verdict"]})
            for e in set(ENT.findall(c["claim"])):
                ents.setdefault(e, []).append(nid)
    for e, ids in ents.items():
        papers = {i.split(":")[0] for i in ids}
        if len(papers) > 1:
            edges += [{"from": a, "to": b, "type": "shares_entity", "entity": e} for a in ids for b in ids if a < b and a.split(":")[0] != b.split(":")[0]]
    data_users = {}
    for e in edges:
        if e["type"] == "uses_data":
            data_users.setdefault(e["to"], set()).add(e["from"])
    shared = {k: sorted(v) for k, v in data_users.items() if len(v) > 1}
    return {"nodes": nodes, "edges": edges, "shared_data": shared}


def summarize(backend, graph: dict) -> str:
    return backend.ask(STRONG, P.COLLECTION, json.dumps(graph, ensure_ascii=False)[:120000])
