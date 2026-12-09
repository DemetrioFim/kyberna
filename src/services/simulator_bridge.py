from __future__ import annotations

import numpy as np
import pandas as pd

from src.services.dto import ExecutiveKpisDTO


def resolve_dynamic_band_and_breakeven(
    curve_df: pd.DataFrame,
    *,
    discount_rate_0: float,
    discount_rate_1: float,
    band_low_change_pct: float,
    band_high_change_pct: float,
    delta_price_pct: float,
    margin_0: float,
) -> tuple[float, float, float, bool, float | None]:
    """Converte a banda líquida [P25-P75] para preço de tabela e calcula repasse mínimo."""
    factor = max(1.0 - discount_rate_0, 0.05) / max(1.0 - discount_rate_1, 0.05)
    eff_low = round((1.0 + band_low_change_pct) * factor - 1.0, 4)
    eff_high = round((1.0 + band_high_change_pct) * factor - 1.0, 4)
    if eff_low > eff_high:
        eff_low, eff_high = eff_high, eff_low

    deltas = curve_df["delta_price_pct"].to_numpy(dtype=np.float64)
    margins = curve_df["contribution_margin"].to_numpy(dtype=np.float64)

    band_mask = (deltas >= eff_low - 1e-6) & (deltas <= eff_high + 1e-6)
    band_sub = curve_df.loc[band_mask] if bool(band_mask.any()) else curve_df
    band_best_pos = int(np.argmax(band_sub["contribution_margin"].to_numpy(dtype=np.float64)))
    band_opt_dp = float(band_sub["delta_price_pct"].iloc[band_best_pos])
    is_out = bool(delta_price_pct < eff_low - 1e-6 or delta_price_pct > eff_high + 1e-6)

    zero_idx = int(np.argmin(np.abs(deltas)))
    margin_at_zero = float(margins[zero_idx])
    breakeven_price: float | None = None
    if margin_at_zero < margin_0 - 1e-2:
        above_mask = margins >= margin_0 - 1e-2
        if bool(above_mask.any()):
            cand_deltas = deltas[above_mask]
            breakeven_price = float(cand_deltas[int(np.argmin(np.abs(cand_deltas)))])

    return eff_low, eff_high, band_opt_dp, is_out, breakeven_price


def simulate_quick_what_if(
    kpis: ExecutiveKpisDTO,
    *,
    price_change_pct: float = 0.0,
    discount_change_pp: float = 0.0,
    commission_or_cost_change_pct: float = 0.0,
    elasticity: float = -1.2,
) -> dict[str, float]:
    """Simula rapidamente o impacto de 3 alavancas no lucro líquido e calcula breakeven."""
    gross_0 = kpis.gross_revenue
    if gross_0 <= 0 or (
        price_change_pct == 0.0 and discount_change_pp == 0.0 and commission_or_cost_change_pct == 0.0
    ):
        return {
            "simulated_revenue_brl": round(gross_0, 2),
            "simulated_margin_brl": round(kpis.contribution_margin, 2),
            "simulated_margin_pct": round(kpis.contribution_margin / gross_0 * 100.0, 2)
            if gross_0 > 0
            else 0.0,
            "margin_delta_brl": 0.0,
            "breakeven_volume_pct": 0.0,
            "estimated_volume_pct": 0.0,
        }

    disc_0 = kpis.discount_amount / gross_0 if gross_0 > 0 else 0.0
    disc_1 = min(max(disc_0 + discount_change_pp / 100.0, 0.0), 0.50)
    price_factor = 1.0 + price_change_pct / 100.0
    net_price_ratio = max(price_factor * (1.0 - disc_1) / max(1.0 - disc_0, 0.01), 0.05)

    vol_factor = max(net_price_ratio**elasticity, 0.05)
    estimated_vol_pct = round((vol_factor - 1.0) * 100.0, 1)

    gross_1 = gross_0 * vol_factor * price_factor
    net_price_rev_1 = gross_1 * (1.0 - disc_1)
    tax_rate = kpis.tax_amount / kpis.net_price_revenue if kpis.net_price_revenue > 0 else 0.174
    net_rev_1 = net_price_rev_1 * (1.0 - tax_rate)

    cogs_factor = 1.0 + commission_or_cost_change_pct / 100.0
    cogs_1 = kpis.cogs * vol_factor * cogs_factor
    comm_rate = kpis.commission_amount / kpis.net_price_revenue if kpis.net_price_revenue > 0 else 0.05
    comm_1 = net_price_rev_1 * comm_rate
    freight_1 = kpis.freight_amount * vol_factor

    margin_1 = net_rev_1 - cogs_1 - comm_1 - freight_1
    margin_pct_1 = round(margin_1 / gross_1 * 100.0, 2) if gross_1 > 0 else 0.0
    margin_delta = round(margin_1 - kpis.contribution_margin, 2)

    margin_at_base_vol = margin_1 / vol_factor
    breakeven_vol = (
        round(((kpis.contribution_margin / margin_at_base_vol) - 1.0) * 100.0, 1)
        if (margin_at_base_vol > 0 and kpis.contribution_margin > 0)
        else 999.0
    )

    return {
        "simulated_revenue_brl": round(gross_1, 2),
        "simulated_margin_brl": round(margin_1, 2),
        "simulated_margin_pct": margin_pct_1,
        "margin_delta_brl": margin_delta,
        "breakeven_volume_pct": breakeven_vol,
        "estimated_volume_pct": estimated_vol_pct,
    }


def compute_simulation_impact_bridge(
    *,
    margin_0: float,
    m_price: float,
    m_disc: float,
    m_cogs: float,
    m_comm: float,
    margin_1: float,
) -> pd.DataFrame:
    """Decompõe exatamente a variação de margem simulada por alavanca + efeito volume (β)."""
    e_price = round(m_price - margin_0, 2)
    e_disc = round(m_disc - m_price, 2)
    e_cogs = round(m_cogs - m_disc, 2)
    e_comm = round(m_comm - m_cogs, 2)
    # Fecha ao centavo com margin_1 - margin_0
    e_vol = round((margin_1 - margin_0) - (e_price + e_disc + e_cogs + e_comm), 2)

    rows = [
        {"step_key": "base", "label": "Margem<br>Base", "amount": round(margin_0, 2), "measure": "absolute"},
        {"step_key": "price", "label": "Efeito<br>Preço", "amount": e_price, "measure": "relative"},
        {"step_key": "discount", "label": "Efeito<br>Desconto", "amount": e_disc, "measure": "relative"},
        {"step_key": "cogs", "label": "Efeito<br>CMV", "amount": e_cogs, "measure": "relative"},
        {"step_key": "commission", "label": "Efeito<br>Comissão", "amount": e_comm, "measure": "relative"},
        {"step_key": "volume", "label": "Efeito<br>Volume (β)", "amount": e_vol, "measure": "relative"},
        {
            "step_key": "final",
            "label": "Margem<br>Simulada",
            "amount": round(margin_1, 2),
            "measure": "total",
        },
    ]
    return pd.DataFrame(rows)
