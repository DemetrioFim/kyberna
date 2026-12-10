from __future__ import annotations

from src.services.clearance_simulator import ClearanceInput, simulate_sku_clearance


def _make_input(**overrides: object) -> ClearanceInput:
    defaults: dict[str, object] = {
        "product_id": "SKU-300",
        "product_name": "Brinquedo Encalhado",
        "family": "Jogos",
        "stock_units": 300.0,
        "unit_list_price": 100.0,
        "unit_cost": 40.0,
        "forecast_daily_demand": 2.0,  # 60 un em 30d
        "beta_elasticity": -2.0,
        "tax_rate_eff": 0.174,
        "commission_rate_0": 0.05,
        "freight_per_unit": 2.0,
        "horizon_days": 30,
        "target_units": 300.0,
        "simulated_price_brl": 45.0,
    }
    defaults.update(overrides)
    return ClearanceInput(**defaults)  # type: ignore[arg-type]


def test_clearance_caps_volume_at_stock_and_finds_highest_optimal_price() -> None:
    """Com Q0=60 e beta=-2.0, meta=300 exige P* = 100*(300/60)^(-0.5) = R$ 44,72."""
    res_opt = simulate_sku_clearance(_make_input(simulated_price_brl=44.72))
    res_low = simulate_sku_clearance(_make_input(simulated_price_brl=30.0))

    # Teto fisico: nenhum preco vende mais que 300 unidades
    assert res_opt.units_sold <= 300.0
    assert res_low.units_sold <= 300.0
    assert res_opt.units_sold >= 299.0
    assert res_low.units_sold == 300.0

    # Preco otimo esta proximo de R$ 44,72 e gera mais caixa e margem do que R$ 30,00
    assert 44.0 <= res_opt.optimal_price_brl <= 45.5
    assert res_opt.net_cash_recovered_brl > res_low.net_cash_recovered_brl
    assert res_opt.contribution_margin_brl > res_low.contribution_margin_brl
    assert res_low.verdict_title.startswith("Desconto Excessivo")


def test_clearance_unreachable_target_and_breakeven() -> None:
    """Meta inatingivel em 15d com -70% sinaliza is_target_reachable=False e calcula piso MC=0."""
    res = simulate_sku_clearance(
        _make_input(
            forecast_daily_demand=0.5,
            horizon_days=15,
            beta_elasticity=-1.1,
            target_units=300.0,
            simulated_price_brl=30.0,
        )
    )
    assert res.is_target_reachable is False
    assert res.optimal_price_brl == 30.0
    assert res.breakeven_price_brl is not None
    expected_be = round((40.0 + 2.0) / (1.0 - 0.174 - 0.05), 2)
    assert res.breakeven_price_brl == expected_be
    assert len(res.curve_df) == 71
    assert len(res.strategies_df) == 4
    assert len(res.waterfall_df) == 6
    wf_vals = dict(zip(res.waterfall_df["step"], res.waterfall_df["value_brl"], strict=False))
    assert abs((wf_vals["Receita Bruta"] + wf_vals["Impostos"]) - wf_vals["Caixa Líquido"]) < 0.05
    assert (
        abs(
            (wf_vals["Caixa Líquido"] + wf_vals["CMV (Custo)"] + wf_vals["Comiss. & Frete"])
            - wf_vals["Margem Queima"]
        )
        < 0.05
    )


def test_clearance_zero_demand_and_zero_stock_safe() -> None:
    """Demanda zero ou estoque zero nao causam erro de divisao por zero."""
    res_zero_dem = simulate_sku_clearance(_make_input(forecast_daily_demand=0.0, target_units=10.0))
    assert res_zero_dem.baseline_units_horizon == 1.0
    assert res_zero_dem.units_sold >= 0.0

    res_zero_stock = simulate_sku_clearance(_make_input(stock_units=0.0, target_units=1.0))
    assert res_zero_stock.units_sold == 0.0
    assert res_zero_stock.remaining_units == 0.0
    assert res_zero_stock.verdict_title == "Sem Estoque Disponível"
