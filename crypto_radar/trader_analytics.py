"""Closed analytic projection for Trader View index/policy v2 (FULL only).

Rules operate on already manifested observations. Source-only keys explicitly
listed below are discarded at production and forbidden at the read boundary.
"""
from dataclasses import dataclass
from math import inf, isclose, isfinite, nextafter

from .avwap import SLOTS
from .coinalyze import ASSETS, EXCHANGES
from .flow import WINDOWS
from .kraken import SYMBOLS
from .market import (BENCHMARK, BITSTAMP, BITSTAMP_OHLC, MARKETS, PERIODS, REPORT_PERIODS,
                     SPOT_KLINES, period_boundary, timestamp, utc_text)
from .report import P04_SCOPES
from .strength import HORIZONS

VERSION = 2
DERIVED_VERSION = 3
ANALYTIC_VERSIONS = (VERSION, DERIVED_VERSION)
SIGNALS = "sinais_derivados"
PIVOT_WINGS = 2
ABSENT = object()
DOCUMENT = "radar.json"
TREND = ("indeterminada", "altista", "baixista", "lateralizada")
FOLLOWUP = {"EM FORMAÇÃO": None, "INVALIDADO": "FALSA RUPTURA",
            "CONFIRMADO": "RETESTE", "SEM CONFIRMAÇÃO NA JANELA": None}
COINALYZE_DISPLAY_NAMES = {"Binance": "binance", "Bybit": "bybit", "OKX": "okx",
                           "Hyperliquid": "hyperliquid"}
COINALYZE_VENUES = tuple(venue for venue in EXCHANGES if venue != "kraken")


@dataclass(frozen=True)
class Rule:
    shape: object
    check: object = None
    discarded: tuple = ()


def record(fields, check=None, *, discard=()):
    return Rule(fields, check, discard)


def seq(item, maximum, check=None):
    return Rule([item, maximum], check)


def enum(*values):
    return values


def nullable(rule):
    return Rule(rule)


def bounded(lo, hi):
    return (lo, hi)


def epoch(value):
    if type(value) is not str:
        raise ValueError("DATE_TYPE")
    out = timestamp(value)
    if not 0 <= out <= 253402300799 or utc_text(out) != value:
        raise ValueError("DATE_UTC")
    return out


def _project(spec, value, cut, reader):
    check = None
    if isinstance(spec, Rule):
        spec, check, discarded = spec.shape, spec.check, spec.discarded
    else:
        discarded = ()
    if isinstance(spec, Rule):
        return None if value is None else _project(spec, value, cut, reader)
    if type(spec) is dict:
        if (type(value) is not dict or not spec.keys() <= value.keys() or
                value.keys() - spec.keys() - (set() if reader else set(discarded))):
            raise ValueError("RECORD_KEYS")
        output = {name: _project(child, value[name], cut, reader) for name, child in spec.items()}
    elif type(spec) is list:
        if type(value) is not list or len(value) > spec[1]:
            raise ValueError("ARRAY_SIZE")
        output = [_project(spec[0], item, cut, reader) for item in value]
    elif type(spec) is tuple and isinstance(spec[0], Rule):
        for variant in spec:
            try:
                output = _project(variant, value, cut, reader)
                break
            except ValueError:
                continue
        else:
            raise ValueError("RECORD_VARIANT")
    else:
        if spec == "utc":
            valid = epoch(value) <= cut
        elif spec == "identifier":
            valid = type(value) is str and 0 < len(value) <= 160
        elif spec == "null":
            valid = value is None
        elif spec == "count":
            valid = type(value) is int and 0 <= value <= 2**31 - 1
        elif spec in ("number", "positive", "nonnegative"):
            valid = (type(value) in (int, float) and isfinite(value)
                     and (type(value) is not int or abs(value) <= 2**53 - 1)
                     and (spec == "number" or (value > 0 if spec == "positive" else value >= 0)))
        elif type(spec) is tuple and isinstance(spec[0], (int, float)):
            valid = type(value) in (int, float) and isfinite(value) and spec[0] <= value <= spec[1]
        else:
            valid = type(value) is str and value in spec
        if not valid:
            raise ValueError("LEAF_TYPE")
        output = value
    if check is not None and not check(output, cut):
        raise ValueError("RECORD_SEMANTICS")
    return output


def lagged_end(row, cut, period, start, end, steps=1):
    a, b = epoch(row[start]), epoch(row[end])
    return b == period_boundary(cut, period) and a == period_boundary(b, period, -steps)


