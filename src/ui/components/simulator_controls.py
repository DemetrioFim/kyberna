from __future__ import annotations

import numpy as np
import pandas as pd
import streamlit as st

from src.services.dto import SimulationResult
from src.ui.components.export_bar import render_compact_csv_export
from src.ui.components.kpi_card import KpiAccent, render_kpi_card
from src.ui.formatting import format_brl, format_pct

ALL_FAMILIES_OPT = "Todas as Famílias (Média)"
NO_SKU_OPT = "Sem SKUs em desvio no recorte"


def format_elasticity_explanation(beta_val: float, scope_label: str) -> str:
    """Traduz o coeficiente beta em impacto pratico de volume e receita para executivos."""
    impact_10 = abs(float(beta_val)) * 10.0
    impact_str = f"{impact_10:.1f}%".replace(".", ",")
    if abs(beta_val) < 1.0:
        return (
            f"<b>Inelástica (|β| &lt; 1):</b> em {scope_label}, cada <b>+10%</b> no preço reduz a "
            f"demanda em ~<b>{impact_str}</b> — há espaço para recompor margem sem perda severa de giro."
        )
    return (
        f"<b>Elástica (|β| ≥ 1):</b> em {scope_label}, cada <b>+10%</b> no preço reduz a "
        f"demanda em ~<b>{impact_str}</b> — reajustes altos derrubam volume; "
        "priorize reduzir descontos ou CMV."
    )


def _apply_optimal_price_callback(target_price_pct: float) -> None:
    """Atualiza o slider de ajuste de preço com o ótimo calculado dentro da Banda Ideal."""
    clamped = max(-30.0, min(30.0, round(float(target_price_pct), 1)))
    st.session_state["_what_if_price"] = clamped


def render_optimal_adjustment_banner(
    res: SimulationResult,
    *,
    scope_label: str,
    active_family: str,
    beta_val: float,
    band_caption: str,
) -> float:
    """Exibe indicativo claro do Ajuste Ideal na Banda + Elasticidade β e retorna o % ótimo."""
    del scope_label
    has_band = bool(band_caption)
    band_txt = (
        f"[{res.effective_band_low_pct * 100.0:+.1f}%, {res.effective_band_high_pct * 100.0:+.1f}%]"
        if has_band
        else "Grade Global [-25%, +25%]"
    )
    fam_txt = active_family if active_family != ALL_FAMILIES_OPT else "média do portfólio"
    el_html = format_elasticity_explanation(beta_val, fam_txt)

    if res.margin_breakeven_price_pct is not None:
        target_pct = round(float(res.margin_breakeven_price_pct * 100.0), 1)
        headline_html = (
            f"<strong>Repasse Mínimo p/ Empate:</strong> "
            f"<b>{format_pct(target_pct, signed=True)}</b> no preço de tabela · "
            f"empata a margem atual (<b>{format_brl(res.contribution_margin_0, compact=True)}</b>). "
            f"<span style='color:var(--kyb-warn);'>Acima da Faixa Histórica {band_txt}; "
            "avalie cortar descontos ou CMV para evitar repasse alto.</span>"
        )
    else:
        opt_pct = (
            res.band_constrained_optimal_pct * 100.0 if has_band else res.optimal_price_change_pct * 100.0
        )
        target_pct = round(float(opt_pct), 1)
        df = res.profit_curve_df
        opt_margin = res.optimal_margin_brl
        if has_band and not df.empty:
            deltas = df["delta_price_pct"].to_numpy(dtype=np.float64)
            idx = int(np.argmin(np.abs(deltas - res.band_constrained_optimal_pct)))
            opt_margin = float(df["contribution_margin"].iloc[idx])
        opt_gain_brl = opt_margin - res.contribution_margin_0
        opt_label = (
            f"<b>{format_pct(target_pct, signed=True)}</b> no preço de tabela"
            if abs(target_pct) >= 0.1
            else "<b>0,0%</b> (já está no topo da faixa)"
        )
        gain_html = (
            f" · Margem estimada: <b>{format_brl(opt_margin, compact=True)}</b> "
            f"(<b>{'+' if opt_gain_brl >= 0 else ''}{format_brl(opt_gain_brl, compact=True)}</b> vs. atual)"
        )
        headline_html = (
            f"<strong>Máximo na {'Faixa ' + band_txt if has_band else band_txt}:</strong> "
            f"{opt_label}{gain_html}"
        )

    st.markdown(
        "<div style='background:var(--kyb-card-bg); border:1px solid var(--kyb-border); "
        "border-left:3px solid var(--kyb-teal); border-radius:8px; padding:0.55rem 0.85rem; "
        "margin:0.15rem 0 0.45rem 0; font-size:0.78rem; line-height:1.42;'>"
        f"<div>{headline_html}</div>"
        f"<div style='color:var(--kyb-text-muted); margin-top:0.15rem;'>"
        f"<strong>Elasticidade Real (β = {beta_val:.2f}):</strong> {el_html}</div>"
        "</div>",
        unsafe_allow_html=True,
    )
    return target_pct


