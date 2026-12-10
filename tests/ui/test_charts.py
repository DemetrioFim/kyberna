from __future__ import annotations

import pandas as pd

from src.ui.components.apriori_charts import (
    apriori_combos_bar_chart,
    apriori_rules_scatter,
    white_space_heatmap_v2,
)
from src.ui.components.charts import (
    dual_trend,
    quadrant_scatter,
    waterfall_margin,
)
from src.ui.components.inventory_charts import abc_xyz_heatmap


def test_waterfall_margin_figure_light_and_dark() -> None:
    """Gera figura Waterfall nos modos claro e escuro e valida traces."""
    steps = pd.DataFrame(
        [
            {"label": "Fat. Bruto", "amount": 100000.0, "measure": "absolute"},
            {"label": "Descontos", "amount": -10000.0, "measure": "relative"},
            {"label": "Rec. Líquida", "amount": 90000.0, "measure": "total"},
            {"label": "CMV", "amount": -50000.0, "measure": "relative"},
            {"label": "Margem Líquida", "amount": 40000.0, "measure": "total"},
        ]
    )

    fig_light = waterfall_margin(steps, theme_mode="light")
    assert "Inter" in fig_light.layout.template.layout.font.family
    assert len(fig_light.data) == 1
    assert fig_light.data[0].type == "waterfall"

    fig_dark = waterfall_margin(steps, theme_mode="dark")
    assert len(fig_dark.data) == 1

    # DataFrame vazio não lança erro
    fig_empty = waterfall_margin(pd.DataFrame(), theme_mode="light")
    assert len(fig_empty.data) == 0


def test_dual_trend_figure_light_and_dark() -> None:
    """Gera figura de Tendência Dupla (Barras + Linha) e valida layout com 2 eixos Y."""
    monthly = pd.DataFrame(
        [
            {"month_label": "Jan/24", "gross_revenue": 500000.0, "margin_pct": 28.5},
            {"month_label": "Fev/24", "gross_revenue": 520000.0, "margin_pct": 27.2},
            {"month_label": "Mar/24", "gross_revenue": 580000.0, "margin_pct": 25.1},
        ]
    )

    fig = dual_trend(monthly, theme_mode="light")
    assert len(fig.data) == 2
    assert fig.data[0].type == "bar"
    assert fig.data[1].type == "scatter"
    assert fig.layout.yaxis2.overlaying == "y"

    comp_monthly = pd.DataFrame(
        [
            {"month_label": "Jan/23", "gross_revenue": 480000.0, "margin_pct": 27.9},
            {"month_label": "Fev/23", "gross_revenue": 500000.0, "margin_pct": 26.8},
            {"month_label": "Mar/23", "gross_revenue": 550000.0, "margin_pct": 25.4},
        ]
    )
    fig_yoy = dual_trend(
        monthly,
        theme_mode="dark",
        comp_monthly_df=comp_monthly,
        comparison_mode="yoy",
    )
    assert len(fig_yoy.data) == 4
    assert fig_yoy.layout.barmode == "group"


def test_abc_xyz_heatmap_figure() -> None:
    """Gera mapa de calor da Matriz 3x3 ABC/XYZ e confere anotações de célula."""
    matrix_data = []
    for abc in ["A", "B", "C"]:
        for xyz in ["X", "Y", "Z"]:
            matrix_data.append(
                {
                    "abc_class": abc,
                    "xyz_class": xyz,
                    "sku_count": 10,
                    "margin_share_pct": 11.1,
                    "recommended_policy": "Ruptura zero / JIT",
                }
            )
    matrix_df = pd.DataFrame(matrix_data)

    fig = abc_xyz_heatmap(matrix_df, theme_mode="dark", selected_cell="AX")
    assert len(fig.data) == 1
    assert fig.data[0].type == "heatmap"
    assert list(fig.data[0].x) == ["X", "Y", "Z"]
    assert list(fig.data[0].y) == ["A", "B", "C"]


