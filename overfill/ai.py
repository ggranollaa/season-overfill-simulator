"""Claude features: stakeholder brief, what-if chat, plain-English buyer priorities.

Rule: Python computes every number. Claude only explains numbers it is given, or
asks Python for new ones through the run_scenario tool.

Spending guard for the public link:
* answers are cached per scenario (same inputs -> no new call)
* each browser session gets AI_CALLS_PER_SESSION calls, the whole app AI_CALLS_PER_DAY
* max_tokens is small and effort is low
With no API key (or the cap reached), every feature falls back to a written template.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
from typing import Callable, Literal

import anthropic
import streamlit as st
from pydantic import BaseModel, Field

from . import config
from .allocation import AllocationRules

# ---------------------------------------------------------------- client + guard


def _api_key() -> str | None:
    try:
        key = st.secrets.get("ANTHROPIC_API_KEY")  # Streamlit Cloud: App settings > Secrets
    except Exception:  # no secrets file
        key = None
    return key or os.environ.get("ANTHROPIC_API_KEY")


@st.cache_resource
def _client(key: str) -> anthropic.Anthropic:
    return anthropic.Anthropic(api_key=key, max_retries=2, timeout=45)


@st.cache_resource
def _daily_counter() -> dict:
    return {}


def ai_available() -> bool:
    return _api_key() is not None


def calls_left() -> int:
    used = st.session_state.get("ai_calls", 0)
    return max(config.AI_CALLS_PER_SESSION - used, 0)


def _take_call() -> str | None:
    """Reserve one API call. Returns a reason string if not allowed."""
    if not ai_available():
        return "No Claude API key is set, so this is the built-in template."
    if calls_left() <= 0:
        return "This session has used its AI calls (spending guard), so this is the built-in template."
    day = dt.date.today().isoformat()
    counter = _daily_counter()
    if counter.get(day, 0) >= config.AI_CALLS_PER_DAY:
        return "The app hit today's AI limit (spending guard), so this is the built-in template."
    counter[day] = counter.get(day, 0) + 1
    st.session_state["ai_calls"] = st.session_state.get("ai_calls", 0) + 1
    return None


def _text(resp) -> str:
    return "".join(b.text for b in resp.content if b.type == "text").strip()


def _call(**kwargs):
    """One Messages API call with the app defaults. Raises anthropic errors to the caller."""
    client = _client(_api_key())
    kwargs.setdefault("model", config.AI_MODEL)
    kwargs.setdefault("output_config", {"effort": "low"})
    return client.messages.create(**kwargs)


def _friendly_error(e: Exception) -> str:
    if isinstance(e, anthropic.AuthenticationError):
        return "The Claude API key was rejected. Check the key in the app's secrets."
    if isinstance(e, anthropic.RateLimitError):
        return "Claude is rate-limited right now. Showing the built-in template."
    if isinstance(e, anthropic.APIConnectionError):
        return "Couldn't reach Claude. Showing the built-in template."
    if isinstance(e, anthropic.APIStatusError):
        return f"Claude returned an error ({e.status_code}). Showing the built-in template."
    return "Something went wrong calling Claude. Showing the built-in template."


# ---------------------------------------------------------------- stakeholder brief

BRIEF_SYSTEM = f"""You write short updates for marketing and sales leaders at {config.COMPANY}, \
a consumer products company that sells outdoor storage to retailers.

Write exactly three sentences, in plain English, for a reader who is not a planner:
1. What is happening (orders vs plan, and whether consumers are really buying more).
2. What the recommended fill level does to the season: does product last through the July 4th promo, \
and when next season's product arrives.
3. The decision or ask for them.

