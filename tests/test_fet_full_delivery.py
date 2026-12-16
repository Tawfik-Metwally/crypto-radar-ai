"""FET is a sealed optional FULL field, not a financial or PULSE input."""
from datetime import datetime, timezone
from hashlib import sha256
from inspect import signature
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from crypto_radar import incremental_delivery as delivery
from crypto_radar.f5_integration import collect_f5_local
from test_fet_full import fixture
from test_incremental_core import CUT, SETTINGS, SyntheticSpot
from test_incremental_delivery import NEW_CUT, NEW_REVISIONS, REVISIONS, read, receipt, sqlite_projection, world


class FetDelivery(unittest.TestCase):
    def test_wrapper_forwards_only_explicit_callback(self):
        self.assertEqual(signature(collect_f5_local), signature(delivery.collect_incremental_report))
        hook = Mock()
        with patch.object(delivery, "collect_incremental_report") as spy:
            collect_f5_local(object(), CUT, SETTINGS, SyntheticSpot(), portfolio=Mock(), fet_capture=hook)
            self.assertIs(spy.call_args.kwargs["fet_capture"], hook)
            collect_f5_local(object(), CUT, SETTINGS, SyntheticSpot(), portfolio=Mock())
            self.assertNotIn("fet_capture", spy.call_args.kwargs)
        hook.assert_not_called()

    def test_full_seal_na_sqlite_and_no_pulse(self):
        raw = fixture()
        stamp = datetime.fromtimestamp(CUT, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        raw["indicators"].update(block_time=stamp, known_at=stamp)
        for row in raw["receipts"]:
            row["received_at"] = stamp
        hook = Mock(return_value=raw)
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            results = []
            for name, callback in (("base", None), ("enriched", hook), ("unavailable", lambda *_: None),
                                   ("invalid", lambda *_: dict(raw, requests=5))):
                with world() as calls:
                    results.append(delivery.collect_incremental_report(
                        root/name, CUT, SETTINGS, SyntheticSpot(), portfolio=calls["portfolio"],
                        revisions=REVISIONS, enabled=True, run_id=42, fet_capture=callback))
                    calls["portfolio"].assert_called_once()
            self.assertTrue(all(x == results[0] for x in results))
            self.assertEqual(results[0][1], 0)
            base = read(root/"base", "radar.json")
            enriched = read(root/"enriched", "radar.json")
            block = enriched.pop("fet_fundamentals_v1")
            self.assertEqual(enriched, base)
            self.assertEqual(block["state"], "CALCULADO_OBSERVACIONAL")
            self.assertEqual(block["indicators"], raw["indicators"])
            self.assertEqual(block["receipts"], raw["receipts"])
            self.assertFalse(block["authorization_operational"])
            self.assertFalse(block["pit_historical"])
            for name, reason in (("unavailable", "NA_DIREITO_OU_ORCAMENTO"), ("invalid", "NA_L5E_RESULTADO")):
                failed = read(root/name, "radar.json")
                self.assertEqual(failed.pop("fet_fundamentals_v1")["state"], reason)
                self.assertEqual(failed, base)
            for name in ("enriched", "unavailable", "invalid"):
                self.assertEqual(sqlite_projection(root/"base"/"historico.sqlite3"),
                                 sqlite_projection(root/name/"historico.sqlite3"))
            manifest = read(root/"enriched")
            for name in ("radar.json", "radar.md"):
                data = (root/"enriched"/name).read_bytes()
                self.assertEqual(manifest["arquivos"][name], dict(bytes=len(data), sha256=sha256(data).hexdigest()))
            self.assertIn("Fundamentos FET", (root/"enriched"/"radar.md").read_text(encoding="utf-8"))
            with world(NEW_CUT) as calls:
                delivery.collect_incremental_report(root/"pulse", NEW_CUT, SETTINGS, SyntheticSpot(),
                    portfolio=calls["portfolio"], revisions=NEW_REVISIONS, enabled=True, mode="PULSE",
                    run_id=43, verified_full=receipt(root/"enriched"), fet_capture=hook)
            hook.assert_called_once()
            self.assertNotIn("fet_fundamentals_v1", read(root/"pulse", "pulso_privado.json"))


if __name__ == "__main__":
    unittest.main()
