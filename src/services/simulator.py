from __future__ import annotations

from typing import Final

import numpy as np
import pandas as pd

from src.core.logging import get_logger
from src.core.types import ScenarioId
from src.db.repository import DataRepository
from src.services.dto import (
    SimulationBaseline,
    SimulationLevers,
    SimulationResult,
)
from src.services.simulator_bridge import (
    compute_simulation_impact_bridge,
    resolve_dynamic_band_and_breakeven,
    simulate_quick_what_if,
)

__all__ = [
    "PROFIT_CURVE_DELTAS",
    "query_family_elasticity",
    "simulate",
    "simulate_quick_what_if",
]

logger = get_logger(__name__)

PROFIT_CURVE_DELTAS: Final[np.ndarray] = np.round(np.linspace(-0.25, 0.25, 101), 4)


def _evaluate_waterfall_arrays(
    baseline: SimulationBaseline,
    *,
    delta_price_pct: np.ndarray,
    delta_discount_pp: np.ndarray,
    delta_commission_pp: np.ndarray,
    delta_cogs_pct: np.ndarray,
    apply_elasticity: bool,
    beta: float,
    volume_override: np.ndarray | None = None,
) -> dict[str, np.ndarray]:
    """Avalia vetorizadamente o Waterfall completo de margem para arrays de alavancas."""
    r_p = np.maximum(1.0 + delta_price_pct, 0.05)
    d_1 = np.clip(baseline.discount_rate_0 + delta_discount_pp, 0.0, 0.50)
    c_1 = np.clip(baseline.commission_rate_0 + delta_commission_pp, 0.0, 0.25)

    denom = max(1.0 - baseline.discount_rate_0, 0.01)
    net_price_ratio = np.maximum(r_p * (1.0 - d_1) / denom, 0.05)

    if volume_override is not None:
        q_ratio = np.maximum(volume_override, 0.01)
    elif apply_elasticity:
        q_ratio = np.maximum(np.power(net_price_ratio, beta), 0.01)
    else:
        q_ratio = np.ones_like(r_p, dtype=np.float64)

    gross_1 = baseline.gross_revenue_0 * q_ratio * r_p
    disc_1 = gross_1 * d_1
    net_price_rev_1 = gross_1 - disc_1
    tax_1 = net_price_rev_1 * baseline.tax_rate_eff
    net_rev_1 = net_price_rev_1 - tax_1
    cogs_1 = baseline.cogs_0 * q_ratio * (1.0 + delta_cogs_pct)
    comm_1 = net_price_rev_1 * c_1
    freight_1 = baseline.freight_0 * q_ratio
    margin_1 = net_rev_1 - cogs_1 - comm_1 - freight_1

    return {
        "q_ratio": q_ratio,
        "net_price_ratio": net_price_ratio,
        "d_1": d_1,
        "c_1": c_1,
        "gross_1": gross_1,
        "disc_1": disc_1,
        "net_price_rev_1": net_price_rev_1,
        "tax_1": tax_1,
        "net_rev_1": net_rev_1,
        "cogs_1": cogs_1,
        "comm_1": comm_1,
        "freight_1": freight_1,
        "margin_1": margin_1,
    }


