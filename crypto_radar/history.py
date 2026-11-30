import hashlib
import json
import sqlite3
import zlib
from contextlib import closing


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
    repeated = 0
    for market, periods in current["mercados"].items():
        for period, row in periods.items():
            old = previous["mercados"].get(market, {}).get(period)
            if old is None:
                continue
            if row["fim_utc"] == old["fim_utc"]:
                repeated += 1
                continue
            if row["fim_utc"] > old["fim_utc"]:
                changes.append({"mercado": market, "periodo": period, "anterior": old, "atual": row})
    events = [{"id": key, "anterior": previous["eventos"].get(key), "atual": state}
              for key, state in current["eventos"].items() if previous["eventos"].get(key) != state]
    return {"estado": "CONFIRMADO", "referencia_anterior_utc": previous_ref,
            "estado_btc_anterior": previous["estado_btc"], "estado_btc_atual": current["estado_btc"],
            "candles_repetidos": repeated, "mudancas": changes, "eventos": events}


def record_report(path, report):
    """Registra um snapshot por referência e configuração em uma transação serializada."""
    path.parent.mkdir(parents=True, exist_ok=True)
    config = json.dumps([report["versao"], report["versao_algoritmo"], report["configuracao"]], sort_keys=True)
    signature = hashlib.sha256(config.encode()).hexdigest()
    reference = report["referencia_utc"]
    snapshot = comparable_snapshot(report)
    with closing(sqlite3.connect(path, timeout=10)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS snapshots (assinatura TEXT, referencia TEXT, dados BLOB NOT NULL, "
                   "PRIMARY KEY (assinatura, referencia))")
        db.execute("BEGIN IMMEDIATE")
        previous = db.execute("SELECT referencia, dados FROM snapshots WHERE assinatura = ? AND referencia < ? "
                              "ORDER BY referencia DESC LIMIT 1", (signature, reference)).fetchone()
        db.execute("INSERT OR IGNORE INTO snapshots VALUES (?, ?, ?)",
                   (signature, reference, zlib.compress(json.dumps(snapshot, allow_nan=False).encode())))
    if previous is None:
        return {"estado": "DADOS INSUFICIENTES", "explicacao": "Sem execução anterior com a mesma configuração e algoritmo."}
    return compare_snapshots(json.loads(zlib.decompress(previous[1])), snapshot, previous[0])