def pivot(value, cut, period, expected=None, confirmed=False):
    start = epoch(value["inicio_utc"])
    at = value["confirmado_em_utc"]
    last_close = period_boundary(cut, period)
    confirmation = period_boundary(start, period, PIVOT_WINGS + 1)
    return (start == period_boundary(start, period) < last_close
            and (expected is None or value["tipo"] == expected)
            and (not confirmed and confirmation > last_close if at is None
                 else epoch(at) == confirmation <= last_close))


def pivot_rule(period, expected=None, *, indicator=None, confirmed=False, derived=False):
    fields = dict(inicio_utc="utc", tipo=enum("topo", "fundo"),
                  confirmado_em_utc=nullable(Rule("utc")))
    if not derived:
        fields["preco"] = "positive"
        if indicator is not None:
            fields["indicador"] = bounded(0, 100) if indicator == "rsi14" else "number"
    return record(fields, lambda row, cut: pivot(row, cut, period, expected, confirmed))


def divergences(market, period, indicator, *, derived=False):
    categories = ("altista_classica", "altista_oculta", "baixista_classica", "baixista_oculta")

    def event(row, cut):
        if len(row["pivos"]) != 2:
            return False
        first, second = row["pivos"]
        a, b = epoch(first["inicio_utc"]), epoch(second["inicio_utc"])
        direction, category = row["tipo"].split("_")
        confirmed, invalidated = second["confirmado_em_utc"], row["invalidado_em_utc"]
        kind = "fundo" if direction == "altista" else "topo"
        geometry = True
        if not derived:
            price = second["preco"] - first["preco"]
            change = second["indicador"] - first["indicador"]
            geometry = (price * change < 0 and (category == "classica") == (price < 0 if kind == "fundo" else price > 0)
                        and row["nivel_invalidacao"] == second["preco"])
        return (first["tipo"] == second["tipo"] == kind and first["confirmado_em_utc"] is not None
                and epoch(first["confirmado_em_utc"]) <= b and a < b
                and row["distancia_segundos"] == b - a and row["distancia_barras"] > PIVOT_WINGS
                and period_boundary(a, period, row["distancia_barras"]) == b
                and row["id"] == f"{market}/{period}/{indicator}/{row['tipo']}/{a}/{b}"
                and geometry
                and row["estado"] == ("EM FORMAÇÃO" if confirmed is None else "INVALIDADO" if invalidated else "CONFIRMADO")
                and (invalidated is None or confirmed is not None
                     and epoch(confirmed) < epoch(invalidated) == period_boundary(epoch(invalidated), period)))

    # IDs have exact reconstructed semantics. The raw type is bounded locally;
    # no free-text ID is ever retained unless the reconstruction above matches.
    fields = dict(id=RuleText, periodo=enum(period), indicador=enum(indicator), tipo=categories,
                  estado=enum("CONFIRMADO", "EM FORMAÇÃO", "INVALIDADO"),
                  pivos=seq(pivot_rule(period, indicator=indicator, derived=derived), 2), distancia_barras="count",
                  distancia_segundos="count", invalidado_em_utc=nullable(Rule("utc")))
    if not derived:
        fields["nivel_invalidacao"] = "positive"
    states = ("CONFIRMADO", "EM FORMAÇÃO", "INVALIDADO")
    items = seq(record(fields, event, discard=("evidencias", "metodologia")), 12,
                lambda rows, cut: len({(r["tipo"], r["estado"]) for r in rows}) == len(rows))

    def consistent(row, cut):
        events = row["eventos"]
        examined = row["pares_avaliados"]
        observed = {event["estado"] for event in events}
        return examined >= len(events) and row["estado"] == next(
            (state for state in states if state in observed), "NÃO ATINGIDO" if examined else "DADOS INSUFICIENTES")

    return record(dict(estado=(*states, "NÃO ATINGIDO", "DADOS INSUFICIENTES"),
                       pares_avaliados="count", eventos=items), consistent, discard=("metodologia",))


