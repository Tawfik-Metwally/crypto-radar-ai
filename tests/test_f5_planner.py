from copy import deepcopy
from datetime import datetime, timezone
import json
from unittest import TestCase

from crypto_radar.f5_planner import plan, revalidate
from crypto_radar.market import period_boundary


def epoch(y, m, d, h=0):
    return int(datetime(y,m,d,h,tzinfo=timezone.utc).timestamp())


T = epoch(2031,1,6)
SOURCE = (-1,1,2,3,4,13,14,15)


def node(id, family=2, *, deps=(), required=True, consult_allowed=True, reuse_allowed=True,
         expected_end=T, clock_sensitive=False, cost=1):
    return {"id":id, "family":f"D{family:02}", "identity":f"venue:spot:BTC:USD:synth:4h:{id}",
            "kind":"SOURCE" if family in SOURCE else "EXTERNAL" if family in (16,17) else "DERIVED",
            "deps":[{"id":e if isinstance(e,str) else e[0],"required":True if isinstance(e,str) else e[1]} for e in deps],
            "required":required,"consult_allowed":consult_allowed,"reuse_allowed":reuse_allowed,
            "expected_end":expected_end,"clock_sensitive":clock_sensitive,"cost":cost,
            "config_id":"config","method_id":"v1","permission_scope_id":"synthetic"}


def evidence(n, **options):
    return ({k:n[k] for k in ("identity","config_id","method_id","permission_scope_id")} |
            {"node_id":n["id"],"integrity_ok":True,"rights_use":True,"rights_reuse":True,
             "sufficient":True,"origin_id":"ORIGIN","input_digest":"a"*64,"known_at":T,"observed_at":T,
             "closed_end":n["expected_end"],"valid_until":T+7200,"revision_current":True,
             "input_signature":[],"clock_cut":T,"as_of_origin":T,"kind":"CURRENT"} | options)


def run(nodes, records=(), **options):
    return plan(nodes,list(records),**({"mode":"AUTO","reuse":True,"market_cut":T,"decision_cut":T,"budget":30} | options))


def records(result):
    return {row["id"]:row for row in result["nos"]}


def signature(**values):
    return [{"id":key,"evidencia":value} for key,value in sorted(values.items())]


