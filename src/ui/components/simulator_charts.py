from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from src.services.dto import SimulationResult
from src.ui.formatting import format_brl
from src.ui.theme import get_theme_tokens

__all__ = [
    "elasticity_family_chart",
    "profit_curve_chart",
    "simulation_impact_waterfall_chart",
    "tornado_sensitivity_chart",
]


def profit_curve_chart(
    sim_result: SimulationResult,
    current_price_pct: float,
    *,
    band_low_pct: float | None = None,
    band_high_pct: float | None = None,
    theme_mode: str = "light",
) -> go.Figure:
    """Curva Trade-Off Margem (R$) x Volume (%) com Banda Dinâmica, Empate e Ótimo."""
    tokens = get_theme_tokens(theme_mode)
    template_name = "kyberna_dark" if theme_mode == "dark" else "kyberna_light"

    df = sim_result.profit_curve_df.copy()
    if df.empty:
        fig = go.Figure()
        fig.update_layout(template=template_name, title=None, height=265)
        return fig

    x_pct = df["delta_price_pct"] * 100.0
    y_margin = df["contribution_margin"]
    y_vol_pct = (df["volume_ratio"] - 1.0) * 100.0 if "volume_ratio" in df.columns else None

    fig = go.Figure()
    has_band = band_low_pct is not None and band_high_pct is not None and band_low_pct <= band_high_pct
    if has_band:
        fig.add_vrect(
            x0=float(band_low_pct),  # type: ignore[arg-type]
            x1=float(band_high_pct),  # type: ignore[arg-type]
            fillcolor="rgba(13, 148, 136, 0.14)",
            line_width=1,
            line_dash="dot",
            line_color=tokens["teal_500"],
            annotation_text="Banda Ideal [P25-P75]",
            annotation_position="top left",
            annotation_font_color=tokens["teal_500"],
            annotation_font_size=10,
        )

    gross_arr = (
        df["gross_revenue"].to_numpy(dtype=float)
        if "gross_revenue" in df.columns
        else np.zeros(len(df), dtype=float)
    )
    vol_arr = y_vol_pct.to_numpy(dtype=float) if y_vol_pct is not None else np.zeros(len(df), dtype=float)
    hover_custom = np.column_stack([gross_arr, vol_arr])

    fig.add_trace(
        go.Scatter(
            x=x_pct,
            y=y_margin,
            customdata=hover_custom,
            mode="lines",
            name="Lucro Projetado (R$)",
            line={"color": tokens["teal_500"], "width": 2.6},
            yaxis="y",
            hovertemplate=(
                "Δ Preço: %{x:+.1f}%<br>"
                "Margem: R$ %{y:,.0f}<br>"
                "Faturamento: R$ %{customdata[0]:,.0f}<br>"
                "Volume (β): %{customdata[1]:+.1f}%<extra></extra>"
            ),
        )
    )
    fig.add_hline(
        y=sim_result.contribution_margin_0,
        line_dash="dot",
        line_width=1.2,
        line_color=tokens["text_muted"],
        annotation_text=f"Margem Atual ({format_brl(sim_result.contribution_margin_0, compact=True)})",
        annotation_position="bottom right",
        annotation_font={"size": 9.5, "color": tokens["text_muted"]},
    )
    if y_vol_pct is not None:
        fig.add_trace(
            go.Scatter(
                x=x_pct,
                y=y_vol_pct,
                mode="lines",
                name="Volume Projetado (%)",
                line={"color": tokens["warning"], "width": 2.0, "dash": "dash"},
                yaxis="y2",
                hovertemplate="Δ Preço: %{x:+.1f}%<br>Volume (β): %{y:+.1f}%<extra></extra>",
            )
        )

    fig.add_trace(
        go.Scatter(
            x=[0.0],
            y=[sim_result.contribution_margin_0],
            mode="markers",
            name="Atual (0%)",
            marker={"color": tokens["text_muted"], "size": 9, "symbol": "circle"},
            hovertemplate=(
                f"<b>Atual (0%)</b><br>Margem: {format_brl(sim_result.contribution_margin_0)}<extra></extra>"
            ),
        )
    )

    fig.add_trace(
        go.Scatter(
            x=[current_price_pct],
            y=[sim_result.contribution_margin_1],
            mode="markers",
            name="Simulado",
            marker={"color": tokens["brass_500"], "size": 11, "symbol": "diamond"},
            hovertemplate=(
                f"<b>Simulado ({current_price_pct:+.1f}%)</b><br>"
                f"Margem: {format_brl(sim_result.contribution_margin_1)}<extra></extra>"
            ),
        )
    )

    if has_band:
        opt_frac = sim_result.band_constrained_optimal_pct
        opt_pct = opt_frac * 100.0
        nearest_idx = int(np.argmin(np.abs(df["delta_price_pct"].to_numpy(dtype=np.float64) - opt_frac)))
        opt_margin = float(df["contribution_margin"].iloc[nearest_idx])
        opt_name = "Ótimo na Banda"
    else:
        opt_pct = sim_result.optimal_price_change_pct * 100.0
        opt_margin = sim_result.optimal_margin_brl
        opt_name = "Ótimo"

    fig.add_trace(
        go.Scatter(
            x=[opt_pct],
            y=[opt_margin],
            mode="markers",
            name=opt_name,
            marker={"color": tokens["positive"], "size": 11, "symbol": "star"},
            hovertemplate=(
                f"<b>{opt_name} ({opt_pct:+.1f}%)</b><br>Margem: {format_brl(opt_margin)}<extra></extra>"
            ),
        )
    )
    fig.add_annotation(
        x=opt_pct,
        y=opt_margin,
        text=f"Ideal: {opt_pct:+.1f}%",
        showarrow=True,
        arrowhead=0,
        arrowcolor=tokens["positive"],
        ax=28 if opt_pct <= 15.0 else -32,
        ay=24,
        font={"size": 10, "color": tokens["positive"]},
        bgcolor=tokens["surface_card"],
        bordercolor=tokens["positive"],
        borderpad=2,
    )

    if sim_result.margin_breakeven_price_pct is not None:
        be_pct = sim_result.margin_breakeven_price_pct * 100.0
        fig.add_trace(
            go.Scatter(
                x=[be_pct],
                y=[sim_result.contribution_margin_0],
                mode="markers",
                name="Repasse Mín. (Empate)",
                marker={"color": tokens["warning"], "size": 10, "symbol": "x"},
                hovertemplate=(
                    f"<b>Repasse Mínimo ({be_pct:+.1f}%)</b><br>"
                    f"Empata Margem Atual: {format_brl(sim_result.contribution_margin_0)}<extra></extra>"
                ),
            )
        )
        fig.add_annotation(
            x=be_pct,
            y=sim_result.contribution_margin_0,
            text=f"Repasse mín.: {be_pct:+.1f}%",
            showarrow=True,
            arrowhead=0,
            arrowcolor=tokens["warning"],
            ax=0,
            ay=-26,
            font={"size": 9.5, "color": tokens["warning"]},
            bgcolor=tokens["surface_card"],
            bordercolor=tokens["warning"],
            borderpad=2,
        )

    fig.update_layout(
        template=template_name,
        title=None,
        height=265,
        margin={"l": 16, "r": 28, "t": 36, "b": 18},
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.04, "xanchor": "right", "x": 1.0},
        xaxis={"title": {"text": "Variação de Preço de Tabela (%)", "standoff": 8}, "automargin": True},
        yaxis={"title": {"text": "Margem de Contribuição (R$)", "standoff": 8}, "automargin": True},
        yaxis2={
            "title": {"text": "Volume (%)", "standoff": 6},
            "side": "right",
            "overlaying": "y",
            "ticksuffix": "%",
            "showgrid": False,
            "automargin": True,
        },
    )
    return fig


