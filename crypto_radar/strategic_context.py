"""Projeção compacta dos candles macro fechados de um FULL."""

from collections.abc import Mapping
from dataclasses import asdict
from hashlib import sha256
import re

from .analysis import Settings, closed_tail
from .indicators import atr_wilder
from .market import BITSTAMP, BITSTAMP_OHLC, DAY, MARKETS, SPOT_KLINES, Candle, period_boundary, utc_text
from .paper_execution import finite
from .paper_integrity import canonical, strict_load, time_utc
from .report import candle_data
from .structure import price_pivots, swing_structure
from .trade_path import confirmed_levels

MACRO_PERIODS = ("1d", "1w", "1M")
MAX_CONTEXT_BYTES = 262144
INVALID = "CONTEXTO_INVALIDO"
COVERAGE = "COBERTURA_INSUFICIENTE"
ORIGIN = "PROVENIENCIA_DIVERGENTE"
CONFIG = "CONFIGURACAO_DIVERGENTE"
PIVOT = ("inicio_utc", "preco", "tipo", "confirmado_em_utc")
TRENDS = ("indeterminada", "altista", "baixista", "lateralizada")
TOP = ("versao", "tipo", "referencia_utc", "expira_em_utc", "origem", "configuracao_sha256", "mercados")
ROW = ("fim_fechado_utc", "fechados_consecutivos", "fechamento", "rsi14", "macd", "atr14", "tendencia_pivos",
       "sequencia", "suporte", "resistencia", "ultimo_rompimento", "ultimo_fundo_protegido",
       "estado_fundo_protegido", "ultimo_pavio")


class ContextRejected(ValueError):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


def require(condition, code=INVALID):
    if not condition:
        raise ContextRejected(code)


def canonical_bytes(value):
    try:
        return canonical(value)
    except ValueError as error:
        raise ContextRejected(INVALID) from error


def decode(raw):
    try:
        return strict_load(raw)
    except ValueError as error:
        raise ContextRejected(INVALID) from error


def exact(value, *keys):
    require(type(value) is dict and value.keys() == set(keys))


def hex_digest(value, size):
    require(type(value) is str and re.fullmatch(rf"[0-9a-f]{{{size}}}", value) is not None)


def epoch(value):
    try:
        return time_utc(value)
    except ValueError as error:
        raise ContextRejected(INVALID) from error


def cut_epoch(value):
    require(type(value) is int and value >= 0)
    try:
        return epoch(utc_text(value))
    except (ValueError, ArithmeticError, OSError) as error:
        raise ContextRejected(INVALID) from error


def expires(cut):
    return min(cut + DAY, period_boundary(cut, "1d", 1))


def config_hash(settings):
    require(isinstance(settings, Settings))
    return sha256(canonical_bytes(asdict(settings))).hexdigest()


def check_origin(value):
    exact(value, "run_id", "motor_sha", "workflow_sha", "radar_sha256")
    require(type(value["run_id"]) is int and value["run_id"] > 0)
    hex_digest(value["motor_sha"], 40)
    hex_digest(value["workflow_sha"], 40)
    hex_digest(value["radar_sha256"], 64)


def native_source(market):
    return BITSTAMP_OHLC if market == BITSTAMP else SPOT_KLINES


def check_candles(candles, period, cut):
    """Valida a série inteira sem exigir continuidade antes da cauda."""
    require(type(candles) is list)
    previous_end = None
    for index, bar in enumerate(candles):
        require(isinstance(bar, Candle) and type(bar.start) is int and type(bar.end) is int
                and type(bar.closed) is bool)
        try:
            aligned = (bar.start == period_boundary(bar.start, period)
                       and bar.end == period_boundary(bar.start, period, 1))
        except (ValueError, ArithmeticError, OSError) as error:
            raise ContextRejected(INVALID) from error
        require(aligned and (previous_end is None or previous_end <= bar.start)
                and (bar.end <= cut if bar.closed else index == len(candles) - 1 and bar.start <= cut < bar.end))
        require(all(finite(price) and price > 0 for price in (bar.open, bar.high, bar.low, bar.close))
                and bar.low <= min(bar.open, bar.close) <= max(bar.open, bar.close) <= bar.high
                and finite(bar.volume) and bar.volume >= 0)
        require(all(value is None or finite(value) and value >= 0
                    for value in (bar.volume_quote, bar.taker_buy_base, bar.taker_buy_quote)))
        require(bar.taker_buy_base is None or bar.taker_buy_base <= bar.volume)
        require(bar.taker_buy_quote is None or bar.volume_quote is None or bar.taker_buy_quote <= bar.volume_quote)
        previous_end = bar.end