def resolve_active_beta(elasticity_df: pd.DataFrame, selected_family: str) -> tuple[float, str]:
    """Resolve o coeficiente beta ativo e seu rótulo de classificação."""
    if elasticity_df.empty:
        return -1.2, "Padrão (-1.20)"
    if selected_family != ALL_FAMILIES_OPT:
        match = elasticity_df[elasticity_df["family"] == selected_family]
        if not match.empty:
            beta_val = float(match["beta_hat"].iloc[0])
            cls_label = str(match["elasticity_classification"].iloc[0])
            return beta_val, f"{cls_label} ({beta_val:.2f})"
    mean_beta = float(elasticity_df["beta_hat"].mean())
    cls_label = "Elástica" if mean_beta < -1.0 else "Inelástica"
    return mean_beta, f"Média {cls_label} ({mean_beta:.2f})"


def build_sku_band_options(sku_deviations_df: pd.DataFrame | None) -> dict[str, tuple[str, float, float]]:
    """Mapeia rótulos de SKU para (family, band_low_frac, band_high_frac)."""
    if sku_deviations_df is None or sku_deviations_df.empty:
        return {}
    needed = {
        "product_name",
        "family",
        "realized_idx_mean",
        "contextual_band_low_idx",
        "contextual_band_high_idx",
    }
    if not needed.issubset(set(sku_deviations_df.columns)):
        return {}
    mapping: dict[str, tuple[str, float, float]] = {}
    head_df = sku_deviations_df.head(30)
    for name, fam, realized_v, low_v, high_v in zip(
        head_df["product_name"].tolist(),
        head_df["family"].tolist(),
        head_df["realized_idx_mean"].tolist(),
        head_df["contextual_band_low_idx"].tolist(),
        head_df["contextual_band_high_idx"].tolist(),
        strict=False,
    ):
        label = f"{name} ({fam})"
        realized = float(realized_v)
        low_frac = (float(low_v) - realized) / 100.0
        high_frac = (float(high_v) - realized) / 100.0
        if low_frac > high_frac:
            low_frac, high_frac = high_frac, low_frac
        mapping[label] = (str(fam), round(low_frac, 4), round(high_frac, 4))
    return mapping


def resolve_active_band(
    family_bands_df: pd.DataFrame | None,
    sku_map: dict[str, tuple[str, float, float]],
    *,
    scope_mode: str,
    selected_family: str,
    selected_sku: str,
) -> tuple[float, float, str, str]:
    """Retorna (band_low_frac, band_high_frac, resolved_family, band_caption)."""
    if scope_mode == "Tático por SKU" and selected_sku in sku_map:
        fam, low_f, high_f = sku_map[selected_sku]
        return low_f, high_f, fam, f"[{low_f * 100.0:+.1f}%, {high_f * 100.0:+.1f}%]"

    if family_bands_df is not None and not family_bands_df.empty:
        if selected_family != ALL_FAMILIES_OPT:
            match = family_bands_df[family_bands_df["family"] == selected_family]
            if not match.empty:
                low_f = float(match["band_low_delta_pct"].iloc[0])
                high_f = float(match["band_high_delta_pct"].iloc[0])
                if low_f > high_f:
                    low_f, high_f = high_f, low_f
                return low_f, high_f, selected_family, f"[{low_f * 100.0:+.1f}%, {high_f * 100.0:+.1f}%]"
        low_f = float(family_bands_df["band_low_delta_pct"].mean())
        high_f = float(family_bands_df["band_high_delta_pct"].mean())
        if low_f > high_f:
            low_f, high_f = high_f, low_f
        return low_f, high_f, selected_family, f"[{low_f * 100.0:+.1f}%, {high_f * 100.0:+.1f}%]"

    return -0.25, 0.25, selected_family, ""


