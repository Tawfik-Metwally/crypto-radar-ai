"""Focal four-market proof and delivery tests, all inputs synthetic."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch
from inspect import signature

from crypto_radar import f5_trades as engine, f5_trades_observed as observed
from crypto_radar import incremental_delivery as delivery
from crypto_radar.f5_integration import collect_f5_local
from test_incremental_core import CUT, SETTINGS, SyntheticSpot
from test_incremental_delivery import NEW_CUT, NEW_REVISIONS, REVISIONS, read, receipt, sqlite_projection, world


def fixture(cut):
    end=cut//900*900
    start=end-900
    s,e=start*1000,end*1000
    def trade(a,p,q,t,m):
        return dict(a=a,p=p,q=q,f=a,l=a,T=t,m=m)
    rows=[trade(9,"100","1",s-1,True),trade(10,"100","2",s,False),
          trade(11,"101","1",s+1,True),trade(12,"102","1",e,False)]
    prev=[s-900000,"100","100","100","100","1",s-1,"100",1,"1","100","0"]
    k=[s,"100","101","100","101","3",e-1,"301",2,"2","200","0"]
    def transport(symbol,endpoint,params):
        if endpoint=="klines":
            out=[prev,k]
        elif "fromId" in params:
            out=[r for r in rows if r["a"]>=params["fromId"]][:params["limit"]]
        elif params["startTime"]==s:
            out=[rows[1]]
        else:
            out=[rows[-1]]
        return json.dumps(out,separators=(",",":")).encode()
    return transport


class TradesObserved(TestCase):
    def test_four_markets_one_budget_and_partial(self):
        frames=[]
        with patch.object(observed,"clock",return_value=(CUT+1)*1000000):
            observed.collect(vars(engine),CUT,10,frames.append,transport=fixture(CUT))
            raw=b"".join(json.dumps(x).encode()+b"\n" for x in frames)
            block=observed.decode_frames(raw,CUT)
            partial=observed.decode_frames(b"".join(json.dumps(x).encode()+b"\n" for x in frames[:2])+b'{"partial":',CUT,timed_out=True)
        self.assertEqual(block["calculated"],4)
        self.assertEqual(block["counters"]["requests"],16)
        self.assertEqual(block["counters"]["weight"],56)
        self.assertEqual(block["counters"]["agg_rows_received"],24)
        self.assertGreater(block["counters"]["bytes_received"],0)
        for row in block["markets"].values():
            self.assertEqual(row["profile"]["base_volume"],"3")
            self.assertEqual(row["footprint"]["delta_base"],"1")
            self.assertEqual(row["grid"]["width"],"0.1")
            self.assertIsNone(row["grid"]["tick_validity"])
            self.assertEqual(row["coverage"]["agg_count"],2)
        self.assertEqual(partial["calculated"],2)
        self.assertIsNone(partial["counters"])
        self.assertTrue(partial["timed_out"])
        self.assertEqual(partial["markets"]["BINANCE:BTCUSDT"]["state"],"NA_PRAZO")
        bad=deepcopy(frames)
        bad[0]["row"]["known_at_us"]=CUT*1000000-1
        with patch.object(observed,"clock",return_value=(CUT+1)*1000000):
            with self.assertRaises(observed.NA):
                observed.decode_frames(b"".join(json.dumps(x).encode()+b"\n" for x in bad),CUT)

    def test_independent_market_parity_and_blocked_venue(self):
        from urllib.error import HTTPError
        original=fixture(CUT)
        def transport(symbol,endpoint,params):
            if symbol=="PENDLEUSDT" and endpoint=="klines":
                rows=json.loads(original(symbol,endpoint,params))
                rows[1][7]="302"
                return json.dumps(rows).encode()
            if symbol=="BTCUSDT":
                raise HTTPError("https://example.invalid",429,"blocked",{},None)
            return original(symbol,endpoint,params)
        frames=[]
        with patch.object(observed,"clock",return_value=(CUT+1)*1000000):
            observed.collect(vars(engine),CUT,10,frames.append,transport=transport)
            block=observed.decode_frames(b"".join(json.dumps(x).encode()+b"\n" for x in frames),CUT)
        self.assertEqual(block["calculated"],1)
        self.assertEqual(block["markets"]["BINANCE:PENDLEUSDT"]["state"],"NA_PARIDADE_TOTAL")
        self.assertEqual(block["markets"]["BINANCE:ETHUSDT"]["state"],"NA_VENUE_BLOCK")

    def test_full_seal_sqlite_pulse_and_fallback(self):
        self.assertEqual(signature(collect_f5_local),signature(delivery.collect_incremental_report))
        frames=[]
        with patch.object(observed,"clock",return_value=(CUT+1)*1000000):
            observed.collect(vars(engine),CUT,10,frames.append,transport=fixture(CUT))
            block=observed.decode_frames(b"".join(json.dumps(x).encode()+b"\n" for x in frames),CUT)
        hook=Mock(return_value=block)
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            outcomes=[]
            for name,fn in (("baseline",None),("trades",hook),("invalid",lambda *_:dict(block,markets=None))):
                with world() as calls:
                    outcomes.append(delivery.collect_incremental_report(root/name,CUT,SETTINGS,SyntheticSpot(),
                        portfolio=calls["portfolio"],revisions=REVISIONS,enabled=True,run_id=42,trades_capture=fn))
                    calls["portfolio"].assert_called_once()
            self.assertEqual(outcomes[0],outcomes[1])
            self.assertEqual(outcomes[0],outcomes[2])
            baseline=read(root/"baseline","radar.json")
            enriched=read(root/"trades","radar.json")
            self.assertEqual(enriched.pop("microestrutura_trades_v1"),block)
            self.assertEqual(enriched,baseline)
            invalid=read(root/"invalid","radar.json")
            self.assertEqual(invalid.pop("microestrutura_trades_v1")["state"],"NA_L4_RESULTADO")
            self.assertEqual(invalid,baseline)
            self.assertEqual(sqlite_projection(root/"baseline"/"historico.sqlite3"),sqlite_projection(root/"trades"/"historico.sqlite3"))
            manifest=read(root/"trades")
            for name in ("radar.json","radar.md"):
                raw=(root/"trades"/name).read_bytes()
                self.assertEqual(manifest["arquivos"][name],dict(bytes=len(raw),sha256=sha256(raw).hexdigest()))
            self.assertIn("Volume Profile e Footprint",(root/"trades"/"radar.md").read_text(encoding="utf-8"))
            with world(NEW_CUT) as calls:
                delivery.collect_incremental_report(root/"pulse",NEW_CUT,SETTINGS,SyntheticSpot(),portfolio=calls["portfolio"],
                    revisions=NEW_REVISIONS,enabled=True,mode="PULSE",run_id=43,verified_full=receipt(root/"trades"),trades_capture=hook)
            hook.assert_called_once()
            self.assertNotIn("microestrutura_trades_v1",read(root/"pulse","pulso_privado.json"))
