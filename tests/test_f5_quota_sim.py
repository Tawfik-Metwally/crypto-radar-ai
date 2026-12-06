from collections import Counter
from copy import deepcopy
import json
from unittest import TestCase

from crypto_radar.f5_quota_sim import simulate

LEGACY, PROTECTED = "LEGADO_MODELO", "PROTEGE_HIST_MODELO"
METRICS = ("funding-rate", "predicted-funding-rate", "open-interest", "open-interest",
           "open-interest-history", "funding-rate-history", "liquidation-history", "long-short-ratio-history")
SPOT = ("5m", "15m", "30m", "1h", "2h", "4h", "1d")


def task(id, *, group="DERIVATIVOS", endpoint="open-interest", cost=1, requires=(),
         duration_ms=0, http=200, retry_after_s=None, deadline_ms=None, priority=0):
    return dict(id=id, group=group, endpoint=endpoint, cost=cost, requires=list(requires),
                duration_ms=duration_ms, http=http, retry_after_s=retry_after_s, deadline_ms=deadline_ms, priority=priority)


def fixture(policy):
    tasks = [task("future",endpoint="future-markets"), task("exchanges",endpoint="exchanges"),
             *[task(f"d{i}", endpoint=e, cost=12, requires=("future", "exchanges")) for i, e in enumerate(METRICS)],
             task("spot",group="SPOT",endpoint="spot-markets"),
             task("cache",group="SPOT",endpoint="exchanges",cost=0,requires=("exchanges","spot")),
             *[task(p,group="SPOT",endpoint="ohlcv-history",cost=5,requires=("spot","cache")) for p in SPOT]]
    order = [r["id"] for r in tasks] if policy == LEGACY else [
        "future", "exchanges", "spot", "cache", "1h", "4h", "1d", "2h",
        *(f"d{i}" for i in range(8)), "30m", "5m", "15m"]
    return [r | {"priority":order.index(r["id"])} for r in tasks]


def run(tasks, deadline=238000, *, start=0, policy=LEGACY):
    return simulate(tasks, start_ms=start, deadline_ms=deadline, policy=policy)


def rows(result):
    return {r["id"]:r for r in result["tarefas"]}


