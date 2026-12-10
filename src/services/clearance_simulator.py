from __future__ import annotations

import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict, Field

__all__ = [
    "ClearanceInput",
    "ClearanceResult",
    "simulate_sku_clearance",
]

MIN_PRICE_FACTOR = 0.30


class ClearanceInput(BaseModel):
    """Parametros de entrada para simulacao de queima de estoque por SKU."""

    model_config = ConfigDict(frozen=True)

    product_id: str
    product_name: str
    family: str
    stock_units: float = Field(ge=0.0)
    unit_list_price: float = Field(gt=0.0)
    unit_cost: float = Field(ge=0.0)
    forecast_daily_demand: float = Field(ge=0.0)
    beta_elasticity: float = -1.2
    tax_rate_eff: float = Field(0.174, ge=0.0, le=0.60)
    commission_rate_0: float = Field(0.05, ge=0.0, le=0.25)
    freight_per_unit: float = Field(0.0, ge=0.0)
    horizon_days: int = Field(30, ge=1, le=365)
    target_units: float = Field(1.0, ge=1.0)
    simulated_price_brl: float = Field(gt=0.0)


class ClearanceResult(BaseModel):
    """Resultado completo da simulacao de desova de estoque por volume absoluto."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    product_id: str
    product_name: str
    family: str
    stock_units: float
    unit_list_price: float
    unit_cost: float
    horizon_days: int
    target_units: float
    beta_used: float
    baseline_units_horizon: float
    simulated_price_brl: float
    discount_pct: float
    unconstrained_demand_units: float
    units_sold: float
    remaining_units: float
    target_hit: bool
    gross_revenue_brl: float
    net_cash_recovered_brl: float
    contribution_margin_brl: float
    margin_pct: float
    unit_margin_brl: float
    optimal_price_brl: float
    optimal_discount_pct: float
    optimal_units_sold: float
    optimal_net_cash_brl: float
    optimal_margin_brl: float
    breakeven_price_brl: float | None
    is_target_reachable: bool
    verdict_title: str
    verdict_text: str
    curve_df: pd.DataFrame = Field(default_factory=pd.DataFrame)
    strategies_df: pd.DataFrame = Field(default_factory=pd.DataFrame)
    waterfall_df: pd.DataFrame = Field(default_factory=pd.DataFrame)


def _evaluate_price_points(
    prices: np.ndarray,
    *,
    p0: float,
    q0: float,
    stock_units: float,
    unit_cost: float,
    beta: float,
    tax_rate_eff: float,
    commission_rate_0: float,
    freight_per_unit: float,
) -> dict[str, np.ndarray]:
    """Avalia vetorizadamente demanda, teto de estoque, caixa e margem por preco."""
    price_ratio = np.maximum(prices / p0, 0.05)
    unconstrained = q0 * np.power(price_ratio, beta)
    units_sold = np.minimum(stock_units, unconstrained)
    remaining = np.maximum(stock_units - units_sold, 0.0)
    gross = units_sold * prices
    net_cash = gross * (1.0 - tax_rate_eff)
    cogs = units_sold * unit_cost
    commission = gross * commission_rate_0
    freight = units_sold * freight_per_unit
    margin = net_cash - cogs - commission - freight
    discount_pct = (1.0 - (prices / p0)) * 100.0
    return {
        "prices": prices,
        "discount_pct": discount_pct,
        "unconstrained": unconstrained,
        "units_sold": units_sold,
        "remaining": remaining,
        "gross": gross,
        "net_cash": net_cash,
        "margin": margin,
    }


def _build_verdict(
    *,
    target_eff: float,
    horizon_days: int,
    sim_price: float,
    opt_price: float,
    opt_discount_pct: float,
    opt_net_cash: float,
    sim_units_sold: float,
    opt_units_sold: float,
    is_target_reachable: bool,
    liq_net_cash: float,
    breakeven_price: float | None,
) -> tuple[str, str]:
    """Gera diagnostico executivo comparando preco simulado, otimo e liquidacao."""
    if target_eff <= 0.0:
        return "Sem Estoque Disponível", "O SKU selecionado não possui unidades físicas em estoque."
    if not is_target_reachable:
        return (
            f"Meta de {target_eff:,.0f} un exige prazo maior que {horizon_days}d",
            (
                f"Mesmo com -70% (R$ {opt_price:,.2f}), a demanda projetada em {horizon_days}d "
                f"atinge {opt_units_sold:,.0f} un. Aumente o horizonte da campanha ou reduza a meta."
            ),
        )
    saved_vs_liq = max(opt_net_cash - liq_net_cash, 0.0)
    if sim_price < opt_price - 0.50 and sim_units_sold >= target_eff - 0.5:
        cash_ratio = opt_net_cash / max(opt_price * opt_units_sold, 1.0)
        sim_cash_est = sim_price * sim_units_sold * cash_ratio
        extra_waste = max(opt_net_cash - sim_cash_est, 0.0)
        return (
            f"Desconto Excessivo: R$ {opt_price:,.2f} (-{opt_discount_pct:.1f}%) já zera a meta",
            (
                f"Vender a R$ {sim_price:,.2f} não vende nenhuma unidade extra além das "
                f"{target_eff:,.0f} un da meta, apenas queima ~R$ {extra_waste:,.0f} de caixa."
            ),
        )
    be_txt = (
        f" Piso sem prejuízo: R$ {breakeven_price:,.2f}."
        if breakeven_price is not None and opt_price < breakeven_price
        else ""
    )
    return (
        f"Preço Ótimo p/ Meta: R$ {opt_price:,.2f} (-{opt_discount_pct:.1f}%)",
        (
            f"Escoa {opt_units_sold:,.0f} un em {horizon_days}d e recupera R$ {opt_net_cash:,.0f} "
            f"de caixa (+R$ {saved_vs_liq:,.0f} vs. liquidação a -70%).{be_txt}"
        ),
    )


def simulate_sku_clearance(inp: ClearanceInput) -> ClearanceResult:
    """Simula queima de estoque com teto fisico e calcula maior preco otimo para a meta."""
    p0 = float(inp.unit_list_price)
    stock = float(inp.stock_units)
    beta = float(inp.beta_elasticity) if inp.beta_elasticity < -0.05 else -1.2
    q0 = max(float(inp.forecast_daily_demand) * float(inp.horizon_days), 1.0)
    target_eff = min(float(inp.target_units), stock) if stock > 0.0 else 0.0
    min_price = max(p0 * MIN_PRICE_FACTOR, 0.01)
    sim_price = float(np.clip(inp.simulated_price_brl, min_price, p0))

    if target_eff <= 0.0 or q0 >= target_eff:
        opt_price = p0
        is_reachable = stock > 0.0
    else:
        raw_opt = p0 * float(np.power(target_eff / q0, 1.0 / beta))
        is_reachable = raw_opt >= min_price
        opt_price = float(np.clip(raw_opt, min_price, p0))

    denom = 1.0 - float(inp.tax_rate_eff) - float(inp.commission_rate_0)
    breakeven_price = (
        round((float(inp.unit_cost) + float(inp.freight_per_unit)) / denom, 2) if denom > 0.01 else None
    )

    grid_prices = np.linspace(min_price, p0, 71)
    curve_arr = _evaluate_price_points(
        grid_prices,
        p0=p0,
        q0=q0,
        stock_units=stock,
        unit_cost=float(inp.unit_cost),
        beta=beta,
        tax_rate_eff=float(inp.tax_rate_eff),
        commission_rate_0=float(inp.commission_rate_0),
        freight_per_unit=float(inp.freight_per_unit),
    )
    curve_df = pd.DataFrame(
        {
            "price_brl": np.round(curve_arr["prices"], 2),
            "discount_pct": np.round(curve_arr["discount_pct"], 2),
            "unconstrained_units": np.round(curve_arr["unconstrained"], 1),
            "units_sold": np.round(curve_arr["units_sold"], 1),
            "gross_revenue_brl": np.round(curve_arr["gross"], 2),
            "net_cash_brl": np.round(curve_arr["net_cash"], 2),
            "contribution_margin_brl": np.round(curve_arr["margin"], 2),
        }
    )

    key_prices = np.array([p0, opt_price, sim_price, min_price], dtype=np.float64)
    key_arr = _evaluate_price_points(
        key_prices,
        p0=p0,
        q0=q0,
        stock_units=stock,
        unit_cost=float(inp.unit_cost),
        beta=beta,
        tax_rate_eff=float(inp.tax_rate_eff),
        commission_rate_0=float(inp.commission_rate_0),
        freight_per_unit=float(inp.freight_per_unit),
    )
    strat_names = ["Atual (0%)", "Ótimo p/ Meta", "Simulado", "Liquidação (-70%)"]
    strategies_df = pd.DataFrame(
        {
            "strategy": strat_names,
            "price_brl": np.round(key_arr["prices"], 2),
            "discount_pct": np.round(key_arr["discount_pct"], 1),
            "units_sold": np.round(key_arr["units_sold"], 1),
            "net_cash_brl": np.round(key_arr["net_cash"], 2),
            "contribution_margin_brl": np.round(key_arr["margin"], 2),
        }
    )

    sim_units = float(key_arr["units_sold"][2])
    sim_gross = float(key_arr["gross"][2])
    sim_net_cash = float(key_arr["net_cash"][2])
    sim_margin = float(key_arr["margin"][2])
    sim_tax = sim_gross - sim_net_cash
    sim_cogs = sim_units * float(inp.unit_cost)
    sim_comm_freight = sim_net_cash - sim_cogs - sim_margin

    waterfall_df = pd.DataFrame(
        {
            "step": [
                "Receita Bruta",
                "Impostos",
                "Caixa Líquido",
                "CMV (Custo)",
                "Comiss. & Frete",
                "Margem Queima",
            ],
            "measure": ["absolute", "relative", "total", "relative", "relative", "total"],
            "value_brl": [
                round(sim_gross, 2),
                round(-sim_tax, 2),
                round(sim_net_cash, 2),
                round(-sim_cogs, 2),
                round(-sim_comm_freight, 2),
                round(sim_margin, 2),
            ],
        }
    )
    opt_units = float(key_arr["units_sold"][1])
    opt_net_cash = float(key_arr["net_cash"][1])
    opt_margin = float(key_arr["margin"][1])
    opt_disc_pct = float(key_arr["discount_pct"][1])

    verdict_title, verdict_text = _build_verdict(
        target_eff=target_eff,
        horizon_days=int(inp.horizon_days),
        sim_price=sim_price,
        opt_price=opt_price,
        opt_discount_pct=opt_disc_pct,
        opt_net_cash=opt_net_cash,
        sim_units_sold=sim_units,
        opt_units_sold=opt_units,
        is_target_reachable=is_reachable,
        liq_net_cash=float(key_arr["net_cash"][3]),
        breakeven_price=breakeven_price,
    )

    return ClearanceResult(
        product_id=inp.product_id,
        product_name=inp.product_name,
        family=inp.family,
        stock_units=round(stock, 1),
        unit_list_price=round(p0, 2),
        unit_cost=round(float(inp.unit_cost), 2),
        horizon_days=int(inp.horizon_days),
        target_units=round(target_eff, 1),
        beta_used=round(beta, 2),
        baseline_units_horizon=round(q0, 1),
        simulated_price_brl=round(sim_price, 2),
        discount_pct=round(float(key_arr["discount_pct"][2]), 1),
        unconstrained_demand_units=round(float(key_arr["unconstrained"][2]), 1),
        units_sold=round(sim_units, 1),
        remaining_units=round(float(key_arr["remaining"][2]), 1),
        target_hit=bool(sim_units >= target_eff - 0.5 and target_eff > 0.0),
        gross_revenue_brl=round(sim_gross, 2),
        net_cash_recovered_brl=round(sim_net_cash, 2),
        contribution_margin_brl=round(sim_margin, 2),
        margin_pct=round((sim_margin / sim_gross) * 100.0, 2) if sim_gross > 0.0 else 0.0,
        unit_margin_brl=round(sim_margin / sim_units, 2) if sim_units > 0.0 else 0.0,
        optimal_price_brl=round(opt_price, 2),
        optimal_discount_pct=round(opt_disc_pct, 1),
        optimal_units_sold=round(opt_units, 1),
        optimal_net_cash_brl=round(opt_net_cash, 2),
        optimal_margin_brl=round(opt_margin, 2),
        breakeven_price_brl=breakeven_price,
        is_target_reachable=is_reachable,
        verdict_title=verdict_title,
        verdict_text=verdict_text,
        curve_df=curve_df,
        strategies_df=strategies_df,
        waterfall_df=waterfall_df,
    )