def breakouts(market, period, *, derived=False):
    def followup(row, cut):
        touch, end = row["toque_em_utc"], row["resolvido_em_utc"]
        state = row["estado"]
        return (row["janela_candles"] == 12 and row.get("tipo") == FOLLOWUP[state]
                and (end is None) == (state == "EM FORMAÇÃO")
                and (touch is None or end is None or epoch(touch) < epoch(end))
                and (state != "CONFIRMADO" or touch is not None))

    base = dict(estado=tuple(FOLLOWUP), janela_candles="count",
                toque_em_utc=nullable(Rule("utc")), resolvido_em_utc=nullable(Rule("utc")))
    if not derived:
        base["margem"] = "nonnegative"

    def event(row, cut):
        p, follow = row["pivo"], row["acompanhamento"]
        start, close = epoch(row["ocorrido_em_utc"]), epoch(row["confirmado_em_utc"])
        trend, direction = row["tendencia_anterior"], row["direcao"]
        top = direction == "altista"
        return (p["tipo"] == ("topo" if top else "fundo") and epoch(p["confirmado_em_utc"]) <= start
                and start == period_boundary(start, period)
                and close == period_boundary(start, period, 1)
                and row["id"] == f"{market}/{period}/estrutura/{p['tipo']}/{epoch(p['inicio_utc'])}/{start}"
                and row["tipo"] == ("BOS" if trend == direction else "CHoCH" if trend in TREND[1:3] else "ROMPIMENTO")
                and (derived or ((row["limiar"] >= p["preco"] if top else row["limiar"] <= p["preco"])
                                 and follow["margem"] == abs(row["limiar"] - p["preco"])))
                and all(v is None or close < epoch(v) <= period_boundary(close, period, 12)
                        and epoch(v) == period_boundary(epoch(v), period)
                        for v in (follow["toque_em_utc"], follow["resolvido_em_utc"])))

    variants = tuple(record(base | (dict(tipo=enum(kind)) if kind else {}), followup,
                            discard=("fechamento",) if kind else ()) for kind in dict.fromkeys(FOLLOWUP.values()))
    fields = dict(id=RuleText, tipo=enum("BOS", "CHoCH", "ROMPIMENTO"),
                  direcao=enum("altista", "baixista"), tendencia_anterior=TREND,
                  ocorrido_em_utc="utc", confirmado_em_utc="utc", pivo=pivot_rule(period, confirmed=True, derived=derived),
                  acompanhamento=Rule(variants))
    if not derived:
        fields.update(limiar="number", atr_anterior="nonnegative")
    return seq(record(fields, event, discard=("fechamento",)), 5,
               lambda rows, cut: len({row["id"] for row in rows}) == len(rows) and
               [row["ocorrido_em_utc"] for row in rows] == sorted(row["ocorrido_em_utc"] for row in rows))


def price_volume(period, spot_aggression, *, derived=False):
    def causality(row, cut):
        direction = row["direcao"]
        observed = period_boundary(cut, period)
        names = ("SPRING", "SELLING CLIMAX") if direction == "altista" else ("UPTHRUST", "BUYING CLIMAX")
        return (row["tipo"] in names + (("POSSÍVEL ABSORÇÃO",) if spot_aggression else ())
                and row["pivo_referencia"]["tipo"] == ("fundo" if direction == "altista" else "topo")
                and epoch(row["observado_em_utc"]) == observed
                and epoch(row["ocorrido_em_utc"]) == period_boundary(observed, period, -1)
                and epoch(row["pivo_referencia"]["confirmado_em_utc"]) <= epoch(row["ocorrido_em_utc"]))

    items = seq(record(dict(tipo=enum("SPRING", "UPTHRUST", "SELLING CLIMAX", "BUYING CLIMAX", "POSSÍVEL ABSORÇÃO"),
                           direcao=enum("altista", "baixista"), estado=enum("HIPÓTESE"), ocorrido_em_utc="utc",
                           observado_em_utc="utc", pivo_referencia=pivot_rule(period, confirmed=True, derived=derived)),
                      causality, discard=("evidencia_favoravel", "evidencia_contraria", "invalidacao_por_fechamento")), 6,
               lambda rows, cut: len({(row["tipo"], row["direcao"]) for row in rows}) == len(rows))
    observations = record(dict(volume_relativo="nonnegative", amplitude_atr_anterior="nonnegative",
                               posicao_fechamento=nullable(Rule(bounded(0,1))),
                               delta_normalizado_base=nullable(Rule(bounded(-1,1))) if spot_aggression else "null"))
    insufficient = record(dict(estado=enum("DADOS INSUFICIENTES"), eventos=seq(items.shape[0], 0)))
    fields = dict(estado=enum("HIPÓTESE", "SEM PADRÃO"), eventos=items,
                  cobertura_agressao=enum("CONFIRMADO", "DADOS INSUFICIENTES"))
    if not derived:
        fields["observacoes"] = observations
    complete = record(fields,
                      lambda row, cut: bool(row["eventos"]) == (row["estado"] == "HIPÓTESE")
                      and (derived or row["cobertura_agressao"] == "CONFIRMADO" or row["observacoes"]["delta_normalizado_base"] is None)
                      and (spot_aggression or row["cobertura_agressao"] == "DADOS INSUFICIENTES"))
    return Rule((insufficient, complete))


