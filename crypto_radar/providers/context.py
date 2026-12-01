"""Fontes de contexto com data da observação, cadência e atribuição."""

import csv
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from email.utils import parsedate_to_datetime
from math import isfinite
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from xml.etree import ElementTree

from ..market import DAY, MarketError, floor_period, get_json, timestamp, utc_text
from .coin_metrics import COMMUNITY, LICENSE, daily_rows


TFTC = "https://www.tftc.io/bitcoin-etf-flows"
CC_BY = "https://creativecommons.org/licenses/by/4.0/"
FRED = "https://fred.stlouisfed.org/graph/fredgraph.csv"
FED_H15 = "https://www.federalreserve.gov/datadownload/Output.aspx"
FED_H15_SERIES = "bf17364827e38702b42a58cf8eaa3f78"
GDELT = "https://api.gdeltproject.org/api/v2/doc/doc"
FED_PRESS = "https://www.federalreserve.gov/feeds/press_all.xml"


def get_text(url, query=None):
    address = url + "?" + urlencode(query) if query else url
    with urlopen(Request(address, headers={"User-Agent": "CryptoRadarAI/2.2"}), timeout=8) as response:
        payload = response.read(1_000_001)
    if len(payload) > 1_000_000:
        raise ValueError("Resposta de contexto acima do limite esperado.")
    return payload.decode("utf-8-sig")


def number(value):
    try:
        parsed = float(value) if not isinstance(value, bool) else None
    except (ValueError, TypeError):
        return None
    return parsed if parsed is not None and isfinite(parsed) else None


def observed_day(value, as_of):
    return date.fromisoformat(value) <= date.fromisoformat(utc_text(as_of)[:10])


def etfs(as_of):
    data = get_json(f"{TFTC}/latest.json", {})
    if data["license"].rstrip("/") != CC_BY.rstrip("/") or data["units"] != "USD":
        raise ValueError("Licença ou unidade inesperada no feed de ETFs.")
    published = timestamp(data["dateModified"])
    if published > as_of:
        raise ValueError("Hora da sessão publicada posterior à referência.")
    rows = []
    for row in data["recentSessions"]:
        flow = number(row.get("netFlowUsd"))
        if observed_day(row["date"], as_of) and flow is not None:
            rows.append({"sessao": row["date"], "fluxo_liquido_usd": flow})
    rows.sort(key=lambda item: item["sessao"])
    return {"estado": "DISPONÍVEL" if rows else "DADOS INSUFICIENTES", "fonte": "The Commoner Bitcoin ETF Tracker by TFTC",
            "link_fonte": TFTC, "licenca": CC_BY, "publicado_utc": utc_text(published),
            "escopo": "ETFs spot de BTC dos EUA. Sessões publicadas em USD, sujeitas a revisões.", "sessoes": rows}


def yield_observations(rows, date_key, rate_keys, as_of):
    series = []
    for row in rows:
        day = row[date_key]
        y2, y10 = (number(row.get(name)) for name in rate_keys)
        if observed_day(day, as_of) and y2 is not None and y10 is not None:
            series.append({"dia": day, "tesouro_2a_pct": y2, "tesouro_10a_pct": y10, "inclinacao_10a_2a_pp": y10 - y2})
    return sorted(series, key=lambda row: row["dia"])[-15:]


def macro(as_of):
    source = "Federal Reserve Board H.15"
    links = ["https://www.federalreserve.gov/datadownload/Download.aspx?rel=H15"]
    try:
        payload = get_text(FED_H15, {"filetype": "csv", "label": "include", "lastObs": 30, "layout": "seriescolumn",
                                     "rel": "H15", "series": FED_H15_SERIES, "type": "package"})
        lines = iter(payload.splitlines())
        header = next(line for line in lines if next(csv.reader([line]), [""])[0] == "Time Period")
        fields = next(csv.reader([header]))
        rates = ("RIFLGFCY02_N.B", "RIFLGFCY10_N.B")
        if not set(rates).issubset(fields):
            raise ValueError("Séries de 2 e 10 anos ausentes do H.15.")
        series = yield_observations(csv.DictReader(lines, fieldnames=fields), "Time Period", rates, as_of)
    except (OSError, ValueError, StopIteration, KeyError, IndexError):
        source = "Federal Reserve Board via FRED"
        links = ["https://fred.stlouisfed.org/series/DGS2", "https://fred.stlouisfed.org/series/DGS10"]
        payload = get_text(FRED, {"id": "DGS2,DGS10", "cosd": utc_text(as_of - 40 * DAY)[:10]})
        rows = csv.DictReader(payload.splitlines())
        day_key = "observation_date" if "observation_date" in (rows.fieldnames or ()) else "DATE"
        series = yield_observations(rows, day_key, ("DGS2", "DGS10"), as_of)
    return {"estado": "DISPONÍVEL" if series else "DADOS INSUFICIENTES", "fonte": source,
            "links_fonte": links, "escopo": "Juros do Tesouro americano por dia de observação, sujeitos a revisão.",
            "campos_pct": "Taxa anual em percentual. Inclinação em pontos percentuais.", "observacoes": series}