def protected_state(protection):
    if protection is None:
        return "AUSENTE"
    return "PERDIDO_POR_FECHAMENTO" if protection["perdido_em_utc"] is not None else "PRESERVADO_NO_CORTE"


def positive(value):
    require(finite(value) and value > 0)


def boundary(value, period):
    stamp = epoch(value)
    require(stamp == period_boundary(stamp, period))
    return stamp


def check_pivot(pivot, period, end, wings, kind=None, *, level=False):
    exact(pivot, *PIVOT, *(("periodo", "pavio_superior_fracao", "volume_relativo") if level else ()))
    require(pivot["tipo"] in ("fundo", "topo") and (kind is None or pivot["tipo"] == kind))
    positive(pivot["preco"])
    start = boundary(pivot["inicio_utc"], period)
    confirmed = boundary(pivot["confirmado_em_utc"], period)
    require(start < confirmed <= end)
    try:
        expected = period_boundary(start, period, wings + 1)
    except (ValueError, ArithmeticError, OSError) as error:
        raise ContextRejected(INVALID) from error
    require(confirmed == expected)
    if level:
        wick, volume = pivot["pavio_superior_fracao"], pivot["volume_relativo"]
        require(wick is None or finite(wick) and 0 <= wick <= 1)
        require(volume is None or finite(volume) and volume >= 0)
    return confirmed


def observed_candle(row, period, end, wings, confirmation_field):
    start = boundary(row["ocorrido_em_utc"], period)
    confirmed = boundary(row[confirmation_field], period)
    require(confirmed <= end and start == period_boundary(confirmed, period, -1))
    kind = {"altista": "topo", "baixista": "fundo"}.get(row["direcao"]) if type(row["direcao"]) is str else None
    require(kind is not None and check_pivot(row["pivo"], period, start, wings, kind) <= start)
    positive(row["limiar"])
    return start, confirmed


def check_event(event, market, period, end, wings):
    exact(event, "id", "tipo", "direcao", "tendencia_anterior", "ocorrido_em_utc", "confirmado_em_utc",
          "pivo", "fechamento", "limiar", "atr_anterior", "acompanhamento")
    start, confirmed = observed_candle(event, period, end, wings, "confirmado_em_utc")
    pivot = event["pivo"]
    identifier = f"{market}/{period}/estrutura/{pivot['tipo']}/{epoch(pivot['inicio_utc'])}/{start}"
    require(event["id"] == identifier and event["tipo"] in ("BOS", "CHoCH", "ROMPIMENTO")
            and event["tendencia_anterior"] in TRENDS)
    positive(event["fechamento"])
    require(finite(event["atr_anterior"]) and event["atr_anterior"] >= 0)
    follow = event["acompanhamento"]
    require(type(follow) is dict)
    state = follow.get("estado")
    resolved = state in ("CONFIRMADO", "INVALIDADO")
    exact(follow, "estado", "janela_candles", "margem", "toque_em_utc", "resolvido_em_utc",
          *(("tipo", "fechamento") if resolved else ()))
    require(resolved or state in ("EM FORMAÇÃO", "SEM CONFIRMAÇÃO NA JANELA"))
    require(type(follow["janela_candles"]) is int and follow["janela_candles"] > 0
            and finite(follow["margem"]) and follow["margem"] >= 0)
    touch, resolution = follow["toque_em_utc"], follow["resolvido_em_utc"]
    if touch is not None:
        require(confirmed < boundary(touch, period) <= end)
    if state == "EM FORMAÇÃO":
        require(resolution is None)
    else:
        last = boundary(resolution, period)
        require(confirmed < last <= end and (touch is None or boundary(touch, period) <= last))
    if resolved:
        require(follow["tipo"] == ("RETESTE" if state == "CONFIRMADO" else "FALSA RUPTURA"))
        positive(follow["fechamento"])


