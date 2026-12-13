"""L5-C candidate tests; synthetic transport only."""
from datetime import datetime,timezone,date,timedelta
from unittest import TestCase
from urllib.error import HTTPError
import json
from crypto_radar import community_liquidity as c

CUT=int(datetime(2000,2,1,tzinfo=timezone.utc).timestamp())
LATEST=date(2000,1,31)

def fixture(*,gap=False,missing_price=False,blocked=False):
    calls=[]
    def transport(endpoint,params):
        calls.append((endpoint,params))
        if endpoint.startswith("catalog"):
            rows=[dict(asset=asset,metrics=[dict(metric=m,frequencies=[dict(frequency="1d",
                 min_time="1999-01-01T00:00:00Z",max_time="2000-01-31T00:00:00Z")]) for m in ids])
                  for asset,ids in c.SPECS.items()]
        else:
            asset=params["assets"]
            if blocked and asset=="usdc":
                raise HTTPError("https://example.invalid",429,"blocked",{},None)
            start=date.fromisoformat(params["start_time"][:10])
            rows=[]
            for i in range((LATEST-start).days+1):
                if gap and i==25 and asset=="usdt":
                    continue
                d=start+timedelta(days=i)
                values={"SplyCur":str(100+i),"PriceUSD":None if missing_price else "0.98",
                        "IssTotNtv":"10","SplyBurntNtv":"4","SplyStkedNtv":"20"}
                rows.append(dict(asset=asset,time=d.isoformat()+"T00:00:00Z",
                                 **{m:values[m] for m in params["metrics"].split(",")}))
        return json.dumps(dict(data=rows)).encode()
    return transport,calls

class LiquidityCandidate(TestCase):
    def test_distinct_assets_windows_and_partial_population(self):
        for gap,missing_price in ((False,False),(True,False),(False,True)):
            transport,calls=fixture(gap=gap,missing_price=missing_price)
            r=c.collect(CUT,10,transport=transport)
            self.assertEqual(r["requests"],5)
            self.assertEqual(len(calls),5)
            self.assertIsNone(r["global_stablecoin_supply"])
            self.assertIsNone(r["eth_active_stake_pct"])
            f=r["modules"]["usdt"]["fields"]
            self.assertEqual(f["supply_delta_1d"]["value"],"1")
            self.assertEqual(f["supply_delta_7d"]["value"],None if gap else "7")
            self.assertEqual(f["supply_delta_30d"]["value"],None if gap else "30")
            self.assertEqual(f["daily_price_deviation_pct"]["value"],None if missing_price else "-2")
            self.assertEqual(f["covered_value_usd"]["value"],None if missing_price else "127.4")
            eth=r["modules"]["eth"]["fields"]
            self.assertEqual(eth["issuance_minus_base_fee_burn_eth"]["value"],"6")
            self.assertEqual(eth["stock_minus_partial_flow_eth"]["value"],"-5")
            self.assertIsNone(eth["net_issuance_reconciled_eth"]["value"])
    def test_venue_block_and_no_live_default(self):
        transport,calls=fixture(blocked=True)
        r=c.collect(CUT,10,transport=transport)
        self.assertEqual(r["requests"],3)
        self.assertEqual(r["modules"]["usdc"]["state"],"NA_HTTP_429")
        self.assertEqual(r["modules"]["eth"]["state"],"NA_NOT_ATTEMPTED")
        with self.assertRaises(c.NA):
            c.collect(CUT,10,transport=None)
