from dataclasses import dataclass


@dataclass(frozen=True)
class CostEstimate:
    low: float
    high: float
    unknown: tuple[str, ...]


def fixed(amount):
    return CostEstimate(amount, amount, ())


def add(a, b):
    return CostEstimate(a.low + b.low, a.high + b.high, tuple(dict.fromkeys(a.unknown + b.unknown)))


def bag_cost(policy, need, travelers, directions):
    if not need.carry_on and not need.checked:
        return fixed(0)
    if policy is None:
        return CostEstimate(0, 0, ('bag policy not fetched',))
    low = high = 0
    unknown = []
    for kind, count, free in (('carry-on', need.carry_on, policy.carry_on_free), ('checked', need.checked, policy.checked_free)):
        for i in range(1, count + 1):
            if free is not None and i <= free:
                continue
            fee = policy.carry_on_fee if kind == 'carry-on' else policy.checked_fees.get(i)
            if fee is None:
                unknown.append(f'{kind} bag {i} fee unknown')
            else:
                low += fee.low
                high += fee.high
    scale = travelers * directions
    return CostEstimate(low * scale, high * scale, tuple(unknown))
