from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from src.services.clearance_simulator import ClearanceResult
from src.ui.formatting import format_brl
from src.ui.theme import get_theme_tokens

__all__ = [
    "clearance_curve_chart",
    "clearance_strategy_comparison_chart",
    "clearance_waterfall_chart",
]


def clearance_curve_chart(
    res: ClearanceResult,
    *,
    theme_mode: str = "light",
) -> go.Figure:
    """Curva Preco (R$) x Caixa/Margem (R$) e Unidades Vendidas (un) com teto de estoque."""
    tokens = get_theme_tokens(theme_mode)
    template_name = "kyberna_dark" if theme_mode == "dark" else "kyberna_light"
    df = res.curve_df
    if df.empty:
        fig = go.Figure()
        fig.update_layout(template=template_name, title=None, height=265)
        return fig

    x_price = df["price_brl"].to_numpy(dtype=float)
    y_cash = df["net_cash_brl"].to_numpy(dtype=float)
    y_margin = df["contribution_margin_brl"].to_numpy(dtype=float)
    y_units = df["units_sold"].to_numpy(dtype=float)
    disc_arr = df["discount_pct"].to_numpy(dtype=float)
    custom = np.column_stack([disc_arr, y_units, y_margin])

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=x_price,
            y=y_cash,
            customdata=custom,
            mode="lines",
            name="Caixa Recuperado (R$)",
            line={"color": tokens["teal_500"], "width": 2.6},
            yaxis="y",
            hovertemplate=(
                "Preço: R$ %{x:,.2f} (-%{customdata[0]:.1f}%)<br>"
                "Caixa Líq.: R$ %{y:,.0f}<br>"
                "Margem: R$ %{customdata[2]:,.0f}<br>"
                "Escoamento: %{customdata[1]:,.0f} un<extra></extra>"
            ),
        )
    )
    fig.add_trace(
        go.Scatter(
            x=x_price,
            y=y_margin,
            mode="lines",
            name="Margem da Queima (R$)",
            line={"color": tokens["text_muted"], "width": 1.8, "dash": "dot"},
            yaxis="y",
            hovertemplate="Preço: R$ %{x:,.2f}<br>Margem: R$ %{y:,.0f}<extra></extra>",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=x_price,
            y=y_units,
            mode="lines",
            name="Unidades Vendidas (un)",
            line={"color": tokens["warning"], "width": 2.2, "dash": "dash"},
            yaxis="y2",
            hovertemplate="Preço: R$ %{x:,.2f}<br>Vendidas: %{y:,.0f} un<extra></extra>",
        )
    )

    if res.target_units > 0.0:
        fig.add_hline(
            y=res.target_units,
            yref="y2",
            line_dash="dot",
            line_width=1.2,
            line_color=tokens["warning"],
            annotation_text=f"Meta: {res.target_units:,.0f} un",
            annotation_position="top left",
            annotation_font={"size": 9.5, "color": tokens["warning"]},
        )

    min_x = float(np.min(x_price))
    max_x = float(np.max(x_price))
    if res.breakeven_price_brl is not None and min_x <= res.breakeven_price_brl <= max_x:
        fig.add_vline(
            x=res.breakeven_price_brl,
            line_dash="dot",
            line_width=1.1,
            line_color=tokens["negative"],
            annotation_text=f"Piso 0% MC (R$ {res.breakeven_price_brl:,.2f})",
            annotation_position="bottom left",
            annotation_font={"size": 9.5, "color": tokens["negative"]},
        )

    fig.add_trace(
        go.Scatter(
            x=[res.optimal_price_brl],
            y=[res.optimal_net_cash_brl],
            mode="markers",
            name="Ótimo p/ Meta",
            marker={"color": tokens["positive"], "size": 12, "symbol": "star"},
            hovertemplate=(
                f"<b>Ótimo p/ Meta</b><br>Preço: R$ {res.optimal_price_brl:,.2f} "
                f"(-{res.optimal_discount_pct:.1f}%)<br>"
                f"Caixa: {format_brl(res.optimal_net_cash_brl)}<br>"
                f"Escoamento: {res.optimal_units_sold:,.0f} un<extra></extra>"
            ),
        )
    )
    fig.add_trace(
        go.Scatter(
            x=[res.simulated_price_brl],
            y=[res.net_cash_recovered_brl],
            mode="markers",
            name="Simulado",
            marker={"color": tokens["warning"], "size": 10, "symbol": "diamond"},
            hovertemplate=(
                f"<b>Simulado</b><br>Preço: R$ {res.simulated_price_brl:,.2f} "
                f"(-{res.discount_pct:.1f}%)<br>"
                f"Caixa: {format_brl(res.net_cash_recovered_brl)}<br>"
                f"Escoamento: {res.units_sold:,.0f} un<extra></extra>"
            ),
        )
    )

    fig.update_layout(
        template=template_name,
        title=None,
        height=265,
        margin={"l": 56, "r": 54, "t": 26, "b": 40},
        xaxis_title="Preço Promocional (R$/un)",
        yaxis={"title": "Caixa & Margem (R$)", "tickprefix": "R$ ", "tickformat": ",.0f"},
        yaxis2={
            "title": "Unidades (un)",
            "overlaying": "y",
            "side": "right",
            "showgrid": False,
            "rangemode": "tozero",
            "range": [0, max(res.stock_units * 1.15, 1.0)],
        },
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "xanchor": "center", "x": 0.5},
        hovermode="x unified",
    )
    return fig


