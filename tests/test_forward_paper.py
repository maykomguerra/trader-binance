"""TB-016-A: forward public data (after 2026-10-31) and FORWARD paper runs."""
from __future__ import annotations

import dataclasses
import hashlib
import io
import math
import random
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal as D
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from trader_binance.forward_public_data import (
    FOLDER, ForwardFile, collect_forward, load_forward_candles, plan_forward_months,
)
from trader_binance.market import Candle, SpotSymbol
from trader_binance.paper_broker import load_declared_filters
from trader_binance.paper_loop import (
    SEGMENTS_FILE, PaperConfig, PaperIntegrityError, PaperLoop, run_paper,
)
from trader_binance.tb010_public_data import ARCHIVE_ROOT, ArchiveNotFound

FILTERS = load_declared_filters(Path(__file__).resolve().parents[1] / "config" /
                                "binance_spot_filters_declared.json")
UTC = timezone.utc
H = timedelta(hours=1)
SYMBOLS = [("BTCUSDT", "BTC", "USDT"), ("ETHUSDT", "ETH", "USDT")]


def _price(symbol: str, t: datetime) -> float:
    base = 90000.0 if symbol == "BTCUSDT" else 3000.0
    k = (t - datetime(2026, 9, 1, tzinfo=UTC)) / H
    return base * math.exp(0.0002 * k + 0.01 * math.sin(k / 7))


def _csv(symbol: str, start: datetime, end: datetime) -> bytes:
    rows, t = [], start
    while t < end:
        o, c = _price(symbol, t), _price(symbol, t + H)
        us = int(t.timestamp()) * 1_000_000
        rows.append(",".join([str(us), f"{o:.2f}", f"{max(o, c) * 1.001:.2f}",
                              f"{min(o, c) * 0.999:.2f}", f"{c:.2f}", "10",
                              str(us + 3_600_000_000 - 1), "100000", "50", "5", "50000",
                              "0"]))
        t += H
    return ("\n".join(rows) + "\n").encode()


def _zip(name: str, csv: bytes) -> bytes:
    buf = io.BytesIO()
    with ZipFile(buf, "w", ZIP_DEFLATED) as z:
        z.writestr(name[:-4] + ".csv", csv)
    return buf.getvalue()


class FakeHost:
    """data.binance.vision stand-in: serves monthly files for the given
    months and daily files up to `published`."""

    def __init__(self, months: set[str], published: date) -> None:
        self.months, self.published, self.requests = months, published, []

    def _file(self, item: ForwardFile) -> bytes:
        lo, hi = item.bounds()
        if item.monthly and item.period not in self.months:
            raise ArchiveNotFound("HTTP 404")
        if not item.monthly and lo.date() > self.published:
            raise ArchiveNotFound("HTTP 404")
        return _zip(item.zip_name, _csv(item.symbol, lo, hi))

    def __call__(self, url: str, limit: int) -> bytes:
        self.requests.append(url)
        name = url.rsplit("/", 1)[1]
        checksum = name.endswith(".CHECKSUM")
        zname = name[:-9] if checksum else name
        symbol, _, period = zname[:-4].split("-", 2)
        data = self._file(ForwardFile(symbol, period))
        if checksum:
            return f"{hashlib.sha256(data).hexdigest()}  {zname}\n".encode()
        return data


def _clock(day: date):
    return lambda: datetime.combine(day, datetime.min.time(), tzinfo=UTC) + timedelta(hours=3)


class ForwardFileTest(unittest.TestCase):
    def test_window_and_warmup_months(self):
        for bad in ("2026-08", "2026-10-31", "2025-06", "2026-09-15"):
            with self.assertRaises(ValueError):
                ForwardFile("BTCUSDT", bad)
        with self.assertRaises(ValueError):
            ForwardFile("SOLUSDT", "2026-11")
        self.assertTrue(ForwardFile("BTCUSDT", "2026-09").seen_warmup)
        f = ForwardFile("ETHUSDT", "2026-12-03")
        self.assertEqual(f.zip_url, ARCHIVE_ROOT + "spot/daily/klines/ETHUSDT/1h/"
                         "ETHUSDT-1h-2026-12-03.zip")
        self.assertEqual(ForwardFile("BTCUSDT", "2026-11").zip_url, ARCHIVE_ROOT +
                         "spot/monthly/klines/BTCUSDT/1h/BTCUSDT-1h-2026-11.zip")

    def test_plan_months(self):
        self.assertEqual(plan_forward_months(date(2026, 12, 9)), ("2026-11", "2026-12"))
        self.assertEqual(plan_forward_months(date(2026, 11, 2), seen_warmup=True),
                         ("2026-09", "2026-10", "2026-11"))
        with self.assertRaises(ValueError):
            plan_forward_months(date(2026, 10, 31))


class CollectAndLoadTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=Path.cwd())
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_monthly_then_daily_and_resume(self):
        host = FakeHost({"2026-09", "2026-10", "2026-11"}, date(2026, 12, 3))
        res = collect_forward(self.root, date(2026, 12, 3), host, seen_warmup=True,
                              symbols=("BTCUSDT",), clock=_clock(date(2026, 12, 4)))
        names = [r.item.zip_name for r in res]
        self.assertEqual(names, ["BTCUSDT-1h-2026-09.zip", "BTCUSDT-1h-2026-10.zip",
                                 "BTCUSDT-1h-2026-11.zip", "BTCUSDT-1h-2026-12-01.zip",
                                 "BTCUSDT-1h-2026-12-02.zip", "BTCUSDT-1h-2026-12-03.zip"])
        self.assertTrue(all(r.status == "DOWNLOADED_VERIFIED" for r in res))
        self.assertEqual(res[2].candles, 30 * 24)
        n = len(host.requests)
        again = collect_forward(self.root, date(2026, 12, 3), host, seen_warmup=True,
                                symbols=("BTCUSDT",), clock=_clock(date(2026, 12, 4)))
        self.assertEqual(len(host.requests), n)  # nothing downloaded twice
        self.assertTrue(all(r.status == "ALREADY_PRESENT_REVERIFIED" for r in again))

    def test_unpublished_month_falls_back_to_daily_and_today_is_refused(self):
        host = FakeHost(set(), date(2026, 11, 30))
        res = collect_forward(self.root, date(2026, 12, 1), host, symbols=("ETHUSDT",),
                              clock=_clock(date(2026, 12, 2)))
        statuses = [(r.item.period, r.status) for r in res]
        self.assertEqual(statuses[0], ("2026-11", "MISSING_UPSTREAM"))
        self.assertEqual(len([s for s in statuses if s[1] == "DOWNLOADED_VERIFIED"]), 30)
        self.assertEqual(statuses[-1], ("2026-12-01", "MISSING_UPSTREAM"))
        with self.assertRaises(ValueError):
            collect_forward(self.root, date(2026, 12, 2), host, clock=_clock(date(2026, 12, 2)))

    def test_load_stops_at_gap_and_common_last_day(self):
        host = FakeHost(set(), date(2026, 11, 6))
        collect_forward(self.root, date(2026, 11, 6), host, clock=_clock(date(2026, 11, 8)))
        eth = self.root / FOLDER / "ETHUSDT"
        for p in eth.glob("ETHUSDT-1h-2026-11-04.zip*"):
            p.unlink()
        candles, last = load_forward_candles(self.root, SYMBOLS, seen_warmup=False,
                                             through=date(2026, 11, 6))
        self.assertEqual(last, date(2026, 11, 3))
        self.assertEqual(len(candles["ETHUSDT"]), 3 * 24)
        self.assertEqual(len(candles["BTCUSDT"]), 3 * 24)  # cut at the common day
        self.assertEqual(candles["BTCUSDT"][0].open_time, datetime(2026, 11, 1, tzinfo=UTC))
        with self.assertRaises(ValueError):  # warmup requested but not collected
            load_forward_candles(self.root, SYMBOLS, seen_warmup=True,
                                 through=date(2026, 11, 6))


def _series(symbol: str, base: str, start: datetime, end: datetime, bump=None) -> tuple:
    rng = random.Random(1 if symbol == "BTCUSDT" else 2)
    pair = SpotSymbol("BINANCE", symbol, base, "USDT")
    price = 90000.0 if symbol == "BTCUSDT" else 3000.0
    out, t = [], datetime(2026, 9, 1, tzinfo=UTC)
    while t < end:
        new = price * math.exp(0.0003 + rng.gauss(0, 0.006))
        o, c = D(f"{price:.2f}"), D(f"{new:.2f}")
        if bump is not None and t == bump:
            c += D("1")
        if t >= start:
            out.append(Candle(pair, H, t, t + H, o, (max(o, c) * D("1.002")).quantize(D("0.01")),
                              (min(o, c) * D("0.998")).quantize(D("0.01")), c, D("10"),
                              D("100000"), "synthetic", f"{symbol}:{int(t.timestamp())}", True))
        price, t = new, t + H
    return tuple(out)