def dynamic_levels(period):
    def check(row, cut):
        available = epoch(row["disponiveis_em_utc"])
        return (available == period_boundary(cut, period, -1)
                and max(epoch(row[k]["confirmado_em_utc"]) for k in ("topo", "fundo")) <= available
                and 0 < row["invalidacao_usd"] < row["suporte_inferior_usd"] == row["fundo"]["preco"]
                < row["suporte_superior_usd"] < row["resistencia_usd"] == row["topo"]["preco"]
                and isclose(row["suporte_superior_usd"], row["suporte_inferior_usd"] + 0.25*row["atr_anterior"],
                            rel_tol=1e-12)
                and isclose(row["invalidacao_usd"], row["suporte_inferior_usd"] - row["atr_anterior"], rel_tol=1e-12))

    return record(dict(resistencia_usd="positive", suporte_inferior_usd="positive",
                       suporte_superior_usd="positive", invalidacao_usd="positive", atr_anterior="positive",
                       topo=pivot_rule(period, "topo", confirmed=True),
                       fundo=pivot_rule(period, "fundo", confirmed=True),
                       disponiveis_em_utc="utc"), check)


def flow_window(period, count, *, futures=False):
    fields = dict(estado=enum("CONFIRMADO"), ancora_utc="utc", fim_utc="utc",
                  cvd_base="number", delta_normalizado=nullable(Rule(bounded(-1, 1))))
    if futures:
        fields.update(esperados="count", observados="count", cvd_cotacao="null")
    else:
        fields.update(periodo_fonte=enum(period), cvd_cotacao="number", cvd_base_por_hora="number")
    return record(fields, lambda row, cut: lagged_end(row, cut, period, "ancora_utc", "fim_utc", count)
                  and (not futures or row["esperados"] == row["observados"] == count))


def strength(period, count):
    return record(dict(estado=enum("CONFIRMADO"), periodo_fonte=enum(period), razao="positive", variacao_pct="number",
                       janela="count", inicio_referencia_utc="utc", inicio_candle_utc="utc", fim_candle_utc="utc",
                       retorno_ativo_pct="number", retorno_referencia_pct="number"),
                  lambda row, cut: row["janela"] == count and
                  lagged_end(row, cut, period, "inicio_candle_utc", "fim_candle_utc") and
                  epoch(row["inicio_referencia_utc"]) == period_boundary(epoch(row["inicio_candle_utc"]), period, -count))


def avwap(market, period, kind):
    def check(row, cut):
        start, known, end = map(lambda k: epoch(row[k]), ("anchor_start_utc", "known_at_utc", "fim_exclusivo_utc"))
        offset = PIVOT_WINGS + 1 if period == "4h" else 1
        return (start == period_boundary(start, period) < known <= end == period_boundary(cut, period)
                and known == period_boundary(start, period, offset)
                and row["id_ancora"] == f"{market}/{period}/{kind}/{start}/{known}"
                and row["candles_esperados"] == row["candles_validos"] == (end-start)//PERIODS[period]
                and row["candles_validos"] > 0)

    return record(dict(estado=enum("CALCULADO"), mercado=enum(market), fonte=enum(SPOT_KLINES), produto=enum("spot"),
                       periodo=enum(period), unidade_base=enum(market.split(":")[1][:-4]), unidade_cotacao=enum("USDT"),
                       tipo=enum(kind), id_ancora=RuleText, anchor_start_utc="utc", known_at_utc="utc",
                       fim_exclusivo_utc="utc", candles_esperados="count", candles_validos="count",
                       valor="positive", distancia_pct="number", inclinacao_pct_1bar=nullable(Rule("number")),
                       cruzamento=nullable(Rule(enum("ACIMA", "ABAIXO", "NENHUM")))),
                  check, discard=("motivo", "volume_base_total", "volume_cotacao_total",
                                  "fechamento_referencia", "estado_ruptura", "resolvido_em_utc"))


def venues(maximum=4):
    return seq(enum(*COINALYZE_VENUES), maximum,
               lambda rows, cut: rows == sorted(set(rows)))


