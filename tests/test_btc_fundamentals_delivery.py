"""Focal Community observations with synthetic transport; no real data or network."""
from datetime import date,timedelta,datetime,timezone
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock
from inspect import signature
from hashlib import sha256
import json
from crypto_radar import btc_fundamentals as b, incremental_delivery as delivery
from crypto_radar.f5_integration import collect_f5_local
from test_incremental_core import CUT,SETTINGS,SyntheticSpot
from test_incremental_delivery import NEW_CUT,NEW_REVISIONS,REVISIONS,read,receipt,sqlite_projection,world


def fixture(cut, *, gap=False, wrong_mc=False, native_puell=True):
    latest=datetime.fromtimestamp(cut,timezone.utc).date()-timedelta(days=1)
    ids=["CapMVRVCur","CapMrktCurUSD","SplyCur","PriceUSD"]
    if native_puell:
        ids.append("PuellMulCont")
    calls=[]
    def transport(endpoint,params):
        calls.append((endpoint,params))
        if endpoint.startswith("catalog"):
            data=[dict(asset="btc",metrics=[dict(metric=m,frequencies=[dict(frequency="1d",
                    min_time="2009-01-01T00:00:00Z",max_time=latest.isoformat()+"T00:00:00Z")]) for m in ids])]
        else:
            selected=params["metrics"].split(",")
            start=date.fromisoformat(params["start_time"][:10])
            data=[]
            for n in range((latest-start).days+1):
                if gap and n==15:
                    continue
                r=dict(asset="btc",time=(start+timedelta(days=n)).isoformat()+"T00:00:00Z")
                for m in selected:
                    r[m]={"CapMVRVCur":"0.8","CapMrktCurUSD":"999" if wrong_mc else "100.00","SplyCur":"10","PriceUSD":"10","PuellMulCont":"0.5"}[m]
                data.append(r)
        return json.dumps(dict(data=data)).encode()
    return transport,calls