def test_quadrant_scatter_figure() -> None:
    """Gera gráfico de dispersão com linhas de quadrante nas medianas."""
    reps_data = pd.DataFrame(
        [
            {"name": "RCA 1", "revenue": 100000.0, "margin_pct": 32.0, "risk_val": 5000.0},
            {"name": "RCA 2", "revenue": 150000.0, "margin_pct": 22.0, "risk_val": 12000.0},
            {"name": "RCA 3", "revenue": 80000.0, "margin_pct": 29.0, "risk_val": 3000.0},
            {"name": "RCA 4", "revenue": 200000.0, "margin_pct": 19.0, "risk_val": 25000.0},
        ]
    )

    fig = quadrant_scatter(
        reps_data,
        x_col="revenue",
        y_col="margin_pct",
        label_col="name",
        size_col="risk_val",
        theme_mode="light",
    )
    assert len(fig.data) == 1
    assert fig.data[0].type == "scatter"
    # Confere se as linhas divisórias de quadrante (shapes) foram adicionadas
    assert len(fig.layout.shapes) >= 2


def test_white_space_heatmap_v2_and_apriori_scatter_light_dark() -> None:
    """Valida heatmap aprimorado (9 segmentos RFM) e bolhas Apriori em light/dark mode."""
    ws_df = pd.DataFrame(
        [
            {
                "recommended_family": "Pelúcias",
                "rfm_segment": "Fiéis",
                "opportunities_count": 12,
                "potential_revenue_brl": 48000.0,
                "potential_margin_brl": 12000.0,
                "avg_confidence_pct": 28.5,
                "avg_lift": 1.18,
            },
            {
                "recommended_family": "Pelúcias",
                "rfm_segment": "Campeões",
                "opportunities_count": 8,
                "potential_revenue_brl": 32000.0,
                "potential_margin_brl": 9000.0,
                "avg_confidence_pct": 31.0,
                "avg_lift": 1.24,
            },
        ]
    )
    for mode in ("light", "dark"):
        fig_hm = white_space_heatmap_v2(ws_df, theme_mode=mode)
        assert len(fig_hm.data) == 1
        assert fig_hm.data[0].type == "heatmap"
        # Campeões deve vir antes de Fiéis na ordenação lógica RFM
        assert list(fig_hm.data[0].x) == ["Campeões", "Fiéis"]
        assert len(fig_hm.layout.annotations) == 2

    rules_df = pd.DataFrame(
        [
            {
                "rule_level": "sku",
                "antecedent_name": "Produto A",
                "consequent_name": "Produto B",
                "pair_baskets": 40,
                "support_pct": 2.1,
                "confidence_pct": 33.5,
                "lift": 1.38,
            },
            {
                "rule_level": "family",
                "antecedent_name": "Pelúcias",
                "consequent_name": "Quebra-Cabeças",
                "pair_baskets": 500,
                "support_pct": 15.8,
                "confidence_pct": 75.2,
                "lift": 1.02,
            },
        ]
    )
    for mode in ("light", "dark"):
        fig_sc = apriori_rules_scatter(rules_df, rule_level="sku", theme_mode=mode)
        assert len(fig_sc.data) == 1
        assert fig_sc.data[0].type == "scatter"
        assert list(fig_sc.data[0].x) == [2.1]

        fig_bar = apriori_combos_bar_chart(rules_df, rule_level="sku", theme_mode=mode)
        assert len(fig_bar.data) == 1
        assert fig_bar.data[0].type == "bar"
        assert fig_bar.data[0].orientation == "h"
        assert fig_bar.layout.height == 275
        assert fig_bar.layout.title.text is None

    # DataFrames vazios não lançam erro
    assert len(white_space_heatmap_v2(pd.DataFrame()).data) == 0
    assert len(apriori_rules_scatter(pd.DataFrame()).data) == 0
    assert len(apriori_combos_bar_chart(pd.DataFrame()).data) == 0