def coinalyze_venues(row, selected):
    # The aggregate is keyed by the catalogue display name. Translate the
    # whole set or reject it; dropping a contributor would mislabel the value.
    names = row["exchanges"]
    if type(names) is not list or any(type(name) is not str for name in names) or names != sorted(set(names)):
        raise ValueError("COINALYZE_VENUES")
    venues = [COINALYZE_DISPLAY_NAMES.get(name, name) for name in names]
    if any(venue not in COINALYZE_VENUES for venue in venues) or len(set(venues)) != len(venues):
        raise ValueError("COINALYZE_VENUES")
    if selected is not None or names != venues:
        if type(selected) is not list or any(type(name) is not str for name in selected):
            raise ValueError("COINALYZE_PROVENANCE")
        for name, venue in zip(names, venues):
            if name not in selected or sum(COINALYZE_DISPLAY_NAMES.get(item, item) == venue for item in selected) != 1:
                raise ValueError("COINALYZE_PROVENANCE")
    return {**row, "exchanges": sorted(venues)}


def coinalyze_projection(key, value, document):
    asset = document["ativos"][key[2]]
    selected = asset.get("exchanges_selecionadas")
    if key[3] == "funding_historico_ponderado_diario" and type(value) is list:
        return [coinalyze_funding_share(coinalyze_venues(row, selected), asset, selected) for row in value]
    if key[3] in ("variacoes_oi", "cvd_futures_1h", "cvd_futures_4h"):
        return coinalyze_venues(value, selected)
    return value


def coinalyze_funding_share(row, asset, selected):
    field = "participacao_no_oi_observado_pct"
    excess = nextafter(100.0, inf)
    if row[field] != excess:
        return row
    history = asset.get("oi_historico_15m")
    if type(history) is not list or type(selected) is not list:
        raise ValueError("COINALYZE_OI_WITNESS")
    matches = [item for item in history if item["fim_exclusivo_utc"] == row["fim_exclusivo_utc"]]
    if len(matches) != 1:
        raise ValueError("COINALYZE_OI_WITNESS")
    witness = coinalyze_venues(matches[0], selected)
    total, weight = witness["oi_usd"], row["oi_elegivel_usd"]
    # The source uses these exact operands. Matching venues alone cannot
    # establish that the published weight covered all observed open interest.
    if (witness["exchanges"] != row["exchanges"] or type(total) not in (int, float)
            or type(weight) not in (int, float) or not isfinite(total) or total <= 0
            or total != weight or 100 * weight / total != excess):
        raise ValueError("COINALYZE_OI_WITNESS")
    return {**row, field: 100.0}


def sampled_funding():
    return record(dict(fim_exclusivo_utc="utc", valor_pct_8h_estimado="number", exchanges=venues(), oi_elegivel_usd="positive",
                       participacao_no_oi_observado_pct=bounded(0, 100), escopo=enum("AMOSTRA DE PERPÉTUOS"),
                       representatividade=enum("MINORIA DO OI OBSERVADO", "MAIORIA DO OI OBSERVADO")),
                  lambda row, cut: epoch(row["fim_exclusivo_utc"]) % 86400 == 0 and bool(row["exchanges"]) and
                  (row["participacao_no_oi_observado_pct"] <= 50) ==
                  (row["representatividade"] == "MINORIA DO OI OBSERVADO"), discard=("exclusoes",))


def sampled_observations(fields, size):
    def check(rows, cut):
        end = period_boundary(cut, "15m")
        stamps = [epoch(row["fim_exclusivo_utc"]) for row in rows]
        return (bool(rows) and stamps == sorted(set(stamps)) and stamps[-1] == end
                and all(stamp % 900 == 0 and end - 8*86400 < stamp
                        for stamp in stamps) and all(row["exchanges"] for row in rows))

    return seq(record(dict(fim_exclusivo_utc="utc", exchanges=venues(), **fields)), size, check)


RuleText = "identifier"


