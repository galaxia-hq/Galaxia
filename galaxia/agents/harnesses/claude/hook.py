"""The context manager as Claude Code's hook. Claude Code has no hook that can replace what it sends
its model; the hook server (ag/integrations/tools/hook_server/hook_server.py) gives it one, and calls
this on every request Claude Code sends its ANTHROPIC_BASE_URL; its class's launch sets that up (launch.py), and names this hook (`hook`), which its hook server runs. It is given a request -- anything
with `method`, `path`, `label`, `headers` and `body` -- and returns the request body with the context
manager's context as its `messages`, or None to leave the request as it is.

    python -m ag.integrations.tools.hook_server.hook_server --hook galaxia.agents.harnesses.claude.hook:ClaudeContextManager [--option cwd=DIR ...]

What it decides, Claude Code's own:

    a model call   a POST to .../messages (the Anthropic Messages API) whose `messages` hold a user
                   message and that offers tools -- the agent's own turn. Claude Code's side calls
                   (a title, a summary for its status line) offer none and go through as they are,
                   and so does its WebSearch tool's own call, which offers the web search server tool
                   alone (`Perform a web search for the query: ...`, the search's summary its result);
                   so do a subagent's (its `Agent` tool), which carry `X-Claude-Code-Agent-Id` and
                   the session's id: a conversation of their own, whose result reaches the session
                   as the Agent call's tool_result. Claude Code's other side calls that do offer
                   tools -- `X-Claude-Code-Request-Class` auxiliary or side_reply -- go through as
                   they are too, but for one:
    a suggestion   Claude Code's prompt suggestion: its conversation so far (the session's last
                   call, as it was) with a user message asking what the user might type next
                   (`[SUGGESTION MODE: ...`), and after it any tool call the suggestion's model
                   made with Claude Code's refusal of it. Not a turn: the conversation's events are
                   inserted, the context the next call would get is made read only (the server's
                   `context`: nothing else of the gatherer changes, no read), the suggestion's own
                   messages are put after it, and that is sent -- nothing of it stored, counted or
                   measured
    a recap        Claude Code's "while you were away" recap: its conversation so far with a user
                   message asking for a short summary (`The user stepped away and is coming
                   back.`). Sent as a suggestion is -- the context read only, the recap's message
                   after it, no events of its own -- and its answer, once back, kept as the
                   session's recap (the server's `recap`: `_recaps`, never history)
    a compaction   Claude Code compacting its history (/compact, or its own at its limit): its
                   conversation with, at the end of its last user message, the instruction to
                   summarize it (`CRITICAL: Respond with TEXT ONLY. ...`). The gatherer builds in
                   its place (the server's `compaction`: the conversation's events inserted, a
                   build that closes the running task, waited for and adopted at the next call),
                   and the compaction call gets the context read only, the instruction after it,
                   for the summary Claude Code goes on from -- which ag does not store, holding
                   the history itself (adaptor.py's `to_events`)
    the session    the `X-Claude-Code-Session-Id` header, else the session id in the body's
                   `metadata.user_id` (a JSON object); none: None. `claude --session-id <uuid>`
                   chooses it, and a resumed session keeps it
    gatherer       the request's label (/h/<label>/ in ANTHROPIC_BASE_URL), each session a channel
                   in it; without one, the session id, and the channel the session id too
    cwd            the `Primary working directory:` Claude Code states in its environment notes,
                   else the `cwd` option

The `system` prompt, `tools`, `thinking` and the rest of the request go through as Claude Code sent
them: only `messages` is the context manager's. Options: `adaptor` (module:Class), `cwd`, `factory`,
`path`, as the codex hook takes them; `system_messages`: how the adaptor sends system messages back
(ClaudeAdaptor), "keep" or "user" for every request, or "auto" (the default): "user" for a Gemini
model (whose gateway moves system messages into its system instruction), else "keep"; `count`:
"on" (the default), "check" or "off" -- see Counting; `files`: "on" (the default) or "off" -- see Files.

Counting (its Counter, below). ag's own count of a context is not Claude's: Claude's tokenizer makes about
half as many tokens again of the same text, and the thinking Claude Code sends back (encrypted) is
counted by the API but not by ag. With `count` "on", once each call is sent, what it holds that is
not counted yet -- its new steps, its thinking, ag's items, the system prompt and tools -- is
counted by the API's /v1/messages/count_tokens, at the request's own upstream with its own
credentials, in the background, and the counts set in place of ag's (the server's `counted`): the
policy then sizes contexts in Claude's tokens. And before a call is sent ("on" or "check"): once
ag's count of all the call sends reaches COUNT_FROM of the policy's budget, the request is counted
exactly (about 0.1 s); a count over the budget is reported as the read's size (`measured`) and the
context read again, so the policy, seeing it, switches to a build or makes one. Under a build, the
thinking from before the switch is not sent (its Counter says why). Tool search itself, a server
tool, cannot be counted and is left out (the count then differs from the call's by a few dozen
tokens); an upstream that cannot count is not asked again.

Files (ag/integrations/tools/ag_orchestrator/file_touches/). With `files` "on", what each of the session's tool calls
did to files is found on disk as they run, and kept in the gatherer (the server's `touches`) for the
platform's Files view: once an answer is back whole, before Claude Code has its end (`before_end`),
the files its calls name are looked at; once their results come in, with the session's next call,
the files are looked at again, and the changes the operating system reported under the session's
directory taken -- in the background, the call not held up.

Its record (ag/integrations/tools/ag_orchestrator/session_files.py). From each call of a session on, Claude Code's
own record of it (<its config folder>/projects/<dir>/<session>.jsonl; the folder as the launcher put it in the URL,
`/c/`) is followed as it is written, and what it says that no call carries -- a message typed while it works, a
question answered or dismissed in its terminal, Esc, a call given up on, a background task's end -- recorded as events
of the session (galaxia.agents.harnesses.claude.facts's Record).

Its hook's reports. A POST to HOOK_PATH (harness_kit's) is not a model call: it is Claude Code's PermissionRequest
hook, which ag's launcher adds for the run, reporting a permission it is about to ask in its terminal. It is recorded
as `asked` and answered {} at once, which decides nothing, so the dialog is drawn as ever. The session's next turn
call, or the asking subagent's next call, settles it (proxy_hook.py's `reported`, `moved_on`).

Claude's own count of what Claude Code's calls hold, for the context manager to size contexts by.

ag counts every event with its own tokenizer, and Claude's is not it: Claude makes about half as
many tokens again of the same text, an image costs a fraction of its base64, and the thinking
Claude Code sends back is encrypted -- ag sees no text in it, while the API counts it. The API's
/v1/messages/count_tokens counts exactly, at the request's own upstream with its own credentials,
and so does this, after each call is sent (`Counter.start`: in the background, never delaying it):

    a new step        each step of Claude Code's messages not counted yet (an assistant message with
                      the tool results answering it, or a user message), counted standalone -- after a
                      one-word placeholder, the placeholder subtracted -- then split into its blocks by
                      counting it again without each: a text, image or tool notice taken out, a tool
                      result's content cut to one word; a tool call gets what is left. A step the API
                      will not take alone (a notice of a tool since gone) is counted in the history.
    thinking          counted as sent, and without it: the difference is what the call's thinking
                      cost, and its rise since the blocks already counted is the new block's. The API
                      counts thinking only after the history the model wrote it in, so standalone it
                      would count nothing.
    the context       ag's own items (its sections, notices) standalone, once per text.
    manager's items
    the preamble      the system prompt and the tools, once per version: the placeholder with them,
                      with the system prompt alone, and with neither.

The counts go to the server (`counted`), which sets them in place of the tokenizer's.

Thinking under a build (`fresh_thinking`, before a call is sent): the API counts a thinking
block -- and the model reads it -- only after the exact history it was written in. A build replaces
that history with its sections, so the thinking from before the switch is dead weight the model no
longer reads (and, sent, it was seen to keep the model from thinking again). From a switch to a new
basis on, the thinking from before it is left out of every call -- but a tool loop's: when the
switch came at tool results, the thinking of the turn that called them stays (the API wants it
there). Their counts go to 0: they are not sent again.

What is remembered is ag's, not this process's. Where the context switched to its basis is the read
log's: the server marks each stored event of a context that came before the event its first read
made from that basis responded to (`before_basis`), and that event (`opens_basis`). Whether an event
is counted, and what it cost, are the store's: each stored event of a context comes with its size as
stored and whether that is the provider's count, and the answer names the call's events not counted
yet (`uncounted`). So a hook server started again, or a second one, leaves out and counts what the
last one would have. A `Channel` keeps caches only, whose loss costs count_tokens calls, never a
count: what this process counted (a call read before the last one's counts were stored would count
them again), what thinking cost, and the costs of ag's texts and of the preamble versions.
"""

