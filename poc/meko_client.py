"""Minimal Meko MCP client (JSON-RPC over HTTP, stdlib only).

Works against a local open-source Meko install (``meko start`` → http://127.0.0.1:7777/mcp,
token from ``meko token``) and against Meko Cloud (https://mcp.mekodata.ai/mcp with a
``mko_tkn_`` API key in MEKO_API_KEY).  No account is needed for the local path.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any


class MekoError(RuntimeError):
    pass


class MekoClient:
    def __init__(self, url: str, token: str, *, timeout_s: float = 60.0, user_agent: str = "opsledger-poc/0.1") -> None:
        self.url = url
        self.token = token
        self.timeout_s = timeout_s
        self.user_agent = user_agent
        self._id = 0
        self.datapack_id: str | None = None

    # -- transport ----------------------------------------------------------
    def _rpc(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        self._id += 1
        body = json.dumps({"jsonrpc": "2.0", "id": self._id, "method": method, "params": params or {}}).encode("utf-8")
        headers = {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "User-Agent": self.user_agent,
        }
        req = urllib.request.Request(self.url, data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                raw = resp.read().decode("utf-8")
        except urllib.error.URLError as exc:
            raise MekoError(f"Meko unreachable at {self.url}: {exc}") from exc
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise MekoError(f"Meko returned non-JSON: {raw[:200]!r}") from exc
        return data

    def initialize(self) -> dict[str, Any]:
        res = self._rpc(
            "initialize",
            {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "opsledger-poc", "version": "0.1"},
            },
        )
        if "error" in res:
            raise MekoError(f"initialize failed: {res['error']}")
        return res.get("result", {}).get("serverInfo", {})

    def call_tool(self, name: str, arguments: dict[str, Any]) -> Any:
        res = self._rpc("tools/call", {"name": name, "arguments": arguments})
        if "error" in res:
            raise MekoError(f"tool {name} failed: {res['error']}")
        result = res.get("result", {})
        content = result.get("content") or []
        if content and content[0].get("type") == "text":
            text = content[0].get("text", "")
            try:
                parsed = json.loads(text)
            except json.JSONDecodeError:
                parsed = text
            if isinstance(parsed, dict) and parsed.get("error"):
                raise MekoError(f"tool {name} returned error: {parsed.get('error')} {parsed.get('detail', '')}")
            return parsed
        return result

    # -- convenience --------------------------------------------------------
    def create_datapack(self, name: str, conversation_id: str) -> str:
        out = self.call_tool("datapack_create", {"name": name, "conversation_id": conversation_id})
        # Response shape varies slightly; find the id field.
        pack = out.get("datapack") if isinstance(out, dict) else None
        pid = None
        if isinstance(pack, dict):
            pid = pack.get("datapack_id") or pack.get("id")
        elif isinstance(out, dict):
            pid = out.get("datapack_id") or out.get("id")
        if not pid:
            raise MekoError(f"datapack_create returned no id: {str(out)[:300]}")
        self.datapack_id = str(pid)
        return self.datapack_id

    def create_conversation(
        self, *, agent_id: str, session_id: str, title: str, datapack_id: str | None = None, metadata: dict[str, Any] | None = None
    ) -> str:
        args: dict[str, Any] = {"agent_id": agent_id, "session_id": session_id, "title": title}
        if datapack_id or self.datapack_id:
            args["datapack_id"] = datapack_id or self.datapack_id
        if metadata:
            args["metadata"] = metadata
        out = self.call_tool("conversation_create", args)
        cid = out.get("id") if isinstance(out, dict) else None
        if not cid:
            raise MekoError(f"conversation_create returned no id: {str(out)[:300]}")
        return str(cid)

    def add_message(
        self,
        *,
        conversation_id: str,
        agent_id: str,
        input_text: str,
        output_text: str,
        reasoning: str = "",
        plan: list[str] | None = None,
        metadata: dict[str, Any] | None = None,
        datapack_id: str | None = None,
    ) -> str:
        args: dict[str, Any] = {
            "conversation_id": conversation_id,
            "agent_id": agent_id,
            "input": input_text,
            "output": output_text,
            "reasoning": reasoning,
            "plan": plan or [],
        }
        if datapack_id or self.datapack_id:
            args["datapack_id"] = datapack_id or self.datapack_id
        if metadata:
            args["metadata"] = metadata
        out = self.call_tool("conversation_add_message", args)
        mid = out.get("message_id") if isinstance(out, dict) else None
        if not mid:
            raise MekoError(f"conversation_add_message returned no message_id: {str(out)[:300]}")
        return str(mid)

    def memory_add(self, *, text: str, conversation_id: str, agent_id: str, metadata: dict[str, Any] | None = None, datapack_id: str | None = None) -> list[str]:
        args: dict[str, Any] = {"text": text, "conversation_id": conversation_id, "agent_id": agent_id}
        if datapack_id or self.datapack_id:
            args["datapack_id"] = datapack_id or self.datapack_id
        if metadata:
            args["metadata"] = metadata
        out = self.call_tool("memory_add", args)
        ids = []
        if isinstance(out, dict):
            for item in out.get("results", []) or []:
                if isinstance(item, dict) and item.get("id"):
                    ids.append(str(item["id"]))
        return ids

    def context_search(
        self,
        *,
        query: str,
        conversation_id: str,
        agent_id: str,
        limit: int = 3,
        datapack_id: str | None = None,
        force_source: str | None = None,
    ) -> dict[str, Any]:
        args: dict[str, Any] = {"query": query, "conversation_id": conversation_id, "agent_id": agent_id, "limit": limit}
        if datapack_id or self.datapack_id:
            args["datapack_id"] = datapack_id or self.datapack_id
        if force_source:
            args["force_source"] = force_source
        out = self.call_tool("context_search", args)
        return out if isinstance(out, dict) else {"raw": out}

    def datapack_metrics(self, conversation_id: str, datapack_id: str | None = None, days: int = 1) -> dict[str, Any]:
        args: dict[str, Any] = {"conversation_id": conversation_id, "days": days}
        if datapack_id or self.datapack_id:
            args["datapack_id"] = datapack_id or self.datapack_id
        out = self.call_tool("datapack_metrics", args)
        return out if isinstance(out, dict) else {"raw": out}


def client_from_env(url: str | None = None, token: str | None = None) -> MekoClient:
    url = url or os.environ.get("MEKO_URL", "http://127.0.0.1:7777/mcp")
    token = token or os.environ.get("MEKO_TOKEN", "")
    if not token:
        raise MekoError("MEKO_TOKEN is empty: run `meko token` (local) or set MEKO_API_KEY (cloud)")
    return MekoClient(url, token)
