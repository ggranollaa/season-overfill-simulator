"""Check Claude's writing against the numbers Python computed.

Every number and date in the AI text is pulled out and matched against the
values we sent Claude. Anything that doesn't match is flagged, so a planner
never forwards a brief with a made-up number in it.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

MONTHS = "Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec"
DATE_RE = re.compile(rf"\b({MONTHS})[a-z]*\.?\s+(\d{{1,2}})\b")
NUM_RE = re.compile(r"(\$)?(\d[\d,]*(?:\.\d+)?)\s*(%|percent|percentage points|points|pts|million|m\b|k\b|thousand)?", re.I)
# numbers that are part of names, not claims
IGNORE = [r"\b150[- ]gallon\b", r"\b150-gal\b", r"\b70[- ]gallon\b", r"July 4(th)?", r"Fourth of July", r"\b2027\b",
          r"\b6\s?x\s?4\b", r"\b80[- ]?(qt|quart)\b", r"\b2[- ]seat\b", r"\bEG-[A-Z]+\d+\b", r"\bFW27\b", r"\bSS27\b"]


@dataclass
class Claim:
    text: str
    kind: str  # "number" | "date"
    ok: bool


def _allowed(ctx) -> tuple[list[float], set[str]]:
    nums: list[float] = []
    dates: set[str] = set()

    def walk(v):
        if isinstance(v, bool) or v is None:
            return
        if isinstance(v, (int, float)):
            nums.append(float(v))
        elif isinstance(v, str):
            for m in DATE_RE.finditer(v):
                dates.add(f"{m.group(1)} {int(m.group(2))}")
            for m in NUM_RE.finditer(v):
                try:
                    nums.append(float(m.group(2).replace(",", "")))
                except ValueError:
                    pass
        elif isinstance(v, dict):
            for x in v.values():
                walk(x)
        elif isinstance(v, (list, tuple)):
            for x in v:
                walk(x)

    walk(ctx)
    return nums, dates


def _matches(x: float, allowed: list[float], is_pct: bool) -> bool:
    for a in allowed:
        for cand in (a, abs(a)):
            if is_pct:
                if abs(x - cand) <= 0.6 or abs(x - round(cand)) < 1e-9:
                    return True
                # differences like "7 points above plan" from 107% -> allow pct - 100
                if abs(x - abs(cand - 100)) <= 0.6:
                    return True
            elif abs(x - cand) <= max(0.6, 0.015 * abs(cand)):
                return True
    return False


def check_text(text: str, ctx: dict) -> list[Claim]:
    nums, dates = _allowed(ctx)
    clean = text
    for pat in IGNORE:
        clean = re.sub(pat, " ", clean, flags=re.I)
    claims: list[Claim] = []
    for m in DATE_RE.finditer(clean):
        d = f"{m.group(1)} {int(m.group(2))}"
        claims.append(Claim(m.group(0), "date", d in dates))
    clean = DATE_RE.sub(" ", clean)
    for m in NUM_RE.finditer(clean):
        raw = m.group(0).strip()
        val = float(m.group(2).replace(",", ""))
        unit = (m.group(3) or "").lower()
        if unit in ("million", "m"):
            val *= 1_000_000
        elif unit in ("k", "thousand"):
            val *= 1_000
        is_pct = unit in ("%", "percent", "percentage points", "points", "pts")
        claims.append(Claim(raw, "number", _matches(val, nums, is_pct)))
    return claims


def summary(claims: list[Claim]) -> tuple[bool, str]:
    if not claims:
        return True, "No numbers to check."
    bad = [c.text for c in claims if not c.ok]
    if not bad:
        return True, f"Verified: all {len(claims)} numbers and dates match the model's results."
    return False, f"{len(bad)} of {len(claims)} numbers or dates don't match the model: " + ", ".join(bad)
