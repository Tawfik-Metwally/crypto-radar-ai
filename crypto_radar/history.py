import hashlib
import json
import sqlite3
import zlib
from contextlib import closing

from .market import DAY, timestamp, utc_text


def comparable_snapshot(report):
    markets = {}
    events = {}
    for market, instrument in report["mercados"].items():
        markets[market] = {}
        for period, data in instrument["periodos"].items():
            if data["situacao"] != "atualizado":
                continue
            candle = data["ultimo_fechado"]
            markets[market][period] = {"fim_utc": candle["fim_exclusivo_utc"], "preco": candle["fechamento"],
                                       "rsi14": data["rsi14"], "volume_relativo": data["volume_relativo"]}
            for module in data["divergencias"].values():
                for event in module["eventos"]:
                    events[event["id"]] = event["estado"]
            for event in data["estrutura"]["estrutura_pivos"]["eventos"]:
                events[event["id"]] = "CONFIRMADO"
                events[event["id"] + "/acompanhamento"] = event["acompanhamento"]["estado"]
    return {"mercados": markets, "eventos": events, "estado_btc": report["radar_btc"]["estado"]}


def compare_snapshots(previous, current, previous_ref):
    changes = []
    revisions = []
    repeated = 0
    for market, periods in current["mercados"].items():
        for period, row in periods.items():
            old = previous["mercados"].get(market, {}).get(period)
            if old is None:
                continue
            if row["fim_utc"] == old["fim_utc"]:
                repeated += 1
                if row != old:
                    revisions.append({"mercado": market, "periodo": period, "anterior": old, "atual": row})
                continue
            if row["fim_utc"] > old["fim_utc"]:
                changes.append({"mercado": market, "periodo": period, "anterior": old, "atual": row})
    events = [{"id": key, "anterior": previous["eventos"].get(key), "atual": state}
              for key, state in current["eventos"].items() if previous["eventos"].get(key) != state]
    return {"estado": "CONFIRMADO", "referencia_anterior_utc": previous_ref,
            "estado_btc_anterior": previous["estado_btc"], "estado_btc_atual": current["estado_btc"],
            "candles_repetidos": repeated, "mudancas": changes, "eventos": events,
            "novos_fechamentos_por_periodo": {period: sum(row["periodo"] == period for row in changes)
                                             for period in ("1h", "4h", "1d")},
            "revisoes_no_mesmo_fechamento": revisions}


def store_snapshot(db, key, reference, snapshot):
    signature = hashlib.sha256(json.dumps(key, sort_keys=True).encode()).hexdigest()
    previous = db.execute("SELECT referencia, dados FROM snapshots WHERE assinatura = ? AND referencia < ? "
                          "ORDER BY referencia DESC LIMIT 1", (signature, reference)).fetchone()
    db.execute("INSERT OR IGNORE INTO snapshots VALUES (?, ?, ?)",
               (signature, reference, zlib.compress(json.dumps(snapshot, allow_nan=False).encode())))
    return (previous[0], json.loads(zlib.decompress(previous[1]))) if previous else (None, None)


def swing_snapshot(report):
    swing = report["swing_trade"]
    scenarios = {}
    for name, row in swing["ativos"].items():
        levels = row["niveis"]
        scenario = levels.get("cenarios_entrada", {}).get(levels.get("cenario_em_foco"), {})
        path = (levels.get("caminho_alvos") or {}).get("objetivo_configurado", {})
        flow = report["mercados"][row["mercado_fluxo"]]["fluxo_cvd"]["janelas"]["4h"]
        scenarios[name] = {"zona": scenario.get("zona"), "stop": (scenario.get("stop_operacional") or {}).get("preco"),
                           "alvo_tecnico": (path.get("alvo_tecnico") or {}).get("preco"), "estado_caminho": path.get("estado"),
                           "cvd_4h": {"fim_utc": flow.get("fim_utc"), "delta_normalizado": flow.get("delta_normalizado")},
                           "rr": row["medidas_ranking"]["entrada_ajustada_ao_risco"]}
    dominance = report.get("rotacao_mercado", {}).get("dominancia", {})
    dominance_snapshot = {"metodo": dominance.get("metodologia"), "observado_utc": dominance.get("observado_em_utc"),
                          "btc_pct": (dominance.get("dados") or {}).get("btc_pct")} if dominance.get("estado") == "CALCULADO" else None
    return {"classificacoes": {name: {"estado": row["estado"], "macro": row["regime_macro"],
                                      "fim_utc": row["niveis"]["fim_utc"]} for name, row in swing["ativos"].items()},
            "ranking": [row["ativo"] for row in swing["ranking"]["qualidade_setup"] if row["score"] is not None],
            "candidato": swing["ranking"]["melhor_candidato"], "cenarios": scenarios, "dominancia": dominance_snapshot}


