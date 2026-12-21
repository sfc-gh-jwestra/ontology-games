"""Run a Cortex Agent with SNOWFLAKE.CORTEX.DATA_AGENT_RUN over the shared Live connection (sf.py).

DATA_AGENT_RUN returns the whole response at once, so there is no token-by-token streaming: this
module emits a "planning" status, then replays the finished response as (event_name, data) pairs,
ending with `response`. parse_response() is shared with scripts/batch_eval.py, so Live and Recorded
answers carry the same fields (steps, tool counts, SQL, tokens).
"""
import asyncio
import json
import re
from typing import AsyncIterator

import sf

DB, SCHEMA = "ONTOLOGY_DEMO", "AGENTS"
AGENTS = {"baseline": "GAMING_BASELINE_AGENT", "ontology": "GAMING_BON_AGENT"}
POLL_SECS = 1.0
RUN_SQL = "SELECT SNOWFLAKE.CORTEX.DATA_AGENT_RUN(%s, %s)"


async def stream_agent(side: str, question: str) -> AsyncIterator[tuple[str, dict]]:
    yield "response.status", {"status": "planning", "message": "Running agent"}
    body = json.dumps({"messages": [{"role": "user", "content": [{"type": "text", "text": question}]}],
                       "stream": False})
    conn, qid = None, None
    try:
        conn = await asyncio.to_thread(sf.get_connection)
        cur = conn.cursor()
        await asyncio.to_thread(cur.execute_async, RUN_SQL, (f"{DB}.{SCHEMA}.{AGENTS[side]}", body))
        qid = cur.sfqid
        yield "metadata", {"metadata": {"run_id": qid}}
        while conn.is_still_running(await asyncio.to_thread(conn.get_query_status_throw_if_error, qid)):
            await asyncio.sleep(POLL_SECS)
        await asyncio.to_thread(cur.get_results_from_sfqid, qid)
        raw = (await asyncio.to_thread(cur.fetchone))[0]
        qid = None  # finished; nothing to cancel
    except asyncio.CancelledError:
        if conn is not None and qid:
            await asyncio.to_thread(_cancel_on, conn, qid)
        raise
    except Exception as exc:
        if "expired" in str(exc).lower():
            sf.reset()  # the next Live run reconnects
        yield "error", {"message": str(exc)}
        return

    response = json.loads(raw) if isinstance(raw, str) else raw
    if not response.get("content") and (response.get("message") or response.get("code")):
        yield "error", {"message": f"{response.get('code', '')} {response.get('message', '')}".strip()}
        return
    for event in _replay(response):
        yield event


def _replay(response: dict):
    """Turn the finished response into the step/text events the UI renders while it waits."""
    for item in response.get("content", []):
        kind = item.get("type")
        if kind == "thinking":
            yield "response.thinking.delta", {"text": (item.get("thinking") or {}).get("text", "")}
        elif kind == "tool_use":
            tu = item.get("tool_use", {})
            yield "response.tool_use", {"name": tu.get("name"), "input": tu.get("input") or {}}
        elif kind == "tool_result":
            tr = item.get("tool_result", {})
            yield "response.tool_result", {"name": tr.get("name"), "status": tr.get("status")}
        elif kind == "text":
            yield "response.text.delta", {"text": item.get("text", "")}
    yield "response", response


def _cancel_on(conn, qid: str) -> None:
    try:
        conn.cursor().execute("SELECT SYSTEM$CANCEL_QUERY(%s)", (qid,))
    except Exception:
        pass


async def cancel_run(run_id: str) -> None:
    """Cancel a running DATA_AGENT_RUN query by its query id (only if Live is connected)."""
    if sf.is_connected():
        await asyncio.to_thread(_cancel_on, sf.get_connection(), run_id)


def parse_response(r: dict) -> dict:
    """Answer text, every tool call in order (name, type, status, SQL or input, rows), SQL list and tokens."""
    steps, by_id, text, retrieved, edges, read_keys = [], {}, [], {}, {}, set()
    for c in r.get("content", []):
        t = c.get("type")
        if t == "text":
            text.append(c.get("text", ""))
        elif t == "tool_use":
            u = c.get("tool_use", {})
            inp = u.get("input") or {}
            step = {"tool": u.get("name"), "type": u.get("type"), "sql": inp.get("sql"),
                    "input": None if inp.get("sql") else json.dumps(inp, ensure_ascii=False)[:600],
                    "status": None, "rows": None, "nodes": None}
            steps.append(step)
            by_id[u.get("tool_use_id")] = step
            if u.get("type") == "cortex_sense":
                # A call with names reads those documents whole: the strongest sign a node mattered.
                read_keys.update(str(k) for k in inp.get("names") or [])
        elif t == "tool_result":
            tr = c.get("tool_result", {})
            step = by_id.get(tr.get("tool_use_id"))
            found = []
            if tr.get("name") == "business_ontology":
                found = parse_ontology_result(tr.get("content", []))
            elif step is not None and step["type"] == "cortex_sense":
                found, rels = parse_sense_result(tr.get("content", []))
                for e in rels:
                    edges.setdefault((e["source"], e["type"], e["target"]), e)
            for n in found:
                retrieved.setdefault(n["name"], n)
            if step is not None and found:
                step["nodes"] = [n["name"] for n in found]
            if step is None:
                continue
            step["status"] = tr.get("status")
            for item in tr.get("content", []):
                j = item.get("json") or {}
                if j.get("sql") and not step["sql"]:
                    step["sql"] = j["sql"]
                rs = j.get("result_set") or {}
                if rs.get("resultSetMetaData"):
                    step["rows"] = rs["resultSetMetaData"].get("numRows")
    tokens = {"input": 0, "output": 0}
    for u in ((r.get("metadata") or {}).get("usage") or {}).get("tokens_consumed", []):
        tokens["input"] += (u.get("input_tokens") or {}).get("total", 0)
        tokens["output"] += (u.get("output_tokens") or {}).get("total", 0)
    for n in [*retrieved.values(), *edges.values()]:
        if n.get("entity_key") in read_keys:
            n["read_full"] = True
    tools = [s["tool"] for s in steps]
    return {"text": "\n".join(x for x in text if x).strip(), "status": r.get("status"), "tokens": tokens,
            "steps": steps, "tool_calls": len(steps),
            "tool_counts": {t: tools.count(t) for t in dict.fromkeys(tools)},
            "sql": [s["sql"] for s in steps if s["sql"]],
            "ontology_retrieved": list(retrieved.values()),
            "ontology_edges": list(edges.values())}


