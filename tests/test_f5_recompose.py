"""DEC-209 synthetic oracles. B05 is the prospective DEC-211 erratum."""

from collections import Counter
from copy import deepcopy
from dataclasses import asdict, replace
from datetime import datetime, timezone
from hashlib import sha256
import json
from math import isclose, sin
from unittest import TestCase
from unittest.mock import patch

from crypto_radar import report as legacy
from crypto_radar.analysis import Settings
from crypto_radar.dependence_extra import MARKETS as MATRIX_MARKETS, common_matrix, daily_residual, portfolio_diagnostic
from crypto_radar.f5_recompose import _bounded, _canonical_size, recompose_report
from crypto_radar.flow import candle_delta, sum_delta
from crypto_radar.incremental_pulse import macro_observation
from crypto_radar.indicators import ema
from crypto_radar.informational_evidence import FIELD, attach_full_evidence, macro_trajectory
from crypto_radar.market import (BENCHMARK, BITSTAMP, BITSTAMP_OHLC, MARKETS, REPORT_PERIODS,
                                 SPOT_KLINES, Candle, floor_period, period_boundary, utc_text)
from crypto_radar.operational import intrabar
from crypto_radar.parity import ObservedSpot
from crypto_radar.strength import daily_relationship, windows_against
from crypto_radar.structure import price_pivots
from crypto_radar.swing import period_context
from crypto_radar.trade_path import cluster_resistances, confirmed_levels, percent, target_path

PIN = "c52bc305d83715179cb95bc1281385049da8324e"
T = int(datetime(2031, 1, 6, 12, 2, 30, tzinfo=timezone.utc).timestamp())
O = T - 3600
ETH, FET = "BINANCE:ETHUSDT", "BINANCE:FETUSDT"
MACRO = ("1d", "1w", "1M")
KEYS = tuple((market, period) for market in MARKETS for period in REPORT_PERIODS)
CORE = legacy._build_report_core
FIXTURE_MANIFEST_HASHES = {False: 'd6d06f786e5931d73ef402e9d3caf1e5aba4e37b104d1eb3bceefed1a597761d', True: 'e52216c60d9681eb0768f7b1cbfd7eb8cac20cc36944ada30916be9d61924d61'}


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(value):
    return sha256(canonical(value)).hexdigest()


def source(market):
    return BITSTAMP_OHLC if market == BITSTAMP else SPOT_KLINES


def record_hash(row):
    return digest(dict(row, bars=[asdict(candle) for candle in row["bars"]]))


def candles(market, period, history, current_cut=T, *, gaps=False, include_open=True):
    """Generate the complete fixture independently for each comparison arm."""
    m = tuple(MARKETS).index(market)
    size = 12 if market == ETH and period == "1M" else history
    series = []
    for i in range(-size, int(include_open)):
        if gaps and ((market, period, i) in ((ETH, "1d", -151), (FET, "1w", 0), (ETH, "5m", -1))):
            continue
        p = (1+m/10)*(190+i*.24+7*sin(i/2.4))
        v = 50+i%13
        size_fields = () if market == BITSTAMP else (v*p, .6*v, .6*v*p)
        series.append(Candle(period_boundary(current_cut,period,i), period_boundary(current_cut,period,i+1),
                             p-.1,p+1,p-1,p,v,i<0,*size_fields))
    return series


def fixture(*, gaps=False, cut=T, origin=None):
    settings = Settings(historico=200 if gaps else 250)
    origin = cut-3600 if origin is None else origin
    config = digest(asdict(settings))
    current, refs, expected = [], [], []
    for market, period in KEYS:
        series = candles(market,period,settings.historico,cut,gaps=gaps)
        identity = {"market":market,"period":period,"source":source(market)}
        macro = period in MACRO
        row = {**identity, "observed_at":cut, "known_at":cut+2,
               "bars":[b for b in series if not b.closed] if macro else series}
        current.append(row)
        descriptor = {**identity,"engine_sha":PIN,"config_sha256":config,"current_digest":record_hash(row),
                      "reference_digest":None}
        if macro:
            ref = {**identity, "bars":candles(market,period,settings.historico,origin,gaps=gaps,include_open=False),
                   "origin_id":"SYNTH_L2_O","origin_cut":origin,"known_at":origin,"observed_at":origin,
                   "valid_until":min(origin+86400,period_boundary(origin,"1d",1)), "revision_current":True,
                   "rights_use":True,"rights_reuse":True,"engine_sha":PIN,"config_sha256":config}
            refs.append(ref)
            descriptor["reference_digest"] = record_hash(ref)
        expected.append(descriptor)
    if cut == T and origin == O and FIXTURE_MANIFEST_HASHES:
        assert digest(expected) == FIXTURE_MANIFEST_HASHES[gaps]
    return dict(current=current,references=refs,expected=expected,ticks={m:(.01,"sintetico") for m in MARKETS},
                market_cut=cut,decision_cut=cut+3,settings=settings)


class BaselineSource:
    def __init__(self, options, gaps):
        self.series = {k:candles(*k,options["settings"].historico,options["market_cut"],gaps=gaps) for k in KEYS}
        self.ticks = {key:(.01,"sintetico") for key in MARKETS}
        self.history = options["settings"].historico
        self.cut = options["market_cut"]
        self.accesses = []
        self.tick_queries = 0

    def candles(self, market, period, history, as_of, include_open=True):
        assert (history, as_of, include_open) == (self.history, self.cut, True)
        self.accesses.append((market,period))
        return list(self.series[market,period])

    def price_ticks(self):
        self.tick_queries += 1
        return dict(self.ticks)