import asyncio
import copy
import hashlib
import json
import sys
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple
from .adaptor import blocks_of, piece_key, pieces, without_cache_control
import os
import time
from typing import Callable, Optional, Tuple, Union
from ..base import CallKind
from .facts import ClaudeCode
from galaxia.agents.harnesses.claude.facts import (AGENT_HEADER, COMPACTION, RECAP, REQUEST_CLASS_HEADER,  # noqa: F401 - Claude Code's
                                SESSION_HEADER, SIDE_CLASSES, SUGGESTION, WEB_SEARCH, compaction_split,  # rules for its
                                cwd_of, is_model_call, is_subagent, is_web_search, recap_at,  # calls, as this module
                                request_class, session_of, suggestion_at)  # had them
from ag.integrations.tools.ag_orchestrator.ag_clients import AgClients
from ag.integrations.tools.ag_orchestrator.adaptor import load_adaptor
from ag.integrations.tools.ag_connection.ag_client import AgClient
from ag.integrations.tools.ag_orchestrator.adaptor import CHANNEL, Adaptor
from ag.integrations.tools.hook_server.hook_server import Answer
from ag.integrations.tools.ag_orchestrator.call_ag import (HUNG_UP, call_ag, keep_stored, preamble_of,
                                                          report_withdrawn)
from ag.integrations.tools.ag_orchestrator.proxy_hook import ProxyHook
from ag.integrations.tools.ag_orchestrator.file_touches import Files
from . import adaptor as back
from .adaptor import ClaudeAdaptor
from .adaptor import COUNTED, TAIL, Continuity


COUNTED = ("model", "messages", "system", "tools", "tool_choice", "thinking")      # what count_tokens takes
CREDENTIALS = ("authorization", "x-api-key", "anthropic-version", "anthropic-beta")
CANNOT_COUNT = (404, 405, 501)               # the upstream has no count_tokens: not asked again
COUNT_SECONDS = 5.0
STEPS_PER_CALL = 25          # new steps counted after one call at most; the rest after the next ones
PLACEHOLDER = [{"role": "user", "content": [{"type": "text", "text": "x"}]}]
THINKING = ("thinking", "redacted_thinking")
TAKEN_OUT = ("text", "image", "document", "tool_addition", "tool_removal")    # counted without them


