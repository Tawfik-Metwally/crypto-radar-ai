"""Pinned synthetic fixtures and exact independent oracles DEC-217/218."""

from copy import deepcopy
from decimal import Context, Decimal, ROUND_HALF_EVEN, getcontext, localcontext
from fractions import Fraction
import inspect
import json
from unittest import TestCase

from crypto_radar.f5_book import _check_size, book_snapshot

T = 1925510550000000
US = 1_000_000
B = "BITSTAMP:BTCUSD"
BTC = "BINANCE:BTCUSDT"
IDENTITIES = {
    B: ("BITSTAMP_SPOT_ORDER_BOOK", "btcusd", "BTC", "USD", None),
    BTC: ("BINANCE_SPOT_DEPTH", "BTCUSDT", "BTC", "USDT", 100),
    "BINANCE:ETHUSDT": ("BINANCE_SPOT_DEPTH", "ETHUSDT", "ETH", "USDT", 100),
    "BINANCE:PENDLEUSDT": ("BINANCE_SPOT_DEPTH", "PENDLEUSDT", "PENDLE", "USDT", 100),
    "BINANCE:FETUSDT": ("BINANCE_SPOT_DEPTH", "FETUSDT", "FET", "USDT", 100),
}
IDENTITY_KEYS = ("source", "product", "base", "quote", "requested_limit")
DERIVED = {"known_at_us", "posterior_ao_corte_mercado", "idade_observacao_us",
           "idade_evento_recebimento_us", "idade_evento_decisao_us", "clock_skew_tolerado"}
CALCULATED = "CALCULADO"
PARTIAL = "LIQUIDEZ_EXIBIDA_INSUFICIENTE"


def fixture(market=BTC, **changes):
    identity = dict(zip(IDENTITY_KEYS, IDENTITIES[market]))
    return {"market": market, **identity, "bids": [["99", "2"], ["98", "1"]],
            "asks": [["101", "1"], ["102", "2"]], "last_update_id": None if market == B else 100,
            "timestamp_s": T//US if market == B else None, "microtimestamp_us": T if market == B else None,
            "request_start_us": T-100_000, "received_us": T, "rtt_us": 100_000, "rights_use": True} | changes


def analyze(snapshot=None, *, market=BTC, cut=T, decision=T+US, **kwargs):
    return book_snapshot(fixture(market) if snapshot is None else snapshot, expected_market=market,
                         market_cut_us=cut, decision_cut_us=decision, **kwargs)