def specifications():
    """Exact new grant paths. Origin is an implementation reference, not a new license."""
    for market in MARKETS:
        source = "Bitstamp Spot" if market == BITSTAMP else "Binance Spot"
        root = (DOCUMENT, "mercados", market)
        for period in REPORT_PERIODS:
            path = (*root, "periodos", period)
            for indicator in ("rsi14", "macd"):
                yield (*path, "divergencias", indicator), source, "divergence.find_divergences", "status, count, quote price and indicator", divergences(market, period, indicator)
            swing = (*path, "estrutura", "estrutura_pivos")
            yield (*swing, "eventos"), source, "structure.swing_structure", "record[]; quote price", breakouts(market, period)
            for label, kind in (("resistencia", "topo"), ("suporte", "fundo")):
                yield (*swing, label), source, "structure.swing_structure", "quote price", pivot_rule(period, kind, confirmed=True)
            yield (*path, "estrutura", "triangulo"), source, "analysis.market_structure", "quote price", record(
                dict(linha_superior="number", linha_inferior="number", fechamento=enum("acima", "abaixo", "dentro")),
                lambda row, cut: row["linha_inferior"] < row["linha_superior"])
            yield (*path, "preco_volume"), source, "price_volume.price_volume", "status, hypotheses and ratios", price_volume(period, market != BITSTAMP)
            if market != BITSTAMP:
                for slot, kind in SLOTS.get(period, {}).items():
                    yield (*path, "avwap", "slots", slot), source, "avwap.anchored_slots", "USDT and percent", avwap(market, period, kind)
            if market == BITSTAMP and period == "1h":
                yield (*path, "estrutura", "niveis_dinamicos"), source, "report.dynamic_levels", "USD", dynamic_levels(period)
        if market != BITSTAMP:
            for name, (period, count) in WINDOWS.items():
                yield (*root, "fluxo_cvd", "janelas", name), source, "flow.flow_report", "base asset / USDT / ratio", flow_window(period, count)
            if market != BENCHMARK:
                for ref in (BENCHMARK, "BINANCE:ETHUSDT"):
                    if ref == market:
                        continue
                    for name, (period, count) in HORIZONS.items():
                        yield (*root, "forca_relativa", "janelas", ref, name), source, "strength.windows_against", "ratio / percent", strength(period, count)
    ranking = record(dict(mercado=enum("BINANCE:ETHUSDT", "BINANCE:PENDLEUSDT", "BINANCE:FETUSDT"),
                          variacao_relativa_pct="number", retorno_absoluto_pct="number", fim_utc="utc"),
                     lambda row, cut: epoch(row["fim_utc"]) == period_boundary(cut, "1h"))
    yield (DOCUMENT, "ranking_altcoins", "ativos"), "Binance Spot", "report._build_report_core", "percent", seq(
        ranking, 3, lambda rows, cut: len({r["mercado"] for r in rows}) == len(rows) and
        [r["variacao_relativa_pct"] for r in rows] == sorted((r["variacao_relativa_pct"] for r in rows), reverse=True))
    for scope in P04_SCOPES:
        yield (DOCUMENT, "analitica_p04_entrega", "estado_por_escopo", scope), "Metadados do motor", "report.p04_metadata", "status", enum("HABILITADO", "NAO_HABILITADO")
    for module, periods in (("tecnico_principal", 5), ("tecnico_intradiario", 3), ("tecnico_mensal", 1)):
        expected = len(MARKETS) * periods
        yield (DOCUMENT, "cobertura_modulos", module, "atualizados"), "Bitstamp Spot + Binance Spot", "report._build_report_core", "series", Rule("count", lambda n, cut, expected=expected: n <= expected)
        yield (DOCUMENT, "cobertura_modulos", module, "esperados"), "Bitstamp Spot + Binance Spot", "report._build_report_core", "series", Rule("count", lambda n, cut, expected=expected: n == expected)
    for asset in ASSETS:
        root = ("coinalyze.json", "ativos", asset)
        yield (*root, "funding_historico_ponderado_diario"), "Coinalyze", "coinalyze_aggregate.funding_history", "% per estimated 8h / USD / venues", seq(
            sampled_funding(), 90, lambda rows, cut: bool(rows) and len({row["fim_exclusivo_utc"] for row in rows}) == len(rows)
            and [row["fim_exclusivo_utc"] for row in rows] == sorted(row["fim_exclusivo_utc"] for row in rows))
        for hours in (1, 4, 24, 168):
            fields = dict(exchanges=venues(), fim_exclusivo_utc="utc", variacao_pct="number")
            yield (*root, "variacoes_oi", f"{hours}h"), "Coinalyze", "coinalyze_aggregate.oi_changes", "percent USD notional", record(
                fields, lambda row, cut: bool(row["exchanges"]) and epoch(row["fim_exclusivo_utc"]) == period_boundary(cut, "15m"))
        for hours in (1, 4):
            fields = dict(delta_base="number", ancora_utc="utc", fim_exclusivo_utc="utc", exchanges=venues())
            yield (*root, f"cvd_futures_{hours}h"), "Coinalyze", "coinalyze_aggregate.cvd_window", asset, record(
                fields, lambda row, cut, hours=hours: bool(row["exchanges"]) and
                lagged_end(row, cut, "15m", "ancora_utc", "fim_exclusivo_utc", hours*4))
        yield (*root, "liquidacoes_15m"), "Coinalyze", "coinalyze_aggregate.flow_history", "USD 15m; sampled notional", sampled_observations(
            dict(longs_usd="nonnegative", shorts_usd="nonnegative"), 768)
        yield (*root, "oi_historico_15m"), "Coinalyze", "coinalyze_aggregate.describe_asset", "USD notional 15m", sampled_observations(
            dict(oi_usd="nonnegative"), 768)
        root = ("kraken.json", "mercados", SYMBOLS[asset])
        for name, (period, count) in WINDOWS.items():
            yield (*root, "fluxo_cvd", "janelas", name), "Kraken Futures", "kraken.cvd_window", asset, flow_window(period if name != "24h" else "5m", count if name != "24h" else 288, futures=True)
        for name, count in (("15m", 1), ("1h", 4), ("4h", 16), ("24h", 96), ("7d", 672)):
            yield (*root, "open_interest", "variacoes", name), "Kraken Futures", "kraken.open_interest_variations", "base asset percent", record(
                dict(estado=enum("CONFIRMADO"), inicio_utc="utc", fim_utc="utc", base_pct="number", cotacao_pct="null"),
                lambda row, cut, count=count: lagged_end(row, cut, "15m", "inicio_utc", "fim_utc", count))
        for name, count in (("15m", 3), ("1h", 12), ("4h", 48), ("24h", 288)):
            yield (*root, "liquidacoes", "janelas", name), "Kraken Futures", "kraken.liquidation_sides", asset, record(
                dict(estado=enum("CONFIRMADO"), ancora_utc="utc", fim_utc="utc", esperados="count", observados="count",
                     volume_base="nonnegative", longs_base="nonnegative", shorts_base="nonnegative",
                     estado_lado=enum("CONFIRMADO")),
                lambda row, cut, count=count: lagged_end(row, cut, "5m", "ancora_utc", "fim_utc", count)
                and row["esperados"] == row["observados"] == count
                and isclose(row["longs_base"] + row["shorts_base"],row["volume_base"],rel_tol=1e-6,abs_tol=1e-12),
                discard=("fonte_lado",))