def check_macro(row, market, period, end, wings):
    exact(row, *ROW)
    require(epoch(row["fim_fechado_utc"]) == end, "NOVO_FECHAMENTO")
    require(type(row["fechados_consecutivos"]) is int and row["fechados_consecutivos"] > 0)
    positive(row["fechamento"])
    rsi, atr, macd = row["rsi14"], row["atr14"], row["macd"]
    require(rsi is None or finite(rsi) and 0 <= rsi <= 100)
    require(atr is None or finite(atr) and atr >= 0)
    if macd is not None:
        exact(macd, "linha", "sinal", "histograma")
        require(all(value is None or finite(value) for value in macd.values()))
    seq = row["sequencia"]
    exact(seq, "topo", "fundo")
    require(seq["topo"] in (None, "HH", "LH", "igual") and seq["fundo"] in (None, "HL", "LL", "igual")
            and row["tendencia_pivos"] in TRENDS)
    for name, kind in (("suporte", "fundo"), ("resistencia", "topo")):
        if row[name] is not None:
            check_pivot(row[name], period, end, wings, kind)
    event, protection, wick = (row[key] for key in ("ultimo_rompimento", "ultimo_fundo_protegido", "ultimo_pavio"))
    if event is not None:
        check_event(event, market, period, end, wings)
    if protection is not None:
        exact(protection, "pivo", "protegido_em_utc", "rompimento_id", "perdido_em_utc")
        protected = boundary(protection["protegido_em_utc"], period)
        require(check_pivot(protection["pivo"], period, protected, wings, "fundo") < protected <= end)
        token = protection["rompimento_id"]
        require(type(token) is str and re.fullmatch(rf"{re.escape(market)}/{period}/estrutura/topo/-?\d{{1,12}}/-?\d{{1,12}}", token)
                is not None and int(token.rsplit("/", 1)[-1]) == period_boundary(protected, period, -1))
        if protection["perdido_em_utc"] is not None:
            require(protected <= boundary(protection["perdido_em_utc"], period) <= end)
    require(row["estado_fundo_protegido"] == protected_state(protection))
    if wick is not None:
        exact(wick, "pivo", "limiar", "extremo", "direcao", "ocorrido_em_utc", "observado_no_fechamento_utc")
        observed_candle(wick, period, end, wings, "observado_no_fechamento_utc")
        positive(wick["extremo"])


def validate_context(raw, *, expected_sha256, expected_origin, as_of, settings, engine_sha):
    require(type(raw) is bytes and 0 < len(raw) <= MAX_CONTEXT_BYTES)
    hex_digest(expected_sha256, 64)
    hex_digest(engine_sha, 40)
    check_origin(expected_origin)
    cut_epoch(as_of)
    config = config_hash(settings)
    require(sha256(raw).hexdigest() == expected_sha256, "HASH_DIVERGENTE")
    context = decode(raw)
    require(raw == canonical_bytes(context))
    exact(context, *TOP)
    require(type(context["versao"]) is int and context["versao"] == 1 and context["tipo"] == "contexto_estrategico_v1")
    check_origin(context["origem"])
    require(context["origem"] == expected_origin and context["origem"]["motor_sha"] == engine_sha, ORIGIN)
    hex_digest(context["configuracao_sha256"], 64)
    require(context["configuracao_sha256"] == config, CONFIG)
    cut, expiration = epoch(context["referencia_utc"]), epoch(context["expira_em_utc"])
    require(0 <= cut <= as_of and expiration == expires(cut))
    ends = {p: period_boundary(cut, p) for p in MACRO_PERIODS}
    require(all(period_boundary(as_of, p) == end for p, end in ends.items()), "NOVO_FECHAMENTO")
    require(as_of < expiration, "CONTEXTO_EXPIRADO")
    markets = context["mercados"]
    exact(markets, *MARKETS)
    for market, instrument in markets.items():
        exact(instrument, "fonte_ohlcv", "periodos", "niveis_1d_1w")
        require(instrument["fonte_ohlcv"] == native_source(market), ORIGIN)
        exact(instrument["periodos"], *MACRO_PERIODS)
        for p, end in ends.items():
            check_macro(instrument["periodos"][p], market, p, end, settings.lados_pivo)
        levels = instrument["niveis_1d_1w"]
        require(type(levels) is list)
        for level in levels:
            require(type(level) is dict and level.get("periodo") in ("1d", "1w"))
            period = level["periodo"]
            check_pivot(level, period, ends[period], settings.lados_pivo, level=True)
    return context