def canonical(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")).encode()


def fraction_text(num, den):
    """Render the independently derived oracle ratio, without using candidate code."""
    with localcontext(Context(prec=24, rounding=ROUND_HALF_EVEN)):
        raw = format(Decimal(num) / Decimal(den), "f")
    return raw.rstrip("0").rstrip(".") if "." in raw else raw


def band(result, depth):
    return next(row for row in result["metricas"]["bandas"] if row["bps"] == depth)


def book_with_event(event, **changes):
    return fixture(B, timestamp_s=event//US, microtimestamp_us=event, **changes)


class OrderBookTests(TestCase):
    def blocked(self, result, state):
        self.assertEqual(result["estado"], state)
        self.assertIsNone(result["estado_temporal"])
        self.assertIsNone(result["metricas"])
        self.assertIs(result["autorizacao_operacional"], False)
        self.assertTrue(all(result["tempo"][key] is None for key in DERIVED))

    def error(self, code, snapshot=None, **options):
        with self.assertRaisesRegex(ValueError, "^" + code + "$"):
            analyze(snapshot, **options)

    def test_O01_identity_and_synthetic_scope(self):
        bitcoin = analyze()
        for market, ident in IDENTITIES.items():
            with self.subTest(market=market):
                result = analyze(market=market)
                self.assertEqual(result["identidade"], {"market": market, **dict(zip(IDENTITY_KEYS, ident))})
                self.assertEqual(result["estado"], CALCULATED)
                self.assertEqual(result["metricas"], bitcoin["metricas"])
                self.assertEqual((result["versao"], result["escopo"], result["autorizacao_operacional"]),
                                 (1, "L3_SINTETICO_OFFLINE", False))
                self.assertEqual((len(result["metricas"]["bandas"]), len(result["metricas"]["walks"])), (4, 6))
                self.assertTrue(all(w["fee_incluida"] is False for w in result["metricas"]["walks"]))
                self.assertEqual(tuple(result["tempo"][k] for k in ("last_update_id","timestamp_s","microtimestamp_us")),
                                 (None,T//US,T) if market==B else (100,None,None))
        for field,value in (("market","KRAKEN:PENDLEUSD"),("product","ETHUSD"),("source","OTHER"),
                            ("base","ETH"),("quote","USD"),("requested_limit",99),("requested_limit",None)):
            with self.subTest(field=field,value=value):
                self.error("IDENTIDADE_DIVERGENTE",fixture(**{field:value}) if field!="market"
                           else fixture()|{"market":value})
        for market in (B,"BITSTAMP:ETHUSD","KRAKEN:PENDLEUSD"):
            with self.subTest(wrong_expected=market):
                self.error("IDENTIDADE_DIVERGENTE",fixture(),market=market)

    def test_O02_schema_invalid_economic_books_and_rights(self):
        for value in ("0","-1","+1","NaN","inf",1.1,False,1,"1e-2"," 1","1 ",
                      "1.0000000000001","1234567890123","01",".1","1.","１","FAKE!secret"):
            for column in (0,1):
                with self.subTest(value=value,column=column):
                    snap=fixture()
                    snap["bids"][0][column]=value
                    self.error("ESQUEMA_INVALIDO",snap)
        for pair in (["99"],["99","1","2"],("99","1"),"99"):
            with self.subTest(pair=pair):
                self.error("ESQUEMA_INVALIDO",fixture(bids=[pair]))
        for changes in ({"bids":[]},{"asks":[]},{"bids":[["98","2"],["99","1"]]},
                        {"asks":[["102","2"],["101","1"]]},{"bids":[["99","2"],["99.0","1"]]},
                        {"asks":[["101","1"],["101.0","2"]]},{"asks":[["98","1"]]},{"asks":[["99","1"]]}):
            with self.subTest(changes=changes):
                result=analyze(fixture(**changes))
                self.blocked(result,"LIVRO_INVALIDO")
                self.assertTrue({"bids","asks"}.isdisjoint(result))
        self.blocked(analyze(fixture(rights_use=False)),"DIREITO_PENDENTE")
        self.error("ESQUEMA_INVALIDO",fixture(rights_use=None))
        self.error("ESQUEMA_INVALIDO",fixture(rights_use=1))
        self.error("IDENTIDADE_DIVERGENTE",fixture(rights_use=False,quote="USD"))

    def test_O03_exact_spread_and_inclusive_depth(self):
        r=analyze()
        m=r["metricas"]
        self.assertEqual([m[k] for k in ("best_bid","best_ask","mid","spread_bps","alcance_bid_bps","alcance_ask_bps")],
                         ["99","101","100","200","200","200"])
        for bps in (10,25,50):
            with self.subTest(band=bps):
                self.assertEqual(band(r,bps),{"bps":bps,"bid_base":"0","bid_quote":"0","ask_base":"0",
                    "ask_quote":"0","cobertura_bid":"COMPLETA","cobertura_ask":"COMPLETA","imbalance":None})
        self.assertEqual(band(r,100),{"bps":100,"bid_base":"2","bid_quote":"198","ask_base":"1",
            "ask_quote":"101","cobertura_bid":"COMPLETA","cobertura_ask":"COMPLETA","imbalance":fraction_text(97,299)})
        self.assertEqual(analyze(fixture(bids=[["99.0","2"],["98","1"]]))["metricas"],m)

    def test_O04_depth_is_distinct_from_coverage_DEC218(self):
        asks=[["100.2","1"]]
        r=analyze(fixture(bids=[["99.8","2"]],asks=asks))
        self.assertEqual((r["metricas"]["mid"],r["metricas"]["alcance_bid_bps"],r["metricas"]["alcance_ask_bps"]),
                         ("100","20","20"))
        for bps in (10,25,50,100):
            with self.subTest(band=bps):
                row=band(r,bps)
                status="COMPLETA" if bps==10 else "LIMITE_INFERIOR"
                values=("0","0","0","0") if bps==10 else ("2","199.6","1","100.2")
                self.assertEqual((row["cobertura_bid"],row["cobertura_ask"],row["imbalance"]),(status,status,None))
                self.assertEqual(tuple(row[k] for k in ("bid_base","bid_quote","ask_base","ask_quote")),values)
        joined=analyze(fixture(bids=[["99.8","2"],["98","1"]],asks=asks))
        self.assertEqual((joined["metricas"]["alcance_bid_bps"],joined["metricas"]["alcance_ask_bps"]),("200","20"))
        self.assertEqual(band(joined,100),{"bps":100,"bid_base":"2","bid_quote":"199.6","ask_base":"1",
            "ask_quote":"100.2","cobertura_bid":"COMPLETA","cobertura_ask":"LIMITE_INFERIOR","imbalance":None})
        # The level at 98 is outside the depth band but is part of the displayed walk.
        self.assertEqual(joined["metricas"]["walks"][1]["quote_preenchivel"],"297.6")
        exact=band(analyze(fixture(bids=[["99","2"]],asks=[["101","1"]])),100)
        self.assertEqual((exact["bid_quote"],exact["ask_quote"],exact["cobertura_bid"],exact["cobertura_ask"]),
                         ("198","101","COMPLETA","COMPLETA"))

    def test_O05_buy_quote_budget_complete_and_partial(self):
        r=analyze(quote_sizes=("203","101","306"))
        expected=[
            ("203","2","203","1","101.5",fraction_text(5000,101),"150","COMPLETO",False),
            ("101","1","101","1","101","0","100","COMPLETO",False),
            ("306","3","305",fraction_text(305,306),fraction_text(305,3),fraction_text(20000,303),
             fraction_text(500,3),PARTIAL,True),
        ]
        for walk,oracle in zip(r["metricas"]["walks"][::2],expected):
            with self.subTest(quote=oracle[0]):
                self.check_walk(walk, "BUY", "QUOTE", oracle, oracle[0])
        for walk,q in zip(analyze()["metricas"]["walks"][::2],(500,1000,2000)):
            with self.subTest(default=q):
                self.check_walk(walk,"BUY","QUOTE",(str(q),"3","305",fraction_text(305,q),fraction_text(305,3),
                    fraction_text(20000,303),fraction_text(500,3),PARTIAL,True),str(q))
        self.assertLess(Fraction(r["metricas"]["walks"][0]["base_preenchivel"]),Fraction(203,101))

    def check_walk(self, actual, side, unit, oracle, reference):
        keys=("alvo","base_preenchivel","quote_preenchivel","fracao_preenchivel","preco_medio_observado",
              "slippage_bps","custo_mid_bps","estado","custo_apenas_parcela")
        self.assertEqual(actual,{**dict(zip(keys,oracle)),"lado":side,"alvo_unidade":unit,
                                 "referencia_quote":reference,"fee_incluida":False})

    def test_O06_sell_uses_mid_target_and_displayed_piece(self):
        r=analyze(quote_sizes=("200","250","400"),sell_base="2.5")
        expected=[
            ("2","2","198","1","99","0","100","COMPLETO",False),
            ("2.5","2.5","247","1","98.8",fraction_text(2000,99),"120","COMPLETO",False),
            ("4","3","296","0.75",fraction_text(296,3),fraction_text(10000,297),
             fraction_text(400,3),PARTIAL,True),
        ]
        walks=r["metricas"]["walks"]
        self.assertEqual([w["lado"] for w in walks],["BUY","SELL"]*3+["SELL"])
        for i,q in enumerate(("200","250","400")):
            with self.subTest(quote=q):
                self.check_walk(walks[2*i+1],"SELL","BASE",expected[i],q)
        self.check_walk(walks[-1],"SELL","BASE",expected[1],None)
        self.assertNotEqual(walks[0]["base_preenchivel"],walks[1]["alvo"])

    def test_O07_causal_availability_and_distinct_clocks(self):
        for market,state,event in ((BTC,"IDADE_EVENTO_DESCONHECIDA",None),(B,"DENTRO_LIMITES_SINTETICOS",0)):
            with self.subTest(market=market):
                r=analyze(market=market)
                self.assertEqual(r["estado_temporal"],state)
                p=r["tempo"]
                self.assertEqual((p["known_at_us"],p["idade_observacao_us"],p["rtt_us"],p["idade_evento_recebimento_us"],
                                  p["idade_evento_decisao_us"],p["clock_skew_tolerado"],p["posterior_ao_corte_mercado"]),
                                 (T,US,100_000,event,US if market==B else None,False,False))
        r=analyze(fixture(request_start_us=T-500,rtt_us=10001),cut=T-1)
        self.assertIs(r["tempo"]["posterior_ao_corte_mercado"],True)
        self.assertEqual(r["tempo"]["rtt_us"],10001)
        mutated=analyze(fixture(last_update_id=999))
        self.assertEqual(mutated["tempo"]["last_update_id"],999)
        self.assertIsNone(mutated["tempo"]["idade_evento_decisao_us"])
        for label,snap,kwargs in (
            ("late receipt",fixture(),{"cut":T-1,"decision":T-1}),
            ("reversed request",fixture(request_start_us=T+1),{}),
            ("cut after decision",fixture(),{"cut":T+US+1}),
            ("event after decision",book_with_event(T+1),{"market":B,"decision":T}),
        ):
            with self.subTest(violation=label):
                self.blocked(analyze(snap,**kwargs),"NA_CAUSALIDADE")
        self.error("ESQUEMA_INVALIDO",fixture(B,timestamp_s=T//US-1),market=B)
        for field in ("request_start_us","received_us","rtt_us","last_update_id"):
            for value in (True,-1):
                with self.subTest(field=field,value=value):
                    self.error("ESQUEMA_INVALIDO",fixture(**{field:value}))
        for opts in ({"cut":True},{"decision":-1},{"decision":253402300800000000}):
            with self.subTest(clocks=opts):
                self.error("ESQUEMA_INVALIDO",**opts)

    def test_O08_exact_temporal_boundaries_and_skew(self):
        for rtt, state in ((2*US,"IDADE_EVENTO_DESCONHECIDA"),(2*US+1,"OBSERVACIONAL")):
            with self.subTest(rtt=rtt):
                self.assertEqual(analyze(fixture(rtt_us=rtt))["estado_temporal"],state)
        for elapsed,state in ((60*US,"IDADE_EVENTO_DESCONHECIDA"),(60*US+1,"OBSERVACIONAL")):
            with self.subTest(elapsed=elapsed):
                self.assertEqual(analyze(decision=T+elapsed)["estado_temporal"],state)
        for age,state in ((4*US,"DENTRO_LIMITES_SINTETICOS"),(4*US+1,"OBSERVACIONAL"),(5*US+1,"OBSERVACIONAL")):
            with self.subTest(event_age=age):
                r=analyze(book_with_event(T-age),market=B)
                self.assertEqual(r["estado_temporal"],state)
                self.assertEqual(r["tempo"]["idade_evento_recebimento_us"],age)
                self.assertEqual(r["tempo"]["idade_evento_decisao_us"],age+US)
        at_receive_limit=analyze(book_with_event(T-5*US),market=B,decision=T)
        self.assertEqual(at_receive_limit["estado_temporal"],"DENTRO_LIMITES_SINTETICOS")
        skew=analyze(book_with_event(T+US),market=B)
        self.assertEqual(skew["estado_temporal"],"OBSERVACIONAL")
        self.assertEqual((skew["tempo"]["idade_evento_recebimento_us"],skew["tempo"]["idade_evento_decisao_us"]),(-US,0))
        self.assertIs(skew["tempo"]["clock_skew_tolerado"],True)
        self.assertEqual(skew["estado"],CALCULATED)
        self.assertIs(skew["autorizacao_operacional"],False)
        self.blocked(analyze(book_with_event(T+US+1),market=B,decision=T+US+1),"NA_CAUSALIDADE")
        self.blocked(analyze(book_with_event(T+1),market=B,decision=T),"NA_CAUSALIDADE")

    def test_O09_exact_small_amounts_and_decimal_context(self):
        least="0.000000000001"
        snapshot=fixture(bids=[[least,least]],asks=[["0.000000000002",least]])
        def ctx_signature():
            ctx=getcontext()
            return ctx.prec,ctx.rounding,ctx.Emin,ctx.Emax,dict(ctx.flags),dict(ctx.traps)
        initial=ctx_signature()
        outcomes=[]
        for prec in (6,28):
            with self.subTest(precision=prec),localcontext() as ctx:
                ctx.prec=prec
                before=ctx_signature()
                result=analyze(snapshot,quote_sizes=(least,))
                outcomes.append(canonical(result))
                self.assertEqual(ctx_signature(),before)
        self.assertEqual(initial,ctx_signature())
        self.assertEqual(len(set(outcomes)),1)
        m=result["metricas"]
        self.assertEqual((m["mid"],m["spread_bps"],m["alcance_bid_bps"],m["alcance_ask_bps"]),
                         ("0.0000000000015",fraction_text(20000,3),fraction_text(10000,3),fraction_text(10000,3)))
        self.assertEqual(band(result,100),{"bps":100,"bid_base":"0","bid_quote":"0","ask_base":"0","ask_quote":"0",
            "cobertura_bid":"COMPLETA","cobertura_ask":"COMPLETA","imbalance":None})
        buy=m["walks"][0]
        self.assertEqual((buy["estado"],buy["base_preenchivel"],buy["quote_preenchivel"],buy["fracao_preenchivel"]),
                         (PARTIAL,least,"0.000000000000000000000002","0.000000000002"))
        def check_types(item):
            if isinstance(item,dict):
                for part in item.values():
                    check_types(part)
            elif isinstance(item,list):
                for part in item:
                    check_types(part)
            else:
                self.assertIsNot(type(item),float)
        check_types(result)

    def test_O10_caps_determinism_and_immunity_to_mutation(self):
        for market, cap in ((BTC,100),(B,5000)):
            with self.subTest(market=market,cap=cap):
                for side in ("bids","asks"):
                    with self.subTest(excess_side=side):
                        self.error("LIMITE_EXCEDIDO",fixture(market,**{side:[["99","1"]]*(cap+1)}),market=market)
                snap=fixture(market,bids=[[str(10000-i),"1"] for i in range(cap)],
                             asks=[[str(10010+i),"1"] for i in range(cap)])
                before=deepcopy(snap)
                targets=["203","101"]
                first=analyze(snap,market=market,quote_sizes=targets)
                second=analyze(snap,market=market,quote_sizes=targets)
                self.assertEqual(first["estado"],CALCULATED)
                self.assertEqual(first["niveis_recebidos"],{"bids":cap,"asks":cap})
                self.assertEqual(snap,before)
                self.assertEqual(targets,["203","101"])
                self.assertEqual(canonical(first),canonical(second))
                self.assertLessEqual(len(canonical(first)),25*1024)
        for q in (("500","500.0"),("1","2","3","4"),(),True,"100",(1,),(float("nan"),)):
            with self.subTest(targets=q):
                self.error("ESQUEMA_INVALIDO",quote_sizes=q)
        for kwargs in ({"sell_base":0},{"sell_base":"0"},{"sell_base":"FAKE!secret"}):
            with self.subTest(sell=kwargs):
                self.error("ESQUEMA_INVALIDO",**kwargs)
        self.error("ESQUEMA_INVALIDO",fixture()|{"url":"FAKE!secret"})
        self.error("ESQUEMA_INVALIDO",fixture(bids=()))
        self.error("ESQUEMA_INVALIDO",[])
        for maximum in (25*1024,1024*1024):
            with self.subTest(serialized_cap=maximum):
                exact="a"*(maximum-2)  # two JSON quote bytes
                _check_size(exact,maximum)
                with self.assertRaisesRegex(ValueError,"^LIMITE_EXCEDIDO$"):
                    _check_size(exact+"a",maximum)
        _check_size("é",4)
        with self.assertRaisesRegex(ValueError,"^LIMITE_EXCEDIDO$"):
            _check_size("é",3)

    def test_O11_single_market_observation_has_no_sequence_inferences(self):
        left=analyze(fixture())
        right=analyze(fixture(last_update_id=101,received_us=T+1,bids=[["99","3"],["98","1"]]))
        l,r=left["metricas"],right["metricas"]
        self.assertEqual((l["best_bid"],l["best_ask"]),(r["best_bid"],r["best_ask"]))
        self.assertNotEqual(band(left,100)["imbalance"],band(right,100)["imbalance"])
        self.assertEqual((right["tempo"]["last_update_id"],right["tempo"]["known_at_us"]),(101,T+1))
        self.assertTrue(right["tempo"]["posterior_ao_corte_mercado"])
        self.assertIsNone(right["tempo"]["idade_evento_recebimento_us"])
        for result in (left,right):
            self.assertEqual(set(result),{"versao","escopo","autorizacao_operacional","estado","estado_temporal",
                                         "identidade","tempo","niveis_recebidos","metricas"})
            for category in ("ofi","heatmap","persistencia","cancelamento","score","posicao","prova","execucao"):
                with self.subTest(category=category):
                    self.assertNotIn('"'+category+'"',canonical(result).decode())
        self.assertEqual(set(inspect.signature(book_snapshot).parameters),
                         {"snapshot","expected_market","market_cut_us","decision_cut_us","quote_sizes","sell_base"})
        self.error("ESQUEMA_INVALIDO",[fixture(),fixture(last_update_id=101)])

    def test_O12_blocked_metrics_and_proof_surface(self):
        for snap,state,options in (
            (fixture(rights_use=False,asks=[]),"DIREITO_PENDENTE",{"decision":T-1}),
            (fixture(asks=[]),"NA_CAUSALIDADE",{"decision":T-1}),
            (fixture(asks=[]),"LIVRO_INVALIDO",{}),
        ):
            with self.subTest(state=state):
                result=analyze(snap,**options)
                self.blocked(result,state)
                self.assertEqual(set(result["tempo"]),DERIVED|{"market_cut_us","decision_cut_us","request_start_us",
                    "received_us","rtt_us","last_update_id","timestamp_s","microtimestamp_us"})
        self.error("ESQUEMA_INVALIDO",fixture(rights_use=False,bids=[["FAKE!secret","1"]]))