class BtcFundamentals(TestCase):
    def test_native_and_implicit_with_catalog_and_gap(self):
        for gap,bad in ((False,False),(True,False),(False,True)):
            transport,calls=fixture(CUT,gap=gap,wrong_mc=bad)
            block=b.collect(CUT,10,transport=transport)
            self.assertEqual(len(calls),3)
            self.assertEqual(block["requests"],3)
            self.assertFalse(block["pit_historical"])
            v=block["modules"]["valuation"]
            f=v["fields"]
            self.assertEqual(f["mvrv"]["value"],"0.8")
            self.assertEqual(f["nupl"]["value"],"-0.25")
            self.assertIsNone(f["realized_price_usd"]["value"])
            self.assertEqual(f["discount_implied_pct"]["value"],"-20")
            self.assertEqual(f["realized_price_implied_usd"]["value"],None if bad else "12.5")
            self.assertEqual(f["below_rp_implied_days"]["value"],None if gap or bad else "31")
            self.assertEqual(v["implicit_below_rp_censored"],None if gap or bad else True)
            self.assertIsNone(f["rp_change_30d_pct"]["value"])
            self.assertEqual(block["modules"]["issuance"]["fields"]["puell_native"]["value"],"0.5")
            self.assertIsNone(block["modules"]["issuance"]["fields"]["puell"]["value"])
        self.assertIsNotNone(b.implicit_point(dict(CapMVRVCur=Fraction("0.8"),CapMrktCurUSD=Fraction("1.24"),SplyCur=Fraction("1"),PriceUSD=Fraction("1.245"),_mc_scale=2)))
        self.assertIsNone(b.implicit_point(dict(CapMVRVCur=Fraction("0.8"),CapMrktCurUSD=Fraction("1.25"),SplyCur=Fraction("1"),PriceUSD=Fraction("1.245"),_mc_scale=2)))

    def test_total_issuance_gross_365_days(self):
        latest=datetime.fromtimestamp(CUT,timezone.utc).date()-timedelta(days=1)
        for gap,short_catalog in ((False,False),(True,False),(False,True)):
            transport,calls=fixture(CUT,native_puell=False)
            def gross_transport(endpoint,params):
                if endpoint.startswith("catalog"):
                    raw=json.loads(transport(endpoint,params))
                    lo=latest-timedelta(days=100 if short_catalog else 364)
                    raw["data"][0]["metrics"].append(dict(metric="IssTotUSD",frequencies=[
                        dict(frequency="1d",min_time=lo.isoformat()+"T00:00:00Z",
                             max_time=latest.isoformat()+"T00:00:00Z")]))
                    return json.dumps(raw).encode()
                if params["metrics"]=="IssTotUSD":
                    calls.append((endpoint,params))
                    start=date.fromisoformat(params["start_time"][:10])
                    self.assertEqual((latest-start).days,364)
                    rows=[dict(asset="btc",time=(start+timedelta(days=n)).isoformat()+"T00:00:00Z",
                               IssTotUSD="2" if n==364 else "1")
                          for n in range(365) if not(gap and n==10)]
                    return json.dumps(dict(data=rows)).encode()
                return transport(endpoint,params)
            result=b.collect(CUT,10,transport=gross_transport)
            self.assertEqual(result["requests"],2 if short_catalog else 3)
            self.assertEqual(len(calls),result["requests"])
            self.assertEqual(result["modules"]["valuation"]["fields"]["mvrv"]["value"],"0.8")
            module=result["modules"]["issuance"]
            if short_catalog:
                self.assertEqual(module["state"],"NA_CATALOG_365")
                continue
            self.assertIsNone(module["fields"]["puell"]["value"])
            self.assertIsNone(module["fields"]["puell_native"]["value"])
            self.assertEqual(module["total_issuance"]["valid_days"],364 if gap else 365)
            self.assertEqual(module["total_issuance"]["complete_365"],not gap)
            self.assertEqual(module["fields"]["puell_total"]["value"],None if gap else b.render(Fraction(730,366)))
            self.assertEqual(module["total_issuance"]["sum_365_usd"],None if gap else "366")
            self.assertIsNone(module["fields"]["puell_total_native"]["value"])

    def test_full_seal_and_no_pulse(self):
        self.assertEqual(signature(collect_f5_local),signature(delivery.collect_incremental_report))
        transport,_=fixture(CUT)
        block=b.collect(CUT,10,transport=transport)
        hook=Mock(return_value=block)
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            outcomes=[]
            for name,callback in (("base",None),("enriched",hook),("invalid",lambda *_:dict(block,modules=None))):
                with world() as calls:
                    outcomes.append(delivery.collect_incremental_report(root/name,CUT,SETTINGS,SyntheticSpot(),
                        portfolio=calls["portfolio"],revisions=REVISIONS,enabled=True,run_id=42,btc_fundamentals_capture=callback))
                    calls["portfolio"].assert_called_once()
            self.assertEqual(outcomes[0],outcomes[1])
            self.assertEqual(outcomes[0],outcomes[2])
            base=read(root/"base","radar.json")
            enriched=read(root/"enriched","radar.json")
            self.assertEqual(enriched.pop("btc_fundamentals_v1"),block)
            self.assertEqual(enriched,base)
            invalid=read(root/"invalid","radar.json")
            self.assertEqual(invalid.pop("btc_fundamentals_v1")["state"],"NA_L5B_RESULTADO")
            self.assertEqual(invalid,base)
            self.assertEqual(sqlite_projection(root/"base"/"historico.sqlite3"),sqlite_projection(root/"enriched"/"historico.sqlite3"))
            manifest=read(root/"enriched")
            for name in ("radar.json","radar.md"):
                raw=(root/"enriched"/name).read_bytes()
                self.assertEqual(manifest["arquivos"][name],dict(bytes=len(raw),sha256=sha256(raw).hexdigest()))
            self.assertIn("Fundamentos BTC",(root/"enriched"/"radar.md").read_text(encoding="utf-8"))
            with world(NEW_CUT) as calls:
                delivery.collect_incremental_report(root/"pulse",NEW_CUT,SETTINGS,SyntheticSpot(),portfolio=calls["portfolio"],
                    revisions=NEW_REVISIONS,enabled=True,mode="PULSE",run_id=43,verified_full=receipt(root/"enriched"),btc_fundamentals_capture=hook)
            hook.assert_called_once()
            self.assertNotIn("btc_fundamentals_v1",read(root/"pulse","pulso_privado.json"))