START = datetime(2026, 11, 1, tzinfo=UTC)
END = datetime(2027, 1, 1, tzinfo=UTC)
WARM = datetime(2026, 9, 1, tzinfo=UTC)


def _candles(first=WARM, last=END, bump=None) -> dict:
    return {"BTCUSDT": _series("BTCUSDT", "BTC", first, last, bump),
            "ETHUSDT": _series("ETHUSDT", "ETH", first, last)}


def _cfg(strategy="D4_MA50", warmup="SEEN_2026-09_2026-10_D-052", **kw) -> PaperConfig:
    return PaperConfig(strategy, START, END, window="FORWARD", warmup_data=warmup, **kw)


class ForwardLoopTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_config_rules(self):
        with self.assertRaises(ValueError):
            PaperConfig("CASH", datetime(2026, 10, 1, tzinfo=UTC), END, window="FORWARD")
        with self.assertRaises(ValueError):  # historical stays sealed
            PaperConfig("CASH", START, END)
        with self.assertRaises(ValueError):
            PaperConfig("CASH", datetime(2024, 1, 1, tzinfo=UTC),
                        datetime(2024, 2, 1, tzinfo=UTC), warmup_data="SEEN_2026-09_2026-10_D-052")
        hist = PaperConfig("CASH", datetime(2024, 1, 1, tzinfo=UTC),
                           datetime(2024, 2, 1, tzinfo=UTC)).payload(FILTERS)
        self.assertNotIn("window", hist)  # historical run ids unchanged
        self.assertEqual(_cfg().payload(FILTERS)["window"], "FORWARD")

    def test_candles_before_the_window_are_refused(self):
        with self.assertRaises(ValueError):
            PaperLoop(_cfg(warmup="NONE"), FILTERS, _candles(), self.root / "r")
        too_old = _candles()
        first = too_old["BTCUSDT"][0]
        early = dataclasses.replace(first, open_time=WARM - H, close_time=WARM,
                                    source_event_id="BTCUSDT:early")
        too_old["BTCUSDT"] = (early,) + too_old["BTCUSDT"]
        with self.assertRaises(ValueError):
            PaperLoop(_cfg(), FILTERS, too_old, self.root / "r")
        # forward-only data is accepted without warmup
        PaperLoop(_cfg("BUY_HOLD_BTC", warmup="NONE"), FILTERS, _candles(first=START),
                  self.root / "r2")

    def test_daily_resume_with_growing_data_equals_continuous_run(self):
        full = _candles()
        cont = self.root / "cont"
        s = run_paper(_cfg(), FILTERS, full, cont, until=datetime(2026, 12, 20, tzinfo=UTC),
                      dataset_sha256="FORWARD_GROWING:test")
        self.assertEqual(s["status"], "PAUSED")
        step = self.root / "step"
        for day in (5, 6, 12, 20):
            until = datetime(2026, 12, day, tzinfo=UTC)
            grown = _candles(last=until)  # only what was published by then
            run_paper(_cfg(), FILTERS, grown, step, until=until,
                      dataset_sha256="FORWARD_GROWING:test")
        for name in ("ledger.jsonl", "orders.jsonl", "risk_audit.jsonl", "journal.jsonl",
                     "ticks.jsonl", "summary.json", "run.json"):
            self.assertEqual((cont / name).read_bytes(), (step / name).read_bytes(), name)
        segs = (step / SEGMENTS_FILE).read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(segs), 4)
        orders = (cont / "orders.jsonl").read_text(encoding="utf-8")
        self.assertIn("ETHUSDT", orders + (cont / "risk_audit.jsonl").read_text("utf-8"))

    def test_revised_processed_candle_halts(self):
        run = self.root / "r"
        run_paper(_cfg(), FILTERS, _candles(), run, until=datetime(2026, 11, 10, tzinfo=UTC))
        revised = _candles(bump=datetime(2026, 11, 5, 3, tzinfo=UTC))
        with self.assertRaises(PaperIntegrityError):
            run_paper(_cfg(), FILTERS, revised, run, until=datetime(2026, 11, 12, tzinfo=UTC))
        # a revision AFTER the processed segment is fine
        later = _candles(bump=datetime(2026, 11, 11, 3, tzinfo=UTC))
        s = run_paper(_cfg(), FILTERS, later, run, until=datetime(2026, 11, 12, tzinfo=UTC))
        self.assertEqual(s["last_tick_utc"], "2026-11-12T00:00:00Z")


if __name__ == "__main__":
    unittest.main()