def simulation_impact_waterfall_chart(
    impact_bridge_df: pd.DataFrame,
    *,
    theme_mode: str = "light",
) -> go.Figure:
    """Waterfall dinâmico mostrando o peso de cada alavanca e volume (β) na margem simulada."""
    tokens = get_theme_tokens(theme_mode)
    template_name = "kyberna_dark" if theme_mode == "dark" else "kyberna_light"

    if impact_bridge_df.empty:
        fig = go.Figure()
        fig.update_layout(template=template_name, title=None, height=265)
        return fig

    measures = impact_bridge_df["measure"].astype(str).tolist()
    amounts = [float(v) for v in impact_bridge_df["amount"].tolist()]
    texts = [
        format_brl(v, compact=True, decimals=1)
        if m in ("absolute", "total")
        else ("R$ 0" if abs(v) < 1.0 else f"{'+' if v > 0 else ''}{format_brl(v, compact=True, decimals=1)}")
        for v, m in zip(amounts, measures, strict=False)
    ]

    fig = go.Figure(
        go.Waterfall(
            x=impact_bridge_df["label"].astype(str).tolist(),
            y=amounts,
            measure=measures,
            text=texts,
            textposition="outside",
            cliponaxis=False,
            connector={"line": {"color": tokens["border_subtle"], "width": 1.2}},
            increasing={"marker": {"color": tokens["positive"]}},
            decreasing={"marker": {"color": tokens["negative"]}},
            totals={"marker": {"color": tokens["teal_500"]}},
            hovertemplate="<b>%{x}</b><br>Impacto / Nível: %{text}<extra></extra>",
        )
    )
    y_vals = [amounts[0], amounts[-1]]
    cum = amounts[0]
    for v, m in zip(amounts[1:-1], measures[1:-1], strict=False):
        if m == "relative":
            cum += v
            y_vals.append(cum)
    y_min = min(y_vals)
    y_max = max(y_vals)
    pad = max((y_max - y_min) * 0.35, abs(y_max) * 0.12, 1.0)

    fig.update_layout(
        template=template_name,
        title=None,
        height=265,
        showlegend=False,
        margin={"l": 16, "r": 12, "t": 22, "b": 22},
        xaxis={"title": None, "automargin": True, "tickfont": {"size": 10}},
        yaxis={
            "title": {"text": "Margem de Contribuição (R$)", "standoff": 8},
            "range": [max(0.0, y_min - pad), y_max + pad],
            "automargin": True,
        },
    )
    return fig


