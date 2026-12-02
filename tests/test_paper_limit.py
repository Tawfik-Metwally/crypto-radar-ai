import random
import unittest
from copy import deepcopy
from dataclasses import replace
from math import isclose

from crypto_radar.market import utc_text
from crypto_radar.paper_gate import verdict
from crypto_radar.paper_integrity import canonical, validate_checkpoint, validate_transition
from crypto_radar.paper_limit import (
    evaluate_limit_candidate, initial_risk, migrate_checkpoint_v3, net_potential, reservation, risk_summary,
    validate_limit_policy,
)
from crypto_radar.paper_portfolio import advance, validate_instruction
from crypto_radar.paper_runner import update_protected
from test_paper_execution import ACCOUNT, BITSTAMP, ENTRY, ETH, FX, MARKETS, PENDLE, action, bar, checkpoint, order


FET = "BINANCE:FETUSDT"
POLICY = {"version":"LIVE_LIMIT_V1","individual_max_pct":1,"aggregate_max_pct":1.5,"max_validity_minutes":1440}
WIDE = {**POLICY,"individual_max_pct":10,"aggregate_max_pct":20}


def limit(market=ETH, entry=ENTRY, *, minutes=3, token="limite", **changes):
    q = "usd" if market==BITSTAMP else "usdt"
    return {"lado":"COMPRA_SPOT","execucao":"LIMITE_1M","versao_execucao":3,"id":token,"mercado":market,
            "entrada_utc":utc_text(entry),"expira_utc":utc_text(entry+minutes*60),"justificativa":"Fixture",
            f"entrada_{q}":105,f"preco_limite_{q}":100,f"invalidacao_{q}":94,f"stop_{q}":92,
            f"alvo_inicial_{q}":115,f"alvo_estendido_{q}":120,"alocado_usd":1000,"taxa_pct":0.1,
            "slippage_bps":10,"risco_max_pct":1,**changes}


def cancel(token, market=ETH, at=ENTRY+60, *, id="cancel"):
    return {**action("CANCELAR_ORDEM",market,at,id),"ordem_id":token}


def start_v3(flat=True):
    state,past=checkpoint(flat=flat)
    return migrate_checkpoint_v3(state),past


def plan_for(book, decisions, verdicts=None, *, state="OK"):
    prefix=len(book["decisoes_processadas"])-1
    verdicts=verdicts or {}
    reason=None if state=="OK" else "INCOMPLETE_LIST" if state=="DEGRADED" else "HISTORICAL_PROOF_CHANGED"
    return {"state":state,"reason":reason,"accepted":[],
            "by_id":{item["id"]:verdict(*verdicts.get(item["id"],("VALIDA","OK") if state=="OK" else ("PENDENTE",reason)))
                     for item in decisions[prefix:]}}


def prices(minutes, **overrides):
    data={market:[bar(ENTRY+60*i,price=1 if market==FX else 103) for i in range(minutes)]
          for market in (BITSTAMP,ETH,PENDLE,FET,FX)}
    for market,rows in overrides.items():
        data[market]=rows
    return data


class Source:
    def __init__(self,series):
        self.series,self.calls=series,[]

    def candles(self, market, start, end, as_of):
        self.calls.append((market,start,end,as_of))
        return [row for row in self.series.get(market,[]) if start<=row.start<end]


