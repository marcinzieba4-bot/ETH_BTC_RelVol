"""USD cash accounting for inverse options. This module never places orders."""
from dataclasses import dataclass
from math import copysign
from statistics import mean

ASSETS = ("ETH", "BTC")
ROLES = ("atm_put", "atm_call", "wing_put", "wing_call")
BASE = 10_000.0  # one basis point of one side equals $1
WINDOW = 26
BUFFER = .0025


@dataclass(frozen=True)
class Leg:
    asset: str
    role: str
    strike: float
    qty: float  # signed units of underlying
    index: float
    coin: float  # positive execution price per unit, denominated in underlying

    @property
    def debit(self):
        return self.qty * self.index * self.coin

    @property
    def trade_fee(self):
        return abs(self.qty) * self.index * min(.0003, .125 * self.coin)

    def settle(self, price):
        sign = 1 if self.role.endswith("call") else -1
        intrinsic = max(sign * (price - self.strike), 0)
        fee = abs(self.qty) * min(.00015 * price, .125 * intrinsic)
        return self.qty * intrinsic, fee


def package(quotes, units, wing_sale=None, protect=True, slip_bp=None, *, long_asset="ETH", eth_sale=None):
    """Buy the long straddle, optionally sell its wings and protect the short.

    The direction is set before pricing so both sides incur trading costs.
    """
    # Preserve the original ETH-only keyword for existing callers.
    if eth_sale is not None:
        if wing_sale is not None or long_asset != "ETH":
            raise ValueError("Use wing_sale for the long-side wing fraction")
        wing_sale = eth_sale
    if wing_sale is None:
        wing_sale = 1.0
    if long_asset not in ASSETS:
        raise ValueError("Unknown long asset")
    if not 0 <= wing_sale <= 1 or any(units[a] <= 0 for a in ASSETS):
        raise ValueError("Invalid size or wing fraction")
    legs = []
    for q in quotes:
        asset, role = q["asset"], q["role"]
        qty = units[asset] * (1 if asset == long_asset else -1)
        if role.startswith("wing"):
            qty *= -wing_sale if asset == long_asset else -int(protect)
        if qty == 0:
            continue
        if slip_bp is None:
            price = q["ask"] if qty > 0 else q["bid"]
        else:
            if slip_bp < 0:
                raise ValueError("Negative slippage")
            price = max(0, q["mark"] + copysign(slip_bp / 10_000, qty))
        legs.append(Leg(asset, role, q["strike"], qty, q["index"], price))
    expected = {(a, r) for a in ASSETS for r in ROLES if r.startswith("atm") or
                (wing_sale if a == long_asset else protect)}
    if len(legs) != len(expected) or {(l.asset, l.role) for l in legs} != expected:
        raise ValueError("Missing or duplicate leg")
    for a in ASSETS:
        k = {l.role: l.strike for l in legs if l.asset == a}
        if k["atm_call"] != k["atm_put"] or not (
                0 <= k.get("wing_put", 0) < k["atm_call"] < k.get("wing_call", float("inf"))):
            raise ValueError("Invalid straddle or wing strikes")
    return legs


def entry(legs, combo=False):
    """Signed USD premium and entry fees. Combo assumes two eligible fills."""
    premium = sum(l.debit for l in legs)
    if combo:
        fees = sum(max(sum(l.trade_fee for l in legs if l.asset == a and l.qty * d > 0)
                       for d in (-1, 1)) for a in ASSETS)
    else:
        fees = sum(l.trade_fee for l in legs)
    return premium, fees


def settle(legs, prices):
    """Gross USD intrinsic and positive delivery fees, before the entry debit."""
    cash, fees = zip(*(l.settle(prices[l.asset]) for l in legs))
    return sum(cash), sum(fees)


def forecast(legs, past_ratios):
    """Apply the prior 26 paired delivery/entry returns to today's actual strikes."""
    if len(past_ratios) < WINDOW:
        return None
    spot = {l.asset: l.index for l in legs}
    payoffs = []
    for ratio in past_ratios[-WINDOW:]:
        gross, fees = settle(legs, {a: spot[a] * ratio[a] for a in ASSETS})
        payoffs.append(gross - fees)
    return mean(payoffs)


def bounds(legs):
    """Return the larger short-side loss and the smaller long-side payout at the wings."""
    values = {}
    for a in ASSETS:
        side = {l.role: l for l in legs if l.asset == a}
        if not all(r in side for r in ROLES):
            raise ValueError("Both wing pairs required")
        k = side["atm_call"].strike
        widths = (k - side["wing_put"].strike, side["wing_call"].strike - k)
        qty = side["atm_call"].qty
        if any(side[r].qty != -qty for r in ("wing_call", "wing_put")):
            raise ValueError("Full-size wings required")
        if qty < 0:
            values["loss"] = -qty * max(widths)
        else:
            values["gain"] = qty * min(widths)
    return values["loss"], values["gain"]