Rules:
- Use only the numbers and dates in the data. Never calculate new numbers or guess.
- Round to whole percents and say dates as "the week of May 10", not week numbers alone.
- No jargon: do not say MAPE, WAPE, bias, OTIF, SKU or allocation. Say "the 150-gallon deck box", "orders", "on-time, complete orders".
- No headings, bullets or preamble. Just the three sentences."""


def _template_brief(ctx: dict) -> str:
    rec = ctx["recommended_fill_pct"]
    orders = ctx.get("promo", {}).get("orders_vs_plan_during_promo_pct", ctx["orders_vs_plan_pct"])
    s = (
        f"Orders for the {ctx['product']} are running {orders:+.0f}% versus plan for the next few weeks, "
        f"and shoppers are buying {ctx['consumer_sales_vs_plan_pct']:+.0f}% versus plan at the register ({ctx['trend_flag'].lower()}). "
    )
    if ctx["selected"]["covers_season"]:
        s += (
            f"If we fill orders up to {ctx['selected']['fill_pct']:.0f}% of forecast, product lasts through the July 4th promo "
            f"(week of {ctx['july4_week_of']}), and next season's product arrives the week of {ctx['next_supply_week_of']}. "
        )
    else:
        s += (
            f"If we fill orders up to {ctx['selected']['fill_pct']:.0f}% of forecast, we run out the week of "
            f"{ctx['selected']['runs_out_week_of']}, which misses the July 4th promo, and next season's product doesn't arrive "
            f"until the week of {ctx['next_supply_week_of']}. "
        )
    s += (
        f"We recommend filling up to {rec:.0f}%, the most we can ship and still cover the July 4th promo; "
        "please plan promotions around that, and let us know if any account needs priority."
    )
    return s


@st.cache_data(show_spinner=False, max_entries=200)
def _brief_cached(ctx_json: str) -> str:
    resp = _call(
        max_tokens=1200,
        system=BRIEF_SYSTEM,
        messages=[{"role": "user", "content": f"Data (JSON):\n{ctx_json}\n\nWrite the three-sentence update."}],
    )
    if resp.stop_reason == "refusal":
        raise RuntimeError("refusal")
    return _text(resp)


class _GuardBlocked(Exception):
    pass


def _brief_from_cache_or_call(ctx_json: str) -> str:
    """A scenario this session already briefed is served from cache without using a call."""
    seen = st.session_state.setdefault("_brief_seen", set())
    if ctx_json not in seen:
        why = _take_call()
        if why:
            raise _GuardBlocked(why)
        seen.add(ctx_json)
    return _brief_cached(ctx_json)


def stakeholder_brief(ctx: dict) -> tuple[str, str]:
    """Returns (text, note). note is '' when Claude wrote it, else why the template was used."""
    if not ai_available():
        return _template_brief(ctx), "No Claude API key is set, so this is the built-in template."
    try:
        return _brief_from_cache_or_call(json.dumps(ctx, sort_keys=True, default=str)), ""
    except _GuardBlocked as g:
        return _template_brief(ctx), str(g)
    except Exception as e:  # noqa: BLE001 - fall back to the template on any API problem
        return _template_brief(ctx), _friendly_error(e)


# ---------------------------------------------------------------- plain-English priorities


class Minimum(BaseModel):
    retailer: str = Field(description="Retailer name, exactly as listed")
    min_fill_pct: float = Field(description="Minimum fill rate in percent, e.g. 98 for 98%")


class ParsedPriorities(BaseModel):
    mode: Literal["fair_share", "max_otif", "priority"] = Field(
        description="How to split what is left after minimums: fair_share = same fill rate for everyone; "
        "max_otif = complete as many order lines in full as possible; priority = fill buyers in a ranked order"
    )
    minimums: list[Minimum] = Field(default_factory=list)
    rank: list[str] = Field(default_factory=list, description="Retailer names in priority order, only for mode=priority")
    summary: str = Field(description="One plain-English sentence restating the rules, for the planner to confirm")
    unclear: str = Field(default="", description="Anything in the request that could not be turned into a rule, else empty")


PRIORITY_SYSTEM = """You turn a supply planner's plain-English instructions about which buyers get product first \
into allocation rules. Only use these rule types:
- minimums: a retailer must get at least X% of what it ordered
- mode fair_share: everyone else at the same fill rate (default when the planner says "fair", "evenly" or gives no rule)
- mode max_otif: complete as many order lines in full as possible ("maximize OTIF", "on time in full", "complete orders")
- mode priority: fill retailers fully in a ranked order
Use retailer names exactly as listed. If the planner names a retailer loosely ("the big box account", "Northstar"), \
map it to the listed name. Put anything you can't express in 'unclear'. Do not invent minimums."""


def _match_retailer(name: str, retailers: list[str]) -> str | None:
    n = name.lower()
    for r in retailers:
        if n == r.lower() or n in r.lower() or r.lower().split()[0] in n:
            return r
    return None


def _to_rules(p: ParsedPriorities, retailers: list[str]) -> tuple[AllocationRules, list[str]]:
    problems = []
    mins = {}
    for m in p.minimums:
        r = _match_retailer(m.retailer, retailers)
        pct = m.min_fill_pct / 100 if m.min_fill_pct > 1.5 else m.min_fill_pct
        if r is None:
            problems.append(f"Unknown retailer '{m.retailer}' was ignored.")
        elif not 0 <= pct <= 1:
            problems.append(f"Minimum for {r} ({m.min_fill_pct}) is outside 0-100% and was ignored.")
        else:
            mins[r] = pct
    rank = [r for r in (_match_retailer(x, retailers) for x in p.rank) if r]
    if p.mode == "priority" and not rank:
        problems.append("Priority order had no known retailers, so fair share is used.")
        return AllocationRules("fair_share", mins), problems
    return AllocationRules(p.mode, mins, rank), problems


