from __future__ import annotations

from typing import Any

import pandas as pd
import streamlit as st

from src.services.clearance_simulator import ClearanceInput, ClearanceResult, simulate_sku_clearance
from src.services.dto import ExecutivePageDTO
from src.ui.cache import cached_simulation_baseline
from src.ui.components.clearance_charts import (
    clearance_curve_chart,
    clearance_waterfall_chart,
)
from src.ui.components.export_bar import render_compact_csv_export
from src.ui.components.kpi_card import KpiAccent, render_kpi_card
from src.ui.components.prescription import section_header
from src.ui.components.simulator_controls import resolve_active_beta
from src.ui.formatting import format_brl, format_int, format_pct

__all__ = ["render_clearance_mode"]


def _build_sku_clearance_catalog(inv_df: pd.DataFrame) -> dict[str, dict[str, Any]]:
    """Ordena SKUs em estoque priorizando Capital Travado (>120d) no topo."""
    if inv_df.empty:
        return {}
    df = inv_df[inv_df["stock_units"] > 0].copy()
    if df.empty:
        return {}
    df["_is_locked"] = (df["stock_status"].astype(str) == "Capital Travado").astype(int)
    df = df.sort_values(
        ["_is_locked", "locked_capital_brl", "stock_value_brl"],
        ascending=[False, False, False],
    ).head(80)

    catalog: dict[str, dict[str, Any]] = {}
    for row in df.to_dict(orient="records"):
        status = str(row.get("stock_status", ""))
        cov = float(row.get("coverage_days", 0.0) or 0.0)
        stock_u = round(float(row.get("stock_units", 0.0) or 0.0))
        price_u = float(row.get("unit_list_price", 0.0) or 0.0)
        prefix = f"[Travado {cov:.0f}d]" if status == "Capital Travado" else f"[{cov:.0f}d]"
        label = f"{prefix} {row['product_name']} | {stock_u} un | R$ {price_u:,.2f}"
        catalog[label] = {str(k): v for k, v in row.items()}
    return catalog


def _apply_clearance_opt_callback(opt_price: float) -> None:
    """Atualiza o slider de preço promocional com o maior preço ótimo p/ a meta."""
    st.session_state["_clear_price_brl"] = round(float(opt_price), 2)


def _render_clearance_comparator(res: ClearanceResult) -> None:
    """Renderiza barra única de 3 ações e tabela comparativa de estratégias de queima."""
    saved: list[dict[str, str]] = st.session_state.setdefault("saved_clearance_simulations", [])
    b_opt, b_save, b_clear = st.columns([1.35, 1.0, 0.70])
    with b_opt:
        btn_label = f"Aplicar Ótimo (R$ {res.optimal_price_brl:,.2f})".replace(".", ",")
        st.button(
            btn_label,
            key="sim_apply_clearance_opt_btn",
            use_container_width=True,
            on_click=_apply_clearance_opt_callback,
            args=(res.optimal_price_brl,),
        )
    with b_save:
        if st.button("Salvar Estratégia", key="sim_clear_save_btn", use_container_width=True):
            idx = len(saved) + 1
            sku_short = res.product_name if len(res.product_name) <= 22 else f"{res.product_name[:20]}..."
            entry = {
                "Est.": f"E{idx}",
                "SKU": sku_short,
                "Preço (R$)": f"R$ {res.simulated_price_brl:,.2f}".replace(".", ","),
                "Desc.": f"-{res.discount_pct:.0f}%",
                "Prazo": f"{res.horizon_days}d",
                "Escoado": f"{format_int(res.units_sold)}/{format_int(res.stock_units)}",
                "Caixa (R$)": format_brl(res.net_cash_recovered_brl, compact=True),
                "Margem (R$)": format_brl(res.contribution_margin_brl, compact=True),
            }
            if len(saved) >= 4:
                saved.pop(0)
            saved.append(entry)
    with b_clear:
        if st.button("Limpar", key="sim_clear_clear_btn", use_container_width=True):
            st.session_state["saved_clearance_simulations"] = []
            saved = []

    if saved:
        saved_df = pd.DataFrame(saved)
        st.dataframe(
            saved_df,
            hide_index=True,
            use_container_width=True,
            height=min(125, 38 + 30 * len(saved)),
        )
        render_compact_csv_export(
            saved_df,
            label="Exportar Estratégias de Queima (.csv)",
            file_name="estrategias_queima_estoque.csv",
            key="sim_clear_export_csv_btn",
            help_text="Exporta as estratégias de queima salvas em CSV para Excel BR.",
        )
    else:
        st.caption(
            "Clique em **Salvar Estratégia** para comparar preços, prazos ou SKUs lado a lado (até 4)."
        )