class PlannerTests(TestCase):
    def test_P_C01_FULL_ignores_reference_and_external(self):
        macro=node("macro",15) | {"reference_policy":"ESTRATEGICO_V1"}
        ext=[node("v3",16),node("hist",17)]
        ref=evidence(macro,kind="REFERENCE",reference_policy="ESTRATEGICO_V1")
        for mode,reuse in (("FULL",True),("AUTO",False)):
            with self.subTest(mode=mode):
                r=run([macro,*ext],[ref],mode=mode,reuse=reuse)
                self.assertEqual(r["modo_planejado"],"FULL")
                self.assertEqual([records(r)[n]["acao"] for n in ("macro","v3","hist")],["CONSULTAR","EXTERNO","EXTERNO"])
                self.assertIsNone(records(r)["macro"]["origem"])

    def test_P_C02_valid_auto_evidence_and_derived_invalidation(self):
        macro, intra = node("macro",15),node("intra",3)
        macro["reference_policy"]="ESTRATEGICO_V1"
        hybrid=node("d11",11,deps=("intra","macro"))
        final=node("d12",12,deps=("d11",))
        prev=evidence(macro,kind="REFERENCE",reference_policy="ESTRATEGICO_V1")
        result=records(run([final,macro,hybrid,intra],[prev,evidence(intra),
                evidence(hybrid,input_signature=signature(intra="b"*64,macro="a"*64))]))
        self.assertEqual((result["macro"]["acao"],result["macro"]["valid_until"],result["macro"]["origem"]),
                         ("REUTILIZAR",T+7200,"ORIGIN"))
        self.assertEqual([result[i]["acao"] for i in ("intra","d11","d12")],
                         ["MANTER_ATUAL","RECALCULAR","RECALCULAR_CONDICIONAL"])

    def test_P_C03_insufficient_v1_and_rights(self):
        a=node("a")
        r=records(run([a],[evidence(a,sufficient=False)]))["a"]
        self.assertEqual(r["acao"],"CONSULTAR")
        a["consult_allowed"]=False
        d=node("d",5,deps=("a",))
        r=records(run([a,d],[evidence(a,sufficient=False)]))
        self.assertEqual((r["a"]["estado"],r["d"]["acao"]),("NA","NA_DEPENDENCIA"))
        self.assertEqual(records(run([a],[evidence(a,rights_use=False)]))["a"]["acao"],"BLOQUEADO")

    def test_P_C04_midnight_cap_and_no_renewal(self):
        midnight=epoch(2031,1,1)
        origin=epoch(2030,12,31,18)
        a=node("macro",15,expected_end=origin) | {"reference_policy":"ESTRATEGICO_V1"}
        for expiry in (midnight,epoch(2031,1,2)):
            with self.subTest(given_expiry=expiry):
                ev=evidence(a,kind="REFERENCE",as_of_origin=origin,known_at=origin,observed_at=origin,
                            valid_until=expiry,clock_cut=origin,reference_policy="ESTRATEGICO_V1")
                r=records(run([a],[ev],market_cut=midnight-1,decision_cut=midnight-1))["macro"]
                self.assertEqual((r["acao"],r["valid_until"]),("REUTILIZAR",midnight))
                self.assertEqual(revalidate(r,consumption_cut=midnight-1)["estado"],"EVIDENCIA_VALIDA")
                self.assertEqual(revalidate(r,consumption_cut=midnight)["motivo"],"EXPIRADO")

    def test_P_C05_explicit_changed_closings(self):
        for period, cut in (("1w",T),("1d",T),("1M",epoch(2031,1,1)),("4h",T+20*3600)):
            expected=period_boundary(cut,period)
            before=period_boundary(cut,period,-1)
            with self.subTest(period=period):
                a,b=node("changed",expected_end=expected),node("same",expected_end=before)
                a["reference_policy"]=b["reference_policy"]="SINTETICO_FIXTURE"
                def ev(n):
                    return evidence(n,kind="REFERENCE",closed_end=before,as_of_origin=before,known_at=before,
                                    observed_at=before,clock_cut=before,valid_until=cut+1,
                                    reference_policy="SINTETICO_FIXTURE")
                r=records(run([a,b],[ev(a),ev(b)],market_cut=cut,decision_cut=cut))
                self.assertEqual((r["changed"]["acao"],r["same"]["acao"]),("CONSULTAR","REUTILIZAR"))

    def test_P_C06_revision_and_clock_affect_only_consumers(self):
        a=node("a")
        time_node=node("time",12,deps=("a",),clock_sensitive=True)
        old=evidence(a,revision_current=False,origin_id="ORIGIN_OLD")
        revised=evidence(a,input_digest="b"*64,origin_id="ORIGIN_NEW")
        static=evidence(time_node,input_signature=signature(a="a"*64))
        r=records(run([a,time_node],[old,static]))
        self.assertEqual((r["a"]["acao"],r["time"]["acao"]),("CONSULTAR","RECALCULAR_CONDICIONAL"))
        r=records(run([a,time_node],[revised,static]))
        self.assertEqual((r["a"]["origem"],r["time"]["acao"]),("ORIGIN_NEW","RECALCULAR"))
        self.assertEqual(old["origin_id"],"ORIGIN_OLD")
        r=records(run([a,time_node],[evidence(a),static],decision_cut=T+1))
        self.assertEqual(r["time"]["acao"],"RECALCULAR")

    def test_P_C07_integrity_and_identity_block(self):
        a=node("a")
        for changes in ({"identity":"other:spot:BTC:USD"},{"identity":"venue:spot:BTC:USDT"},{"input_digest":"fake"},
                        {"integrity_ok":False},{"config_id":"other"},{"method_id":"other"},{"permission_scope_id":"other"}):
            with self.subTest(changes=changes):
                r=records(run([a],[evidence(a,**changes)]))["a"]
                self.assertEqual((r["acao"],r["cost_reserved"]),("BLOQUEADO",0))

    def test_P_C08_rights_and_no_consult(self):
        a=node("a") | {"reference_policy":"SINTETICO_FIXTURE"}
        for field in ("rights_use","rights_reuse"):
            for value in (None,False):
                with self.subTest(field=field,value=value):
                    ev=evidence(a,kind="REFERENCE",as_of_origin=T-1,reference_policy="SINTETICO_FIXTURE")
                    if value is None:
                        del ev[field]
                    else:
                        ev[field]=value
                    result=records(run([a],[ev]))["a"]
                    self.assertEqual(result["acao"],"BLOQUEADO")
                    self.assertEqual(result["motivo"],"DIREITO_PENDENTE")
        a["consult_allowed"]=False
        self.assertEqual(records(run([a]))["a"]["estado"],"NA")

    def test_P_C09_availability_clock_distinct_from_market_cut(self):
        cut=T+12*3600
        a=node("a",expected_end=cut)
        def state(known,seen,decision):
            ev=evidence(a,as_of_origin=cut,clock_cut=cut,known_at=known,observed_at=seen,valid_until=cut+100)
            return records(run([a],[ev],market_cut=cut,decision_cut=decision))["a"]["acao"]
        self.assertEqual(state(cut+2,cut,cut+1),"CONSULTAR")
        self.assertEqual(state(cut+2,cut,cut+3),"MANTER_ATUAL")
        self.assertEqual(state(cut+2,cut+3,cut+3),"CONSULTAR")
        self.assertEqual(state(None,cut,cut+3),"CONSULTAR")

    def test_P_C10_missing_policy_expiry_and_clock(self):
        a=node("a")
        for field in ("valid_until","clock_cut"):
            for consult in (True,False):
                with self.subTest(field=field,consult=consult):
                    n=a | {"consult_allowed":consult}
                    r=records(run([n],[evidence(n,**{field:None})]))["a"]
                    self.assertEqual(r["acao"],"CONSULTAR" if consult else "INDISPONIVEL")
                    self.assertIsNone(r["valid_until"])

    def test_P_C11_earliest_expiry_and_optional_signature(self):
        a,b=node("a"),node("b",consult_allowed=False)
        d=node("d",5,deps=("a",("b",False)))
        evs=[evidence(a,valid_until=T+12*3600),evidence(b,valid_until=T+13*3600),
             evidence(d,valid_until=T+14*3600,input_signature=signature(a="a"*64,b="a"*64))]
        maintained=records(run([d,b,a],evs))["d"]
        self.assertEqual((maintained["acao"],maintained["valid_until"]),("MANTER_RESULTADO_VALIDADO",T+12*3600))
        changed=records(run([d,b,a],[evs[0],evs[2]]))["d"]
        self.assertEqual((changed["acao"],changed["input_signature"]),
                         ("RECALCULAR",signature(a="a"*64,b="NA")))

    def test_P_C12_dependency_states(self):
        for required,consult,corrupt,action,state in (
            (False,False,False,"RECALCULAR","PLANEJADO"),(True,False,False,"NA_DEPENDENCIA","NA"),
            (True,False,True,"BLOQUEADO","BLOQUEADO"),(True,True,False,"RECALCULAR_CONDICIONAL","PLANEJADO")):
            with self.subTest(required=required,consult=consult,corrupt=corrupt):
                a=node("a",consult_allowed=consult)
                b=node("b",5,deps=(("a",required),))
                r=records(run([a,b],[evidence(a,integrity_ok=False)] if corrupt else []))["b"]
                self.assertEqual((r["acao"],r["estado"]),(action,state))
                self.assertEqual(r["dependencias"][0]["required"],required)

    def test_P_C13_structural_errors_and_limits(self):
        capped=[]
        count=0
        for i in range(47):
            deps=[str(j) for j in range(min(i,1025-count))]
            count+=len(deps)
            capped.append(node(str(i),deps=deps))
        self.assertEqual(count,1025)
        cases={"cycle":[node("a",deps=("b",)),node("b",deps=("a",))],
               "duplicate node":[node("a"),node("a")],"duplicate edge":[node("a"),node("b",deps=("a","a"))],
               "absent dep":[node("a",deps=("b",))],"bool":[node("a",cost=True)],
               "nodes":[node(str(i)) for i in range(257)],"edges":capped,
               "secret":[node("a") | {"id":"sensitive!sample"}]}
        for label,fixture in cases.items():
            with self.subTest(label=label), self.assertRaises(ValueError) as exc:
                run(fixture)
            self.assertNotIn("sensitive!sample",str(exc.exception))
        a=node("a")
        with self.assertRaises(ValueError):
            run([a],[evidence(a),evidence(a)])

    def test_P_C14_deterministic_order_and_required_closure(self):
        a=node("a-opt",required=False)
        dep=node("z-dep",required=False)
        root=node("y-root",5,deps=("z-dep",))
        nodes=[a,dep,root]
        evs=[evidence(a),evidence(dep)]
        before=deepcopy((nodes,evs))
        def encode(ns,es):
            return json.dumps(run(ns,es),sort_keys=True,allow_nan=False,separators=(",",":"))
        self.assertEqual(encode(nodes,evs),encode(nodes[::-1],evs[::-1]))
        self.assertEqual((nodes,evs),before)
        self.assertEqual([r["id"] for r in run(nodes,evs)["nos"]],["z-dep","y-root","a-opt"])

    def test_P_C15_residual_budget_priority_and_zero_cost(self):
        a,b=node("z",cost=3),node("a",cost=1,required=False)
        r=run([a,b],budget=3)
        self.assertEqual(r["budget"],{"inicial":3,"usado":3,"restante":0})
        self.assertEqual((records(r)["z"]["cost_reserved"],records(r)["a"]["motivo"]),(3,"NA_ORCAMENTO"))
        self.assertEqual(records(run([node("zero",cost=0)],budget=0))["zero"]["acao"],"CONSULTAR")

    def test_P_C16_consumption_revalidates_without_renewing(self):
        close=T+12*3600
        a=node("a")
        r=records(run([a],[evidence(a,valid_until=close)],decision_cut=close-1))["a"]
        for when, reason in ((close-1,None),(close,"EXPIRADO"),(close-2,"NA_CAUSALIDADE")):
            with self.subTest(when=when):
                check=revalidate(r,consumption_cut=when)
                self.assertEqual((check["motivo"],check["valid_until"]),(reason,close))
        self.assertEqual(revalidate(r | {"known_at":close},consumption_cut=close-1)["motivo"],"NA_CAUSALIDADE")

    def test_P_C17_signature_and_clock_exact_match(self):
        a=node("a")
        d=node("d",12,deps=(("a",False),),clock_sensitive=True)
        v3,hist=node("v3",16),node("hist",17)
        for new_digest, decision, expected in (("a"*64,T,"MANTER_RESULTADO_VALIDADO"),("b"*64,T,"RECALCULAR"),
                                                ("a"*64,T+1,"RECALCULAR"),(None,T,"RECALCULAR")):
            with self.subTest(new_digest=new_digest,decision=decision):
                x=a | {"consult_allowed":False}
                evs=[evidence(d,input_signature=signature(a="a"*64))]
                if new_digest:
                    evs.append(evidence(x,input_digest=new_digest))
                r=records(run([x,d,v3,hist],evs,decision_cut=decision))
                self.assertEqual(r["d"]["acao"],expected)
                self.assertEqual([r[id]["acao"] for id in ("v3","hist")],["EXTERNO","EXTERNO"])
                self.assertTrue(all("ordem" not in row and "financeiro" not in row for row in r.values()))

    def test_P_C18_all_families_by_purpose(self):
        graph = [
            ("identity",1,()),("daily",2,("identity",)),("intra",3,("identity",)),
            ("ticks",4,("identity","intra")),("tech_d",5,("daily",)),("tech_i",5,("intra",)),
            ("aggression",6,("intra",)),("pivot",7,("intra","tech_i")),
            ("short",8,("intra",)),("long",8,("intra","daily")),
            ("level",9,("daily","intra","long")),("risk",10,("daily",)),
            ("pattern",11,("tech_i","aggression","short","intra")),
            ("combine",12,("pattern","level","ticks","identity","tech_i")),
            ("derivatives",13,()),("dominance",14,()),("context",15,()),
            ("portfolio",16,(("risk",False),)),("history",17,()),
        ]
        purpose=tuple((key,family not in (16,17)) for key,family,_ in graph)
        ns=[node(key,num,deps=deps) for key,num,deps in graph]+[node("sufficiency",18,deps=purpose)]
        result=run(ns)
        self.assertEqual({r["family"] for r in result["nos"]},{f"D{i:02}" for i in range(1,19)})
        self.assertEqual(len(result["nos"]),20)
        self.assertEqual(sum(r["acao"]=="CONSULTAR" for r in result["nos"]),7)
        self.assertEqual(records(result)["sufficiency"]["estado"],"PLANEJADO")
        self.assertLessEqual(len(json.dumps(result,allow_nan=False,sort_keys=True,separators=(",",":")).encode()),256*1024)

    def test_P_C19_reference_policy_must_be_explicit_and_match(self):
        strategic = "ESTRATEGICO_V1"
        synthetic = "SINTETICO_FIXTURE"
        cases = (
            ("strategic", strategic, strategic, True),
            ("synthetic", synthetic, synthetic, True),
            ("missing_node", None, strategic, False),
            ("missing_record", strategic, None, False),
            ("missing_both", None, None, False),
            ("invalid", "INVALIDA", "INVALIDA", False),
            ("strategic_to_synthetic", strategic, synthetic, False),
            ("synthetic_to_strategic", synthetic, strategic, False),
        )
        for label, node_policy, record_policy, accepted in cases:
            with self.subTest(case=label):
                target = node("a",15)
                ref = evidence(target,kind="REFERENCE")
                if node_policy is not None:
                    target["reference_policy"] = node_policy
                if record_policy is not None:
                    ref["reference_policy"] = record_policy
                row = records(run([target],[ref]))["a"]
                if accepted:
                    self.assertEqual((row["acao"],row["origem"],row["valid_until"],row["reference_policy"]),
                                     ("REUTILIZAR","ORIGIN",T+7200,record_policy))
                else:
                    self.assertEqual((row["acao"],row["estado"],row["motivo"],row["cost_reserved"]),
                                     ("BLOQUEADO","BLOQUEADO","POLITICA_REFERENCIA_INVALIDA",0))
                    for field in ("origem","valid_until","input_digest","evidence_kind"):
                        self.assertIsNone(row[field], field)
