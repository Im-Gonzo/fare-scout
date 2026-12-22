from dataclasses import dataclass
from typing import Mapping, Iterable
import re


@dataclass(frozen=True)
class FeeRange:
    low: float
    high: float


@dataclass(frozen=True)
class BagPolicy:
    carry_on_free: int | None
    carry_on_fee: FeeRange | None
    checked_free: int | None
    checked_fees: Mapping[int, FeeRange]
    raw: tuple[str, ...]
    unparsed: tuple[str, ...]


def _fee(text):
    amount = r'(?:[A-Za-z]{2,3}\s*)?[$€£]?\s*(\d[\d,]*(?:\.\d+)?)'
    m = re.fullmatch(r'\s*' + amount + r'(?:\s*[-–]\s*' + amount + r')?\s*', text)
    if not m:
        return None
    low = float(m.group(1).replace(',', ''))
    return FeeRange(low, float(m.group(2).replace(',', '')) if m.group(2) else low)


def parse_baggage(strings: Iterable[str]) -> BagPolicy:
    raw = tuple(strings)
    cf = chf = fee = None
    checked = {}
    unparsed = []
    for s in raw:
        t = s.strip().lower()
        if m := re.fullmatch(r'(\d+)\s+free\s+carry-on(?:s|\s+bags?)?', t):
            cf = int(m.group(1))
        elif re.fullmatch(r'no\s+carry-on.*|carry-on.*not included', t):
            cf = 0
        elif m := re.fullmatch(r'(?:1\s+)?carry-on\s+bag\s*:\s*(.*)', t):
            parsed = _fee(m.group(1))
            if parsed is None:
                unparsed.append(s)
            else:
                fee = parsed
        elif m := re.fullmatch(r'(\d+)\s+free\s+checked\s+bags?', t):
            chf = int(m.group(1))
        elif m := re.fullmatch(r'(\d+)(?:st|nd|rd|th)\s+checked\s+bag\s+free', t):
            chf = max(chf or 0, int(m.group(1)))
        elif t == 'no checked bags':
            chf = 0
        elif m := re.fullmatch(r'(\d+)(?:st|nd|rd|th)\s+checked\s+bag\s*:\s*(.*)', t):
            parsed = _fee(m.group(2))
            if parsed is None:
                unparsed.append(s)
            else:
                checked[int(m.group(1))] = parsed
        else:
            unparsed.append(s)
    return BagPolicy(cf, fee, chf, checked, raw, tuple(unparsed))
