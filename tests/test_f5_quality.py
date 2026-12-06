from copy import deepcopy
from datetime import datetime, timezone
import json
from unittest import TestCase

from crypto_radar.f5_quality import _intersection, quality_snapshot
from crypto_radar.market import BITSTAMP, MARKETS, period_boundary, utc_text

T = int(datetime(2031, 1, 6, tzinfo=timezone.utc).timestamp())
PERIODS = ("5m","15m","30m","1h","2h","4h","1d")
SYNTHETIC_PERMISSIONS = {"coinalyze":True,"kraken":True}


def archive(n=500):
    def source(period):
        return {"fonte":"Coinalyze","recebidos":n,"fechados":n,"ultimo_fim_utc":utc_text(period_boundary(T,period)),
                "atraso_fechamento_segundos":0,"lacunas":0,"candles_ausentes":0,"autorizacao":"AUTORIZADA",
                "estado_validacao":"VALIDADO","estado_paridade":"IDÊNTICA","invalidos":0,"conflitos":0}
    return {"mercados":{market:{"periodos":{p:{"fonte_nativa":{},"coinalyze":source(p),
            "exportado":True,"fonte_exportada":"Coinalyze"} for p in PERIODS}} for market in MARKETS},
            "exportados":35,"requisicoes_coinalyze":[]}


def co_contracts(series):
    inventory = {key:{"id":key,"ativo":"BTC","exchange":"venue"+key,"metricas":{"liquidacoes":{
        "validado":True,"unidade":"USD","invalidos":0,"conflitos":0}}} for key in series}
    rows = [{"contrato":key,"exchange":"venue"+key,"series":{"liq_usd":value}} for key,value in series.items()
            if value is not None]
    return {"ativos":{"BTC":{"por_exchange":rows}}, "qualidade_por_contrato":inventory,"requisicoes":[]}


def liqs(size, longs=2, shorts=3):
    return [{"fim_exclusivo_utc":utc_text(T-900*i),"longs_usd":longs,"shorts_usd":shorts}
            for i in reversed(range(size))]


def kraken_row(**changes):
    row = {"estado":"CONFIRMADO","estado_lado":"CONFIRMADO","ancora_utc":utc_text(T-3600),"fim_utc":utc_text(T),
           "volume_base":5,"longs_base":2,"shorts_base":3,"observados":12,"esperados":12} | changes
    return {"referencias_por_ativo":{"BTC":"SYNTH-BTC"},"mercados":{"SYNTH-BTC":{"liquidacoes":{
        "unidade_base":"BTC","janelas":{"1h":row}}}}}


def snap(**options):
    return quality_snapshot(**({"mode":"FULL","as_of":T,"technical":{"atualizados":45,"esperados":45},
                                "operational":archive(),"coinalyze":None,"kraken":None,
                                "permissions":SYNTHETIC_PERMISSIONS} | options))


def encoded(value):
    return json.dumps(value,allow_nan=False,sort_keys=True,separators=(",",":")).encode()