NODE_HEAD = re.compile(r"^\s*\d+\.\s+(.+?)\.(.+?) \((ENTITY|METRIC|TERM|POLICY|DIMENSION)\)\s*$")
NODE_FIELD = re.compile(r"^\s+(Name|Domain|Definition|Formula|Synonyms):\s?(.*)$")
DEF_CHARS = 500


SENSE_NODE = re.compile(r"^(.+?) \((entity|concept)(?: \u2192 (?:entity|concept))?(?:, ([^)]*))?\)\s*$")
SENSE_EDGE = re.compile(r"^(.+?) --(.+?)--> (.+?) \((?:entity|concept) \u2192 (?:entity|concept)(?:, [^)]*)?\)\s*$")
SENSE_SOURCE = re.compile(r"Source: business ontology \(domain=([^,)]*)(?:, kind=(\w+))?")


def parse_sense_result(content: list) -> tuple[list[dict], list[dict]]:
    """Parse a cortex_sense result into ontology nodes and the relationships between them.

    The tool returns [{"type": "json", "json": {"documents": [{"doc_type": "ontology_node", "entity_key": ...,
    "cam_content": "Name (concept, metric)\\nAliases: ...\\n\\nDescription:\\n...\\nSource: business ontology
    (domain=..., kind=TERM, term_id=...)"}, ...]}}]. Relationship documents have the head
    "Source --type--> Target (concept \u2192 entity)". Table, datamart and qbe documents are not ontology nodes.
    Governed means the document carries the Business Ontology source line; otherwise Sense inferred it.
    """
    nodes, edges = [], []
    for item in content or []:
        for d in (item.get("json") or {}).get("documents") or []:
            if d.get("doc_type") != "ontology_node":
                continue
            text = d.get("cam_content") or ""
            head = text.splitlines()[0].strip() if text else ""
            edge = SENSE_EDGE.match(head)
            if edge:
                edges.append({"source": edge.group(1).strip(), "type": edge.group(2).strip(), "target": edge.group(3).strip(),
                              "entity_key": d.get("entity_key")})
                continue
            m = SENSE_NODE.match(head)
            if not m:
                continue
            src = SENSE_SOURCE.search(text)
            kind = (src.group(2) if src and src.group(2) else
                    "ENTITY" if m.group(2) == "entity" else "METRIC" if (m.group(3) or "") == "metric" else "TERM")
            desc = text.split("Description:", 1)[1] if "Description:" in text else ""
            desc = re.sub(r"\s+", " ", desc.split("Source: business ontology", 1)[0]).strip()
            aliases = re.search(r"^Aliases: (.*)$", text, re.M)
            nodes.append({"name": m.group(1).strip(), "domain": src.group(1).strip() if src else "", "kind": kind.upper(),
                          "definition": desc[:DEF_CHARS], "formula": "", "governed": bool(src),
                          "entity_key": d.get("entity_key"), "doc_id": d.get("id"),
                          "synonyms": [s.strip() for s in aliases.group(1).split(",")] if aliases else []})
    return nodes, edges


def parse_ontology_result(content: list) -> list[dict]:
    """Parse a business_ontology search result into nodes.

    The tool returns [{"type": "json", "json": {"message": "Found N object(s):\\n\\n1. Domain.Name (KIND)\\n
       Name: ...\\n   Domain: ...\\n   Definition: ...\\n   Formula: ...\\n   Synonyms: ..."}}].
    """
    nodes = []
    for item in content or []:
        msg = (item.get("json") or {}).get("message") or item.get("text") or ""
        node = None
        for line in msg.splitlines():
            head = NODE_HEAD.match(line)
            if head:
                node = {"name": head.group(2).strip(), "domain": head.group(1).strip(), "kind": head.group(3),
                        "definition": "", "formula": "", "synonyms": []}
                nodes.append(node)
                continue
            field = NODE_FIELD.match(line)
            if node is None or not field:
                continue
            key, val = field.group(1), field.group(2).strip()
            if key == "Definition":
                node["definition"] = val[:DEF_CHARS]
            elif key == "Formula":
                node["formula"] = val
            elif key == "Synonyms":
                node["synonyms"] = [s.strip() for s in val.split(",") if s.strip()]
    return nodes