def press_references(as_of):
    root = ElementTree.fromstring(get_text(FED_PRESS))
    topics = ("monetary policy", "fomc", "stablecoin", "digital asset", "payment", "policy rate", "federal funds")
    links = []
    for row in root.findall("./channel/item"):
        title = (row.findtext("title") or "").lower()
        if not any(topic in title for topic in topics):
            continue
        published = parsedate_to_datetime(row.findtext("pubDate")).timestamp()
        url = row.findtext("link")
        if url and published <= as_of:
            links.append({"url": url, "publicado_utc": utc_text(published)})
    return {"estado": "DISPONÍVEL" if links else "DADOS INSUFICIENTES", "fonte": "Federal Reserve Press Releases",
            "escopo": "Comunicados oficiais selecionados por tema", "links": links[:8]}


def news(as_of):
    links = []
    try:
        payload = json.loads(get_text(GDELT, {"query": "(bitcoin OR ethereum)", "mode": "artlist", "timespan": "48h",
                                                   "maxrecords": 8, "format": "json"}))
        for row in payload.get("articles", ()):
            seen = datetime.strptime(row["seendate"], "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc).timestamp()
            url = urlsplit(row["url"])
            if url.scheme in ("https", "http") and url.hostname and not url.username and seen <= as_of:
                links.append({"url": url.geturl(), "dominio": url.hostname, "indexado_utc": utc_text(seen)})
        crypto_status = "DISPONÍVEL" if links else "DADOS INSUFICIENTES"
    except (MarketError, OSError, ValueError, KeyError, TypeError, AttributeError):
        crypto_status = "FONTE INDISPONÍVEL"
    crypto = {"estado": crypto_status, "fonte": "GDELT DOC 2.0", "links": links}
    try:
        macro = press_references(as_of)
    except (OSError, ValueError, TypeError, ElementTree.ParseError):
        macro = {"estado": "FONTE INDISPONÍVEL", "fonte": "Federal Reserve Press Releases", "links": []}
    available = sum(row["estado"] == "DISPONÍVEL" for row in (macro, crypto))
    return {"estado": "DISPONÍVEL" if available == 2 else "COBERTURA PARCIAL" if available else "FONTES SEM COBERTURA",
            "macro": macro, "cripto": crypto, "busca_gdelt": crypto_status,
            "fonte": crypto["fonte"] if crypto_status == "DISPONÍVEL" else macro["fonte"],
            "escopo": "Comunicados macro e links específicos de cripto com cobertura própria.",
            "links": [*crypto["links"], *macro["links"]]}


def onchain(as_of):
    boundary = floor_period(as_of, DAY)
    records = {}
    for stamp, row in daily_rows(("btc", "eth"), ("TxCnt", "SplyCur"), boundary - 6 * DAY, 100):
        if stamp >= boundary:
            continue
        records[row["asset"].upper(), stamp] = {"ativo": row["asset"].upper(), "dia_utc": utc_text(stamp),
            "transacoes": number(row.get("TxCnt")), "oferta_circulante_base": number(row.get("SplyCur"))}
    rows = [value for _, value in sorted(records.items()) if value["transacoes"] is not None or value["oferta_circulante_base"] is not None]
    return {"estado": "DISPONÍVEL" if rows else "DADOS INSUFICIENTES", "fonte": "Coin Metrics Community API",
            "link_fonte": COMMUNITY, "licenca": LICENSE, "observacoes": rows,
            "escopo": "Métricas de rede diárias de BTC e ETH. Cobertura de transações e oferta pode diferir."}


def collect_context(as_of):
    sources = {"etfs_btc": etfs, "macro_us": macro, "noticias": news, "onchain": onchain}

    def collect(source):
        try:
            return source(as_of)
        except (MarketError, OSError, ValueError, TypeError, KeyError, ElementTree.ParseError) as error:
            return {"estado": "FONTE INDISPONÍVEL", "motivo": str(error)}

    with ThreadPoolExecutor(max_workers=len(sources)) as pool:
        context = dict(zip(sources, pool.map(collect, sources.values())))
    ready = sum(row["estado"] == "DISPONÍVEL" for row in context.values())
    state = "DISPONÍVEL" if ready == len(sources) else "COBERTURA PARCIAL" if ready or any(
        row["estado"] == "COBERTURA PARCIAL" for row in context.values()) else "FONTE INDISPONÍVEL"
    return {"estado": state, "referencia_utc": utc_text(as_of), **context}