def _keyword_priorities(text: str, retailers: list[str]) -> ParsedPriorities:
    """No-API fallback: catches the common phrasings."""
    t = text.lower()
    mode = "max_otif" if ("otif" in t or "in full" in t or "complete" in t) else "fair_share"
    mins = []
    for r in retailers:
        key = r.split()[0].lower()
        if key in t or (r == "Northstar Home" and ("big box" in t or "big-box" in t)):
            seg = t[t.find(key) if key in t else t.find("big"):]
            m = re.search(r"(\d{2,3}(?:\.\d+)?)\s*%", seg[:80])
            if m:
                mins.append(Minimum(retailer=r, min_fill_pct=float(m.group(1))))
    rules = ", ".join(f"{m.retailer} at {m.min_fill_pct:.0f}%+" for m in mins)
    summary = ("Keep " + rules + ", then " if rules else "") + (
        "maximize on-time, in-full order lines for everyone." if mode == "max_otif" else "share the rest evenly."
    )
    return ParsedPriorities(mode=mode, minimums=mins, summary=summary[0].upper() + summary[1:])


def parse_priorities(text: str, retailers: list[str]) -> tuple[AllocationRules, str, list[str], str]:
    """Plain English -> (rules, summary to confirm, problems, note)."""
    note = ""
    parsed = None
    why = _take_call() if text.strip() else "empty"
    if why is None:
        try:
            client = _client(_api_key())
            resp = client.messages.parse(
                model=config.AI_MODEL,
                max_tokens=1500,
                output_config={"effort": "low"},
                system=PRIORITY_SYSTEM,
                messages=[{"role": "user", "content": f"Retailers: {retailers}\n\nPlanner says: {text}"}],
                output_format=ParsedPriorities,
            )
            parsed = resp.parsed_output
        except Exception as e:  # noqa: BLE001
            note = _friendly_error(e).replace("Showing the built-in template.", "Used simple keyword matching instead.")
    elif why != "empty":
        note = why.replace("this is the built-in template", "this used simple keyword matching")
    if parsed is None:
        parsed = _keyword_priorities(text, retailers)
    rules, problems = _to_rules(parsed, retailers)
    if parsed.unclear:
        problems.append(f"Not turned into a rule: {parsed.unclear}")
    return rules, parsed.summary, problems, note


# ---------------------------------------------------------------- what-if chat

CHAT_SYSTEM = f"""You are a demand planning assistant inside the Season Overfill Simulator at {config.COMPANY}. \
You help planners and their marketing and sales partners understand overfill decisions for the Spring/Summer 2027 season.

You get the current scenario as JSON. For any number that isn't in it (a different fill %, a different SKU), \
call the run_scenario tool. Never do the arithmetic yourself. Never invent numbers.
Answer in 2-4 short sentences of plain English. Say dates as "the week of May 10". \
If a question is outside this tool's data, say so briefly."""

RUN_SCENARIO_TOOL = {
    "name": "run_scenario",
    "description": "Run the overfill scenario math for one SKU at a given fill %. Returns runout week and dates, "
    "whether supply covers the season including the July 4th promo, leftover units, highest safe fill %, "
    "and the trend flag.",
    "input_schema": {
        "type": "object",
        "properties": {
            "sku": {"type": "string", "description": "SKU id, e.g. EG-DB150"},
            "fill_pct": {"type": "number", "description": "Fill % of forecast, e.g. 105 for 105%"},
        },
        "required": ["sku", "fill_pct"],
        "additionalProperties": False,
    },
    "strict": True,
}


def chat_answer(
    question: str, history: list[dict], ctx: dict, run_tool: Callable[[str, float], dict]
) -> tuple[str, str]:
    """Returns (answer, note). history = prior [{'role','content'}] text turns."""
    msgs = [{"role": h["role"], "content": h["content"]} for h in history[-6:]]
    msgs.append(
        {"role": "user", "content": f"Current scenario (JSON):\n{json.dumps(ctx, default=str)}\n\nQuestion: {question}"}
    )
    for _ in range(4):  # at most 3 tool round-trips
        why = _take_call()
        if why:
            return "", why
        try:
            resp = _call(max_tokens=2000, system=CHAT_SYSTEM, tools=[RUN_SCENARIO_TOOL], messages=msgs)
        except Exception as e:  # noqa: BLE001
            return "", _friendly_error(e).replace(" Showing the built-in template.", "")
        if resp.stop_reason == "refusal":
            return "", "Claude declined to answer that one."
        if resp.stop_reason != "tool_use":
            return _text(resp), ""
        msgs.append({"role": "assistant", "content": resp.content})
        results = []
        for block in resp.content:
            if block.type == "tool_use":
                try:
                    out = run_tool(block.input["sku"], float(block.input["fill_pct"]))
                    results.append({"type": "tool_result", "tool_use_id": block.id, "content": json.dumps(out, default=str)})
                except Exception as e:  # noqa: BLE001
                    results.append(
                        {"type": "tool_result", "tool_use_id": block.id, "content": f"Error: {e}", "is_error": True}
                    )
        msgs.append({"role": "user", "content": results})
    return "", "That question needed too many steps. Try asking it more simply."