class QuotaTests(TestCase):
    def test_S_D01_reproduce_134_units(self):
        value = run(fixture(LEGACY))
        self.assertEqual((value["units"], value["reservas"], value["cache"], value["end_ms"]), (134,18,1,180300))
        reserved = [r for r in value["tarefas"] if r["estado"]=="RESERVADO"]
        batches = Counter()
        for r in reserved:
            batches[r["start_ms"]] += r["units"]
        self.assertEqual(batches, {0:26,60100:36,120200:36,180300:36})
        for t in batches:
            with self.subTest(t=t):
                self.assertLessEqual(sum(n for s,n in batches.items() if 0<=t-s<60100), 36)

    def test_S_D02_deadline_is_strict_at_start(self):
        value = run(fixture(LEGACY),180300)
        self.assertEqual(value["units"],98)
        result = rows(value)
        self.assertEqual(result["spot"]["estado"],"OMITIDO_ORCAMENTO")
        self.assertEqual(result["cache"]["estado"],"NA_DEPENDENCIA")
        for p in SPOT:
            with self.subTest(period=p):
                self.assertIsNone(result[p]["start_ms"])
                self.assertEqual(result[p]["estado"],"NA_DEPENDENCIA")
        for duration, expected in ((1000,"OMITIDO_ORCAMENTO"),(500,"RESERVADO")):
            with self.subTest(duration=duration):
                r = rows(run([task("t",duration_ms=duration,deadline_ms=238000)],240000,start=237500))["t"]
                self.assertEqual(r["estado"],expected)
        self.assertEqual(r["end_ms"],238000)

    def test_S_D03_shared_slots_and_cache_proof(self):
        jobs = [task(f"d{i}",cost=12) for i in range(3)]+[task("s",group="SPOT",priority=1)]
        self.assertEqual(rows(run(jobs))["s"]["start_ms"],60100)
        self.assertEqual(rows(run(jobs,60100))["s"]["estado"],"OMITIDO_ORCAMENTO")
        for cost in (21,True):
            with self.subTest(cost=cost), self.assertRaises(ValueError):
                run([task("d",cost=cost)])
        for http, expected in ((200,"CACHE"),(500,"NA_DEPENDENCIA"),(None,"NA_DEPENDENCIA")):
            with self.subTest(http=http):
                result = run([task("first",endpoint="exchanges",http=http),
                              task("second",endpoint="exchanges",cost=0,priority=1)])
                self.assertEqual(rows(result)["second"]["estado"],expected)
        self.assertEqual(rows(run([task("alone",endpoint="exchanges",cost=0)]))["alone"]["estado"],"NA_DEPENDENCIA")

    def test_S_D04_cooldowns_and_hard_stops(self):
        for retry, expected in ((None,61000),(0,1000),(60,61000),(61,None)):
            with self.subTest(retry=retry):
                val = run([task("a",http=429,duration_ms=1000,retry_after_s=retry),task("b")])
                self.assertEqual(rows(val)["b"]["start_ms"],expected)
                self.assertEqual(val["reservas"],1 if expected is None else 2)
                self.assertEqual(rows(val)["a"]["units"],1)
        for http in (401,403,451):
            with self.subTest(http=http):
                val=run([task("a",http=http),task("b")])
                self.assertEqual(rows(val)["b"]["estado"],"BLOQUEADO_HTTP")
                self.assertEqual(val["units"],1)

    def test_S_D05_dependencies_require_known_success(self):
        for http in (403,500,None):
            with self.subTest(http=http):
                rr=rows(run([task("cat",endpoint="future-markets",http=http),
                             task("dep",requires=("cat",)),task("ind",priority=1)]))
                self.assertEqual(rr["cat"]["http"],http)
                self.assertEqual(rr["dep"]["estado"],"NA_DEPENDENCIA")
                self.assertEqual(rr["ind"]["estado"],"BLOQUEADO_HTTP" if http==403 else "RESERVADO")

    def test_S_D06_fixed_policy_displacement(self):
        l, p = (run(fixture(policy),100000,policy=policy) for policy in (LEGACY,PROTECTED))
        self.assertEqual((l["units"],p["units"]),(62,71))
        self.assertEqual({r["id"] for r in p["tarefas"] if r["endpoint"]=="ohlcv-history" and r["potencial"]},
                         {"1h","4h","1d","2h"})
        self.assertTrue(all(not rows(l)[id]["potencial"] for id in SPOT))
        self.assertEqual(sum(rows(p)[f"d{i}"]["potencial"] for i in range(8)),4)
        self.assertEqual({r["id"] for r in p["tarefas"] if r["estado"]=="CACHE"},{"cache"})
        self.assertEqual(rows(p)["cache"]["units"],0)

    def test_S_D07_invalid_structure_and_duration(self):
        val = run([task("b",duration_ms=1001),task("a",duration_ms=1001)],1000)
        self.assertEqual([r["id"] for r in val["tarefas"]],["a","b"])
        self.assertEqual(val["units"],0)
        self.assertTrue(all(r["estado"]=="OMITIDO_ORCAMENTO" for r in val["tarefas"]))
        for jobs in ([task("x",duration_ms=-1)],[task("x"),task("x")],
                     [task("x",requires=("x",))],[task(str(i)) for i in range(257)],[task("x",requires=("y",))]):
            with self.subTest(kind=len(jobs)), self.assertRaises(ValueError):
                run(jobs)
        with self.assertRaises(ValueError):
            run([],1000,start=1001)

    def test_S_D08_canonical_immutable_virtual_result(self):
        jobs=fixture(LEGACY)
        copy=deepcopy(jobs)
        def encoded(value):
            return json.dumps(value,allow_nan=False,sort_keys=True,separators=(",",":")).encode()
        left=encoded(run(jobs))
        self.assertEqual(encoded(run(jobs[::-1])),left)
        self.assertEqual(jobs,copy)
        self.assertLessEqual(len(left),256*1024)

    def test_S_D09_conservative_window_and_all_deadlines(self):
        r=run([task("a",cost=20),task("b",cost=16),task("c",cost=1)])
        self.assertEqual(r["janela_ms"],60100)
        self.assertEqual(rows(r)["c"]["start_ms"]-60000,100)
        for group in ("DERIVATIVOS","SPOT"):
            with self.subTest(group=group):
                self.assertEqual(rows(run([task("a",group=group)],0))["a"]["estado"],"OMITIDO_ORCAMENTO")