def project_period(row, candles, market, period, cut, settings):
    require(type(row) is dict)
    require(row.get("situacao") == "atualizado" and row.get("qualidade_dados") == "CONFIRMADO", COVERAGE)
    check_candles(candles, period, cut)
    closed = closed_tail(candles)
    end = period_boundary(cut, period)
    require(bool(closed) and closed[-1].end == end, COVERAGE)
    count = row.get("fechados_consecutivos")
    require(type(count) is int and count == len(closed)
            and canonical_bytes(row.get("ultimo_fechado")) == canonical_bytes(candle_data(closed[-1])), COVERAGE)
    pivots = list(price_pivots(closed, settings.lados_pivo))
    detailed = swing_structure(closed, pivots, atr_wilder(closed), market, period, detailed=True)
    structure = row.get("estrutura")
    fields = ("tendencia", "sequencia", "resistencia", "suporte", "eventos", "tolerancia_atr")
    legacy = {key: detailed[key] for key in fields}
    legacy["eventos"] = legacy["eventos"][-5:]
    require(type(structure) is dict and canonical_bytes(structure.get("estrutura_pivos")) == canonical_bytes(legacy))
    require(all(key in row for key in ("rsi14", "macd", "atr14")))
    protection = detailed["ultimo_fundo_protegido"]
    result = {"fim_fechado_utc": utc_text(end), "fechados_consecutivos": count, "fechamento": closed[-1].close,
              "rsi14": row["rsi14"], "macd": row["macd"], "atr14": row["atr14"],
              "tendencia_pivos": detailed["tendencia"], "sequencia": detailed["sequencia"],
              "suporte": detailed["suporte"], "resistencia": detailed["resistencia"],
              "ultimo_rompimento": next(iter(detailed["eventos"][-1:]), None),
              "ultimo_fundo_protegido": protection, "estado_fundo_protegido": protected_state(protection),
              "ultimo_pavio": next(iter(detailed["rompimentos_por_pavio"][-1:]), None)}
    return result, closed


def build_context(report_raw, observed, settings, *, run_id, engine_sha, workflow_sha):
    require(type(report_raw) is bytes and isinstance(observed, Mapping))
    origin = {"run_id": run_id, "motor_sha": engine_sha, "workflow_sha": workflow_sha,
              "radar_sha256": sha256(report_raw).hexdigest()}
    check_origin(origin)
    config = config_hash(settings)
    report = decode(report_raw)
    require(type(report) is dict and type(report.get("versao")) is int and report["versao"] == 1
            and report.get("versao_algoritmo") == "2.2")
    require(canonical_bytes(report.get("configuracao")) == canonical_bytes(asdict(settings)), CONFIG)
    refs = report.get("revisoes")
    require(type(refs) is dict and refs.get("motor") == engine_sha and refs.get("workflow") == workflow_sha, ORIGIN)
    cut = cut_epoch(epoch(report.get("referencia_utc")))
    coverage = report.get("cobertura")
    require(type(coverage) is dict and all(type(coverage.get(key)) is int and coverage[key] == 45
                                          for key in ("atualizados", "esperados")), COVERAGE)
    instruments = report.get("mercados")
    exact(instruments, *MARKETS)
    markets = {}
    for market, instrument in instruments.items():
        require(type(instrument) is dict and instrument.get("fonte_ohlcv") == native_source(market), ORIGIN)
        rows = instrument.get("periodos")
        require(type(rows) is dict)
        periods, tails = {}, {}
        for period in MACRO_PERIODS:
            require(period in rows and (market, period) in observed, COVERAGE)
            periods[period], tails[period] = project_period(rows[period], observed[market, period], market, period, cut, settings)
        levels = confirmed_levels({"1h": [], "4h": [], "1d": tails["1d"], "1w": tails["1w"]}, settings)
        markets[market] = {"fonte_ohlcv": native_source(market), "periodos": periods, "niveis_1d_1w": levels}
    raw = canonical_bytes({"versao": 1, "tipo": "contexto_estrategico_v1", "referencia_utc": utc_text(cut),
                           "expira_em_utc": utc_text(expires(cut)), "origem": origin,
                           "configuracao_sha256": config, "mercados": markets})
    return validate_context(raw, expected_sha256=sha256(raw).hexdigest(), expected_origin=origin,
                            as_of=cut, settings=settings, engine_sha=engine_sha)