SPECS = {key: (source, origin, units, rule) for key, source, origin, units, rule in specifications()}


def derived_specifications():
    for market in MARKETS:
        for period in REPORT_PERIODS:
            root = (DOCUMENT, "mercados", market, "periodos", period)
            swing = (*root, "estrutura", "estrutura_pivos")
            for indicator in ("rsi14", "macd"):
                yield (*root, SIGNALS, "divergencias_" + indicator), (*root, "divergencias", indicator), (
                    divergences(market, period, indicator, derived=True), "prioritaria")
            yield (*root, SIGNALS, "rompimentos"), (*swing, "eventos"), (breakouts(market, period, derived=True), "prioritaria")
            yield (*root, SIGNALS, "preco_volume"), (*root, "preco_volume"), (
                price_volume(period, market != BITSTAMP, derived=True), "prioritaria")
            for label, kind in (("suporte", "fundo"), ("resistencia", "topo")):
                yield (*root, SIGNALS, label), (*swing, label), (
                    pivot_rule(period, kind, confirmed=True, derived=True), "condicional")
            if market == BITSTAMP and period == "1h":
                def available(row, cut):
                    stamp = epoch(row["disponiveis_em_utc"])
                    return (stamp == period_boundary(cut, "1h", -1) and
                            all(epoch(row[name]["confirmado_em_utc"]) <= stamp for name in ("topo", "fundo")))

                yield (*root, SIGNALS, "niveis_dinamicos"), (*root, "estrutura", "niveis_dinamicos"), (
                    record(dict(topo=pivot_rule(period, "topo", confirmed=True, derived=True),
                                fundo=pivot_rule(period, "fundo", confirmed=True, derived=True),
                                disponiveis_em_utc="utc"), available), "condicional")


DERIVED_SPECS = {path: (origin, rule, group) for path, origin, (rule, group) in derived_specifications()}
WITHHELD_ORIGINS = frozenset(origin for origin, _, _ in DERIVED_SPECS.values()) | {
    key for key, (_, origin, _, _) in SPECS.items()
    if origin in ("coinalyze_aggregate.flow_history", "coinalyze_aggregate.describe_asset")}


def derived_shape(spec, value):
    """Copy only the target allowlist from a fully validated source value."""
    shape = spec.shape if isinstance(spec, Rule) else spec
    if type(shape) is dict:
        return {name: derived_shape(child, value[name]) for name, child in shape.items()}
    if type(shape) is list:
        return [derived_shape(shape[0], item) for item in value]
    if type(shape) is tuple and isinstance(shape[0], Rule):
        # Both unions are disjoint by their already validated source keys.
        cases = [rule for rule in shape if rule.shape.keys() <= value.keys()]
        return derived_shape(max(cases, key=lambda rule: len(rule.shape)), value)
    return value