def test_waterfall_short_x_map_covers_all_steps() -> None:
    """Garante 9/9 casamentos dos rótulos curtos no eixo X do Waterfall DRE real."""
    from src.services.dto import ExecutiveKpisDTO
    from src.services.waterfall_steps import build_waterfall_steps

    kpis = ExecutiveKpisDTO(
        gross_revenue=1_000_000.0,
        discount_amount=80_000.0,
        net_price_revenue=920_000.0,
        tax_amount=160_000.0,
        net_revenue=760_000.0,
        cogs=430_000.0,
        commission_amount=46_000.0,
        freight_amount=12_000.0,
        contribution_margin=272_000.0,
        contribution_margin_pct=27.2,
        total_orders=500,
        active_customers=80,
        avg_ticket=2000.0,
        total_boxes=1200.0,
        total_units=15000,
    )
    steps_df = build_waterfall_steps(kpis)
    fig = waterfall_margin(steps_df, theme_mode="light")
    x_labels = [str(lbl) for lbl in fig.data[0].x]

    assert len(x_labels) == 9
    assert all(not lbl.startswith(("(-)", "(=)")) for lbl in x_labels)
    assert all(len(lbl.replace("<br>", " ")) <= 16 for lbl in x_labels)


def test_rfm_treemap_colorbar_title_is_pt_br() -> None:
    """Garante colorbar 'Margem %' e prefixo R$ no Treemap RFM."""
    from src.ui.components.commercial_charts import rfm_treemap

    rfm_df = pd.DataFrame(
        [
            {
                "rfm_segment": "Campeões",
                "customer_count": 40,
                "gross_revenue": 500_000.0,
                "contribution_margin": 140_000.0,
                "margin_pct": 28.0,
                "avg_ticket": 1250.0,
                "estimated_ltv_brl": 18_000.0,
            },
            {
                "rfm_segment": "Fiéis",
                "customer_count": 30,
                "gross_revenue": 300_000.0,
                "contribution_margin": 75_000.0,
                "margin_pct": 25.0,
                "avg_ticket": 950.0,
                "estimated_ltv_brl": 12_000.0,
            },
        ]
    )
    fig = rfm_treemap(rfm_df, theme_mode="light")
    assert fig.layout.coloraxis.colorbar.title.text == "Margem %"
    assert "R$" in str(fig.data[0].texttemplate)


def test_quadrant_scatter_hover_uses_pt_br_titles() -> None:
    """Garante títulos amigáveis pt-BR no hover e anotações com fundo sólido no Quadrante."""
    reps_df = pd.DataFrame(
        [
            {"sales_rep_name": "RCA Alfa", "gross_revenue": 400_000.0, "margin_pct": 31.0, "risk": 10_000.0},
            {"sales_rep_name": "RCA Beta", "gross_revenue": 900_000.0, "margin_pct": 21.0, "risk": 50_000.0},
            {"sales_rep_name": "RCA Gama", "gross_revenue": 250_000.0, "margin_pct": 24.0, "risk": 15_000.0},
        ]
    )
    fig = quadrant_scatter(
        reps_df,
        x_col="gross_revenue",
        y_col="margin_pct",
        label_col="sales_rep_name",
        size_col="risk",
    )
    hover = str(fig.data[0].hovertemplate)
    assert "gross_revenue" not in hover
    assert "margin_pct" not in hover
    assert "Faturamento Bruto (R$)" in hover
    assert "Margem de Contribuição (%)" in hover
    assert fig.data[0].mode == "markers"


def test_tornado_chart_customdata_labels() -> None:
    """Valida traços Adverso (customdata=+5% CMV) e Favorável (-5% CMV) no gráfico Tornado."""
    from src.services.dto import ExecutiveKpisDTO, SimulationBaseline, SimulationLevers
    from src.services.simulator import simulate
    from src.ui.components.simulator_charts import tornado_sensitivity_chart

    kpis = ExecutiveKpisDTO(
        gross_revenue=1_000_000.0,
        discount_amount=80_000.0,
        net_price_revenue=920_000.0,
        tax_amount=160_000.0,
        net_revenue=760_000.0,
        cogs=430_000.0,
        commission_amount=46_000.0,
        freight_amount=12_000.0,
        contribution_margin=272_000.0,
        contribution_margin_pct=27.2,
        total_orders=500,
        active_customers=80,
        avg_ticket=2000.0,
        total_boxes=1200.0,
        total_units=15000,
    )
    res = simulate(SimulationBaseline.from_executive_kpis(kpis, beta_elasticity=-1.2), SimulationLevers())
    fig = tornado_sensitivity_chart(res.tornado_df, theme_mode="dark")

    assert len(fig.data) == 2
    assert "+5% CMV" in list(fig.data[0].customdata)
    assert "-5% CMV" in list(fig.data[1].customdata)