class QualityTests(TestCase):
    def test_Q_A01_full_inventory_35_10_and_zero(self):
        for count, state in ((35,"COMPLETO"),(10,"PARCIAL"),(0,"INDISPONIVEL")):
            with self.subTest(exported=count):
                operational=archive()
                for item in operational["mercados"].values():
                    for p,row in item["periodos"].items():
                        if count==0 or count==10 and p not in ("5m","15m"):
                            row.update(exportado=False,fonte_exportada=None)
                operational["exportados"]=count
                before=deepcopy(operational)
                r=snap(operational=operational)
                h=r["historico"]
                self.assertEqual((h["exportados"],h["estado"]),(count,state))
                self.assertEqual(h["ausentes"],[{"market":m,"periodo":p} for m in sorted(MARKETS)
                    for p in PERIODS if count==0 or count==10 and p not in ("5m","15m")])
                self.assertEqual(r["tecnico"],{"atualizados":45,"esperados":45,"estado":"COMPLETO"})
                self.assertEqual(operational,before)
        for bad in ("missing line","legacy count"):
            with self.subTest(bad=bad):
                op=archive()
                if bad=="missing line":
                    del op["mercados"][BITSTAMP]["periodos"]["4h"]
                else:
                    op["exportados"]=33
                result=snap(operational=op)["historico"]
                self.assertEqual(result["estado"],"INDETERMINADO")
                self.assertEqual(result["exportados"],34 if bad=="missing line" else 35)
                self.assertEqual(result["ausentes"],[])

    def test_Q_A02_minimum_is_not_requested_window(self):
        op=archive(250)
        def read():
            return next(r for r in snap(operational=op)["historico"]["linhas"]
                        if r["market"]==BITSTAMP and r["periodo"]=="4h")
        r=read()
        self.assertEqual((r["janela_minima"],r["janela_solicitada"],r["n_tail"]),("COMPLETO","PARCIAL",250))
        dest=op["mercados"][BITSTAMP]["periodos"]["4h"]
        for change, reason in (({"lacunas":1,"candles_ausentes":1},"LACUNA"),
                               ({"atraso_fechamento_segundos":1},"ATRASO"),
                               ({"ultimo_fim_utc":utc_text(T-14400)},"ATRASO")):
            with self.subTest(change=change):
                source=dest["coinalyze"]
                dest["coinalyze"]=source | change
                r=read()
                self.assertEqual((r["janela_minima"],r["janela_solicitada"],r["motivo"],r["n_tail"],r["exportado"]),
                                 ("PARCIAL","PARCIAL",reason,None,True))
                dest["coinalyze"]=source
        dest["fonte_nativa"]={"fonte":"Coinalyze"}
        self.assertEqual(read()["janela_minima"],"INDETERMINADO")
        dest.update(exportado=False,fonte_exportada=None,coinalyze={},
                    fonte_nativa={"fonte":"Bitstamp","autorizacao":"PENDENTE"})
        self.assertEqual((read()["fonte_exportada"],read()["motivo"]),(None,"DIREITO_PENDENTE"))

    def test_Q_A03_pulse_reference_is_not_current_history(self):
        for ref,state in (({"id":"R","corte":T-3600},"REFERENCIA_FULL"),(None,"NAO_AVALIADO")):
            with self.subTest(ref=ref):
                r=snap(mode="PULSE",reference=ref,technical={"atualizados":30,"esperados":30})
                self.assertEqual(r["historico"]["estado"],state)
                self.assertEqual([r["historico"][k] for k in ("exportados","ausentes","esperados")],[None]*3)
                self.assertEqual(r["tecnico"]["atualizados"],30)
        self.assertEqual(snap(technical=None)["tecnico"]["estado"],"INDETERMINADO")

    def test_Q_A04_coinalyze_observed_zero_not_missing(self):
        result=snap(coinalyze=co_contracts({"A":liqs(4,0,0),"B":None,"C":liqs(4)}))["coinalyze"]
        w=result["janela_por_contrato"]
        self.assertEqual(result["validos_legado"],3)
        self.assertEqual((w["A"]["1h"]["valor_longs"],w["A"]["1h"]["valor_shorts"]),(0,0))
        self.assertIsNone(w["B"]["1h"]["valor_longs"])
        self.assertEqual((w["C"]["1h"]["valor_longs"],w["C"]["1h"]["valor_shorts"]),(8,12))
        self.assertEqual([w[k]["4h"]["estado"] for k in ("A","C")],["PARCIAL","PARCIAL"])
        sample=result["amostra_por_ativo"]["BTC"]["1h"]
        self.assertEqual((sample["completos"],sample["selecionados"],sample["ids"],sample["unidade"]),(2,3,["A","C"],"USD"))
        self.assertEqual(sample["total_amostra"],{"longs":8,"shorts":12})
        self.assertIsNone(sample["total_universo"])

    def test_Q_A05_holes_invalid_units_rights_and_population_intersection(self):
        incomplete=liqs(16)
        del incomplete[1]
        data=co_contracts({"A":incomplete})
        def window(value,label="4h",allowed=True):
            return snap(coinalyze=value,permissions={"coinalyze":allowed})["coinalyze"]["janela_por_contrato"]["A"][label]
        w=window(data)
        self.assertEqual((w["estado"],w["observados_validos"],w["ausentes"],w["valor_shorts"]),("PARCIAL",15,1,None))
        original=liqs(16)
        for series in (original+[original[-1]],original[:-1]+[original[-1]|{"longs_usd":True}],
                       original[:-1]+[original[-1]|{"shorts_usd":-1}],original[:-1]+[{}]):
            with self.subTest(last=series[-1]):
                self.assertNotEqual(window(co_contracts({"A":series}))["estado"],"COMPLETO")
        for key,val,reason in (("conflitos",1,"INVALIDO"),("unidade","BASE_ASSET","INCOMPATIVEL")):
            with self.subTest(field=key):
                conflict=co_contracts({"A":original})
                conflict["qualidade_por_contrato"]["A"]["metricas"]["liquidacoes"][key]=val
                self.assertEqual(window(conflict)["motivo"],reason)
        w=window(co_contracts({"A":original}),allowed=False)
        self.assertEqual((w["estado"],w["observados_validos"],w["valor_longs"],w["valor_shorts"]),
                         ("COMPLETO",16,None,None))
        duplicates=co_contracts({"A":original,"B":original})
        duplicates["qualidade_por_contrato"]["B"]["exchange"]="venueA"
        with self.assertRaises(ValueError):
            snap(coinalyze=duplicates)
        early=snap(coinalyze=co_contracts({"A":liqs(4),"C":liqs(4)}))["coinalyze"]["amostra_por_ativo"]["BTC"]
        other=snap(coinalyze=co_contracts({"C":original,"D":original}))["coinalyze"]["amostra_por_ativo"]["BTC"]
        self.assertEqual((early["1h"]["ids"],other["4h"]["ids"]),( ["A","C"],["C","D"]))
        self.assertEqual(_intersection(early["1h"]["ids"],other["4h"]["ids"]),["C"])

    def test_Q_A06_kraken_separate_aggregate_and_sides(self):
        for body,rights,expected in (({},True,(5,2,3)),({"shorts_base":2},True,(5,None,None)),
                  ({"volume_base":0,"longs_base":0,"shorts_base":0},True,(0,0,0)),
                  ({"volume_base":None},True,(None,None,None)),
                  ({"estado_lado":"INDETERMINADO"},True,(5,None,None)),({},False,(None,None,None))):
            with self.subTest(body=body,rights=rights):
                r=snap(kraken=kraken_row(**body),permissions={"kraken":rights})
                windows=r["kraken"]["janelas"]["SYNTH-BTC"]
                self.assertEqual(tuple(windows["1h"][k] for k in ("volume_base","longs_base","shorts_base")),expected)
                self.assertEqual(windows["1h"]["unidade"],"BTC")
                self.assertEqual(windows["4h"]["estado"],"INDISPONIVEL")
        data=co_contracts({"A":liqs(4)})
        data["ativos"]["BTC"]["oi_historico_15m"]=[{"oi_usd":1000},{"oi_usd":1100}]
        result=snap(coinalyze=data,kraken=kraken_row())
        self.assertEqual(result["coinalyze"]["distincoes"],{"oi_unidades":["USD","BASE_ASSET"],
              "funding":["PREVISTO","LIQUIDADO"],"premium":["MARK_INDEX","BASIS"],"long_short_agregado":None})
        self.assertNotIn("1100",encoded(result).decode())
        self.assertEqual(result["coinalyze"]["amostra_por_ativo"]["BTC"]["1h"]["unidade"],"USD")

    def test_Q_A07_receipts_quota_and_redaction(self):
        fake="FAKE!secret-value"
        co=co_contracts({})
        co["requisicoes"]=[{"endpoint":"open-interest","http":200,"custo_em_simbolos":12,"latencia_ms":20},
                          {"endpoint":"liquidation-history","http":429,"custo_em_simbolos":12,"latencia_ms":30,
                           "motivo":fake,"query":fake,"url":fake,"cabecalho":fake}]
        op=archive()
        op["requisicoes_coinalyze"]=[{"endpoint":"exchanges","http":200,"custo_em_simbolos":0,"cache_execucao":True},
                                {"endpoint":"ohlcv-history","http":None,"custo_em_simbolos":0,"motivo":"ORCAMENTO"}]
        q=snap(coinalyze=co,operational=op)["coinalyze"]["quota"]
        self.assertEqual(tuple(q[k] for k in ("unidades_observadas","unidades_totais","reservas_observadas",
                                              "cache_observado","omitidas_observadas","soma_latencias_conhecidas_ms")),
                         (24,24,2,1,1,50))
        self.assertEqual(q["http"],{"200":2,"429":1,"NA":1})
        self.assertEqual(next(r for r in q["recibos"] if r["http"]==429)["motivo"],"INDETERMINADO")
        self.assertNotIn(fake,encoded(q).decode())
        for bad in (None,[{}]):
            with self.subTest(incomplete=bad):
                op["requisicoes_coinalyze"]=bad
                r=snap(coinalyze=co,operational=op)["coinalyze"]["quota"]
                self.assertEqual(r["unidades_observadas"],24)
                self.assertIsNone(r["unidades_totais"])

    def test_Q_A08_limits_strict_json_and_stable_order(self):
        overtime=archive()
        overtime["mercados"][BITSTAMP]["periodos"]["FAKE!secret"]={}
        kr=kraken_row()
        kr["mercados"]={f"symbol{i}":{} for i in range(5)}
        large=archive()
        large["requisicoes_coinalyze"]=[{"endpoint":"open-interest","http":200,"custo_em_simbolos":1}]*650
        cases={"35 rows":{"operational":overtime},"12 contracts":{"coinalyze":co_contracts({str(i):None for i in range(13)})},
               "4 Kraken":{"kraken":kr},"768 observations":{"coinalyze":co_contracts({"A":liqs(769)})},
               "64KiB":{"operational":large},"strict bool":{"permissions":{"kraken":1}},"mode":{"mode":"AUTO"}}
        for label,opt in cases.items():
            with self.subTest(label=label):
                with self.assertRaises(ValueError) as exc:
                    snap(**opt)
                self.assertNotIn("FAKE!secret",str(exc.exception))
        op=archive()
        co=co_contracts({"C":liqs(4),"A":liqs(4)})
        original=deepcopy((op,co))
        b=encoded(snap(operational=op,coinalyze=co))
        self.assertEqual((op,co),original)
        def reverse(value):
            if isinstance(value,dict):
                return {key:reverse(value[key]) for key in reversed(value)}
            return [reverse(row) for row in value] if isinstance(value,list) else value
        self.assertEqual(b,encoded(snap(operational=reverse(op),coinalyze=reverse(co))))
        self.assertLessEqual(len(b),65536)

    def test_Q_A09_surface_is_diagnostic_only(self):
        result=snap()
        for token in ('"score"','"sinal"','"ordem"','"acao"'):
            with self.subTest(token=token):
                self.assertNotIn(token,encoded(result).decode())
        self.assertEqual(set(result),{"versao","mode","as_of","tecnico","historico","coinalyze","kraken"})