def _compute_profit_curve(
    baseline: SimulationBaseline,
    levers: SimulationLevers,
    *,
    beta: float,
) -> tuple[pd.DataFrame, float, float]:
    """Avalia a curva Lucro x Preço em 41 pontos [-25%, +25%] e identifica o ótimo."""
    n_pts = len(PROFIT_CURVE_DELTAS)
    res = _evaluate_waterfall_arrays(
        baseline,
        delta_price_pct=PROFIT_CURVE_DELTAS,
        delta_discount_pp=np.full(n_pts, levers.delta_discount_pp, dtype=np.float64),
        delta_commission_pp=np.full(n_pts, levers.delta_commission_pp, dtype=np.float64),
        delta_cogs_pct=np.full(n_pts, levers.delta_cogs_pct, dtype=np.float64),
        apply_elasticity=levers.apply_elasticity,
        beta=beta,
    )
    gross = res["gross_1"]
    margin = res["margin_1"]
    margin_pct = np.divide(margin, gross, out=np.zeros_like(margin, dtype=float), where=gross > 0.0) * 100.0

    curve_df = pd.DataFrame(
        {
            "delta_price_pct": PROFIT_CURVE_DELTAS,
            "price_change_label_pct": np.round(PROFIT_CURVE_DELTAS * 100.0, 2),
            "volume_ratio": np.round(res["q_ratio"], 4),
            "gross_revenue": np.round(gross, 2),
            "contribution_margin": np.round(margin, 2),
            "margin_pct": np.round(margin_pct, 2),
        }
    )
    best_idx = int(np.argmax(margin))
    return (
        curve_df,
        float(PROFIT_CURVE_DELTAS[best_idx]),
        round(float(margin[best_idx]), 2),
    )


def _compute_tornado_sensitivity(
    baseline: SimulationBaseline,
    *,
    margin_0: float,
    apply_elasticity: bool,
    beta: float,
) -> pd.DataFrame:
    """Calcula impacto individual (±) na margem de contribuição para os 5 drivers do Tornado."""
    dp = np.array([-0.05, 0.05, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0], dtype=np.float64)
    dd = np.array([0.0, 0.0, -0.02, 0.02, 0.0, 0.0, 0.0, 0.0], dtype=np.float64)
    dcogs = np.array([0.0, 0.0, 0.0, 0.0, -0.05, 0.05, 0.0, 0.0], dtype=np.float64)
    dcomm = np.array([0.0, 0.0, 0.0, 0.0, 0.0, 0.0, -0.01, 0.01], dtype=np.float64)

    res = _evaluate_waterfall_arrays(
        baseline,
        delta_price_pct=dp,
        delta_discount_pp=dd,
        delta_commission_pp=dcomm,
        delta_cogs_pct=dcogs,
        apply_elasticity=apply_elasticity,
        beta=beta,
    )
    deltas = res["margin_1"] - margin_0

    vol_res = _evaluate_waterfall_arrays(
        baseline,
        delta_price_pct=np.zeros(2, dtype=np.float64),
        delta_discount_pp=np.zeros(2, dtype=np.float64),
        delta_commission_pp=np.zeros(2, dtype=np.float64),
        delta_cogs_pct=np.zeros(2, dtype=np.float64),
        apply_elasticity=False,
        beta=beta,
        volume_override=np.array([0.95, 1.05], dtype=np.float64),
    )
    vol_deltas = vol_res["margin_1"] - margin_0

    raw_drivers = [
        ("Preço (±5%)", float(deltas[0]), "-5% preço", float(deltas[1]), "+5% preço"),
        ("Desconto (±2 p.p.)", float(deltas[2]), "-2 p.p. desc.", float(deltas[3]), "+2 p.p. desc."),
        ("Custo / CMV (±5%)", float(deltas[4]), "-5% CMV", float(deltas[5]), "+5% CMV"),
        ("Comissão (±1 p.p.)", float(deltas[6]), "-1 p.p. comiss.", float(deltas[7]), "+1 p.p. comiss."),
        ("Volume (±5%)", float(vol_deltas[0]), "-5% vol.", float(vol_deltas[1]), "+5% vol."),
    ]
    rows: list[dict[str, object]] = []
    for driver, d_a, lbl_a, d_b, lbl_b in raw_drivers:
        if d_a <= d_b:
            low_val, adv_lbl, high_val, fav_lbl = d_a, lbl_a, d_b, lbl_b
        else:
            low_val, adv_lbl, high_val, fav_lbl = d_b, lbl_b, d_a, lbl_a
        rows.append(
            {
                "driver": driver,
                "low_delta_brl": low_val,
                "high_delta_brl": high_val,
                "adverse_label": adv_lbl,
                "favorable_label": fav_lbl,
            }
        )
    tornado_df = pd.DataFrame(rows)
    tornado_df["low_delta_brl"] = tornado_df["low_delta_brl"].round(2)
    tornado_df["high_delta_brl"] = tornado_df["high_delta_brl"].round(2)
    tornado_df["swing_brl"] = (tornado_df["high_delta_brl"] - tornado_df["low_delta_brl"]).abs().round(2)
    return tornado_df.sort_values("swing_brl", ascending=False).reset_index(drop=True)


