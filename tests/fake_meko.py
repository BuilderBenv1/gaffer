"""A stand-in Meko that remembers, following the replies in Meko's published docs. It checks our plumbing and says
nothing about how well Meko searches: every search returns everything."""
import itertools, json
from http.server import BaseHTTPRequestHandler


class State:
    def __init__(self):
        self.ids, self.packs, self.convs, self.turns, self.mem, self.shared, self.docs, self.tokens, self.files = itertools.count(1), {}, {}, {}, [], [], {}, [], 0


S = State()


def tool(n, a, port):
    new = lambda k: f"{k}{next(S.ids)}"
    dp, conv = a.get("datapack_id", ""), a.get("conversation_id")
    if n not in ("conversation_create", "conversation_list") and not conv: return {"error": "conversation_id_required"}
    if n == "conversation_create":
        key = a.get("session_id") or new("s")
        S.convs.setdefault(key, dict(id=new("c"), agent_id=a.get("agent_id"))); return S.convs[key]
    if n == "datapack_create": i = new("dp"); S.packs[i] = a["name"]; return {"datapack_id": i}
    if n == "datapack_list": return [dict(datapack_id=i, datapack_name=k) for i, k in S.packs.items()]
    if n == "conversation_add_message":
        turns = S.turns.setdefault(conv, {}); seed = a.get("seed") or new("t")
        turns.setdefault(seed, dict(message_id=new("m"), input=a["input"], output=a["output"], reasoning=a.get("reasoning"), created_at="2026-12-26T17:00:00Z"))
        return dict(status="accepted", message_id=turns[seed]["message_id"], conversation_id=conv)
    if n == "conversation_get": return dict(id=conv, messages=list(S.turns.get(conv, {}).values()))
    if n == "memory_add": m = dict(id=new("mem"), memory=a["text"], data=a["text"], dp=dp, agent=a.get("agent_id")); S.mem.append(m); return {"results": [m]}
    if n == "memory_search": return {"results": [m for m in S.mem if m["dp"] == dp][-a.get("limit", 10):]}
    if n == "memory_get_all": return {"promoted_memories": [m for m in S.shared if m["dp"] == dp]} if a.get("promoted") else {"memories": [m for m in S.mem if m["dp"] == dp and m["agent"] == a.get("agent_id")][::-1][:100]}
    if n == "memory_promote":
        go = [m for m in S.mem if m["id"] in a["memory_ids"]]; S.shared += go; S.mem[:] = [m for m in S.mem if m not in go]; return {"inserted_ids": [m["id"] for m in go]}
    if n == "knowledgebase_upload_document": return dict(url=f"http://127.0.0.1:{port}/upload", fields={"key": "k1"}, key="k1", already_uploaded="k1" in S.docs)
    if n == "knowledgebase_document_status": return {"state": "completed" if "k1" in S.docs else "awaiting_upload"}
    if n == "knowledgebase_search": return {"results": [{"chunk_text": m["data"]} for m in S.shared] + [{"chunk_text": t} for t in S.docs.values()]}
    if n == "track_token_usage": S.tokens.append(a); return {"ok": True}
    if n == "artifact_put": S.files += 1; return {"artifact_id": "a"}
    return {"error": "unknown_tool", "detail": n}


class FakeMeko(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send(self, out, kind="application/json"):
        body = out.encode(); self.send_response(200); self.send_header("Content-Type", kind); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def do_POST(self):
        raw = self.rfile.read(int(self.headers["Content-Length"]))
        if self.path == "/upload": S.docs["k1"] = raw.split(b"text/markdown\r\n\r\n")[1].split(b"\r\n--")[0].decode(); return self.send("")
        b = json.loads(raw)
        if "id" not in b: self.send_response(202); self.end_headers(); return
        res = {}
        if b["method"] == "tools/call": res = {"content": [{"type": "text", "text": json.dumps(tool(b["params"]["name"], b["params"]["arguments"], self.server.server_port))}]}
        self.send(json.dumps({"jsonrpc": "2.0", "id": b["id"], "result": res}))