def _render_clearance_kpis(res: ClearanceResult) -> None:
    """Renderiza 5 KPI cards do simulador de queima de estoque por volume absoluto."""
    cols = st.columns(5)
    with cols[0]:
        pct_stock = (res.units_sold / res.stock_units * 100.0) if res.stock_units > 0.0 else 0.0
        accent: KpiAccent = "pos" if res.target_hit else "gold"
        foot = (
            f"Meta atingida ({pct_stock:.0f}% do estoque)"
            if res.target_hit
            else f"Meta: {format_int(res.target_units)} un ({pct_stock:.0f}% do estoque)"
        )
        render_kpi_card(
            "Unidades Escoadas",
            f"{format_int(res.units_sold)} / {format_int(res.stock_units)} un",
            subfooter_left=foot,
            accent=accent,
            help_text=(
                "Volume efetivamente escoado no horizonte da campanha, limitado ao estoque fisico "
                "disponivel (teto = unidades em estoque)."
            ),
        )
    with cols[1]:
        render_kpi_card(
            "Preço Promocional",
            f"R$ {res.simulated_price_brl:,.2f}".replace(".", ","),
            subfooter_left=f"-{res.discount_pct:.1f}% vs. Tabela R$ {res.unit_list_price:,.2f}".replace(
                ".", ","
            ),
            accent="blue",
            help_text=(
                "Preço unitário simulado na campanha de liquidação e desconto percentual frente "
                "ao preço de lista atual."
            ),
        )
    with cols[2]:
        render_kpi_card(
            "Caixa Recuperado",
            format_brl(res.net_cash_recovered_brl),
            subfooter_left=f"Bruto: {format_brl(res.gross_revenue_brl, compact=True)}",
            accent="teal",
            help_text=(
                "Receita liquida de impostos gerada pela venda das unidades escoadas ao preco "
                "promocional simulado."
            ),
        )
    with cols[3]:
        m_accent: KpiAccent = "pos" if res.contribution_margin_brl >= 0.0 else "neg"
        render_kpi_card(
            "Margem da Queima",
            format_brl(res.contribution_margin_brl),
            subfooter_left=f"MC: {format_pct(res.margin_pct)} | Custo: R$ {res.unit_cost:,.2f}".replace(
                ".", ","
            ),
            accent=m_accent,
            help_text=(
                "Margem de contribuicao gerada pela campanha (Caixa Recuperado menos CMV, "
                "comissao e frete unitario)."
            ),
        )
    with cols[4]:
        rem_accent: KpiAccent = "pos" if res.remaining_units <= 0.5 else "gold"
        rem_foot = "Estoque zerado na campanha" if res.remaining_units <= 0.5 else "Saldo apos campanha"
        render_kpi_card(
            "Saldo Restante",
            f"{format_int(res.remaining_units)} un",
            subfooter_left=rem_foot,
            accent=rem_accent,
            help_text="Unidades que permanecem em estoque ao final do horizonte simulado.",
        )


def _render_clearance_banner(res: ClearanceResult, *, beta_val: float) -> None:
    """Exibe diagnostico prescritivo comparando preco simulado, otimo e liquidacao."""
    be_txt = (
        f"R$ {res.breakeven_price_brl:,.2f}".replace(".", ",")
        if res.breakeven_price_brl is not None
        else "N/D"
    )
    st.markdown(
        "<div style='background:var(--kyb-card-bg); border:1px solid var(--kyb-border); "
        "border-left:3px solid var(--kyb-teal); border-radius:8px; padding:0.65rem 0.9rem; "
        "margin:0.15rem 0 0.5rem 0; font-size:0.80rem; line-height:1.45;'>"
        f"<div style='font-weight:700; color:var(--kyb-text);'>{res.verdict_title}</div>"
        f"<div style='color:var(--kyb-text-muted); margin-top:0.2rem;'>{res.verdict_text}</div>"
        "<div style='color:var(--kyb-text-muted); margin-top:0.25rem; font-size:0.74rem;'>"
        f"<strong>Elasticidade β ({res.family}):</strong> {beta_val:.2f} | "
        f"<strong>Giro base ({res.horizon_days}d):</strong> {format_int(res.baseline_units_horizon)} un | "
        f"<strong>Piso 0% MC:</strong> {be_txt}</div>"
        "</div>",
        unsafe_allow_html=True,
    )