def select_derived(key, value, cut, *, document=None, reader=False):
    origin, rule, _ = DERIVED_SPECS[key]
    try:
        if not reader:
            source = select(origin, value, cut, document=document)
            if source is ABSENT:
                return ABSENT
            value = derived_shape(rule, source)
        return _project(rule, value, cut, True)
    except (ValueError, TypeError, OverflowError, KeyError, AttributeError, OSError):
        return ABSENT


def source_valid(key, document, cut):
    """Check metadata from the manifested parent before projecting any row."""
    if type(document) is not dict:
        return False
    if key[0] == "coinalyze.json":
        specimen = document.get("ativos", {}).get(key[2], {})
        return (document.get("fonte") == "Coinalyze" and document.get("referencia_utc") == utc_text(cut)
                and specimen.get("escopo") == "AMOSTRA DE PERPÉTUOS")
    if key[0] == "kraken.json":
        specimen = document.get("mercados", {}).get(key[2], {})
        flow = specimen.get("fluxo_cvd", {})
        return (document.get("rede") == "Kraken Futures" and document.get("referencia_utc") == utc_text(cut)
                and specimen.get("mercado") == "KRAKEN-FUTURES:" + key[2]
                and specimen.get("produto") == "perpetuo_linear_usd"
                and SYMBOLS.get(specimen.get("ativo_base")) == key[2] and specimen.get("unidade_cotacao") == "USD"
                and flow.get("mercado") == specimen["mercado"] and flow.get("produto") == specimen["produto"]
                and flow.get("unidade_base") == specimen["ativo_base"] and flow.get("unidade_cotacao") == "USD")
    if key[1] != "mercados":
        if key[1] == "analitica_p04_entrega":
            p04 = document.get(key[1], {})
            states = p04.get("estado_por_escopo", {})
            scopes = p04.get("escopos")
            return (p04.get("versao") == "p04_private_v1" and p04.get("referencia_utc") == utc_text(cut)
                    and type(scopes) is list and scopes == [k for k in P04_SCOPES if k in scopes]
                    and ("portfolio_diagnostic" not in scopes or "binance_analytics" in scopes)
                    and states == {k: "HABILITADO" if k in scopes else "NAO_HABILITADO" for k in P04_SCOPES})
        if key[1] == "cobertura_modulos":
            counts = document.get(key[1], {}).get(key[2], {})
            return (type(counts.get("atualizados")) is int and type(counts.get("esperados")) is int
                    and 0 <= counts["atualizados"] <= counts["esperados"])
        return True
    market = document.get("mercados", {}).get(key[2], {})
    expected_source = BITSTAMP_OHLC if key[2] == BITSTAMP else SPOT_KLINES
    if market.get("produto") != "spot" or market.get("fonte_ohlcv") != expected_source:
        return False
    if key[3] == "fluxo_cvd":
        flow = market.get("fluxo_cvd", {})
        return (flow.get("mercado") == key[2] and flow.get("produto") == "spot"
                and flow.get("fonte") == market.get("fonte_ohlcv") == SPOT_KLINES
                and flow.get("unidade_base") == key[2].split(":")[1][:-4]
                and flow.get("unidade_cotacao") == "USDT" and flow.get("referencia_utc") == utc_text(cut))
    if key[3] == "periodos":
        row = market.get("periodos", {}).get(key[4], {})
        wings = document.get("configuracao", {}).get("lados_pivo")
        return (row.get("situacao") == "atualizado" and row.get("qualidade_dados") == "CONFIRMADO"
                and type(wings) is int and wings == PIVOT_WINGS
                and row.get("inicio_fechado_esperado_utc") == utc_text(period_boundary(cut, key[4], -1)))
    if key[3] == "forca_relativa":
        ref = document["mercados"].get(key[5], {})
        return ref.get("produto") == "spot" and ref.get("fonte_ohlcv") == SPOT_KLINES
    return True


def select(key, value, cut, *, document=None, reader=False):
    try:
        if not reader and not source_valid(key, document, cut):
            return ABSENT
        if not reader and key[0] == "coinalyze.json":
            value = coinalyze_projection(key, value, document)
        return _project(SPECS[key][3], value, cut, reader)
    except (ValueError, TypeError, OverflowError, KeyError, AttributeError, OSError):
        return ABSENT
