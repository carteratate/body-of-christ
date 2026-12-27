"""Who a run may call, and how much it may spend.

Three run modes, from the plan's boundaries (#686):

- ``offline``       fakes only. The default. No network, no credentials, zero spend.
- ``subscription``  fakes plus the Claude Code subscription judge. Never an API key: a
                    subscription provider that cannot prove it runs on the plan refuses
                    itself (2C); this module only refuses everything that is not one.
- ``paid``          ordinary production APIs, only under a cap Carter authorized. No cap
                    is authorized by the plan, so nothing constructs this mode today
                    without one written by hand.

Every provider declares its ``billing`` and calls :meth:`SpendPolicy.check` before it
does anything. Paid calls also reserve their worst-case cost first, so concurrent workers
cannot jointly overrun the cap, and settle the actual cost after.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from decimal import Decimal
from collections.abc import Iterable
from typing import Protocol

from theoeval.records import Attempt, Billing, Manifest, RunMode

_ALLOWED: dict[RunMode, frozenset[Billing]] = {
    "offline": frozenset({"fake"}),
    "subscription": frozenset({"fake", "subscription"}),
    "paid": frozenset({"fake", "subscription", "paid"}),
}


class PolicyRefused(RuntimeError):
    """A provider the run's mode does not allow was about to be called."""


class BudgetExhausted(RuntimeError):
    """The cap cannot cover the next request's worst case. Stop scheduling."""


class WorstCaseExceeded(BudgetExhausted):
    """A request cost more than its reserved worst case: the bound was wrong, and the money
    is spent. Distinct from an ordinary stop at the cap, so it is reported plainly."""


class Provider(Protocol):
    name: str
    billing: Billing


@dataclass
class SpendPolicy:
    mode: RunMode = "offline"
    cap_usd: Decimal | None = None
    authorized_by: str | None = None
    _spent: Decimal = field(default=Decimal("0"), init=False)
    _reserved: Decimal = field(default=Decimal("0"), init=False)
    _lock: threading.Lock = field(default_factory=threading.Lock, init=False, repr=False)

    def __post_init__(self) -> None:
        if self.mode == "paid":
            if self.cap_usd is None or self.cap_usd <= 0 or not self.authorized_by:
                raise PolicyRefused("a paid run needs a positive cap and who authorized it")
        elif self.cap_usd is not None:
            raise PolicyRefused(f"a {self.mode} run spends nothing; it takes no cap")

    def check(self, provider: Provider) -> None:
        if provider.billing not in _ALLOWED[self.mode]:
            raise PolicyRefused(
                f"{provider.name} bills as {provider.billing!r}; a {self.mode} run allows "
                f"only {sorted(_ALLOWED[self.mode])}"
            )

    @classmethod
    def from_manifest(cls, manifest: Manifest, attempts: Iterable[Attempt] = ()) -> SpendPolicy:
        """The policy a run was started under, carrying the spend its attempts already settled.

        A resumed paid run must not start again at $0. An attempt is appended once with its
        reservation before dispatch and again when settled, so only its last record counts.
        An attempt whose last record still holds a reservation died mid-request and what it
        spent is unknown: refuse until someone settles it by hand.
        """
        policy = cls(manifest.mode, manifest.cap_usd, manifest.authorized_by)
        from theoeval.artifacts import latest_attempts

        for a in latest_attempts(attempts):
            if a.reserved_usd:
                raise PolicyRefused(f"attempt {a.attempt_id} still holds {a.reserved_usd} reserved; settle it first")
            if a.spend_usd:
                policy._spent += a.spend_usd
        return policy

    def reserve(self, worst_case_usd: Decimal) -> Decimal:
        """Hold the worst case of one paid request before dispatching it."""
        if self.mode != "paid":
            raise PolicyRefused(f"a {self.mode} run reserves no dollars")
        if worst_case_usd <= 0:
            raise PolicyRefused("a paid request's worst case must be positive")
        assert self.cap_usd is not None
        with self._lock:
            if self._spent + self._reserved + worst_case_usd > self.cap_usd:
                raise BudgetExhausted(
                    f"cap {self.cap_usd} cannot cover {worst_case_usd} more "
                    f"(spent {self._spent}, reserved {self._reserved})"
                )
            self._reserved += worst_case_usd
            return worst_case_usd

    def settle(self, reserved: Decimal, actual_usd: Decimal) -> None:
        """Release a reservation and record what the request actually cost.

        An actual cost above its reservation means the worst-case bound was wrong: the cost
        is still recorded (it was spent), then the run is stopped.
        """
        if self.mode != "paid":
            raise PolicyRefused(f"a {self.mode} run settles no dollars")
        with self._lock:
            if reserved > self._reserved:
                raise PolicyRefused(f"settling {reserved} but only {self._reserved} is reserved")
            self._reserved -= reserved
            self._spent += actual_usd
        if actual_usd > reserved:
            raise WorstCaseExceeded(f"a request cost {actual_usd}, above its worst case {reserved}; stop the run")

    @property
    def spent(self) -> Decimal:
        return self._spent

    @property
    def reserved(self) -> Decimal:
        return self._reserved
