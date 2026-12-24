"""Small Meko client: MCP over HTTP. Works with Meko Cloud or a local `meko start`.

MEKO_URL    default https://mcp.mekodata.ai/mcp  (local: http://127.0.0.1:7777/mcp)
MEKO_TOKEN  Cloud API key, or the output of `meko token`
"""
import base64, itertools, json, os, time, urllib.error, urllib.request


class MekoError(RuntimeError):
    pass


class Meko:
    def __init__(self, url=None, token=None, datapack=None, agent="estimator"):
        self.url = url or os.environ.get("MEKO_URL") or "https://mcp.mekodata.ai/mcp"
        self.token = token or os.environ.get("MEKO_TOKEN", "")
        self.datapack, self.agent = datapack or os.environ.get("MEKO_DATAPACK_ID", ""), agent
        self.session, self.ids = None, itertools.count(1)
        self.rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                "clientInfo": {"name": "gaffer", "version": "0.1"}})
        self.rpc("notifications/initialized", notify=True)

    def rpc(self, method, params=None, notify=False):
        body = {"jsonrpc": "2.0", "method": method}
        if params is not None: body["params"] = params
        if not notify: body["id"] = next(self.ids)
        h = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
             "Authorization": f"Bearer {self.token}"}
        if self.session: h["Mcp-Session-Id"] = self.session
        try:
            with urllib.request.urlopen(urllib.request.Request(self.url, json.dumps(body).encode(), h), timeout=60) as r:
                self.session = r.headers.get("Mcp-Session-Id") or self.session
                raw, kind = r.read().decode(), r.headers.get("Content-Type", "")
        except urllib.error.HTTPError as e:
            raise MekoError(f"{method}: HTTP {e.code} {e.read().decode()[:300]}") from None
        if notify: return None
        if "event-stream" in kind:
            msgs = [json.loads(l[5:]) for l in raw.splitlines() if l.startswith("data:") and l[5:].strip()]
            msg = next((m for m in msgs if m.get("id") == body["id"]), {})
        else:
            msg = json.loads(raw)
        if "error" in msg: raise MekoError(f"{method}: {msg['error']}")
        return msg.get("result", {})

    def call(self, tool, **args):
        """Meko Cloud can take a few seconds to find a conversation it has just made, so give it time."""
        for pause in (1, 2, 4, 8, 0):
            try: return self.call_once(tool, **args)
            except MekoError as e:
                if not pause or "not_found" not in str(e) or not args.get("conversation_id"): raise
                time.sleep(pause)

    def call_once(self, tool, **args):
        if self.datapack and tool != "datapack_create": args.setdefault("datapack_id", self.datapack)
        res = self.rpc("tools/call", {"name": tool, "arguments": {k: v for k, v in args.items() if v is not None}})
        text = "".join(c.get("text", "") for c in res.get("content", []))
        try: out = json.loads(text)
        except ValueError: out = {"text": text}
        if res.get("isError") or (isinstance(out, dict) and out.get("error")):
            raise MekoError(f"{tool}: {text[:300]}")
        return out

    def new_datapack(self, name):
        # Meko Cloud wants a conversation on every call, so start one in the default datapack
        self.datapack = ""
        out = self.call("datapack_create", name=name, conversation_id=self.conversation(f"Set up {name}"))
        self.datapack = out.get("datapack_id") or out.get("id")
        if not self.datapack: raise MekoError(f"datapack_create gave no ID: {str(out)[:300]}")
        return self.datapack

    def conversation(self, title, agent=None):
        return self.call("conversation_create", title=title, agent_id=agent or self.agent)["id"]

    def remember(self, text, conv, metadata, agent=None):
        return self.call("memory_add", text=text, conversation_id=conv, agent_id=agent or self.agent,
                         metadata=json.dumps(metadata))

    def search(self, query, conv, limit=10):
        r = (self.call("context_search", query=query, conversation_id=conv, agent_id=self.agent,
                       limit=limit).get("results") or {})
        mem = r.get("memory") or []
        if isinstance(mem, dict): mem = mem.get("results") or []
        mem = mem[:limit]
        kb = r.get("knowledge_base") or []
        if isinstance(kb, dict): kb = kb.get("results") or []
        return ([dict(id=m.get("id"), text=m.get("memory") or m.get("text") or "", score=m.get("score")) for m in mem]
                + [dict(id=k.get("id"), text=k.get("chunk_text") or "", score=k.get("rerank_score")) for k in kb])

    def trace(self, conv, question, answer, reasoning, metadata):
        return self.call("conversation_add_message", conversation_id=conv, agent_id=self.agent, input=question,
                         output=answer, reasoning=reasoning, metadata=json.dumps(metadata))

    def file(self, name, data, conv):
        return self.call("artifact_put", filename=name, content_type="application/json", conversation_id=conv,
                         agent_id=self.agent, content_base64=base64.b64encode(json.dumps(data).encode()).decode())