def simulate(
    baseline: SimulationBaseline,
    levers: SimulationLevers,
) -> SimulationResult:
    """Executa simulação What-If pura com Waterfall, Breakeven, Curva Lucro x Preço e Tornado."""
    beta = (
        float(levers.beta_override) if levers.beta_override is not None else float(baseline.beta_elasticity)
    )

    base_arr = _evaluate_waterfall_arrays(
        baseline,
        delta_price_pct=np.array([0.0]),
        delta_discount_pp=np.array([0.0]),
        delta_commission_pp=np.array([0.0]),
        delta_cogs_pct=np.array([0.0]),
        apply_elasticity=False,
        beta=beta,
    )
    sim_arr = _evaluate_waterfall_arrays(
        baseline,
        delta_price_pct=np.array([levers.delta_price_pct]),
        delta_discount_pp=np.array([levers.delta_discount_pp]),
        delta_commission_pp=np.array([levers.delta_commission_pp]),
        delta_cogs_pct=np.array([levers.delta_cogs_pct]),
        apply_elasticity=levers.apply_elasticity,
        beta=beta,
    )

    gross_0 = float(base_arr["gross_1"][0])
    gross_1 = float(sim_arr["gross_1"][0])
    margin_0 = float(base_arr["margin_1"][0])
    margin_1 = float(sim_arr["margin_1"][0])
    q_ratio = float(sim_arr["q_ratio"][0])
    units_1 = float(baseline.units_0 * q_ratio)
    unit_margin_1 = margin_1 / units_1 if units_1 > 0.0 else 0.0
    margin_delta = margin_1 - margin_0

    if gross_0 <= 0.0:
        breakeven_pct: float | None = None
        verdict = "Sem Receita Baseline"
    elif unit_margin_1 <= 0.0:
        breakeven_pct = None
        verdict = "Destruição de Margem Unitária Negativa"
    else:
        breakeven_pct = round(((margin_0 / (unit_margin_1 * baseline.units_0)) - 1.0) * 100.0, 2)
        if abs(margin_delta) < 1e-4:
            verdict = "Neutro (Baseline)"
        elif margin_delta > 0.0:
            verdict = "Ganho de Margem Projetado"
        else:
            verdict = "Erosão de Margem Projetada"

    curve_df, opt_dp, opt_margin = _compute_profit_curve(baseline, levers, beta=beta)
    eff_low, eff_high, band_opt_dp, is_out, be_price_dp = resolve_dynamic_band_and_breakeven(
        curve_df,
        discount_rate_0=baseline.discount_rate_0,
        discount_rate_1=float(sim_arr["d_1"][0]),
        band_low_change_pct=levers.band_low_change_pct,
        band_high_change_pct=levers.band_high_change_pct,
        delta_price_pct=levers.delta_price_pct,
        margin_0=margin_0,
    )
    tornado_df = _compute_tornado_sensitivity(
        baseline, margin_0=margin_0, apply_elasticity=levers.apply_elasticity, beta=beta
    )
    seq = _evaluate_waterfall_arrays(
        baseline,
        delta_price_pct=np.full(4, levers.delta_price_pct, dtype=np.float64),
        delta_discount_pp=np.array(
            [0.0, levers.delta_discount_pp, levers.delta_discount_pp, levers.delta_discount_pp]
        ),
        delta_commission_pp=np.array([0.0, 0.0, 0.0, levers.delta_commission_pp]),
        delta_cogs_pct=np.array([0.0, 0.0, levers.delta_cogs_pct, levers.delta_cogs_pct]),
        apply_elasticity=False,
        beta=beta,
        volume_override=np.ones(4, dtype=np.float64),
    )["margin_1"]
    impact_bridge_df = compute_simulation_impact_bridge(
        margin_0=margin_0,
        m_price=float(seq[0]),
        m_disc=float(seq[1]),
        m_cogs=float(seq[2]),
        m_comm=float(seq[3]),
        margin_1=margin_1,
    )

    return SimulationResult(
        units_0=baseline.units_0,
        units_1=round(units_1, 2),
        volume_ratio=round(q_ratio, 6),
        projected_volume_change_pct=round((q_ratio - 1.0) * 100.0, 2),
        net_price_ratio=round(float(sim_arr["net_price_ratio"][0]), 6),
        effective_discount_rate=round(float(sim_arr["d_1"][0]), 6),
        effective_commission_rate=round(float(sim_arr["c_1"][0]), 6),
        gross_revenue_0=round(gross_0, 2),
        gross_revenue_1=round(gross_1, 2),
        discount_amount_0=round(float(base_arr["disc_1"][0]), 2),
        discount_amount_1=round(float(sim_arr["disc_1"][0]), 2),
        net_price_revenue_0=round(float(base_arr["net_price_rev_1"][0]), 2),
        net_price_revenue_1=round(float(sim_arr["net_price_rev_1"][0]), 2),
        tax_amount_0=round(float(base_arr["tax_1"][0]), 2),
        tax_amount_1=round(float(sim_arr["tax_1"][0]), 2),
        net_revenue_0=round(float(base_arr["net_rev_1"][0]), 2),
        net_revenue_1=round(float(sim_arr["net_rev_1"][0]), 2),
        cogs_0=round(float(base_arr["cogs_1"][0]), 2),
        cogs_1=round(float(sim_arr["cogs_1"][0]), 2),
        commission_amount_0=round(float(base_arr["comm_1"][0]), 2),
        commission_amount_1=round(float(sim_arr["comm_1"][0]), 2),
        freight_0=round(float(base_arr["freight_1"][0]), 2),
        freight_1=round(float(sim_arr["freight_1"][0]), 2),
        contribution_margin_0=round(margin_0, 2),
        contribution_margin_1=round(margin_1, 2),
        margin_pct_0=round((margin_0 / gross_0 * 100.0), 2) if gross_0 > 0.0 else 0.0,
        margin_pct_1=round((margin_1 / gross_1 * 100.0), 2) if gross_1 > 0.0 else 0.0,
        margin_delta_brl=round(margin_delta, 2),
        revenue_delta_brl=round(gross_1 - gross_0, 2),
        unit_margin_1=round(unit_margin_1, 4),
        breakeven_volume_change_pct=breakeven_pct,
        verdict=verdict,
        optimal_price_change_pct=opt_dp,
        optimal_margin_brl=opt_margin,
        band_constrained_optimal_pct=band_opt_dp,
        effective_band_low_pct=eff_low,
        effective_band_high_pct=eff_high,
        margin_breakeven_price_pct=be_price_dp,
        is_outside_band=is_out,
        profit_curve_df=curve_df,
        tornado_df=tornado_df,
        impact_bridge_df=impact_bridge_df,
    )


def query_family_elasticity(repo: DataRepository, scenario_id: ScenarioId) -> pd.DataFrame:
    """Consulta elasticidade-preço real por família em `gold.mart_price_elasticity`."""
    sql = """
    SELECT
        family,
        beta_hat,
        ci_95_low,
        ci_95_high,
        optimal_price_change_pct,
        elasticity_classification,
        prescription_text
    FROM gold.mart_price_elasticity
    WHERE scenario_id = ?
    ORDER BY family ASC
    """
    try:
        return repo.query(sql, params=[scenario_id])
    except Exception as exc:
        logger.warning("mart_price_elasticity indisponível para %s: %s", scenario_id, exc)
        return pd.DataFrame()
