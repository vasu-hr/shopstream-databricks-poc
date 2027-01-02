"""ShopStream event generator.

Writes fake orders, clicks and payments as JSON Lines files, one file per stream per batch:

    <output>/orders/part-....json
    <output>/clicks/part-....json
    <output>/payments/part-....json
    <output>/reference/customers.csv, products.csv   (with --write-reference)
    <output>/_truth/fraud/part-....json               (which payments are fraud, to score your detector)

It uses only the Python standard library, so it runs on your laptop or in a Databricks
notebook, where <output> is a Volume path such as /Volumes/shopstream_dev/bronze/landing.

Problems you can switch on, for the use cases that need them:
    late events, duplicates     --late-rate, --duplicate-rate              (UC-16)
    schema drift                --drift-after N                            (UC-04, UC-09)
    bad records                 --bad-rate                                 (UC-10)
    fraud patterns              --fraud-rate                               (UC-16, UC-41)
    one huge region (skew)      --skew-region US                           (UC-26, UC-42)
    payload as a JSON string    --payload-as-string                        (UC-09, parse_json)
    backfill history            --start 2025-12-01 --step-minutes 60       (UC-12, UC-34)
    refunds for past orders     --refund-rate                              (UC-12, UC-29)

A scenario (--scenario normal | messy | chaos) sets all the rates at once.
Any rate you pass yourself wins over the scenario.

Customer C-10042 always exists, for the GDPR drill (UC-34).

Examples (laptop):
    python src/generator/event_generator.py --output ./landing --batches 5 --write-reference
    python src/generator/event_generator.py --output ./landing --scenario messy --batches 0
    python src/generator/event_generator.py --output ./landing --start 2025-12-01 --step-minutes 60 --batches 720 --interval 0

Example (Databricks notebook):
    import sys; sys.path.append("/Workspace/Users/<you>/shopstream-databricks-poc/src/generator")
    from event_generator import Config, run
    run(Config(output="/Volumes/shopstream_dev/bronze/landing", batches=20, scenario="messy"))
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import random
import time
import uuid
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

# --------------------------------------------------------------------------------------
# Reference data
# --------------------------------------------------------------------------------------

REGIONS = {
    "EU": {"currency": "EUR", "countries": ["DE", "FR", "NL", "ES", "IT"]},
    "UK": {"currency": "GBP", "countries": ["GB"]},
    "US": {"currency": "USD", "countries": ["US"]},
    "IN": {"currency": "INR", "countries": ["IN"]},
    "SG": {"currency": "SGD", "countries": ["SG"]},
    "BR": {"currency": "BRL", "countries": ["BR"]},
}

# Rough centre of each country, so lat/lon look plausible (for haversine_km in UC-17).
COUNTRY_CENTRES = {
    "DE": (51.2, 10.4), "FR": (46.6, 2.2), "NL": (52.1, 5.3), "ES": (40.4, -3.7),
    "IT": (42.8, 12.6), "GB": (53.0, -1.5), "US": (39.8, -98.6), "IN": (21.1, 78.0),
    "SG": (1.35, 103.8), "BR": (-14.2, -51.9),
}

# Approximate units of each currency per 1 USD. Fixed on purpose: this is not an FX source.
FX_PER_USD = {"USD": 1.0, "EUR": 0.92, "GBP": 0.79, "INR": 83.0, "SGD": 1.34, "BRL": 5.0}

CATEGORIES = ["electronics", "fashion", "home", "beauty", "sports", "toys", "books", "grocery"]
BRANDS = ["Acme", "Northwind", "Contoso", "Globex", "Initech", "Umbrella", "Stark", "Wayne"]
FIRST_NAMES = ["Asha", "Ben", "Chen", "Diego", "Emma", "Farah", "Gita", "Hugo", "Ines", "Jon",
               "Kofi", "Lena", "Mia", "Nikhil", "Olga", "Priya", "Raj", "Sara", "Tom", "Yuki"]
LAST_NAMES = ["Silva", "Smith", "Kumar", "Muller", "Tan", "Garcia", "Rossi", "Dubois",
              "Jansen", "Patel", "Brown", "Costa", "Lee", "Novak", "Sato", "Ali"]
TIERS = ["Bronze", "Silver", "Gold", "Platinum"]
PAGE_TYPES = ["home", "category", "product", "search", "cart", "checkout"]
BROWSERS = ["chrome", "safari", "firefox", "edge"]
APP_OS = ["ios", "android"]

GDPR_CUSTOMER_ID = "C-10042"

RATE_FIELDS = ("late_rate", "duplicate_rate", "bad_rate", "fraud_rate", "refund_rate", "drift_after")

SCENARIOS = {
    # Clean data: build the happy path first.
    "normal": dict(late_rate=0.0, duplicate_rate=0.0, bad_rate=0.0, fraud_rate=0.0,
                   refund_rate=0.02, drift_after=None),
    # Some of every problem: everyday practice.
    "messy": dict(late_rate=0.05, duplicate_rate=0.03, bad_rate=0.02, fraud_rate=0.01,
                  refund_rate=0.02, drift_after=5),
    # Lots of every problem: the game day in UC-43.
    "chaos": dict(late_rate=0.15, duplicate_rate=0.10, bad_rate=0.05, fraud_rate=0.05,
                  refund_rate=0.05, drift_after=2),
}


# --------------------------------------------------------------------------------------
# Config
# --------------------------------------------------------------------------------------

@dataclass
class Config:
    output: str
    batches: int = 10                 # 0 = run until stopped
    orders_per_batch: int = 200
    interval_seconds: float = 5.0     # pause between batches
    start: datetime | None = None     # None = live clock; a date = simulated clock (backfill)
    step_minutes: float = 1.0         # simulated time per batch when start is set
    seed: int | None = None
    num_customers: int = 5000
    num_products: int = 500
    scenario: str = "normal"          # normal | messy | chaos: fills any rate left as None
    late_rate: float | None = None
    duplicate_rate: float | None = None
    bad_rate: float | None = None
    fraud_rate: float | None = None
    refund_rate: float | None = None
    drift_after: int | None = None    # batch number from which new fields appear
    skew_region: str | None = None
    skew_share: float = 0.9
    payload_as_string: bool = False
    write_reference: bool = False

    def __post_init__(self):
        if self.scenario not in SCENARIOS:
            raise ValueError(f"unknown scenario {self.scenario!r}, pick one of {list(SCENARIOS)}")
        for key in RATE_FIELDS:
            if getattr(self, key) is None:
                setattr(self, key, SCENARIOS[self.scenario][key])
        if self.skew_region and self.skew_region not in REGIONS:
            raise ValueError(f"unknown region {self.skew_region!r}, pick one of {list(REGIONS)}")
        if self.start is not None and self.start.tzinfo is None:
            self.start = self.start.replace(tzinfo=timezone.utc)
        self.num_customers = max(self.num_customers, 100)  # keeps C-10042 in the pool
        self.num_products = max(self.num_products, 20)


def iso(ts: datetime) -> str:
    return ts.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def parse_iso(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


# --------------------------------------------------------------------------------------
# Generator
# --------------------------------------------------------------------------------------

class ShopStreamGenerator:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.rng = random.Random(cfg.seed)
        self.out = Path(cfg.output)
        self.batch = 0
        self.customers = [self._make_customer(i) for i in range(cfg.num_customers)]
        self.products = [self._make_product(i) for i in range(cfg.num_products)]
        self.by_region: dict[str, list[dict]] = {r: [] for r in REGIONS}
        for c in self.customers:
            self.by_region[c["region"]].append(c)
        self.cards = {c["customer_id"]: [self._card_id() for _ in range(self.rng.randint(1, 2))]
                      for c in self.customers}
        self.recent_orders: deque[dict] = deque(maxlen=5000)   # clean copies, for refunds
        self.resend: list[dict] = []                             # duplicates for the next batch

    # ---- reference data -------------------------------------------------------------

    def _make_customer(self, i: int) -> dict:
        r = self.rng
        region = r.choice(list(REGIONS))
        country = r.choice(REGIONS[region]["countries"])
        lat, lon = COUNTRY_CENTRES[country]
        first, last = r.choice(FIRST_NAMES), r.choice(LAST_NAMES)
        return {
            "customer_id": f"C-{10000 + i}",
            "first_name": first,
            "last_name": last,
            "email": f"{first}.{last}.{i}@example.com".lower(),
            "phone": f"+{r.randint(1, 99)}{r.randint(100000000, 999999999)}",
            "birth_date": (datetime(1950, 1, 1) + timedelta(days=r.randint(0, 25000))).date().isoformat(),
            "region": region,
            "country": country,
            "postcode": f"{r.randint(10000, 99999)}",
            "lat": round(lat + r.uniform(-2, 2), 5),
            "lon": round(lon + r.uniform(-2, 2), 5),
            "tier": r.choices(TIERS, weights=[50, 30, 15, 5])[0],
            "signup_date": (datetime(2020, 1, 1) + timedelta(days=r.randint(0, 2000))).date().isoformat(),
        }

    def _make_product(self, i: int) -> dict:
        r = self.rng
        category = r.choice(CATEGORIES)
        brand = r.choice(BRANDS)
        return {
            "sku": f"P-{1000 + i}",
            "name": f"{brand} {category} item {i}",
            "category": category,
            "brand": brand,
            "price_usd": round(r.lognormvariate(3.2, 0.8), 2),
        }

    def _card_id(self) -> str:
        return "card_" + uuid.UUID(int=self.rng.getrandbits(128)).hex[:12]

    def _uid(self, prefix: str) -> str:
        return f"{prefix}-{uuid.UUID(int=self.rng.getrandbits(128)).hex[:16]}"

    def write_reference(self):
        ref = self.out / "reference"
        ref.mkdir(parents=True, exist_ok=True)
        for name, rows in (("customers", self.customers), ("products", self.products)):
            with open(ref / f"{name}.csv", "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=list(rows[0]))
                w.writeheader()
                w.writerows(rows)

    # ---- clock ----------------------------------------------------------------------

    def now(self) -> datetime:
        if self.cfg.start is None:
            return datetime.now(timezone.utc)
        return self.cfg.start + timedelta(minutes=self.cfg.step_minutes * self.batch)

    def window_seconds(self) -> float:
        if self.cfg.start is None:
            return max(self.cfg.interval_seconds, 1.0)
        return self.cfg.step_minutes * 60

    # ---- one batch ------------------------------------------------------------------

    def pick_customer(self) -> dict:
        if self.cfg.skew_region and self.rng.random() < self.cfg.skew_share:
            return self.rng.choice(self.by_region[self.cfg.skew_region])
        return self.rng.choice(self.customers)

    def make_batch(self) -> dict[str, list]:
        r, cfg = self.rng, self.cfg
        t = self.now()
        drifted = cfg.drift_after is not None and self.batch >= cfg.drift_after
        out = {"orders": [], "clicks": [], "payments": [], "fraud_truth": []}

        # Duplicates held back from the previous batch arrive now.
        out["payments"].extend(self.resend)
        self.resend = []

        # Refunds only for orders from earlier batches, so they change past days.
        self._refunds(out, t)
        new_orders = []

        for _ in range(cfg.orders_per_batch):
            customer = self.pick_customer()
            order_ts = t - timedelta(seconds=r.uniform(0, self.window_seconds()))
            order = self._order(customer, order_ts, drifted)
            out["clicks"].extend(self._session(customer, order_ts, drifted, order))
            out["orders"].append(order)
            out["payments"].append(self._payment(order, customer, order_ts))
            new_orders.append(order)

            # A browse-only session, without an order.
            if r.random() < 0.7:
                other = self.pick_customer()
                out["clicks"].extend(self._session(other, order_ts - timedelta(minutes=r.uniform(0, 30)),
                                                   drifted, None))

            if r.random() < cfg.fraud_rate:
                self._fraud(out, t, drifted)

        # Keep clean copies before the problems below change anything.
        self.recent_orders.extend(dict(o) for o in new_orders)

        self._late(out)
        self._duplicates(out)
        self._bad(out)
        return out

    def _order(self, customer: dict, ts: datetime, drifted: bool) -> dict:
        r = self.rng
        region = customer["region"]
        currency = REGIONS[region]["currency"]
        items = [{"sku": p["sku"], "qty": r.randint(1, 3),
                  "unit_price": round(p["price_usd"] * FX_PER_USD[currency], 2)}
                 for p in r.sample(self.products, r.randint(1, 4))]
        gross = round(sum(i["qty"] * i["unit_price"] for i in items), 2)
        discount = round(gross * r.choice([0, 0, 0, 0.05, 0.1, 0.2]), 2)
        order = {
            "order_id": self._uid("O"),
            "customer_id": customer["customer_id"],
            "order_ts": iso(ts),
            "status": "placed",
            "region": region,
            "currency": currency,
            "channel": r.choice(["web", "web", "app"]),
            "items": items,
            "gross_amount": gross,
            "discount_amount": discount,
            "amount": round(gross - discount, 2),
            "shipping": {"country": customer["country"], "postcode": customer["postcode"],
                         "lat": customer["lat"], "lon": customer["lon"]},
            "is_test": r.random() < 0.005,
        }
        if drifted:  # new fields, for schema evolution
            if r.random() < 0.3:
                order["coupon_code"] = f"SAVE{r.choice([5, 10, 20])}"
            order["delivery"] = {"type": r.choice(["standard", "express"]), "promised_days": r.randint(1, 7)}
        return order

    def _payment(self, order: dict, customer: dict, order_ts: datetime, card: str | None = None,
                 country: str | None = None, delay_s: float | None = None) -> dict:
        r = self.rng
        if delay_s is None:
            # Mostly within 10 minutes. About 3% come 25-40 minutes later: outside a 20-minute join window.
            delay_s = r.uniform(25 * 60, 40 * 60) if r.random() < 0.03 else r.uniform(5, 600)
        return {
            "payment_id": self._uid("PAY"),
            "order_id": order["order_id"],
            "card_id": card or r.choice(self.cards[customer["customer_id"]]),
            "amount": order["amount"],
            "currency": order["currency"],
            "card_country": country or customer["country"],
            "payment_ts": iso(order_ts + timedelta(seconds=delay_s)),
            "status": "declined" if r.random() < 0.04 else "authorized",
            "provider": r.choice(["stripe", "adyen", "paypal"]),
        }

    def _session(self, customer: dict, end_ts: datetime, drifted: bool, order: dict | None) -> list:
        """Clicks ending near end_ts. Gaps are seconds to minutes, sometimes 35-50 minutes (a new session)."""
        r = self.rng
        n = r.randint(3, 12)
        ts = end_ts - timedelta(seconds=r.uniform(30, 120))
        channel = order["channel"] if order else r.choice(["web", "web", "app"])
        anonymous_id = self._uid("anon") if order is None and r.random() < 0.3 else None
        events = []
        for k in range(n):  # built newest first, reversed at the end
            if order is not None and k == 0:
                event_type = "checkout"
            elif k == n - 1:
                event_type = "page_view"
            else:
                event_type = r.choice(["page_view", "page_view", "search", "add_to_cart"])
            payload = self._click_payload(event_type, channel, drifted, order)
            events.append({
                "event_id": self._uid("E"),
                "event_ts": iso(ts),
                "event_type": event_type,
                "customer_id": None if anonymous_id else customer["customer_id"],
                "anonymous_id": anonymous_id,
                "channel": channel,
                "payload": json.dumps(payload) if self.cfg.payload_as_string else payload,
            })
            gap = r.uniform(35 * 60, 50 * 60) if r.random() < 0.05 else r.uniform(5, 240)
            ts -= timedelta(seconds=gap)
        events.reverse()  # oldest first
        return events

    def _click_payload(self, event_type: str, channel: str, drifted: bool, order: dict | None) -> dict:
        r = self.rng
        if channel == "web":
            device = {"os": r.choice(["windows", "macos", "linux", "android", "ios"]),
                      "browser": r.choice(BROWSERS)}
        elif drifted:  # new app release: the OS field moves to a new place
            device = {"platform": {"os": r.choice(APP_OS), "version": f"{r.randint(14, 18)}.{r.randint(0, 5)}"},
                      "app_version": f"5.{r.randint(0, 9)}"}
        else:
            device = {"os": r.choice(APP_OS), "app_version": f"4.{r.randint(0, 9)}"}

        payload: dict = {"device": device, "page": {"type": r.choice(PAGE_TYPES)}}
        if event_type == "search":
            payload["page"]["type"] = "search"
            payload["search"] = {"query": r.choice(CATEGORIES), "results": r.randint(0, 200)}
        elif event_type == "add_to_cart":
            p = r.choice(self.products)
            payload["page"] = {"type": "product", "sku": p["sku"]}
            payload["cart"] = {"items": [{"sku": p["sku"], "qty": r.randint(1, 3)}]}
        elif event_type == "checkout" and order is not None:
            payload["page"]["type"] = "checkout"
            payload["cart"] = {"items": [{"sku": i["sku"], "qty": i["qty"]} for i in order["items"]],
                               "value": order["amount"]}
        if drifted and r.random() < 0.5:
            payload["experiment"] = {"id": "exp_checkout_v2", "variant": r.choice(["A", "B"])}
        return payload

    # ---- problems on purpose --------------------------------------------------------

    def _fraud(self, out: dict, t: datetime, drifted: bool):
        r = self.rng
        pattern = r.choice(["orphan_payment", "velocity_burst", "geo_mismatch"])
        customer = self.pick_customer()
        ts = t - timedelta(seconds=r.uniform(0, self.window_seconds()))

        if pattern == "orphan_payment":
            # A payment whose order is never sent.
            ghost = self._order(customer, ts, drifted)
            pays = [self._payment(ghost, customer, ts)]
        elif pattern == "velocity_burst":
            # 6 orders and payments on one new card within about 8 minutes.
            card = self._card_id()
            pays = []
            for k in range(6):
                o_ts = ts - timedelta(seconds=k * r.uniform(30, 80))
                order = self._order(customer, o_ts, drifted)
                out["orders"].append(order)
                pays.append(self._payment(order, customer, o_ts, card=card, delay_s=r.uniform(5, 60)))
        else:
            # Card country far from the shipping country.
            order = self._order(customer, ts, drifted)
            out["orders"].append(order)
            far = r.choice([c for c in COUNTRY_CENTRES if c != customer["country"]])
            pays = [self._payment(order, customer, ts, country=far)]

        out["payments"].extend(pays)
        out["fraud_truth"].extend({"payment_id": p["payment_id"], "order_id": p["order_id"],
                                   "pattern": pattern, "batch": self.batch} for p in pays)

    def _refunds(self, out: dict, t: datetime):
        """Refund events for orders from earlier batches."""
        r = self.rng
        n = min(round(self.cfg.orders_per_batch * self.cfg.refund_rate), len(self.recent_orders))
        for order in r.sample(list(self.recent_orders), n):
            refund = dict(order)
            refund["status"] = "refunded"
            refund["original_order_ts"] = order["order_ts"]
            refund["order_ts"] = iso(t - timedelta(seconds=r.uniform(0, self.window_seconds())))
            out["orders"].append(refund)
            self.recent_orders.remove(order)  # refund each order only once

    def _late(self, out: dict):
        """Move some event times into the past: most a little late, a few very late."""
        r = self.rng
        for stream, ts_col in (("orders", "order_ts"), ("clicks", "event_ts"), ("payments", "payment_ts")):
            for e in out[stream]:
                if r.random() < self.cfg.late_rate:
                    minutes = r.uniform(30, 120) if r.random() < 0.2 else r.uniform(2, 15)
                    e[ts_col] = iso(parse_iso(e[ts_col]) - timedelta(minutes=minutes))

    def _duplicates(self, out: dict):
        """Re-send some payments: half in the same file, half in the next batch."""
        r = self.rng
        extra = []
        for p in out["payments"]:
            if r.random() < self.cfg.duplicate_rate:
                (extra if r.random() < 0.5 else self.resend).append(dict(p))
        out["payments"].extend(extra)

    def _bad(self, out: dict):
        """Break some records. Each record gets at most one problem."""
        r = self.rng
        for o in out["orders"]:
            if r.random() < self.cfg.bad_rate:
                problem = r.choice(["null_customer", "negative_amount", "unknown_country", "amount_as_text"])
                if problem == "null_customer":
                    o["customer_id"] = None
                elif problem == "negative_amount":
                    o["amount"] = -abs(o["amount"])
                elif problem == "unknown_country":
                    o["shipping"] = dict(o["shipping"], country="ZZ")
                else:
                    o["amount"] = f"{o['amount']}{o['currency']}"   # wrong type
        for p in out["payments"]:
            if r.random() < self.cfg.bad_rate:
                p.pop("currency", None)                              # payment without currency

    # ---- writing --------------------------------------------------------------------

    def _write(self, folder: str, records: list[dict], bad_lines: int = 0):
        if not records:
            return
        d = self.out / folder
        d.mkdir(parents=True, exist_ok=True)
        lines = [json.dumps(rec, separators=(",", ":")) for rec in records]
        for _ in range(bad_lines):  # truncated JSON
            i = self.rng.randrange(len(lines))
            lines[i] = lines[i][: len(lines[i]) // 2]
        name = f"part-{datetime.now(timezone.utc):%Y%m%dT%H%M%S}-b{self.batch:06d}-{uuid.uuid4().hex[:8]}.json"
        tmp = d / f"_tmp-{name}"   # Spark file readers skip names starting with _
        with open(tmp, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        try:
            os.replace(tmp, d / name)  # so readers never see a half-written file
        except OSError:
            (d / name).write_text(tmp.read_text(encoding="utf-8"), encoding="utf-8")
            tmp.unlink(missing_ok=True)

    def write_batch(self, out: dict) -> dict:
        def n_bad(records):
            return sum(1 for _ in records if self.rng.random() < self.cfg.bad_rate / 4)

        self._write("orders", out["orders"], n_bad(out["orders"]))
        self._write("clicks", out["clicks"], n_bad(out["clicks"]))
        self._write("payments", out["payments"])
        self._write("_truth/fraud", out["fraud_truth"])
        return {k: len(v) for k, v in out.items()}


# --------------------------------------------------------------------------------------
# Entry points
# --------------------------------------------------------------------------------------

def run(cfg: Config) -> None:
    gen = ShopStreamGenerator(cfg)
    print(f"scenario={cfg.scenario} " + " ".join(f"{k}={getattr(cfg, k)}" for k in RATE_FIELDS))
    if cfg.write_reference:
        gen.write_reference()
        print(f"reference data -> {gen.out / 'reference'}")
    try:
        while cfg.batches == 0 or gen.batch < cfg.batches:
            counts = gen.write_batch(gen.make_batch())
            print(f"batch {gen.batch:>5}  event time {iso(gen.now())}  " +
                  "  ".join(f"{k}={v}" for k, v in counts.items()), flush=True)
            gen.batch += 1
            if cfg.interval_seconds > 0 and (cfg.batches == 0 or gen.batch < cfg.batches):
                time.sleep(cfg.interval_seconds)
    except KeyboardInterrupt:
        print("stopped")


def parse_args(argv: list[str] | None = None) -> Config:
    p = argparse.ArgumentParser(description="ShopStream fake event generator")
    p.add_argument("--output", required=True, help="landing folder, e.g. /Volumes/shopstream_dev/bronze/landing")
    p.add_argument("--batches", type=int, default=10, help="number of batches, 0 = run until stopped")
    p.add_argument("--orders-per-batch", type=int, default=200)
    p.add_argument("--interval", type=float, default=5.0, help="seconds between batches")
    p.add_argument("--start", help="simulated start time (ISO date), for backfilling history")
    p.add_argument("--step-minutes", type=float, default=1.0, help="simulated minutes per batch with --start")
    p.add_argument("--seed", type=int)
    p.add_argument("--num-customers", type=int, default=5000)
    p.add_argument("--num-products", type=int, default=500)
    p.add_argument("--scenario", choices=list(SCENARIOS), default="normal")
    p.add_argument("--late-rate", type=float)
    p.add_argument("--duplicate-rate", type=float)
    p.add_argument("--bad-rate", type=float)
    p.add_argument("--fraud-rate", type=float)
    p.add_argument("--refund-rate", type=float)
    p.add_argument("--drift-after", type=int)
    p.add_argument("--skew-region", choices=list(REGIONS))
    p.add_argument("--skew-share", type=float, default=0.9)
    p.add_argument("--payload-as-string", action="store_true")
    p.add_argument("--write-reference", action="store_true", help="also write customers.csv and products.csv")
    a = p.parse_args(argv)
    return Config(
        output=a.output, batches=a.batches, orders_per_batch=a.orders_per_batch,
        interval_seconds=a.interval,
        start=datetime.fromisoformat(a.start) if a.start else None,
        step_minutes=a.step_minutes, seed=a.seed, num_customers=a.num_customers,
        num_products=a.num_products, scenario=a.scenario,
        late_rate=a.late_rate, duplicate_rate=a.duplicate_rate, bad_rate=a.bad_rate,
        fraud_rate=a.fraud_rate, refund_rate=a.refund_rate, drift_after=a.drift_after,
        skew_region=a.skew_region, skew_share=a.skew_share,
        payload_as_string=a.payload_as_string, write_reference=a.write_reference,
    )


if __name__ == "__main__":
    run(parse_args())