def countable(body: dict) -> dict:
    """What count_tokens takes of a Messages request: its model, messages, system prompt, thinking,
    and its tools but the server tools it refuses (tool search itself). Deferred tools stay: once tool
    search has loaded one, the history refers to it, and a count without it is refused."""
    out = {k: body[k] for k in COUNTED if k in body}
    tools = [t for t in out.get("tools") or () if isinstance(t, dict) and t.get("type") in (None, "custom")]
    if tools:
        out["tools"] = tools
    else:
        out.pop("tools", None)
        out.pop("tool_choice", None)
    return out


def without_markers(value):
    """`value` without cache_control anywhere: Claude Code moves its markers from call to call."""
    if isinstance(value, dict):
        return {k: without_markers(v) for k, v in value.items() if k != "cache_control"}
    if isinstance(value, list):
        return [without_markers(v) for v in value]
    return value


def as_blocks(messages: list) -> List[dict]:
    """The messages with a string content as its one text block, cache markers taken out."""
    return [dict(m, content=[{"type": "text", "text": m["content"]}]) if isinstance(m.get("content"), str) else m
            for m in without_markers(messages)]


def signature(block: dict) -> Optional[str]:
    """What names a thinking block: its signature (or redacted data)."""
    return block.get("signature") or block.get("data")


def steps_of(messages: list) -> List[tuple]:
    """(start, end) of each step: cut after any message but an assistant one ending in a tool call or
    thinking -- the cuts the API takes."""
    out, start = [], 0
    for i, m in enumerate(messages):
        blocks = blocks_of(m)
        last = blocks[-1].get("type") if blocks else None
        if m.get("role") != "assistant" or last not in ("tool_use",) + THINKING:
            out.append((start, i + 1))
            start = i + 1
    if start < len(messages):
        out.append((start, len(messages)))
    return out


def answers_tools(messages: list) -> bool:
    """Whether the request's last message is tool results: the call goes on a turn's tool loop."""
    return bool(messages) and messages[-1].get("role") == "user" and \
        any(b.get("type") == "tool_result" for b in blocks_of(messages[-1]))


def stored(context: Optional[list]) -> Dict[str, dict]:
    """The stored events of a context the server answered, by id."""
    return {e["id"]: e for e in context or () if isinstance(e, dict) and isinstance(e.get("id"), str)
            and isinstance(e.get("payload"), dict)}


def thinking_of(context: Optional[list]) -> Dict[str, dict]:
    """The thinking blocks of a context the server answered: each signature, its stored event."""
    return {signature(b): e for e in stored(context).values() for b in blocks_of(e["payload"])
            if b.get("type") in THINKING and signature(b)}


def opened_at(messages: list, piece: Optional[dict]) -> Optional[int]:
    """The index of the message of `messages` holding the event `piece` (its payload), the latest such;
    None if none does."""
    want = [without_cache_control(b) for b in blocks_of(piece or {})]
    if not want:
        return None
    for i in range(len(messages) - 1, -1, -1):
        if messages[i].get("role") == piece.get("role"):
            have = [without_cache_control(b) for b in blocks_of(messages[i])]
            if all(w in have for w in want):
                return i
    return None


def fresh_thinking(context: Optional[list], messages: list) -> Tuple[list, Dict[str, int]]:
    """(`messages`, made from the server's `context` to be sent, without the thinking from before its
    basis -- see the module's doc --, and what that took out: {its event's id: its size as stored}).
    As they are under the history itself (no event of the context `before_basis`)."""
    before = {s: e for s, e in thinking_of(context).items() if e.get("before_basis")}
    if not before:
        return messages, {}
    opening = next((e["payload"] for e in stored(context).values() if e.get("opens_basis")), None)
    at, keep = opened_at(messages, opening), set()
    if at is not None and answers_tools(messages[:at + 1]):      # the tool loop's own, at the switch
        last = next((m for m in reversed(messages[:at]) if m.get("role") == "assistant"), None)
        keep = {signature(b) for b in blocks_of(last or {}) if b.get("type") in THINKING}
    out, gone = [], {}
    for m in messages:
        if m.get("role") == "assistant" and isinstance(m.get("content"), list):
            kept = []
            for b in m["content"]:
                s = signature(b) if b.get("type") in THINKING else None
                if s in before and s not in keep:
                    gone[before[s]["id"]] = before[s].get("tokens") or 0
                else:
                    kept.append(b)
            if not kept:
                continue
            if len(kept) != len(m["content"]):
                m = dict(m, content=kept)
        out.append(m)
    return out, gone


@dataclass
class Channel:
    """One conversation's caches (see the module's doc): what is known of them is the store's."""
    counting: Set[str] = field(default_factory=set)           # event ids this process counted
    thinking: Dict[str, int] = field(default_factory=dict)    # a thinking block's signature: its cost
    texts: Dict[str, int] = field(default_factory=dict)       # the sha of an ag item's text: its cost
    made: Set[int] = field(default_factory=set)               # made ids counted
    preambles: Set[str] = field(default_factory=set)          # the system prompt and tools counted
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


