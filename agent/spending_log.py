"""Tracks sats spent per agent session."""

import time
from dataclasses import dataclass, field


@dataclass
class PaymentRecord:
    """Single payment event."""

    url: str
    sats: int
    payment_hash_prefix: str
    timestamp: float = field(default_factory=time.time)


class SpendingLog:
    """
    In-memory log of all Lightning payments made during an agent session.

    Records are printed at session end for transparency.
    """

    def __init__(self) -> None:
        self._records: list[PaymentRecord] = []

    def record(self, url: str, sats: int, payment_hash: str) -> None:
        """Log a payment. Truncates payment_hash to first 16 chars for display."""
        self._records.append(
            PaymentRecord(
                url=url,
                sats=sats,
                payment_hash_prefix=payment_hash[:16] + "...",
            )
        )

    @property
    def total_sats(self) -> int:
        """Total sats spent this session."""
        return sum(r.sats for r in self._records)

    def print_summary(self) -> None:
        """Print all payments to stdout."""
        if not self._records:
            print("\n[Spending log: no payments this session]")
            return
        print("\n── Spending Log ──────────────────────────────────")
        for r in self._records:
            ts = time.strftime("%H:%M:%S", time.localtime(r.timestamp))
            print(f"  {ts}  {r.sats:>4} sat  {r.url}  [{r.payment_hash_prefix}]")
        print(f"  Total: {self.total_sats} sats")
        print("──────────────────────────────────────────────────\n")