def tornado_sensitivity_chart(
    tornado_df: pd.DataFrame,
    *,
    theme_mode: str = "light",
) -> go.Figure:
    """Gráfico Tornado de sensibilidade individual (impacto R$ na margem)."""
    tokens = get_theme_tokens(theme_mode)
    template_name = "kyberna_dark" if theme_mode == "dark" else "kyberna_light"

    if tornado_df.empty:
        fig = go.Figure()
        fig.update_layout(template=template_name, title=None, height=260)
        return fig

    df = tornado_df.sort_values("swing_brl", ascending=True).reset_index(drop=True)
    adv_labels = df["adverse_label"].tolist() if "adverse_label" in df.columns else ["Adverso"] * len(df)
    fav_labels = (
        df["favorable_label"].tolist() if "favorable_label" in df.columns else ["Favorável"] * len(df)
    )

    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            y=df["driver"],
            x=df["low_delta_brl"],
            customdata=adv_labels,
            orientation="h",
            name="Cenário Adverso",
            marker_color=tokens["negative"],
            hovertemplate="<b>%{y}</b><br>Cenário Adverso (%{customdata}): %{x:+,.0f} R$<extra></extra>",
        )
    )
    fig.add_trace(
        go.Bar(
            y=df["driver"],
            x=df["high_delta_brl"],
            customdata=fav_labels,
            orientation="h",
            name="Cenário Favorável",
            marker_color=tokens["positive"],
            hovertemplate="<b>%{y}</b><br>Cenário Favorável (%{customdata}): %{x:+,.0f} R$<extra></extra>",
        )
    )

    fig.update_layout(
        template=template_name,
        title=None,
        height=260,
        barmode="relative",
        margin={"l": 16, "r": 12, "t": 16, "b": 16},
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "xanchor": "right", "x": 1.0},
        xaxis={"title": {"text": "Impacto na Margem (R$)", "standoff": 8}, "automargin": True},
        yaxis={"title": None, "automargin": True},
    )
    fig.add_vline(x=0.0, line_width=1.2, line_dash="solid", line_color=tokens["chart_zero_line"])
    return fig


def elasticity_family_chart(elasticity_df: pd.DataFrame, *, theme_mode: str = "light") -> go.Figure:
    """Gráfico exclusivo de Elasticidade-Preço por Família (Tela 4 — Temperança)."""
    tokens = get_theme_tokens(theme_mode)
    template_name = "kyberna_dark" if theme_mode == "dark" else "kyberna_light"

    if elasticity_df.empty:
        fig = go.Figure()
        fig.update_layout(template=template_name, title=None, height=245)
        return fig

    df = elasticity_df.sort_values("beta_hat", ascending=True).reset_index(drop=True)
    colors = [tokens["negative"] if float(b) < -1.0 else tokens["positive"] for b in df["beta_hat"].tolist()]
    texts = [
        f"{float(b):.2f} ({c})" for b, c in zip(df["beta_hat"], df["elasticity_classification"], strict=False)
    ]

    fig = go.Figure(
        go.Bar(
            y=df["family"],
            x=df["beta_hat"],
            orientation="h",
            marker={"color": colors},
            text=texts,
            textposition="outside",
            cliponaxis=False,
            hovertemplate="<b>%{y}</b><br>Elasticidade β: %{x:.2f}<extra></extra>",
        )
    )
    min_beta = float(df["beta_hat"].min()) if not df.empty else -1.5
    x_min = min(min_beta * 1.52, -1.65)
    fig.add_vline(
        x=-1.0,
        line_width=1.5,
        line_dash="dash",
        line_color=tokens["warning"],
        annotation_text="Limiar Elástico (-1.0)",
        annotation_position="top left",
        annotation_bgcolor=tokens["surface_card"],
        annotation_borderpad=2,
        annotation_font_color=tokens["warning"],
    )
    fig.update_layout(
        template=template_name,
        title=None,
        height=245,
        margin={"l": 16, "r": 24, "t": 24, "b": 16},
        xaxis={
            "title": {"text": "Elasticidade-Preço (β)", "standoff": 8},
            "range": [x_min, 0.08],
            "automargin": True,
        },
        yaxis={"title": None, "automargin": True},
    )
    return fig