class Counter:
    """Claude's own counts of Claude Code's calls, for one hook: `exact` before a call is sent (the
    pre-send check), `start` once it is sent."""

    def __init__(self, enabled: bool = True, log=lambda gatherer, line: None):
        self.enabled, self.log = enabled, log
        self.uncountable: Set[str] = set()
        self.channels: Dict[tuple, Channel] = {}
        self.tasks: Set[asyncio.Task] = set()

    def channel(self, gatherer: str, channel: str) -> Channel:
        return self.channels.setdefault((gatherer, channel), Channel())

    # ------------------------------------------------------------------ asking the API

    async def ask(self, session, request, body: dict):
        """count_tokens of `body` at the request's upstream with its credentials: the count; an error's
        message (a string) when the API refuses it; None when it cannot be asked."""
        upstream = getattr(request, "upstream", None)
        if not self.enabled or not upstream or upstream in self.uncountable:
            return None
        url = upstream.rstrip("/") + request.path.rstrip("/") + "/count_tokens"
        headers = {k: v for k, v in (request.headers or {}).items() if k.lower() in CREDENTIALS}
        headers["content-type"] = "application/json"
        from aiohttp import ClientError                 # the hook server's own: it runs there
        try:
            async with session.post(url, json=countable(body), headers=headers) as resp:
                if resp.status in CANNOT_COUNT:
                    self.uncountable.add(upstream)
                    print(f"{upstream} cannot count tokens ({resp.status}); not asked again", file=sys.stderr, flush=True)
                    return None
                answer = await resp.json(content_type=None)
        except (ClientError, OSError, ValueError, asyncio.TimeoutError) as exc:
            print(f"counting tokens failed: {exc!r}", file=sys.stderr, flush=True)
            return None
        if resp.status != 200:
            error = answer.get("error") if isinstance(answer, dict) else answer
            return str(error.get("message") if isinstance(error, dict) else error)[:300]
        tokens = answer.get("input_tokens") if isinstance(answer, dict) else None
        return tokens if isinstance(tokens, int) and tokens >= 0 else None

    def session(self):
        from aiohttp import ClientSession, ClientTimeout
        return ClientSession(timeout=ClientTimeout(total=COUNT_SECONDS))

    async def exact(self, request, body: dict) -> Optional[int]:
        """The request counted exactly as it is; None if it cannot be."""
        async with self.session() as session:
            n = await self.ask(session, request, body)
        return n if isinstance(n, int) else None

    # ------------------------------------------------------------------ after a call is sent

    def start(self, request, client, gatherer: str, properties: dict, body: dict, messages: list,
              sent: list, out: dict) -> None:
        """Count what the call holds that is not counted yet, in the background: `messages` Claude
        Code's own, `sent` what the model got, `out` call_ag's (its events, the context answered, the
        events not counted yet, ag's items, its read_id, and `left_out`, what the hook took out of the
        read's context before sending it, and `left_out_events`, by event: `fresh_thinking`'s)."""
        if not self.enabled or not getattr(request, "upstream", None) or request.upstream in self.uncountable:
            return
        task = asyncio.ensure_future(self.count_call(request, client, gatherer, properties, body, messages, sent, out))
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    async def count_call(self, request, client, gatherer, properties, body, messages, sent, out) -> None:
        from ag.integrations.tools.ag_orchestrator.adaptor import CHANNEL
        ch = self.channel(gatherer, properties.get(CHANNEL, ""))
        async with ch.lock:
            try:
                async with self.session() as session:
                    counts = await self.counts(session, request, ch, body, messages, sent, out)
            except Exception as exc:  # noqa: BLE001 - a lost count never breaks the hook
                print(f"[{gatherer}] counting failed: {exc!r}", file=sys.stderr, flush=True)
                return
            if any(counts.values()):
                await client.request("counted", {"gatherer": gatherer, "properties": properties, **counts})
                self.log(gatherer, f"counted {len(counts['counts'])} events, {len(counts['made'])} of ag's items, "
                                   f"{len(counts['preamble_counts'])} preamble parts")

    async def counts(self, session, request, ch: Channel, body: dict, messages: list, sent: list, out: dict) -> dict:
        found = {"counts": {}, "made": {}, "preamble_counts": [], "left_out": {}}
        if out.get("left_out") and isinstance(out.get("read_id"), int):
            found["left_out"][str(out["read_id"])] = out["left_out"]
        known = stored(out.get("context"))
        for event in out.get("left_out_events") or ():      # not sent again: 0, unless the store has it so
            if not (known.get(event, {}).get("counted") and not known[event].get("tokens")):
                found["counts"][event] = 0
                ch.counting.add(event)
        base = {k: body[k] for k in COUNTED if k in body and k != "messages"}
        placeholder = await self.ask(session, request, dict(base, messages=PLACEHOLDER))
        if not isinstance(placeholder, int):
            return found
        await self.preamble(session, request, ch, base, placeholder, found)
        ids = self.event_ids(messages, out.get("events") or [])
        uncounted = set(out["uncounted"]) if isinstance(out.get("uncounted"), list) else None
        await self.steps(session, request, ch, base, placeholder, as_blocks(messages), ids, uncounted, found)
        await self.thinking(session, request, ch, base, as_blocks(sent), out.get("context"), out.get("events"), found)
        for made_id, text in out.get("ag_items") or ():
            if made_id in ch.made or not isinstance(text, str):
                continue
            sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
            if sha not in ch.texts:
                n = await self.ask(session, request, dict(base, messages=PLACEHOLDER + [
                    {"role": "user", "content": [{"type": "text", "text": text}]}]))
                if not isinstance(n, int):
                    continue
                ch.texts[sha] = max(n - placeholder, 0)
            found["made"][str(made_id)] = ch.texts[sha]
            ch.made.add(made_id)
        return found

    async def preamble(self, session, request, ch: Channel, base: dict, placeholder: int, found: dict) -> None:
        """The system prompt's and the tools' counts, once per version (named as preamble_of names them)."""
        from ag.integrations.tools.ag_orchestrator.call_ag import preamble_of
        parts = {p["name"]: p["text"] for p in preamble_of({"system": base.get("system"), "tools": base.get("tools")})}
        sha = hashlib.sha256(json.dumps(parts, sort_keys=True).encode("utf-8")).hexdigest()
        if not parts or sha in ch.preambles:
            return
        bare = await self.ask(session, request, {"model": base.get("model"), "messages": PLACEHOLDER})
        system = await self.ask(session, request, {"model": base.get("model"), "system": base.get("system"),
                                                    "messages": PLACEHOLDER}) if "system" in parts else bare
        if not (isinstance(bare, int) and isinstance(system, int)):
            return
        sizes = {"system": system - bare, "tools": placeholder - system}
        found["preamble_counts"] += [{"name": n, "text": t, "tokens": max(sizes.get(n, 0), 0)} for n, t in parts.items()]
        ch.preambles.add(sha)

    @staticmethod
    def event_ids(messages: list, events: list) -> List[List[Optional[str]]]:
        """For each block of each message, the id of the event it is (None: one stored before this
        call's events start, counted after an earlier call)."""
        queue: Dict[str, List[str]] = {}
        for e in events:
            if isinstance(e, dict) and isinstance(e.get("id"), str):
                queue.setdefault(piece_key(e.get("payload")), []).append(e["id"])
        out = []
        for m in messages:
            ids = []
            for piece in pieces([m]):
                taken = queue.get(piece_key(piece))
                ids.append(taken.pop(0) if taken else None)
            out.append(ids)
        return out

    async def steps(self, session, request, ch: Channel, base: dict, placeholder: int, messages: list,
                    ids: List[list], uncounted: Optional[Set[str]], found: dict) -> None:
        """The new steps' counts (the module's doc): of the blocks of this call's events the store has
        not counted (`uncounted`; None: not known, all of them), but those this process has."""
        def due(event) -> bool:
            return bool(event) and event not in ch.counting and (uncounted is None or event in uncounted)

        done = 0
        for start, end in steps_of(messages):
            if done >= STEPS_PER_CALL:
                return
            blocks = [(i, j, b) for i in range(start, end) for j, b in enumerate(blocks_of(messages[i]))]
            todo = [(i, j, b) for i, j, b in blocks if b.get("type") not in THINKING
                    and j < len(ids[i]) and due(ids[i][j])]
            if not todo:
                continue
            # thinking is the thinking count's: the step without it, each block keeping its place
            at = [[j for j, b in enumerate(blocks_of(m)) if b.get("type") not in THINKING] for m in messages[start:end]]
            step = [dict(m, content=[blocks_of(m)[j] for j in js]) for m, js in zip(copy.deepcopy(messages[start:end]), at)]
            if any(not m["content"] for m in step):
                at = [list(range(len(blocks_of(m)))) for m in messages[start:end]]
                step = copy.deepcopy(messages[start:end])
            costs = await self.split(session, request, base, placeholder, step, start)
            if costs is not None:
                costs = {(i, at[i - start][j]): n for (i, j), n in costs.items()}
            if costs is None:                       # not standalone: in the history, by size
                costs = await self.in_history(session, request, base, messages, start, end)
            if costs is None:
                continue
            for (i, j), n in costs.items():
                event = ids[i][j] if j < len(ids[i]) else None
                if due(event):
                    found["counts"][event] = max(n, 0)
                    ch.counting.add(event)
            done += 1

    async def split(self, session, request, base: dict, placeholder: int, step: list, offset: int):
        """{(message index, block index): cost} of a step's blocks but thinking, standalone; None if the
        API will not take the step alone."""
        whole = await self.ask(session, request, dict(base, messages=PLACEHOLDER + step))
        if not isinstance(whole, int):
            return None
        costs, rest = {}, []
        for i, m in enumerate(step):
            for j, b in enumerate(blocks_of(m)):
                kind = b.get("type")
                if kind in THINKING:
                    continue
                n = None
                if kind in TAKEN_OUT:
                    cut = copy.deepcopy(step)
                    cut[i]["content"] = [x for k, x in enumerate(cut[i]["content"]) if k != j]
                    cut = [x for x in cut if x["content"]]
                    c = await self.ask(session, request, dict(base, messages=PLACEHOLDER + cut)) if cut else placeholder
                    n = whole - c if isinstance(c, int) else None
                elif kind == "tool_result":
                    cut = copy.deepcopy(step)
                    cut[i]["content"][j]["content"] = "x"
                    c = await self.ask(session, request, dict(base, messages=PLACEHOLDER + cut))
                    n = whole - c + 1 if isinstance(c, int) else None      # beside a one-word result
                if n is None:
                    rest.append((offset + i, j))
                else:
                    costs[(offset + i, j)] = n
        left = whole - placeholder - sum(costs.values())
        if rest:                                    # tool calls: what is left, shared
            for k, at in enumerate(rest):
                costs[at] = left // len(rest) + (1 if k < left % len(rest) else 0)
        elif costs:                                 # the step's framing, on its last block
            last = list(costs)[-1]
            costs[last] += left
        return costs

    async def in_history(self, session, request, base: dict, messages: list, start: int, end: int):
        """{(message index, block index): cost} of a step counted where it is -- the history to its end
        less the history before it -- shared by the size of each block but thinking; None if refused."""
        before = await self.ask(session, request, dict(base, messages=messages[:start])) if start else 0
        upto = await self.ask(session, request, dict(base, messages=messages[:end]))
        if not (isinstance(before, int) and isinstance(upto, int)):
            return None
        sizes = {(i, j): len(json.dumps(b)) for i in range(start, end)
                 for j, b in enumerate(blocks_of(messages[i])) if b.get("type") not in THINKING}
        total, whole = sum(sizes.values()) or 1, upto - before
        return {at: whole * s // total for at, s in sizes.items()}

    async def thinking(self, session, request, ch: Channel, base: dict, sent: list, context: Optional[list],
                       new_events: Optional[list], found: dict) -> None:
        """The sent thinking's cost, by counting the call with and without it: a new block's is the rise
        over the blocks already counted -- by the store (as the context came), or by this process."""
        events = {**thinking_of(new_events), **thinking_of(context)}
        for s, e in events.items():
            if e.get("counted") and s not in ch.thinking:
                ch.thinking[s] = e.get("tokens") or 0
        sigs = [signature(b) for m in sent if m.get("role") == "assistant"
                for b in blocks_of(m) if b.get("type") in THINKING and signature(b)]
        new = [s for s in sigs if s not in ch.thinking]
        if not new:
            return
        full = await self.ask(session, request, dict(base, messages=sent))
        bare = []
        for m in copy.deepcopy(sent):
            if m.get("role") == "assistant":
                m["content"] = [b for b in m["content"] if b.get("type") not in THINKING]
                if not m["content"]:
                    continue
            bare.append(m)
        without = await self.ask(session, request, dict(base, messages=bare))
        if not (isinstance(full, int) and isinstance(without, int)):
            return
        rise = full - without - sum(ch.thinking[s] for s in sigs if s in ch.thinking)
        for k, s in enumerate(new):
            ch.thinking[s] = max(rise // len(new) + (1 if k < rise % len(new) else 0), 0)
            if s in events:
                found["counts"][events[s]["id"]] = ch.thinking[s]
                ch.counting.add(events[s]["id"])

    async def close(self) -> None:
        """Let counts still being taken finish (briefly)."""
        if self.tasks:
            await asyncio.wait(list(self.tasks), timeout=COUNT_SECONDS * 2)


ANSWERED = "claude_answered"   # the hook's key in the hook server's `request.state`: where a call's answer is kept
RECAPPED = "claude_recap"      # the same, for a recap: (gatherer, session), its answer kept as the session's recap
FILES = "claude_files"         # the same, for what the answer's calls do to files: (gatherer, session, cwd, since)


def is_gemini(model) -> bool:
    """Whether the request's model is a Gemini model (as a gateway names it: gemini-..., or provider/gemini-...)."""
    return isinstance(model, str) and model.lower().rsplit("/", 1)[-1].startswith("gemini")


def _print(gatherer: str, line: str) -> None:
    print(f"[{gatherer}] {line}", flush=True)


class ClaudeContextManager(ProxyHook):
    """The hook: `await hook(request)` -> Claude Code's body with new `messages`, or None.

    Args:
        cwd: the working directory when a request does not state one.
        factory, path: handed to each gatherer's server (`--factory`, `--path`).
        ag_clients: the server client per gatherer (`AgClients` of `ag_client.AgClient` by default).
        adaptor: the adaptor, or its class as "module:Class"; Claude Code's own by default.
        system_messages: "auto" (by the request's model: Gemini "user", any other "keep"), "keep" or
            "user" -- the adaptor's setting for a request (see ClaudeAdaptor).
        count: "on" (a context near its budget counted before it is sent, and every call's new
            events after it is), "check" (only the first), or "off".
        files: "on" (what each tool call did to files, found on disk -- see Files) or "off".
        log: (gatherer, line) -> None, for what each model call came to.
    """
    harness = ClaudeCode()
    ANSWERED, FILES = ANSWERED, FILES

    def __init__(self, cwd: Optional[str] = None, factory: Optional[str] = None, path: Optional[str] = None,
                 ag_clients: Optional[AgClients] = None, log: Callable[[str, str], None] = _print,
                 adaptor: Union[Adaptor, str, None] = None, system_messages: str = "auto", count: str = "on",
                 files: str = "on"):
        args = (["--factory", factory] if factory else []) + \
            [x for p in (path.split(os.pathsep) if path else []) for x in ("--path", p)]
        ag_clients = ag_clients or AgClients(lambda gatherer: AgClient("claude", args=args))
        if files not in ("on", "off"):
            raise ValueError(f"files: {files!r}, not on or off")
        super().__init__(ag_clients, log, Files(ag_clients, log, harness=self.harness) if files == "on" else None)
        self.cwd = cwd
        self.adaptor = load_adaptor(adaptor) if isinstance(adaptor, str) else (adaptor or ClaudeAdaptor())
        if system_messages not in ("auto", "keep", "user"):
            raise ValueError(f"system_messages: {system_messages!r}, not auto, keep or user")
        self.system_messages = system_messages
        if count not in ("on", "check", "off"):
            raise ValueError(f"count: {count!r}, not on, check or off")
        self.counter = Counter(enabled=count != "off", log=log)
        self.count_events = count == "on"
        self.adaptors = {}                                  # one per mode: requests run concurrently
        for mode in ("keep", "user"):
            a = copy.copy(self.adaptor)
            a.system_messages = mode                        # the adaptor's own setting (ClaudeAdaptor)
            self.adaptors[mode] = a

    async def __call__(self, request) -> Optional[dict]:
        body, since = request.body, time.time()
        if self.reporting(request):                       # its own hook's report: a permission it asks (`reported`),
            session = body.get("session_id") if isinstance(body, dict) else None     # answered {} at once: deciding
            if isinstance(session, str) and session:                                  # nothing, its dialog drawn as ever
                self.reported(request, *self.where(request, session))
            return Answer(200, {})
        call = self.harness.call(request.method, request.path, request.headers, body)
        if call is not None and call.session and call.kind in (CallKind.TURN, CallKind.SUBAGENT) and self.permissions:
            agent = next((str(v) for k, v in (request.headers or {}).items() if k.lower() == AGENT_HEADER and v), None)
            self.moved_on(*self.where(request, call.session), agent if call.kind == CallKind.SUBAGENT else None)
        if call is not None and call.session:              # its record of the session, followed (session_files.py)
            self.following(request, *self.where(request, call.session), call)
        if call is None or not call.detail.get("model") or call.kind == CallKind.SUBAGENT:
            if call is not None and call.session:         # a call of its own ag takes no part in: recorded, as it is
                self.called(*self.where(request, call.session), call)
            return None
        session = call.session
        if not session:
            print("a model call with no session id; request unchanged", file=sys.stderr, flush=True)
            return None
        gatherer, channel = self.where(request, session)
        client = self.ag_clients.client(gatherer)
        refused = await self.refused(client, gatherer, channel, getattr(request, "process", None))
        if refused is not None:
            return refused
        if call.kind == CallKind.OTHER:
            self.called(gatherer, channel, call)
            return None                                   # a side call of Claude Code's own: as it is
        messages = body["messages"]
        mode = self.system_messages if self.system_messages != "auto" else \
            ("user" if is_gemini(body.get("model")) else "keep")
        adaptor = self.adaptors[mode]
        continuity = None
        if isinstance(adaptor, ClaudeAdaptor):                    # its ids carry on from the channel's stored history
            continuity = await self.continuity(client, gatherer, channel)
            adaptor = adaptor.for_channel(continuity, body.get("tools"))
        if call.kind == CallKind.RECAP and isinstance(getattr(request, "state", None), dict):
            request.state[RECAPPED] = (gatherer, channel)
        if call.kind in (CallKind.RECAP, CallKind.SUGGESTION, CallKind.COMPACTION):
            self.called(gatherer, channel, call)
            op = "compaction" if call.kind == CallKind.COMPACTION else "context"
            return await self.side_call(request, client, gatherer, channel, body, call.history, call.own,
                                        adaptor, mode, op, call.kind)

        cwd = cwd_of(messages) or self.cwd

        def fell_back(out):                                # Claude Code went back: which case ag took it for
            said = continuity.fallback() if continuity is not None else None      # (adaptor.py's `to_events`)
            if said:
                self.log(gatherer, f"[{channel}] {said}")
        new, out = await self.turn(request, call, gatherer, channel, cwd, messages, "messages", body,
                                   preamble_of({"system": body.get("system"), "tools": body.get("tools")}), since,
                                   adaptor=adaptor, first=fell_back)
        if new is None or new == messages:
            return None                                   # nothing to change: Claude Code's own bytes go through
        return dict(body, messages=new)

    def arrived(self, gatherer: str, channel: str, messages: list) -> None:
        # its last answer and what came after -- its calls' results, tasks' notices: what they say of its asks and tasks
        last = next((i for i in range(len(messages) - 1, -1, -1) if isinstance(messages[i], dict)
                     and messages[i].get("role") == "assistant"), 0)
        self.derive(gatherer, channel, self.harness.read(self.harness.items(messages[last:])), asks=False)

    async def count(self, request, gatherer: str, channel: str, body: dict) -> Optional[int]:
        return await self.counter.exact(request, body)      # its own counter (Counter, here)

    def kept(self, request, gatherer: str, channel: str, call, out: dict, stored) -> None:
        keep_stored(request, gatherer, {CHANNEL: channel}, stored)   # withdrawn, should Claude Code take it back

    def sending(self, new, out: dict):
        if new is not None and "read_id" in out:          # thinking the model has not had: left out, off the read's count
            new, out["left_out_events"] = fresh_thinking(out.get("context"), new)
            out["left_out"] = sum(out["left_out_events"].values())
        return new

    def counting(self, request, client, gatherer: str, channel: str, body: dict, items: list, sent: list, out: dict,
                 preamble: list) -> None:
        self.counter.start(request, client, gatherer, {CHANNEL: channel}, body, items, sent, out)

    @staticmethod
    def where(request, session: str) -> Tuple[str, str]:
        """(gatherer, channel) of a call of `session`: the request's label and the session, else the session for both."""
        return (request.label, session) if request.label else (session, session)

    async def continuity(self, client, gatherer: str, channel: str) -> Continuity:
        """Where the channel's next request carries on (adaptor.py's `to_events`): its last stored events -- TAIL of them
        counted without Claude Code's own notes (COUNTED), the notes among them too -- read from the
        gatherer on every call -- nothing of it is kept here, so a hook server started again carries on as
        this one would. The gatherer not answering: none, and the ids are chained from the request's start."""
        try:
            answer = await client.request("latest", {"gatherer": gatherer, "properties": {CHANNEL: channel}, "n": TAIL,
                                                     "types": list(self.adaptor.outputs),
                                                     "counted": [t for t in self.adaptor.outputs if t in COUNTED]})
        except Exception as exc:  # noqa: BLE001 - never block the model call
            answer = {"error": repr(exc)}
        events = answer.get("events") if isinstance(answer, dict) else None
        if not isinstance(events, list):
            self.log(gatherer, f"[{channel}] the stored history's end not read "
                               f"({answer.get('error') if isinstance(answer, dict) else answer!r}): ids chained from the start")
            return Continuity()
        return Continuity((e["payload"], e["id"]) for e in events if isinstance(e, dict) and isinstance(e.get("id"), str))

    async def refused(self, client, gatherer: str, channel: str, process: Optional[dict]):
        """None when the call may go on: its process opens the session (the server's `claim`), or it
        cannot be told. Else the hook server's Answer refusing it: another process that still runs
        has the session open -- after a /resume to it, say -- and two must never write one session."""
        if not process:
            return None
        begun = time.monotonic()
        try:
            answer = await client.request("claim", {"gatherer": gatherer, "session": channel, "process": process})
        except Exception as exc:  # noqa: BLE001 - a claim that cannot be made never blocks the call
            self.log(gatherer, f"[{channel}] could not claim the session: {exc!r}")
            return None
        if isinstance(answer, dict) and answer.get("error"):          # the call went on regardless: said
            self.log(gatherer, f"[{channel}] could not claim the session after {time.monotonic() - begun:.1f} s: "
                               f"{answer['error']}")
        if not isinstance(answer, dict) or answer.get("claimed") is not False:
            return None
        held = answer.get("holder") or {}
        why = (f"ag: session {channel} is open in another process ({held.get('pid')}, since "
               f"{held.get('opened_at')}): close it there first, or resume another session")
        self.log(gatherer, f"[{channel}] refused: {why}")
        return Answer(400, {"type": "error", "error": {"type": "invalid_request_error", "message": why}})

    async def side_call(self, request, client, gatherer: str, channel: str, body: dict, history: list,
                        prompt: list, adaptor, mode: str, op: str, what: str) -> Optional[dict]:
        """A side call's body (a prompt suggestion, a compaction): the context the session's next call
        would get, read only (`op`: the server's `context`, or `compaction`, which builds first), with
        the call's own message after it; None (Claude Code's own) when there is none."""
        out = {}
        new, note = await call_ag(client, gatherer, {CHANNEL: channel}, cwd_of(history) or self.cwd, history,
                                  adaptor, out=out, limit=getattr(request, "limit", None), op=op,
                                  preamble=preamble_of({"system": body.get("system"), "tools": body.get("tools")}))
        self.log(gatherer, f"[{channel}] {what}: {note}")
        if new is None:
            return None
        new, _ = fresh_thinking(out.get("context"), new)
        joined = new + [dict(m) for m in prompt]
        joined = back.as_user(back.tools_placed(joined)) if mode == "user" else back.placed(back.tools_placed(joined))
        return dict(body, messages=joined)

    def answer_items(self, output_items: list) -> list:
        return [{"role": "assistant", "content": output_items}]

    async def failed(self, request, status: Optional[int], error: str, withdrawn: Optional[bool] = None) -> None:
        """ProxyHook's (`call_failed` recorded), and for a call Claude Code hung up on (HUNG_UP: the user pressed Esc)
        before the answer was through, the events it stored withdrawn too. Before any of the answer, Claude Code puts
        the user's message back in its input box and never sends it again; after, it sends it again with its next call,
        and storing it again keeps it (the server's `withdraw`). Withdrawn first: a reader that finds the hang-up finds
        what it withdrew with it (the platform tells a message taken back from a turn stopped by the two together),
        and the hang-up says it withdrew (`withdrawn`). Not when Claude Code's process has ended (`harness_ended`): its
        terminal closed -- Claude Code drops its calls only once its process is gone -- and its record keeps the
        message, which a resumed session shows and sends with its next call."""
        if status == HUNG_UP:
            if await self.harness_ended(request):
                withdrawn = False
                kept = (getattr(request, "state", None) or {}).get(self.ANSWERED)
                if kept is not None:
                    self.log(kept[0], f"[{kept[1]}] hung up as its process ended: what the call stored kept")
            else:
                withdrawn = await report_withdrawn(self.ag_clients, request)
        await super().failed(request, status, error, withdrawn)

    async def side_answered(self, request, status: int, answer) -> bool:
        """A recap's answer, kept as its session's recap (`recap`): the text of its answer, if any."""
        recapped = (getattr(request, "state", None) or {}).get(RECAPPED)
        if recapped is None:
            return False
        if status == 200 and isinstance(answer, dict) and not answer.get("error"):
            reply = self.harness.read(self.harness.items(self.answer_items(answer.get("output_items") or [])))
            await self.recapped(*recapped, self.harness.recap(reply))
        return True