def render_simulator_kpis(res: SimulationResult, baseline_margin_pct: float) -> None:
    """Renderiza os 5 KPI Cards reativos do Simulador What-If (sem sub-abas)."""
    delta_pp = res.margin_pct_1 - baseline_margin_pct
    delta_accent: KpiAccent = (
        "green" if res.margin_delta_brl > 0 else "alert_neg" if res.margin_delta_brl < 0 else "teal"
    )
    be_str = (
        f"{res.breakeven_volume_change_pct:+.1f}%"
        if res.breakeven_volume_change_pct is not None
        else "Inviável"
    )

    c1, c2, c3, c4, c5 = st.columns(5)
    with c1:
        render_kpi_card(
            title="Receita Bruta Simulada",
            value=format_brl(res.gross_revenue_1, compact=True),
            subfooter_left=f"Volume β: {res.projected_volume_change_pct:+.1f}%",
            accent="teal",
            help_text="Faturamento bruto projetado considerando preço simulado e elasticidade de demanda.",
        )
    base_cm_str = format_brl(res.contribution_margin_1 - res.margin_delta_brl, compact=True)
    delta_prefix = "+" if res.margin_delta_brl > 0 else ""
    delta_cm_str = f"{delta_prefix}{format_brl(res.margin_delta_brl, compact=True)}"
    with c2:
        render_kpi_card(
            title="Margem Simulada",
            value=format_brl(res.contribution_margin_1, compact=True),
            subfooter_left=f"Base: {base_cm_str}",
            accent=delta_accent,
            help_text="Margem de contribuição resultante após todas as alavancas ajustadas.",
        )
    with c3:
        render_kpi_card(
            title="Nova Margem Contr. %",
            value=f"{res.margin_pct_1:.1f}%",
            subfooter_left=f"Delta: {delta_pp:+.1f} pp",
            accent=delta_accent,
            help_text="Rentabilidade de contribuição sobre faturamento comparada ao cenário base.",
        )
    with c4:
        render_kpi_card(
            title="Impacto Direto no Lucro",
            value=delta_cm_str,
            subfooter_left=res.verdict,
            accent=delta_accent,
            help_text="Ganho ou perda líquida no bolso decorrente da combinação de alavancas.",
        )
    with c5:
        render_kpi_card(
            title="Equilíbrio vs. Projetado",
            value=be_str,
            subfooter_left=f"Volume proj. (β): {res.projected_volume_change_pct:+.1f}%",
            accent="brass",
            help_text="Variação mínima de volume para empatar o lucro comparada ao volume esperado via β.",
        )


def render_scenario_comparator(
    res: SimulationResult,
    *,
    scope_label: str,
    price_pct: float,
    discount_pp: float,
    cost_pct: float,
    comm_pp: float,
    optimal_price_pct: float | None = None,
) -> None:
    """Exibe barra única de ações (Aplicar Ideal, Salvar, Limpar) e tabela comparativa."""
    if "saved_simulations" not in st.session_state:
        st.session_state.saved_simulations = []

    saved: list[dict[str, str]] = st.session_state.saved_simulations
    if optimal_price_pct is not None:
        c_opt, c_save, c_clear = st.columns([1.25, 1.0, 0.75])
        with c_opt:
            prefix = "Aplicar Repasse" if res.margin_breakeven_price_pct is not None else "Aplicar Alvo"
            opt_lbl = f"{prefix} ({optimal_price_pct:+.1f}%)".replace(".", ",")
            st.button(
                opt_lbl,
                key="sim_apply_optimal_btn",
                use_container_width=True,
                on_click=_apply_optimal_price_callback,
                args=(optimal_price_pct,),
                help=f"Posiciona o slider de Ajuste de Preço em {optimal_price_pct:+.1f}% ({scope_label}).",
            )
    else:
        c_save, c_clear = st.columns([1.0, 1.0])

    with c_save:
        if st.button("Salvar Cenário", key="sim_save_btn", use_container_width=True):
            entry = {
                "Cenário": f"C{len(saved) + 1} · {scope_label}",
                "Preço (%)": f"{price_pct:+.1f}%",
                "Desc. (pp)": f"{discount_pp:+.1f}",
                "CMV (%)": f"{cost_pct:+.1f}%",
                "Comiss. (pp)": f"{comm_pp:+.1f}",
                "Receita (R$)": format_brl(res.gross_revenue_1, compact=True),
                "Δ Margem (R$)": format_brl(res.margin_delta_brl, compact=True),
            }
            if len(saved) >= 3:
                saved.pop(0)
            saved.append(entry)
            st.session_state.saved_simulations = saved
    with c_clear:
        if st.button("Limpar", key="sim_clear_btn", use_container_width=True):
            st.session_state.saved_simulations = []

    if st.session_state.saved_simulations:
        saved_df = pd.DataFrame(st.session_state.saved_simulations)
        st.dataframe(
            saved_df,
            column_config={"Cenário": st.column_config.TextColumn("Cenário", width="medium")},
            use_container_width=True,
            hide_index=True,
            height=115,
        )
        render_compact_csv_export(
            saved_df,
            label="Exportar Cenários (.csv)",
            file_name="cenarios_what_if.csv",
            key="sim_export_csv_btn",
            help_text="Exporta os cenários salvos do Simulador What-If em CSV para Excel BR.",
        )