def differing_pointers(left, right, pointer=""):
    if type(left) is type(right) is dict:
        for field in sorted(left.keys() | right.keys()):
            child = pointer+"/"+field.replace("~","~0").replace("/","~1")
            if field not in left or field not in right:
                yield {"pointer":child,"types":[type(left.get(field)).__name__,type(right.get(field)).__name__],
                       "presence":[field in left,field in right]}
            else:
                yield from differing_pointers(left[field],right[field],child)
    elif type(left) is type(right) is list and len(left) == len(right):
        for i, (a,b) in enumerate(zip(left,right)):
            yield from differing_pointers(a,b,f"{pointer}/{i}")
    elif canonical(left) != canonical(right):
        yield {"pointer":pointer,"types":[type(left).__name__,type(right).__name__],
               "hashes":[digest(left),digest(right)]}


def numbered(period, closes, *, cut=T, quote=False):
    n=len(closes)
    return [Candle(period_boundary(cut,period,i-n),period_boundary(cut,period,i-n+1),
                   p,p+1,p-1,p,10,True,*( (1000,6,600) if quote else () ))
            for i,p in enumerate(closes)]


def level(value, period="1w"):
    start=period_boundary(T,period,-4)
    return {"tipo":"topo","preco":value,"periodo":period,"inicio_utc":utc_text(start),
            "confirmado_em_utc":utc_text(period_boundary(start,period,3)),
            "pavio_superior_fracao":.4,"volume_relativo":1.3}


def trajectory_fixture():
    g=period_boundary(T,"5m")
    cut=g+1020
    values=[(101,104,98,102),(102,104,101,103),(102,104,101,103),(103,104,101,103)]
    series=[Candle(g+i*300,g+(i+1)*300,*ohlc,1,i<3) for i,ohlc in enumerate(values)]
    pivot={"preco":100,"inicio_utc":utc_text(period_boundary(g,"1w",-4)),
           "confirmado_em_utc":utc_text(period_boundary(g,"1w",-1))}
    weekly={"ultimo_fundo_protegido":{"pivo":pivot,"perdido_em_utc":None},
            "estado_fundo_protegido":"PRESERVADO_NO_CORTE","fim_fechado_utc":utc_text(period_boundary(g,"1w"))}
    return g,cut,series,{"periodos":{"1w":weekly}}


def b05_series():
    f=period_boundary(T,"4h")
    closed=[Candle(f+(i-100)*14400,f+(i-99)*14400,100,101,99,100,1,True) for i in range(100)]
    return f, closed


class RecomposeTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.calls = []
        cls.baselines = {}
        cls.good = {}

        def count(*args, **kwargs):
            if len(cls.calls) >= 12:
                raise AssertionError("CORE_CALL_LIMIT")
            cls.calls.append({"cut":args[1],"p04":kwargs["p04_spot"],
                              "source":type(args[0].source).__name__})
            return CORE(*args,**kwargs)

        spy = patch.object(legacy,"_build_report_core",count)
        spy.start()
        cls.addClassCleanup(spy.stop)
        cls.addClassCleanup(lambda: print("L2_CORE_CALLS "+canonical(cls.calls).decode(),flush=True))

    def close(self, actual, expected, *, abs_tol=1e-10, rel_tol=1e-10):
        self.assertTrue(isclose(actual,expected,abs_tol=abs_tol,rel_tol=rel_tol),(actual,expected))

    def baseline(self, profile, gaps, options):
        key=profile,gaps
        if key not in self.baselines:
            adapter=BaselineSource(options,gaps)
            observed=ObservedSpot(adapter)
            if profile=="CORE":
                report=legacy.build_report(observed,options["market_cut"],deepcopy(options["settings"]),
                                           include_history=False,positions=None,archive_dir=None,derivatives=None,public=True)
            else:
                report=legacy.build_private_report(observed,options["market_cut"],deepcopy(options["settings"]),
                                                   derivatives=None,p04_scopes=("binance_analytics",))
            attach_full_evidence(report,observed.observed,options["market_cut"],options["settings"])
            self.assertEqual((Counter(adapter.accesses),adapter.tick_queries),(Counter(KEYS),1))
            self.baselines[key]=(report,{"adapter_candles":len(adapter.accesses),"adapter_ticks":adapter.tick_queries})
        return self.baselines[key]

    def parity(self, base, candidate, label, baseline_access):
        raw_a, raw_b = canonical(base), canonical(candidate["relatorio"])
        pointers = []
        if raw_a != raw_b:
            from itertools import islice
            pointers = list(islice(differing_pointers(base,candidate["relatorio"]),32))
        evidence = {"case":label,"baseline_sha256":sha256(raw_a).hexdigest(),"candidate_sha256":sha256(raw_b).hexdigest(),
                    "baseline_bytes":len(raw_a),"candidate_bytes":len(raw_b),"byte_equal":raw_a==raw_b,"pointers":pointers,
                    "baseline_access":baseline_access,"candidate_access":candidate["acessos_logicos"],
                    "candidate_envelope_bytes":len(canonical(candidate))}
        print("L2_PARITY "+canonical(evidence).decode(),flush=True)
        self.assertTrue(raw_a==raw_b,evidence)

    def test_B01_byte_parity_of_three_independent_pairs(self):
        for profile,gaps in (("CORE",False),("P04_SPOT",False),("CORE",True)):
            with self.subTest(profile=profile,gaps=gaps):
                options=fixture(gaps=gaps)
                stable=deepcopy(options)
                base,counts=self.baseline(profile,gaps,options)
                result=recompose_report(**options,profile=profile)
                self.good[profile,gaps]=result
                self.parity(base,result,profile+("-gaps" if gaps else "-normal"),counts)
                self.assertEqual(options,stable)
                report=result["relatorio"]
                self.assertEqual(report["cobertura"],{"esperados":45,"atualizados":44 if gaps else 45})
                self.assertEqual(report["cobertura_modulos"],{"tecnico_principal":{"esperados":25,"atualizados":25},
                    "tecnico_intradiario":{"esperados":15,"atualizados":14 if gaps else 15},
                    "tecnico_mensal":{"esperados":5,"atualizados":5}})
                eth=report["mercados"][ETH]["periodos"]
                self.assertEqual(eth["1M"]["fechados_consecutivos"],12)
                self.assertIsNone(eth["1M"]["rsi14"])
                bit=report["mercados"][BITSTAMP]
                self.assertNotIn("fluxo_cvd",bit)
                for b in bit["periodos"].values():
                    self.assertNotIn("fluxo",b["ultimo_fechado"])
                self.assertIsNone(report["series_historicas"]["arquivo"])
                self.assertTrue(all("ohlcv" not in period for instrument in report["mercados"].values()
                                    for period in instrument["periodos"].values()))
                if gaps:
                    self.assertEqual(eth["1d"]["fechados_consecutivos"],150)
                    self.assertEqual(eth["5m"]["situacao"],"atrasado")
                    self.assertEqual(report["series_historicas"]["mercados"][ETH]["periodos"]["1d"]["lacunas"],1)
                    self.assertIsNone(report["mercados"][FET]["periodos"]["1w"]["em_formacao"])
                if profile=="P04_SPOT":
                    self.assertIn("analitica_p04",report["rotacao_mercado"])
                    slots=bit["periodos"]["4h"]["avwap"]["slots"]
                    self.assertEqual(set(slots),{"topo_4h","fundo_4h"})
                    for slot in slots.values():
                        self.assertEqual(slot["estado"],"SEM_VOLUME_COTACAO")
                        self.assertEqual(slot["motivo"],"A fonte Bitstamp não fornece volume de cotação.")
                        self.assertIsNone(slot["valor"])
                    self.assertTrue(any(s["estado"]=="CALCULADO" for s in eth["4h"]["avwap"]["slots"].values()))
                    self.assertNotIn("premium_mark_index",report["derivativos"])
                    self.assertNotIn("carteira",report["rotacao_mercado"]["analitica_p04"])
                self.provenance(result,options,profile,gaps)

    def provenance(self, result, fixture_data, profile, gaps=False):
        self.assertEqual(set(result),{"versao","escopo","autorizacao_operacional","relatorio","proveniencia","acessos_logicos"})
        self.assertEqual((result["versao"],result["escopo"],result["autorizacao_operacional"]),(1,"L2_SINTETICO_OFFLINE",False))
        self.assertEqual(result["acessos_logicos"],dict(current_intraday=30,reference_macro=15,
                         current_macro_open_available=14 if gaps else 15,adapter_candles=45,adapter_ticks=1))
        prov=result["proveniencia"]
        self.assertEqual({k:v for k,v in prov.items() if k!="series"},{"market_cut":T,"decision_cut":T+3,
            "engine_sha":PIN,"config_sha256":digest(asdict(fixture_data["settings"])),"profile":profile})
        self.assertEqual([(r["market"],r["period"]) for r in prov["series"]],list(KEYS))
        for descriptor,row in zip(fixture_data["expected"],prov["series"]):
            key=row["market"],row["period"]
            macro=key[1] in MACRO
            closed=[b for b in candles(*key,fixture_data["settings"].historico,gaps=gaps) if b.closed]
            self.assertEqual(row,{**descriptor,"closed_kind":"REFERENCE" if macro else "CURRENT",
                "origin_id":"SYNTH_L2_O" if macro else None,"origin_cut":O if macro else None,
                "known_at":O if macro else None,"valid_until":period_boundary(O,"1d",1) if macro else None,
                "closed_digest":digest([asdict(bar) for bar in closed]),"current_known_at":T+2,
                "current_open":"NA" if gaps and key==(FET,"1w") else "CURRENT","fim_fechado":closed[-1].end,
                "contagem_fechados":len(closed)})

    def test_B02_distance_changes_only_with_the_entry(self):
        top=level(110)
        before=deepcopy(top)
        for entry,expected,atr in ((100,10,5),(105,100*(110/105-1),2.5)):
            with self.subTest(entry=entry):
                self.close(percent(110,entry),expected)
                row,=cluster_resistances([top],entry,2,T)
                self.assertEqual((row["preco"],row["faixa"],row["confirmado_em_utc"],row["relevancia"]),
                                 (110,{"de":110,"ate":110},top["confirmado_em_utc"],"FORTE"))
                self.close(row["distancia_pct"],expected)
                self.close(row["distancia_atr_4h"],atr)
        self.assertEqual(top,before)

    def test_B03_trajectory_distinct_from_point_observation(self):
        g,cut,bars,reference=trajectory_fixture()
        result=macro_trajectory(reference,bars,g,cut)
        self.assertEqual((result["cobertura"]["estado"],result["cobertura"]["fechados_presentes"],
                          result["cobertura"]["parcial_presente"]),("COMPLETA",3,True))
        row=result["por_periodo"]["1w"]
        self.assertEqual((row["estado_trajetoria"],row["evidencia"]["tipo"],row["evidencia"]["minima"],row["evidencia"]["fechado"]),
                         ("VARREDURA_NO_INTERVALO","MINIMA_NO_INTERVALO",98,True))
        self.assertEqual(row["evidencia"]["inicio_candle_utc"],utc_text(g))
        original=reference["periodos"]["1w"]
        point=macro_observation(original,legacy.candle_data(bars[-1]),cut)
        self.assertEqual((point["preco_recente"],point["estado_observacao"]),(103,"ACIMA_OU_NO_NIVEL_OBSERVADO"))
        self.assertEqual(point["fim_fechado_referencia_utc"],original["fim_fechado_utc"])
        self.assertEqual(point["estado_fundo_protegido_referencia"],"PRESERVADO_NO_CORTE")
        self.assertEqual(point["pivo_protegido"],original["ultimo_fundo_protegido"]["pivo"])

    def test_B04_no_substitution_for_missing_evidence(self):
        g,cut,bars,reference=trajectory_fixture()
        before=deepcopy(reference)
        cases=((bars[1:],g,"PARCIAL",1,"DADOS_INSUFICIENTES"),
               (bars[:1]+bars[2:],g,"PARCIAL",1,"VARREDURA_NO_INTERVALO"),
               ([replace(bars[0],low=100)]+bars[1:],g,"COMPLETA",0,"SEM_VARREDURA_PROVADA"),
               (bars,g+60,"COMPLETA",0,"INDETERMINADO_CANDLE_CRUZA_T0"))
        for candidate,origin,coverage,gaps,state in cases:
            with self.subTest(origin=origin,state=state):
                outcome=macro_trajectory(reference,candidate,origin,cut)
                self.assertEqual((outcome["cobertura"]["estado"],outcome["cobertura"]["lacunas_fechados"],
                                  outcome["por_periodo"]["1w"]["estado_trajetoria"]),(coverage,gaps,state))
        self.assertEqual(reference,before)

    def test_B05_causal_indicators_with_DEC211_erratum(self):
        f, closed=b05_series()
        step=14400
        fixture_before=deepcopy(closed)
        settings=Settings()
        for close,high,change in ((105,106,5),(104,105,4)):
            with self.subTest(preliminary=close):
                open_bar=Candle(f,f+step,100,high,99,close,1,False)
                bars=closed+[open_bar]
                point=intrabar(bars,closed,"4h",f+120,settings)
                summary,used=legacy.summarize(bars,BITSTAMP,"4h",f+120,settings,None)
                self.assertEqual(used,closed)
                self.assertEqual(summary["intrabar"],point)
                self.assertEqual((point["estado"],point["preco_recente"],point["rsi14"],point["fechamento_anterior"]),
                                 ("PRELIMINAR",close,100.0,100))
                self.close(point["variacao_desde_fechamento_pct"],change)
                self.assertEqual((summary["ultimo_fechado"]["fechamento"],summary["rsi14"],summary["atr14"]),(100,100.0,2))
                self.assertEqual(summary["macd"],{"linha":0,"sinal":0,"histograma":0})
        new=replace(open_bar,closed=True)
        result,used=legacy.summarize(closed+[new],BITSTAMP,"4h",f+step,settings,None)
        self.assertEqual((len(used),result["ultimo_fechado"]["fechamento"],result["rsi14"],result["rsi14_anterior"]),
                         (101,104,100.0,100.0))
        self.assertEqual(result["ultimo_fechado"]["fim_exclusivo_utc"],utc_text(f+step))
        self.close(percent(used[-1].close,used[-2].close),4)
        self.close(result["atr14"],16/7)
        for field,want in (("linha",112/351),("sinal",112/1755),("histograma",448/1755)):
            with self.subTest(macd=field):
                self.close(result["macd"][field],want)
        self.assertIsNone(result["em_formacao"])
        point=result["intrabar"]
        self.assertEqual((point["estado"],point["fechamento_anterior"]),("DADOS INSUFICIENTES",104))
        self.assertTrue(all(point[k] is None for k in ("preco_recente","volume_acumulado_base","variacao_desde_fechamento_pct")))
        self.assertEqual(closed,fixture_before)

    def test_B06_strict_pivot_and_right_wing_confirmation(self):
        f=period_boundary(T,"4h")
        bars=[Candle(f+(i-5)*14400,f+(i-4)*14400,100,h,90,100,1,True)
              for i,h in enumerate((101,102,110,103,102))]
        for size in (4,5):
            with self.subTest(size=size):
                pivot,=[p for p in price_pivots(bars[:size],2) if p.price==110]
                expected=period_boundary(bars[2].start,"4h",3) if size==5 else None
                self.assertEqual(pivot.confirmed_at,expected)
                levels=confirmed_levels({"1h":[],"4h":bars[:size],"1d":[],"1w":[]},Settings())
                self.assertEqual([d["preco"] for d in levels],[110] if size==5 else [])
        tied=bars[:3]+[replace(bars[3],high=110)]+bars[4:]
        self.assertFalse(any(p.price==110 for p in price_pivots(tied,2)))

    def test_B07_same_tail_end_does_not_imply_same_seed(self):
        for n,expected in ((250,100+5*(19/21)**230),(21,100+5*19/21)):
            with self.subTest(length=n):
                prices=[200]+[100]*(n-1)
                latest=ema(prices,20)[-1]
                self.close(latest,expected,rel_tol=0,abs_tol=2e-12)
                self.assertGreater(latest,100)
                self.assertEqual(ema(prices[1:],20)[-1],100)

    def test_B08_synchronized_windows_residual_and_matrix(self):
        def mono(n,k,period):
            return numbered(period,[100+k*i for i in range(n)])
        for n,period,horizon in ((31,"1d","30d"),(169,"1h","7d")):
            with self.subTest(horizon=horizon):
                a,b=mono(n,2,period),mono(n,1,period)
                self.assertEqual(windows_against({period:a},{period:b})[horizon]["estado"],"CONFIRMADO")
                self.assertEqual(windows_against({period:a[1:]},{period:b[1:]})[horizon]["estado"],"DADOS INSUFICIENTES")
                if period=="1d":
                    self.assertEqual(daily_relationship({period:a},{period:b})["estado"],"CONFIRMADO")
                    self.assertEqual(daily_relationship({period:a[1:]},{period:b[1:]})["estado"],"DADOS INSUFICIENTES")
        a,b=[100.0],[100.0]
        for i in range(97):
            x=(-.02,.01,.015,-.005)[i%4]
            a.append(a[-1]*(1+2*x))
            b.append(b[-1]*(1+x))
        a,b=numbered("1d",a),numbered("1d",b)
        result=daily_residual(a,b,ETH,T)
        self.assertEqual((result["estado"],result["n_treino"],result["n_avaliacao"]),("CALCULADO",90,7))
        self.close(result["regressao"]["beta"],2)
        self.close(result["residual_7d_pp"],0)
        missing=daily_residual(a[1:],b[1:],ETH,T)
        self.assertEqual((missing["estado"],missing["elegivel_r1"],missing["residual_7d_pp"]),
                         ("DADOS_INSUFICIENTES",False,None))
        self.assertEqual(daily_residual(a,numbered("1d",[100]*98),ETH,T)["estado"],"INCONCLUSIVO")
        for days in (30,90):
            with self.subTest(days=days):
                data={market:{"1d":mono(days+1,i+1,"1d")} for i,market in enumerate(MATRIX_MARKETS)}
                matrix=common_matrix(data,T,days)
                self.assertEqual((matrix["estado"],matrix["n"]),("CALCULADO",days))
                cov=matrix["covariancia_diaria"]
                self.assertEqual(cov,[list(c) for c in zip(*cov)])
                data[ETH]["1d"]=data[ETH]["1d"][1:]
                self.assertEqual(common_matrix(data,T,days)["estado"],"DADOS_INSUFICIENTES")

    def test_B09_cvd_needs_aligned_native_aggression(self):
        b=numbered("5m",[100]*12,quote=True)
        start,end=b[0].start,b[-1].end
        result=sum_delta(b,start,end)
        self.assertEqual((result["estado"],result["cvd_base"],result["cvd_cotacao"],result["fim_utc"]),
                         ("CONFIRMADO",24,2400,utc_text(end)))
        self.close(result["delta_normalizado"],.2)
        self.assertEqual(end-start,3600)
        for candidate in (b[:2]+b[3:],b[:2]+[replace(b[2],taker_buy_quote=None)]+b[3:]):
            with self.subTest(length=len(candidate)):
                self.assertEqual(sum_delta(candidate,start,end)["estado"],"DADOS INSUFICIENTES")
        self.assertIsNone(candle_delta(numbered("5m",[100])[0]))
        self.assertNotEqual(source(BITSTAMP),source(BENCHMARK))

    def test_B10_expiry_clock_of_same_divergence(self):
        h=period_boundary(T,"4h")
        bars=numbered("4h",[100]*100,cut=h)
        row={"qualidade_dados":"CONFIRMADO","estrutura":{"estrutura_pivos":{"eventos":[],"tendencia":"altista","sequencia":[]}},
             "preco_volume":{"eventos":[]},"rsi14":100,"macd":{},"atr14":2,"divergencias":{"rsi14":{"eventos":[
                 {"tipo":"altista_regular","estado":"CONFIRMADO","pivos":[{},{"confirmado_em_utc":utc_text(h)}]}]}}}
        before=deepcopy((row,bars))
        for now,age,state in ((h+11*14400-1,10,"CONFIRMADO"),(h+11*14400,11,"EXPIRADO")):
            with self.subTest(age=age):
                result=period_context(row,bars,"4h",now)
                event,=result["divergencias"]
                self.assertEqual((event["idade_candles"],event["estado"],result["fim_utc"],result["preco"]),
                                 (age,state,utc_text(h),100))
        self.assertEqual((row,bars),before)

    def test_B11_all_levels_and_projection_refusal(self):
        levels=[level(p,"1h") for p in range(101,106)]+[level(109),level(120,"1d")]
        result=target_path(levels,100,{"referencia":T,"atr4":2,"cobertura":True,"estrutura_4h":"altista",
                           "estrutura_diaria":"altista","rompimento_4h":None},Settings(),stop=None)
        objective=result["objetivo_configurado"]
        self.assertEqual([g["preco"] for g in result["resistencias_agrupadas"]],[101,102,103,104,105,109,120])
        self.close(objective["objetivo_matematico"],110)
        self.assertEqual((objective["obstaculos_ate_objetivo"],objective["alvo_tecnico"]["preco"],objective["estado"]),
                         (6,120,"CAMINHO COM OBSTÁCULOS INTERMEDIÁRIOS"))
        self.assertTrue(110<objective["preco_minimo_com_custos_e_rr"]<120)
        summary=levels[:5]
        self.assertTrue({109,120}.isdisjoint(l["preco"] for l in summary))
        options=fixture()
        projection={"versao":1,"mercados":{"sintetico":{"niveis":levels[:5]}}}
        original=options["references"][0]
        for candidate,code in ((projection,"REFERENCIA_INSUFICIENTE"),(dict(original,bars=summary),"ESQUEMA_INVALIDO")):
            with self.subTest(projection=code):
                options["references"][0]=candidate
                self.reject(options,code)

    def test_B12_pure_diagnostic_of_two_invented_books(self):
        matrix={"estado":"CALCULADO","periodo":"1d","fim_utc":utc_text(period_boundary(T,"1d")),"n":30,
                "mercados":list(MATRIX_MARKETS),"covariancia_diaria":[[.0004 if i==j else 0 for j in range(4)] for i in range(4)],
                "beta_btc":[1]*4}
        original=digest(matrix)
        book={"versao":3,"estado_dados":"ATUALIZADO","referencia_utc":utc_text(floor_period(T,60)),
              "caixa_usd":1000,"caixa_disponivel_usd":1000,"caixa_reservado_usd":0,"patrimonio_usd":1000,
              "exposicao_usd":0,"posicoes":{},"marcacoes_usd":{}}
        cash=portfolio_diagnostic(matrix,book,validated=True,as_of=T)
        self.assertEqual((cash["estado"],cash["peso_caixa"],cash["beta_carteira"],cash["volatilidade_diaria_pct"]),
                         ("CALCULADO",1,0,0))
        updated={**book,"caixa_usd":500,"caixa_disponivel_usd":400,"caixa_reservado_usd":100,
                 "exposicao_usd":500,"posicoes":{BITSTAMP:{"quantidade":5}},"marcacoes_usd":{BITSTAMP:100}}
        result=portfolio_diagnostic(matrix,updated,validated=True,as_of=T)
        self.assertEqual((result["estado"],result["proxy_btc_usd"]),("CALCULADO",True))
        for key,want in (("peso_caixa",.5),("peso_caixa_disponivel",.4),("peso_caixa_reservado",.1),
                         ("beta_carteira",.5),("volatilidade_diaria_pct",1)):
            self.close(result[key],want)
        self.close(result["pesos_por_mercado"][BENCHMARK],.5)
        for data,verified in ((dict(updated,referencia_utc=utc_text(floor_period(T,60)-60)),True),(updated,False)):
            with self.subTest(verified=verified):
                row=portfolio_diagnostic(matrix,data,validated=verified,as_of=T)
                self.assertEqual((row["estado"],row["beta_carteira"]),("DADOS_INSUFICIENTES",None))
        self.assertEqual(digest(matrix),original)

    def test_B13_offline_surface_not_an_operational_authorization(self):
        import inspect
        self.assertEqual(set(inspect.signature(recompose_report).parameters),
                         {"current","references","expected","ticks","market_cut","decision_cut","settings","profile"})
        for p in ("AUTO","FULL","PULSE"):
            with self.subTest(profile=p):
                self.reject(fixture()|{"profile":p},"ESQUEMA_INVALIDO")
        result=self.good.get(("CORE",False))
        if result is None:
            result=recompose_report(**fixture())
        self.assertIs(result["autorizacao_operacional"],False)
        self.assertEqual(result["escopo"],"L2_SINTETICO_OFFLINE")
        self.assertIn("estado",result["relatorio"]["radar_btc"])
        self.assertTrue({"ordens","prova","carteira","cancelamento"}.isdisjoint(result))

    def test_B14_canonical_sensitivity_and_permutation(self):
        options=fixture()
        original=deepcopy(options)
        base,counts=self.baseline("CORE",False,options)
        self.assertEqual(set(base),{"versao","versao_algoritmo","referencia_utc","versoes_metodologia",
            "cobertura","cobertura_modulos","radar_btc","checklist","ranking_altcoins","derivativos",
            "contexto_institucional","configuracao","mercados","swing_trade","rotacao_mercado","cenarios_btc",
            "qualidade","sintese","series_historicas"})
        for instrument in base["mercados"].values():
            self.assertTrue({FIELD,"operacional","periodos"}.issubset(instrument))
            self.assertEqual(set(instrument["periodos"]),set(REPORT_PERIODS))
        self.assertTrue({"estrutura","preco_volume","intrabar","macd","atr14","rsi14"}.issubset(
                        base["mercados"][ETH]["periodos"]["4h"]))
        mutations=(
            ("NA",lambda r: r["mercados"][ETH]["periodos"]["1M"].update(rsi14=0)),
            ("float",lambda r: r["mercados"][ETH].update(tick_preco=.010000000000001)),
            ("type",lambda r: r.update(versao=True)),
            ("list order",lambda r: r["configuracao"]["swing_cenarios_pct"].reverse()),
            ("state",lambda r: r["radar_btc"].update(estado="MUTADO")),
            ("DI provenance",lambda r: r["mercados"][ETH][FIELD]["preco"].update(observado_em_utc="MUTADO")),
        )
        raw=canonical(base)
        for name,mutate in mutations:
            with self.subTest(mutation=name):
                changed=deepcopy(base)
                mutate(changed)
                self.assertNotEqual(canonical(changed),raw)
                self.assertTrue(list(differing_pointers(base,changed)))
        swapped={**options,"current":options["current"][::-1],"references":options["references"][::-1],
                 "expected":options["expected"][::-1],"ticks":dict(reversed(tuple(options["ticks"].items())))}
        candidate=recompose_report(**swapped)
        self.parity(base,candidate,"CORE-permutado",counts)
        if ("CORE",False) in self.good:
            self.assertEqual(canonical(candidate),canonical(self.good["CORE",False]))
        self.provenance(candidate,options,"CORE")
        self.assertEqual(options,original)
        candidate["relatorio"]["configuracao"]["swing_cenarios_pct"].append(99)
        candidate["proveniencia"]["series"][0]["source"]="sintetico-mudado"
        self.assertEqual(options,original)

    def reject(self, options, code):
        before=len(self.calls)
        with self.assertRaisesRegex(ValueError,"^"+code+"$") as exc:
            recompose_report(**options)
        self.assertNotIn("FAKE!secret",str(exc.exception))
        self.assertEqual(len(self.calls),before)

    def test_V01_preflight_adversarial_bindings_and_clocks(self):
        original=fixture()
        def change(kind,index,mutation,code,*,bind=False):
            options={**original,kind:list(original[kind]),"expected":[dict(d) for d in original["expected"]]}
            row=deepcopy(options[kind][index])
            mutation(row)
            options[kind][index]=row
            if bind:
                descriptor=next(d for d in options["expected"] if (d["market"],d["period"])==(row["market"],row["period"]))
                descriptor["reference_digest" if kind=="references" else "current_digest"]=record_hash(row)
            self.reject(options,code)
        self.reject({**original,"references":original["references"][:-1]},"REFERENCIA_INSUFICIENTE")
        self.reject({**original,"references":original["references"][:-1]+[original["references"][0]]},"IDENTIDADE_DIVERGENTE")
        for field,value,code in (
            ("source","FAKE!secret","IDENTIDADE_DIVERGENTE"),("market","OTHER:BTCUSD","IDENTIDADE_DIVERGENTE"),
            ("period","4h","IDENTIDADE_DIVERGENTE"),("engine_sha","0"*40,"IDENTIDADE_DIVERGENTE"),
            ("config_sha256","0"*64,"IDENTIDADE_DIVERGENTE"),("origin_id","FAKE!secret","IDENTIDADE_DIVERGENTE"),
            ("rights_use",False,"DIREITO_PENDENTE"),("rights_use",None,"DIREITO_PENDENTE"),
            ("rights_reuse",False,"DIREITO_PENDENTE"),("rights_reuse",None,"DIREITO_PENDENTE"),
            ("revision_current",False,"REFERENCIA_INSUFICIENTE"),("observed_at",O-1,"NA_CAUSALIDADE"),
            ("known_at",O+1,"NA_CAUSALIDADE"),("valid_until",T+3,"REFERENCIA_EXPIRADA"),
        ):
            with self.subTest(reference=field,value=value):
                change("references",0,lambda r:r.update({field:value}),code,
                       bind=field in {"rights_use","rights_reuse","revision_current","observed_at","known_at","valid_until"})
        change("references",0,lambda r:r.pop("bars"),"REFERENCIA_INSUFICIENTE")
        change("references",0,lambda r:r["bars"].pop(0),"HASH_DIVERGENTE")
        change("references",0,lambda r:r["bars"].__setitem__(0,replace(r["bars"][0],volume=99)),"HASH_DIVERGENTE")
        change("expected",0,lambda r:r.update(current_digest="0"*64),"HASH_DIVERGENTE")
        change("expected",0,lambda r:r.update(reference_digest="0"*64),"HASH_DIVERGENTE")
        for field,value in (("known_at",T+4),("observed_at",T-1),("known_at",True)):
            with self.subTest(current=field,value=value):
                change("current",0,lambda r:r.update({field:value}),"NA_CAUSALIDADE",bind=True)
        self.reject(original|{"decision_cut":T-1},"NA_CAUSALIDADE")
        self.reject(original|{"market_cut":True},"NA_CAUSALIDADE")
        macro_open=KEYS.index((BITSTAMP,"1d"))
        change("current",macro_open,lambda r:r.update(bars=[replace(r["bars"][0],
            start=r["bars"][0].start-86400,end=r["bars"][0].end-86400)]),"NA_CAUSALIDADE",bind=True)
        change("current",0,lambda r:r["bars"].__setitem__(-1,replace(r["bars"][-1],closed=True)),"NA_CAUSALIDADE",bind=True)
        for label,mut in (
            ("duplicate",lambda b:b.__setitem__(1,b[0])),("reversed",lambda b:b.reverse()),
            ("overlap",lambda b:b.__setitem__(1,replace(b[1],start=b[0].start))),
        ):
            with self.subTest(invalid=label):
                change("current",0,lambda r:mut(r["bars"]),"ESQUEMA_INVALIDO",bind=True)
        def invalid_bar(row, field, value):
            invalid=replace(row["bars"][0])
            object.__setattr__(invalid,field,value)
            row["bars"][0]=invalid
        for field,value in (("volume",float("nan")),("close",float("inf")),("open",True)):
            with self.subTest(field=field):
                change("current",0,lambda r:invalid_bar(r,field,value),"ESQUEMA_INVALIDO")
        binance=KEYS.index((ETH,"5m"))
        for field,value in (("taker_buy_base",10000),("taker_buy_quote",1000000),("trades",-1),
                            ("taker_buy_trades",True),("volume_quote",None)):
            with self.subTest(field=field,value=value):
                change("current",binance,lambda r:invalid_bar(r,field,value),"ESQUEMA_INVALIDO",bind=True)
        change("current",binance,lambda r:r["bars"].__setitem__(0,replace(r["bars"][0],trades=1,taker_buy_trades=2)),
               "ESQUEMA_INVALIDO",bind=True)
        change("current",0,lambda r:invalid_bar(r,"taker_buy_base",1),"IDENTIDADE_DIVERGENTE",bind=True)
        change("references",0,lambda r:r["bars"].__setitem__(-1,replace(r["bars"][-1],closed=False)),"NA_CAUSALIDADE",bind=True)
        daily=period_boundary(T,"1d")
        for cut,origin,decision,code in (
            (daily-1,daily-3600,daily,"REFERENCIA_EXPIRADA"),
            (T,T-86400,T+3,"REFERENCIA_EXPIRADA"),
        ):
            with self.subTest(expiry_origin=origin):
                options=fixture(cut=cut,origin=origin)
                options["decision_cut"]=decision
                # For the exact midnight test, make observations known by that cut.
                if cut==daily-1:
                    for row,desc in zip(options["current"],options["expected"]):
                        row["known_at"]=decision
                        desc["current_digest"]=record_hash(row)
                if cut==T:
                    row=options["references"][0]
                    row["valid_until"]=T+86400
                    index=KEYS.index((row["market"],row["period"]))
                    options["expected"][index]["reference_digest"]=record_hash(row)
                self.reject(options,code)
        for period in ("1d","1w"):
            with self.subTest(rollover=period):
                # Preserve a valid clock and manifest while the snapshot truncates at the old closing.
                index=next(i for i,r in enumerate(original["references"]) if r["period"]==period)
                change("references",index,lambda r:r["bars"].pop(),"REFERENCIA_INSUFICIENTE",bind=True)
        # Erratum B05: at the new 4h close, publication after decision is blocked before any analytical call.
        f, b05_closed=b05_series()
        new_cut=f+14400
        late=fixture(cut=new_cut,origin=new_cut-3600)
        idx=KEYS.index((BITSTAMP,"4h"))
        late["current"][idx]["bars"]=b05_closed+[Candle(f,new_cut,100,105,99,104,1,True)]
        late["current"][idx]["known_at"]=new_cut+4
        late["expected"][idx]["current_digest"]=record_hash(late["current"][idx])
        self.reject(late,"NA_CAUSALIDADE")

    def test_V02_bounds_and_strict_surface(self):
        options=fixture()
        self.reject(options|{"current":options["current"]+[options["current"][0]]},"LIMITE_EXCEDIDO")
        self.reject(options|{"references":options["references"]+[options["references"][0]]},"LIMITE_EXCEDIDO")
        self.reject(options|{"settings":Settings(historico=251)},"LIMITE_EXCEDIDO")
        self.reject(options|{"current":tuple(options["current"])},"ESQUEMA_INVALIDO")
        self.reject(options|{"ticks":options["ticks"]|{BITSTAMP:(True,"sintetico")}},"ESQUEMA_INVALIDO")
        oversized={**options,"references":list(options["references"])}
        oversized["references"][0]=dict(oversized["references"][0],bars=oversized["references"][0]["bars"]+
                                         [oversized["references"][0]["bars"][0]])
        self.reject(oversized,"LIMITE_EXCEDIDO")
        with self.assertRaisesRegex(ValueError,"^LIMITE_EXCEDIDO$"):
            _canonical_size(([8*1024*1024],[],[]),options["ticks"],options["settings"],T,T+3,"CORE")
        class SyntheticLength:
            def __init__(self, size):
                self.size=size

            def __len__(self):
                return self.size

        _bounded(SyntheticLength(8*1024*1024))
        with self.assertRaisesRegex(ValueError,"^LIMITE_EXCEDIDO$"):
            _bounded(SyntheticLength(8*1024*1024+1))
        result=self.good.get(("CORE",False))
        if result is not None:
            self.assertLessEqual(len(canonical(result)),8*1024*1024)
