"""One loss-based progression, independent of the direction of the next trade."""
from math import isfinite


# (label, cap on base notional, reference move for loss-based sizing)
SIGNAL_CASES = (("fixed", 1, None), ("double2", 2, None), ("loss2", 2, .05),
                ("double4", 4, None), ("loss4", 4, .05))


def next_multiplier(multiplier, pnl, base, cap, recovery_move=None):
    """pnl is the last trade's realized result in the same currency as base.

    With a reference move, add enough notional that a move of that size on
    the extra exposure would offset this one loss, subject to the cap.
    Without it, use classic doubling as a comparison.
    """
    if not all(map(isfinite, (multiplier, pnl, base, cap))) or min(multiplier, cap) < 1 or base <= 0:
        raise ValueError("Invalid sizing inputs")
    if recovery_move is not None and (not isfinite(recovery_move) or recovery_move <= 0):
        raise ValueError("The reference move must be positive")
    if pnl >= 0:
        return 1
    if recovery_move is None:
        return min(cap, 2 * multiplier)
    return min(cap, 1 + (-pnl) / (base * recovery_move))