class LimitTests(unittest.TestCase):
    def setup(self, flat=True):
        self.book,self.past=start_v3(flat)
        self.options={"limit_policy":POLICY,"migration_count":len(self.past)}

    def run_book(self, commands, data, end, *, initial=None, plan=None, policy=None):
        book=self.book if initial is None else initial
        all_decisions=self.past+commands
        result={}
        state=advance(book,data,end,all_decisions,MARKETS,execution_v2=True,temporal=plan or plan_for(book,all_decisions),
                      temporal_result=result,**{**self.options,"limit_policy":policy or self.options["limit_policy"]})
        return state,result

    def test_schema_policy_and_disabled_mode(self):
        self.setup()
        self.assertEqual(validate_instruction(limit(),MARKETS,limit_policy=POLICY),ENTRY)
        self.assertEqual(validate_instruction(cancel("unknown"),MARKETS,limit_policy=POLICY),ENTRY+60)
        self.assertEqual(validate_instruction(limit(BITSTAMP),MARKETS,limit_policy=POLICY),ENTRY)
        self.assertAlmostEqual(reservation(limit()),1001)
        self.assertAlmostEqual(initial_risk(limit(),100),82.83908)
        self.assertAlmostEqual(net_potential(limit(),100),0.1477022977)
        for fields in ({"versao_execucao":3.0},{"invalidacao_usdt":True},{"stop_usdt":float("nan")},{"stop_usd":92},
                       {"preco_limite_usdt":108},{"mercado":"BITSTAMP:ETHUSD"},{"mercado_sinal":PENDLE},
                       {"expira_utc":utc_text(ENTRY)},{"entrada_utc":"2030-01-01T12:01:00+00:00"},
                       {"preco_min_usdt":99},{"risco_max_pct":0}):
            with self.subTest(fields=fields),self.assertRaises(ValueError):
                validate_instruction(limit(**fields),MARKETS,limit_policy=POLICY)
        for values in ({"max_validity_minutes":True},{"max_validity_minutes":1441},{"individual_max_pct":2},
                       {"aggregate_max_pct":float("inf")}):
            with self.assertRaises(ValueError):
                validate_limit_policy({**POLICY,**values})
        for decision in (limit(),cancel("x")):
            with self.assertRaisesRegex(ValueError,"LIMIT_DISABLED"):
                validate_instruction(decision,MARKETS)
        for decision in (order(ETH, expira_utc=utc_text(ENTRY+60)),
                         {**action("ESPERA", ETH, ENTRY, "informativa"), "invalidacao_usdt": 94}):
            self.assertEqual(validate_instruction(decision, MARKETS), ENTRY)
            with self.assertRaisesRegex(ValueError, "LIMIT_SCHEMA"):
                validate_instruction(decision, MARKETS, limit_policy=POLICY)
        for decision in (order(ETH,ordem_id="x"),{**cancel("x"),"slippage_bps":3}):
            with self.assertRaises(ValueError):
                validate_instruction(decision,MARKETS,limit_policy=POLICY)
        with self.assertRaisesRegex(ValueError,"LIMIT_MODE_INVALID"):
            advance(self.book,{},ENTRY,self.past,MARKETS,**self.options)

    def test_default_v2_runs_market_and_observation_with_informative_fields(self):
        book, past = checkpoint(flat=True)
        buy = order(ETH, expira_utc=utc_text(ENTRY + 60))
        watch = {**action("ESPERA", ETH, ENTRY, "informativa"), "invalidacao_usdt": 94}
        choices = past + [buy, watch]
        result = advance(book, prices(1), ENTRY + 60, choices, MARKETS, execution_v2=True)
        validate_transition(book, result, ACCOUNT, past, choices, MARKETS)
        self.assertEqual(result["versao"], 2)
        self.assertNotIn("ordens_limite", result)
        self.assertEqual([(row["estado"], row["decisao"]) for row in result["decisoes_processadas"][-2:]],
                         [("APLICADA", buy), ("REGISTRADA", watch)])

    def test_candle_model_price_penetration_volume_and_fx(self):
        decision=limit()
        for row,mode,price,invalid,sufficient in (
            (bar(price=102,low=100),None,None,False,False),
            (bar(price=102,low=99),"LIMITE_INTRABAR",100,False,True),
            (bar(price=100,low=99),"LIMITE_INTRABAR",100,False,True),
            (bar(price=98,low=97),"LIMITE_ABERTURA",98.098,False,True),
            (bar(price=94,low=91),None,None,True,False),
            (bar(price=93,low=91,volume=0),None,None,False,False),
            (bar(price=99.95,low=98,high=99.99),None,None,False,False),
            (bar(price=99.95,low=98,high=101),"LIMITE_INTRABAR",100,False,True),
            (bar(price=98,low=97,high=101,volume=1),"LIMITE_ABERTURA",98.098,False,False),
            (bar(price=102,low=99,volume=10/0.99),"LIMITE_INTRABAR",100,False,True),
        ):
            with self.subTest(row=row):
                actual=evaluate_limit_candidate(decision,row,bar(price=0.99))
                self.assertEqual((actual["modo"],actual["invalidacao_abertura"],actual["volume_suficiente"]),
                                 (mode,invalid,sufficient))
                if price is None:
                    self.assertIsNone(actual["preco"])
                else:
                    self.assertAlmostEqual(actual["preco"],price)
                    self.assertAlmostEqual(actual["quantidade"],1000/(price*0.99))

    def test_reservation_risk_net_and_other_market_buy(self):
        self.setup()
        held,_=self.run_book([limit(),limit(PENDLE,token="concorrente")],prices(1),ENTRY+60)
        self.assertEqual([e["razao"] for e in held["eventos_ordens"]],["LIMIT_ADMITTED","LIMIT_RISK"])
        self.assertEqual(held["caixa_usd"],self.book["caixa_usd"])
        self.assertEqual(held["taxas_usd"],0)
        self.assertAlmostEqual(held["caixa_reservado_usd"],1001)
        self.assertAlmostEqual(held["caixa_disponivel_usd"],8999)
        self.assertAlmostEqual(risk_summary(held,POLICY)["risco_reservado_usd"],82.83908)
        for command,reason in ((limit(minutes=1441),"LIMIT_VALIDITY"),(limit(alvo_inicial_usdt=105.1),"LIMIT_NET"),
                               (limit(risco_max_pct=0.1),"LIMIT_RISK")):
            result,_=self.run_book([command],prices(1),ENTRY+60)
            self.assertEqual(result["eventos_ordens"][0]["razao"],reason)
        reserve=limit(alocado_usd=8500,risco_max_pct=10)
        options={**WIDE,"max_validity_minutes":60}
        buy=order(PENDLE,token="abertura",alocado_usd=2000,risco_max_pct=10)
        result,_=self.run_book([reserve,buy],prices(1),ENTRY+60,policy=options)
        self.assertEqual(result["decisoes_processadas"][-1]["motivo"],"LIMIT_RESERVED_CASH")
        duplicate,_=self.run_book([limit(),order(ETH,token="dup")],prices(1),ENTRY+60)
        self.assertEqual(duplicate["decisoes_processadas"][-1]["motivo"],"LIMIT_DUPLICATE")

    def test_cancel_expiry_and_prefix_before_missing_bar(self):
        self.setup()
        first=limit(minutes=2)
        at_cut,_=self.run_book([first],prices(1),ENTRY+60)
        self.assertEqual(at_cut["ordens_limite"]["limite"]["estado"],"PENDENTE")
        gap,_=self.run_book([first],prices(1),ENTRY+120,initial=at_cut)
        self.assertEqual(gap["ordens_limite"]["limite"]["estado"],"PENDENTE")
        result,_=self.run_book([first],prices(2),ENTRY+120,initial=gap)
        self.assertEqual(result["ordens_limite"]["limite"]["estado"],"EXPIRADA")
        self.assertEqual(result["eventos_ordens"][-1]["confirmado_em_utc"],utc_text(ENTRY+120))
        candle_data=prices(2)
        candle_data[ETH][1]=bar(ENTRY+60,price=98)
        commands=[first,cancel("limite",at=ENTRY,id="cedo"),cancel("?",id="desconhecido"),
                  cancel("limite",market=PENDLE,id="outro"),cancel("limite"),cancel("limite",id="terminal")]
        result,_=self.run_book(commands,candle_data,ENTRY+120)
        self.assertEqual([r["motivo"] for r in result["decisoes_processadas"][-5:]],
                         ["CANCEL_TOO_EARLY","CANCEL_UNKNOWN","CANCEL_MARKET",None,"CANCEL_TERMINAL"])
        self.assertEqual(result["eventos_ordens"][-1]["estado"],"CANCELADA")
        self.assertFalse(result["posicoes"])
        validate_checkpoint(result,ACCOUNT,self.past+commands,MARKETS,**self.options)
        successor=limit(entry=ENTRY+120,token="nova")
        result,_=self.run_book([first,successor],prices(3),ENTRY+180)
        self.assertEqual([e["estado"] for e in result["eventos_ordens"]],["PENDENTE","EXPIRADA","PENDENTE"])

    def test_open_invalidation_close_invalidation_and_intrabar_exits(self):
        self.setup()
        decision=limit()
        for candle,why,stop in ((bar(price=94,low=93),"LIMIT_OPEN_INVALIDATION",False),
                                (bar(price=102,close=93,low=92,volume=1),"LIMIT_CLOSE_INVALIDATION",False),
                                (bar(price=103,high=116,low=91),"LIMIT_FILLED_INTRABAR",True),
                                (bar(price=103,high=116,low=99),"LIMIT_FILLED_INTRABAR",False)):
            data=prices(1); data[ETH]=[candle]
            result,_=self.run_book([decision],data,ENTRY+60)
            event=result["eventos_ordens"][-1]
            self.assertEqual(event["razao"],why)
            if why=="LIMIT_FILLED_INTRABAR":
                self.assertTrue(event["execucao"]["ambiguidade_alvo_intrabar"])
                if stop:
                    closed=result["operacoes_encerradas"][-1]
                    self.assertEqual(closed["saida"]["motivo"],"STOP")
                    self.assertAlmostEqual(closed["saida"]["preco_usdt"],92*0.999)
                else:
                    self.assertIn(ETH,result["posicoes"])
                validate_transition(self.book,result,ACCOUNT,self.past,self.past+[decision],MARKETS,**self.options)
        market_prices=prices(2)
        market_prices[ETH]=[bar(price=103,high=116,low=99),bar(ENTRY+60,price=90,low=89,volume=0)]
        result,_=self.run_book([decision],market_prices,ENTRY+120)
        self.assertAlmostEqual(result["operacoes_encerradas"][-1]["saida"]["preco_usdt"],90*0.999)

    def test_fill_risk_and_causal_open_before_intrabar(self):
        self.setup()
        commands=[limit(ETH,token="intra",alocado_usd=500),limit(PENDLE,token="abertura",alocado_usd=500)]
        data=prices(1)
        data[ETH]=[bar(price=102,low=99)]
        data[PENDLE]=[bar(price=98,low=97)]
        result,_=self.run_book(commands,data,ENTRY+60)
        fills=result["eventos_ordens"][2:]
        self.assertEqual([(e["ordem_id"],e["razao"]) for e in fills],
                         [("abertura","LIMIT_FILLED_OPEN"),("intra","LIMIT_FILLED_INTRABAR")])
        self.assertLess(fills[1]["diagnostico"]["patrimonio_base_usd"],fills[0]["diagnostico"]["patrimonio_base_usd"])
        self.assertGreater(fills[1]["diagnostico"]["risco_aberto_usd"],0)
        validate_transition(self.book,result,ACCOUNT,self.past,self.past+commands,MARKETS,**self.options)
        threshold=100*initial_risk(limit(),100)/10000
        result,_=self.run_book([limit(risco_max_pct=threshold)],data,ENTRY+60)
        self.assertEqual(result["eventos_ordens"][-1]["razao"],"LIMIT_RISK_AT_FILL")
        self.assertFalse(result["posicoes"])

    def test_proof_freezes_minute_and_degraded_admitted_order_fetches_nothing(self):
        self.setup()
        decision=limit()
        values=self.past+[decision]
        source=Source(prices(2))
        awaiting=plan_for(self.book,values,{"limite":("PENDENTE","UNVERIFIED_COMMIT")})
        pending,temporal=update_protected(self.book,ACCOUNT,values,ENTRY+60,source,MARKETS,awaiting,**self.options)
        self.assertFalse(source.calls)
        self.assertEqual(temporal["ids"],["limite"])
        self.assertFalse(pending["ordens_limite"])
        admitted,_=self.run_book([decision],prices(1),ENTRY+60)
        degraded=plan_for(admitted,values,state="DEGRADED")
        frozen,temporal=update_protected(admitted,ACCOUNT,values,ENTRY+120,source,MARKETS,degraded,**self.options)
        self.assertEqual(temporal["reason"],"ORDER_PROOF_UNAVAILABLE")
        self.assertFalse(source.calls)
        self.assertAlmostEqual(frozen["caixa_reservado_usd"],1001)
        data=prices(2); data[ETH][1]=bar(ENTRY+60,price=98)
        resumed,_=self.run_book([decision],data,ENTRY+120,initial=frozen)
        self.assertEqual(resumed["ordens_limite"]["limite"]["estado"],"EXECUTADA")
        refused=plan_for(self.book,values,{"limite":("RECUSADA","LATE_PROOF")})
        result,_=self.run_book([decision],{BITSTAMP:[bar()]},ENTRY+60,plan=refused)
        self.assertEqual(result["ordens_limite"]["limite"]["estado"],"RECUSADA")
        self.assertIsNone(result["eventos_ordens"][0]["diagnostico"])
        progressed,_=self.run_book([],prices(1),ENTRY+60)
        late,_=self.run_book([decision],{},ENTRY+60,initial=progressed)
        self.assertEqual(late["eventos_ordens"][0]["razao"],"LIMIT_LATE")
        validate_transition(progressed,late,ACCOUNT,self.past,values,MARKETS,**self.options)

    def test_opening_risk_uses_open_fx_and_high_risk_never_sells(self):
        self.setup(flat=False)
        data = prices(2)
        data[BITSTAMP][:] = [bar(price=92), bar(ENTRY + 60, price=92)]
        data[ETH][:] = [bar(price=98), bar(ENTRY + 60, price=98)]
        first = limit(alocado_usd=500)
        admitted, _ = self.run_book([first], data, ENTRY + 60)
        self.assertEqual(admitted["ordens_limite"]["limite"]["estado"], "EXECUTADA")
        second = limit(PENDLE, ENTRY + 60, token="second", alocado_usd=500)
        baseline, _ = self.run_book([first, second], data, ENTRY + 120, initial=admitted)
        divergent = {**data, FX: [data[FX][0], bar(ENTRY + 60, price=1, close=3)]}
        higher, _ = self.run_book([first, second], divergent, ENTRY + 120, initial=admitted)
        self.assertEqual(baseline["eventos_ordens"], higher["eventos_ordens"])
        self.assertGreater(risk_summary(higher, POLICY)["risco_agregado_pct"], POLICY["aggregate_max_pct"])
        self.assertEqual(baseline["posicoes"].keys(), higher["posicoes"].keys())
        self.assertEqual(higher["operacoes_encerradas"], admitted["operacoes_encerradas"])

    def test_explicit_sale_finances_only_later_commands(self):
        self.setup(flat=False)
        sale = action("VENDA_SPOT", BITSTAMP, ENTRY, "venda")
        buy = limit(alocado_usd=8500, risco_max_pct=10)
        data = prices(1)
        ahead, _ = self.run_book([sale, buy], data, ENTRY + 60, policy=WIDE)
        behind, _ = self.run_book([buy, sale], data, ENTRY + 60, policy=WIDE)
        self.assertEqual(ahead["eventos_ordens"][-1]["razao"], "LIMIT_ADMITTED")
        self.assertEqual(behind["eventos_ordens"][-1]["razao"], "LIMIT_CASH")
        self.assertAlmostEqual(ahead["caixa_usd"], behind["caixa_usd"])

    def test_canonical_invariance_all_boundaries_twenty_splits_and_gap(self):
        self.setup()
        commands=[limit(ETH,token="cancelada",minutes=3,alocado_usd=500),cancel("cancelada",at=ENTRY+60),
                  limit(PENDLE,ENTRY+60,token="executada",alocado_usd=500),
                  order(FET,ENTRY+120,token="compra-mercado",alocado_usd=500),
                  limit(ETH,ENTRY+180,token="expirada",minutes=2,alocado_usd=500)]
        data=prices(10)
        data[PENDLE][1]=bar(ENTRY+60,price=103,low=99,high=117)
        data[PENDLE][2]=bar(ENTRY+120,price=91,low=90,volume=0)
        data[FET][2]=bar(ENTRY+120,price=100)
        data[FET][3]=bar(ENTRY+180,price=116)
        end=ENTRY+600
        untouched=deepcopy((self.book,commands,data))
        full,_=self.run_book(commands,data,end)
        validate_transition(self.book,full,ACCOUNT,self.past,self.past+commands,MARKETS,**self.options)
        rng=random.Random(202)
        boundaries=[[x] for x in range(11)]+[sorted(rng.sample(range(11),rng.randint(1,10))) for _ in range(20)]
        for cuts in boundaries:
            part=self.book
            for stop in [*cuts,10]:
                nxt,_=self.run_book(commands,data,ENTRY+60*stop,initial=part)
                validate_transition(part,nxt,ACCOUNT,self.past+commands,self.past+commands,MARKETS,**self.options)
                part=nxt
            self.assertEqual(canonical(part),canonical(full))
            self.assertEqual(canonical(risk_summary(part,POLICY)),canonical(risk_summary(full,POLICY)))
        gapped={**data,FX:data[FX][:1]+data[FX][2:]}
        gap,_=self.run_book(commands,gapped,end)
        self.assertEqual(gap["mercados_com_lacuna"],[FX])
        recovered,_=self.run_book(commands,data,end,initial=gap)
        self.assertEqual(canonical(recovered),canonical(full))
        self.assertEqual((self.book,commands,data),untouched)
