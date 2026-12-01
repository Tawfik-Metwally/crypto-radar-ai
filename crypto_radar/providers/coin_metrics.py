"""Consulta séries comunitárias diárias com grade UTC e proveniência."""

import re

from ..market import get_json, timestamp, utc_text


COMMUNITY = "https://community-api.coinmetrics.io/v4/timeseries/asset-metrics"
LICENSE = "https://creativecommons.org/licenses/by-nc/4.0/"


def daily_rows(assets, metrics, start, page_size, request=get_json):
    payload = request(COMMUNITY, {"assets": ",".join(assets), "metrics": ",".join(metrics), "frequency": "1d",
                                "start_time": utc_text(start)[:10], "page_size": page_size},
                      headers={"User-Agent": "CryptoRadarAI/2.2"})
    if payload.get("next_page_token"):
        raise ValueError("Consulta Coin Metrics retornou uma página incompleta.")
    for row in payload["data"]:
        day = re.fullmatch(r"(\d{4}-\d\d-\d\dT00:00:00)(?:\.0{1,9})?Z", row["time"])
        if row["asset"] not in assets or day is None:
            raise ValueError("Ativo ou horário inesperado na série da Coin Metrics.")
        yield timestamp(day[1] + "Z"), row
