"""One end-to-end offline regression for the new optional FULL book field."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from crypto_radar import incremental_delivery as delivery
from test_incremental_core import CUT, SETTINGS, SyntheticSpot
from test_incremental_delivery import NEW_CUT, NEW_REVISIONS, REVISIONS, read, receipt, sqlite_projection, world


class BookDelivery(unittest.TestCase):
    def test_legacy_f5_wrapper_keeps_signature_and_forwards_explicit_callback(self):
        from inspect import signature
        from crypto_radar.f5_integration import collect_f5_local
        self.assertEqual(signature(collect_f5_local), signature(delivery.collect_incremental_report))
        callback = Mock()
        with patch.object(delivery, "collect_incremental_report") as spy:
            collect_f5_local(object(), CUT, SETTINGS, SyntheticSpot(), portfolio=Mock(), book_capture=callback)
        self.assertIs(spy.call_args.kwargs["book_capture"], callback)
        callback.assert_not_called()

    def test_book_is_sealed_in_full_and_does_not_enter_pulse_or_sqlite(self):
        book = dict(scope="L3_FULL_OBSERVATIONAL_ONLY", state="OBSERVATIONAL_ONLY", report_cut_s=CUT,
                    authorization_operational=False, markets={
                        "BITSTAMP:BTCUSD": {"state": "NA_NETWORK"},
                        "BINANCE:PENDLEUSDT": {"state": "CALCULADO", "calculation": {"metricas": {
                            "spread_bps": "10", "bandas": [{"bps": 10, "imbalance": "-0.5"}],
                            "walks": [{"lado": "BUY", "referencia_quote": "2000", "estado": "COMPLETO", "slippage_bps": "2"},
                                      {"lado": "SELL", "referencia_quote": "2000", "estado": "COMPLETO", "slippage_bps": "3"}]}}}})
        callback = Mock(return_value=book)
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            results = []
            for name, hook in (("baseline", None), ("book", callback)):
                with world() as calls:
                    kwargs = {"book_capture": hook} if hook is not None else {}
                    results.append(delivery.collect_incremental_report(
                        root / name, CUT, SETTINGS, SyntheticSpot(), portfolio=calls["portfolio"],
                        revisions=REVISIONS, enabled=True, run_id=42, **kwargs))
                self.assertEqual(calls["portfolio"].call_count, 1)
            self.assertEqual(results[0], results[1])
            self.assertEqual(results[1][1], 0)
            callback.assert_called_once()
            ordinary = read(root / "baseline", "radar.json")
            enriched = read(root / "book", "radar.json")
            self.assertEqual(enriched.pop("order_book_v1"), book)
            self.assertEqual(ordinary, enriched)
            self.assertEqual(sqlite_projection(root / "baseline" / "historico.sqlite3"),
                             sqlite_projection(root / "book" / "historico.sqlite3"))
            markdown = (root / "book" / "radar.md").read_text(encoding="utf-8")
            self.assertIn("Order Book Spot", markdown)
            self.assertIn("| BINANCE:PENDLEUSDT | CALCULADO | 10 | -0.5 | 2 / 3 |", markdown)
            self.assertIn("| BITSTAMP:BTCUSD | NA_NETWORK | NA |", markdown)
            self.assertEqual(read(root / "baseline")["contexto"]["estado"], read(root / "book")["contexto"]["estado"])
            manifest = read(root / "book")
            for name in ("radar.json", "radar.md"):
                raw = (root / "book" / name).read_bytes()
                self.assertEqual(manifest["arquivos"][name], dict(bytes=len(raw), sha256=sha256(raw).hexdigest()))
            with world(NEW_CUT) as calls:
                outcome = delivery.collect_incremental_report(
                    root / "pulse", NEW_CUT, SETTINGS, SyntheticSpot(), portfolio=calls["portfolio"],
                    revisions=NEW_REVISIONS, enabled=True, mode="PULSE", run_id=43,
                    verified_full=receipt(root / "book"), book_capture=callback)
            self.assertEqual(outcome[1], 0)
            callback.assert_called_once()
            self.assertNotIn("order_book_v1", read(root / "pulse", "pulso_privado.json"))
            malformed = dict(book, markets={"BITSTAMP:BTCUSD": None})
            with world() as calls:
                fallback = delivery.collect_incremental_report(
                    root / "malformed", CUT, SETTINGS, SyntheticSpot(), portfolio=calls["portfolio"],
                    revisions=REVISIONS, enabled=True, run_id=42, book_capture=lambda *_: malformed)
            self.assertEqual(fallback, results[0])
            fallback_report = read(root / "malformed", "radar.json")
            self.assertEqual(fallback_report.pop("order_book_v1")["state"], "NA_L3_RESULTADO")
            self.assertEqual(fallback_report, ordinary)