def render_clearance_mode(
    dto: ExecutivePageDTO,
    *,
    inventory_position_df: pd.DataFrame | None,
    elasticity_df: pd.DataFrame,
    theme_mode: str,
) -> None:
    """Renderiza modo Queima de Estoque (SKU) conectado ao estoque fisico D-0."""
    inv_df = inventory_position_df if inventory_position_df is not None else pd.DataFrame()
    catalog = _build_sku_clearance_catalog(inv_df)
    if not catalog:
        st.info("Sem SKUs com estoque físico disponível para simulação de queima neste recorte.")
        return

    kpi_slot = st.container()
    c_ctrl, c_summary = st.columns([1.15, 1.0])

    with c_ctrl:
        sku_opts = list(catalog.keys())
        selected_label = str(
            st.selectbox(
                "SKU para Queima de Estoque",
                options=sku_opts,
                key="sim_clear_sku",
                label_visibility="collapsed",
            )
        )
        row = catalog[selected_label]
        product_id = str(row["product_id"])
        stock_units = max(round(float(row["stock_units"])), 1)
        list_price = max(float(row["unit_list_price"]), 1.0)
        unit_cost = max(float(row["unit_cost"]), 0.0)
        daily_demand = max(float(row.get("forecast_daily_demand", 0.0) or 0.0), 0.0)
        family = str(row["family"])
        beta_active, _ = resolve_active_beta(elasticity_df, family)

        min_p = round(list_price * 0.30, 2)
        max_p = round(list_price, 2)
        if st.session_state.get("_clear_last_sku") != product_id:
            st.session_state["_clear_last_sku"] = product_id
            st.session_state["_clear_target_units"] = stock_units
            st.session_state["_clear_price_brl"] = round(list_price * 0.65, 2)

        st.session_state["_clear_target_units"] = min(
            max(int(st.session_state.get("_clear_target_units", stock_units)), 1),
            stock_units,
        )
        st.session_state["_clear_price_brl"] = min(
            max(float(st.session_state.get("_clear_price_brl", list_price * 0.65)), min_p),
            max_p,
        )

        c_t, c_h = st.columns([1.4, 1.0])
        with c_t:
            target_units = st.slider(
                "Meta de Desova (un)",
                min_value=1,
                max_value=stock_units,
                step=1,
                key="_clear_target_units",
            )
        with c_h:
            horizon_days = int(
                st.selectbox(
                    "Horizonte (dias)",
                    options=[15, 30, 60, 90],
                    index=1,
                    format_func=lambda d: f"{d} dias",
                    key="sim_clear_horizon",
                )
            )
        price_step = round(max((max_p - min_p) / 100.0, 0.05), 2)
        sim_price = st.slider(
            "Preço Promocional Simulado (R$/un)",
            min_value=min_p,
            max_value=max_p,
            step=price_step,
            key="_clear_price_brl",
            format="R$ %.2f",
        )

    baseline = cached_simulation_baseline(dto.kpis, beta_elasticity=beta_active)
    freight_unit = baseline.freight_0 / max(baseline.units_0, 1.0)
    res = simulate_sku_clearance(
        ClearanceInput(
            product_id=product_id,
            product_name=str(row["product_name"]),
            family=family,
            stock_units=float(stock_units),
            unit_list_price=list_price,
            unit_cost=unit_cost,
            forecast_daily_demand=daily_demand,
            beta_elasticity=beta_active,
            tax_rate_eff=baseline.tax_rate_eff,
            commission_rate_0=baseline.commission_rate_0,
            freight_per_unit=freight_unit,
            horizon_days=horizon_days,
            target_units=float(target_units),
            simulated_price_brl=float(sim_price),
        )
    )

    with kpi_slot:
        _render_clearance_kpis(res)

    with c_summary:
        _render_clearance_banner(res, beta_val=beta_active)
        _render_clearance_comparator(res)

    c_l, c_r = st.columns(2)
    with c_l:
        section_header(
            "Curva Preço (R$) x Volume Escoado & Caixa",
            "Mostra o platô do estoque onde baixar mais o preço não vende unidades extras",
            help_text=(
                "A linha âmbar (eixo direito) trava no estoque disponível. A estrela verde marca o "
                "maior preço que atinge sua meta; descontos abaixo dela apenas reduzem caixa e margem."
            ),
        )
        st.plotly_chart(
            clearance_curve_chart(res, theme_mode=theme_mode),
            use_container_width=True,
            theme=None,
        )
    with c_r:
        section_header(
            "Decomposição Financeira da Queima (R$)",
            "Caminho do dinheiro na campanha: Receita Bruta -> Impostos -> Caixa Líquido -> Custos -> Margem",
            help_text=(
                "Mostra ao centavo quanto da receita bruta vira Caixa Líquido após impostos e quanto "
                "resta de Margem de Contribuição após descontar CMV, comissão e frete."
            ),
        )
        st.plotly_chart(
            clearance_waterfall_chart(res.waterfall_df, theme_mode=theme_mode),
            use_container_width=True,
            theme=None,
        )