def test_profit_curve_chart_renders_price_band_vrect() -> None:
    """Valida sombreamento da Banda Ideal [P25-P75] e marcador Ótimo na Banda."""
    from src.services.dto import ExecutiveKpisDTO, SimulationBaseline, SimulationLevers
    from src.services.simulator import simulate
    from src.ui.components.simulator_charts import (
        profit_curve_chart,
        simulation_impact_waterfall_chart,
    )

    kpis = ExecutiveKpisDTO(
        gross_revenue=1_000_000.0,
        discount_amount=80_000.0,
        net_price_revenue=920_000.0,
        tax_amount=160_000.0,
        net_revenue=760_000.0,
        cogs=430_000.0,
        commission_amount=46_000.0,
        freight_amount=12_000.0,
        contribution_margin=272_000.0,
        contribution_margin_pct=27.2,
        total_orders=500,
        active_customers=80,
        avg_ticket=2000.0,
        total_boxes=1200.0,
        total_units=15000,
    )
    levers = SimulationLevers(
        delta_price_pct=0.04,
        delta_cogs_pct=0.08,
        band_low_change_pct=-0.05,
        band_high_change_pct=0.08,
    )
    res = simulate(SimulationBaseline.from_executive_kpis(kpis, beta_elasticity=-1.2), levers)
    fig = profit_curve_chart(res, 4.0, band_low_pct=-5.0, band_high_pct=8.0, theme_mode="light")

    assert len(fig.layout.shapes) >= 2
    assert any(tr.name == "Volume Projetado (%)" for tr in fig.data)
    assert any(tr.name == "Repasse Mín. (Empate)" for tr in fig.data)
    assert fig.layout.yaxis2.overlaying == "y"

    # Sem choque de custos, exibe o marcador Máximo na Faixa
    res_no_shock = simulate(
        SimulationBaseline.from_executive_kpis(kpis, beta_elasticity=-1.2),
        SimulationLevers(band_low_change_pct=-0.05, band_high_change_pct=0.08),
    )
    fig_band = profit_curve_chart(res_no_shock, 0.0, band_low_pct=-5.0, band_high_pct=8.0, theme_mode="light")
    assert any(tr.name == "Máximo na Faixa" for tr in fig_band.data)

    fig_bridge = simulation_impact_waterfall_chart(res.impact_bridge_df, theme_mode="dark")
    assert len(fig_bridge.data) == 1
    assert fig_bridge.data[0].type == "waterfall"


def test_recovery_by_virtue_chart_light_dark_and_empty() -> None:
    """Valida gráfico horizontal Potencial de Recuperação por Virtude em Light/Dark Mode e vazio."""
    from src.ui.components.executive_charts import recovery_by_virtue_chart

    actions_df = pd.DataFrame(
        [
            {
                "owner_pillar": "1. Prudência · Estoque",
                "initiative": "Reposição A",
                "recoverable_brl": 120000.0,
            },
            {
                "owner_pillar": "3. Justiça · Precificação",
                "initiative": "Banda P25",
                "recoverable_brl": 250000.0,
            },
        ]
    )
    for mode in ("light", "dark"):
        fig = recovery_by_virtue_chart(actions_df, theme_mode=mode)
        assert len(fig.data) == 1
        assert fig.data[0].type == "bar"
        assert fig.data[0].orientation == "h"

    fig_empty = recovery_by_virtue_chart(pd.DataFrame(), theme_mode="light")
    assert len(fig_empty.data) == 0