def clearance_strategy_comparison_chart(
    strategies_df: pd.DataFrame,
    *,
    theme_mode: str = "light",
) -> go.Figure:
    """Compara estrategias de desova em Caixa Recuperado (R$) e Margem (R$)."""
    tokens = get_theme_tokens(theme_mode)
    template_name = "kyberna_dark" if theme_mode == "dark" else "kyberna_light"
    if strategies_df.empty:
        fig = go.Figure()
        fig.update_layout(template=template_name, title=None, height=265)
        return fig

    x_labels = [
        f"{s}<br>R$ {p:,.0f} ({u:,.0f} un)"
        for s, p, u in zip(
            strategies_df["strategy"].astype(str),
            strategies_df["price_brl"].astype(float),
            strategies_df["units_sold"].astype(float),
            strict=False,
        )
    ]
    cash_vals = strategies_df["net_cash_brl"].to_numpy(dtype=float)
    margin_vals = strategies_df["contribution_margin_brl"].to_numpy(dtype=float)
    margin_colors = [tokens["positive"] if v >= 0.0 else tokens["negative"] for v in margin_vals]

    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            x=x_labels,
            y=cash_vals,
            name="Caixa Recuperado (R$)",
            marker_color=tokens["teal_500"],
            text=[format_brl(v, compact=True) for v in cash_vals],
            textposition="outside",
            cliponaxis=False,
            hovertemplate="%{x}<br>Caixa Recuperado: R$ %{y:,.0f}<extra></extra>",
        )
    )
    fig.add_trace(
        go.Bar(
            x=x_labels,
            y=margin_vals,
            name="Margem da Queima (R$)",
            marker_color=margin_colors,
            text=[format_brl(v, compact=True) for v in margin_vals],
            textposition="outside",
            cliponaxis=False,
            hovertemplate="%{x}<br>Margem: R$ %{y:,.0f}<extra></extra>",
        )
    )

    y_all = np.concatenate([cash_vals, margin_vals, np.array([0.0])])
    y_min = float(np.min(y_all))
    y_max = float(np.max(y_all))
    pad_top = max((y_max - y_min) * 0.22, 100.0)
    pad_bot = max(abs(y_min) * 0.20, 50.0) if y_min < 0.0 else 0.0

    fig.update_layout(
        template=template_name,
        title=None,
        height=265,
        barmode="group",
        margin={"l": 56, "r": 16, "t": 26, "b": 46},
        yaxis={
            "title": "Resultado (R$)",
            "tickprefix": "R$ ",
            "tickformat": ",.0f",
            "range": [y_min - pad_bot, y_max + pad_top],
        },
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "xanchor": "center", "x": 0.5},
    )
    return fig


def clearance_waterfall_chart(
    waterfall_df: pd.DataFrame,
    *,
    theme_mode: str = "light",
) -> go.Figure:
    """Decomposicao financeira Waterfall da campanha de queima (Receita Bruta -> Margem)."""
    tokens = get_theme_tokens(theme_mode)
    template_name = "kyberna_dark" if theme_mode == "dark" else "kyberna_light"
    if waterfall_df.empty:
        fig = go.Figure()
        fig.update_layout(template=template_name, title=None, height=265)
        return fig

    steps = waterfall_df["step"].astype(str).tolist()
    measures = waterfall_df["measure"].astype(str).tolist()
    values = waterfall_df["value_brl"].to_numpy(dtype=float)

    labels = [
        f"+{format_brl(v, compact=True)}"
        if m == "relative" and v > 0
        else (f"-{format_brl(abs(v), compact=True)}" if v < 0 else format_brl(v, compact=True))
        for m, v in zip(measures, values, strict=False)
    ]

    fig = go.Figure(
        go.Waterfall(
            orientation="v",
            measure=measures,
            x=steps,
            y=values,
            text=labels,
            textposition="outside",
            cliponaxis=False,
            connector={"line": {"color": tokens["border_subtle"], "width": 1.2, "dash": "dot"}},
            increasing={"marker": {"color": tokens["positive"]}},
            decreasing={"marker": {"color": tokens["negative"]}},
            totals={"marker": {"color": tokens["teal_500"]}},
            hovertemplate="%{x}<br>Valor: R$ %{y:,.2f}<extra></extra>",
        )
    )

    gross_val = float(values[0]) if len(values) else 0.0
    final_val = float(values[-1]) if len(values) else 0.0
    y_max = max(gross_val, float(np.max(values)), 10.0)
    y_min = min(0.0, final_val, float(np.min(values)))
    pad_top = max((y_max - y_min) * 0.22, 10.0)
    pad_bot = max(abs(y_min) * 0.20, 10.0) if y_min < 0.0 else 0.0

    fig.update_layout(
        template=template_name,
        title=None,
        height=265,
        showlegend=False,
        margin={"l": 56, "r": 16, "t": 26, "b": 40},
        yaxis={
            "title": "Resultado Financeiro (R$)",
            "tickprefix": "R$ ",
            "tickformat": ",.0f",
            "range": [y_min - pad_bot, y_max + pad_top],
        },
    )
    return fig