def compare_swing(previous, current, reference):
    if previous is None:
        return {"estado": "DADOS INSUFICIENTES", "explicacao": "Primeira execução compatível de swing na metodologia atual."}
    scenarios = []
    for asset, new in current.get("cenarios", {}).items():
        old = previous.get("cenarios", {}).get(asset)
        if old and old != new:
            scenarios.append({"ativo": asset, "mudancas": {key: {"anterior": old.get(key), "atual": value}
                                                          for key, value in new.items() if old.get(key) != value}})
    old_dom, new_dom = previous.get("dominancia"), current.get("dominancia")
    dominance = None
    if old_dom and new_dom and old_dom["metodo"] == new_dom["metodo"] and old_dom["observado_utc"] < new_dom["observado_utc"]:
        dominance = {"anterior": old_dom, "atual": new_dom}
    return {"estado": "CONFIRMADO", "referencia_anterior_utc": reference,
            "ranking_anterior": previous["ranking"], "ranking_atual": current["ranking"],
            "candidato_anterior": previous["candidato"], "candidato_atual": current["candidato"],
            "mudancas_cenarios": scenarios, "dominancia": dominance,
            "mudancas": [{"ativo": name, "anterior": previous["classificacoes"].get(name), "atual": row}
                         for name, row in current["classificacoes"].items()
                         if (row["estado"], row["macro"]) != (previous["classificacoes"].get(name, {}).get("estado"),
                                                              previous["classificacoes"].get(name, {}).get("macro"))]}


def record_report(path, report, retention_days=None):
    """Grava análises distintas na mesma transação e preserva as chaves técnicas anteriores."""
    path.parent.mkdir(parents=True, exist_ok=True)
    config = report["configuracao"]
    methods = report.get("versoes_metodologia", {})
    technical_config = {key: value for key, value in config.items() if not key.startswith("swing_")}
    technical_key = [report["versao"], methods.get("tecnico", report["versao_algoritmo"]), technical_config]
    reference = report["referencia_utc"]
    snapshot = comparable_snapshot(report)
    swing_comparison = None
    with closing(sqlite3.connect(path, timeout=10)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS snapshots (assinatura TEXT, referencia TEXT, dados BLOB NOT NULL, "
                   "PRIMARY KEY (assinatura, referencia))")
        db.execute("BEGIN IMMEDIATE")
        previous_ref, previous = store_snapshot(db, technical_key, reference, snapshot)
        if "swing_trade" in report:
            relevant = {key: value for key, value in config.items() if key.startswith("swing_") or key in
                        ("historico", "minimo_rsi", "janela_volume", "janela_pivos", "lados_pivo")}
            sources = {market: item["fonte_ohlcv"] for market, item in report["mercados"].items()}
            swing_key = ["swing_trade", methods.get("swing_trade"), methods.get("tecnico"), sources, relevant]
            current_swing = swing_snapshot(report)
            swing_ref, previous_swing = store_snapshot(db, swing_key, reference, current_swing)
            swing_comparison = compare_swing(previous_swing, current_swing, swing_ref)
        if retention_days is not None:
            cutoff = utc_text(timestamp(reference) - retention_days * DAY)
            db.execute("DELETE FROM snapshots WHERE referencia < ?", (cutoff,))
    if previous is None:
        comparison = {"estado": "DADOS INSUFICIENTES", "explicacao": "Sem execução técnica anterior compatível."}
    else:
        comparison = compare_snapshots(previous, snapshot, previous_ref)
    if swing_comparison is not None:
        comparison["swing_trade"] = swing_comparison
    return comparison
