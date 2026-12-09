from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

from src.ui.components.executive_charts import quadrant_scatter
from src.ui.formatting import format_brl
from src.ui.theme import get_theme_tokens

__all__ = ["dual_trend", "family_margin_chart", "quadrant_scatter", "waterfall_margin"]

_WATERFALL_KEY_MAP: dict[str, str] = {
    "gross_revenue": "Fat.<br>Bruto",
    "discount": "Desc.",
    "net_price_revenue": "Rec.<br>Faturada",
    "taxes": "Impostos",
    "net_revenue": "Rec.<br>Líquida",
    "cogs": "CPV",
    "commission": "Comiss.",
    "freight": "Frete<br>CIF",
    "contribution_margin": "Margem<br>Contr.",
}

_WATERFALL_LABEL_MAP: dict[str, str] = {
    "Faturamento Bruto": "Fat.<br>Bruto",
    "(-) Descontos Concedidos": "Desc.",
    "(=) Receita Faturada": "Rec.<br>Faturada",
    "(-) Impostos (ICMS/PIS/COFINS)": "Impostos",
    "(=) Receita Líquida": "Rec.<br>Líquida",
    "(-) Custo Mercadoria (CPV)": "CPV",
    "(-) Comissões Comerciais": "Comiss.",
    "(-) Frete de Entrega CIF": "Frete<br>CIF",
    "(=) Margem de Contribuição": "Margem<br>Contr.",
    "1. Faturamento Bruto": "1. Fat.<br>Bruto",
    "2. Descontos Comerciais": "2. Desc.",
    "3. Receita Faturada": "3. Rec.<br>Faturada",
    "4. Impostos (ICMS/PIS/COFINS)": "4. Impostos",
    "5. Receita Líquida": "5. Rec.<br>Líquida",
    "6. CPV (Custo Mercadoria)": "6. CPV",
    "7. Comissões RCA": "7. Comiss.",
    "8. Frete CIF Expedição": "8. Frete<br>CIF",
    "9. Margem Contribuição": "9. Margem<br>Contrib.",
}


def waterfall_margin(
    steps_df: pd.DataFrame,
    theme_mode: str = "light",
) -> go.Figure:
    """Gera o gráfico Waterfall de decomposição completa da Margem de Contribuição Líquida.

    Espera DataFrame com as colunas:
        - `label`: Nome descritivo da etapa (ex: 'Faturamento Bruto', 'Descontos').
        - `amount`: Valor monetário em R$ (positivo para ganhos, negativo para deduções).
        - `measure`: 'absolute', 'relative' ou 'total'.
    """
    tokens = get_theme_tokens(theme_mode)
    template_name = "kyberna_dark" if theme_mode == "dark" else "kyberna_light"

    if steps_df.empty:
        fig = go.Figure()
        fig.update_layout(template=template_name, title="Sem dados para o Waterfall")
        return fig

    text_values = [format_brl(float(val), compact=True, decimals=1) for val in steps_df["amount"]]
    if "pct_of_gross" in steps_df.columns:
        hover_extra = [
            f"{abs(float(pct)):.1f}% do Faturamento Bruto" if m == "relative" else "Marco DRE"
            for pct, m in zip(steps_df["pct_of_gross"], steps_df["measure"], strict=False)
        ]
    else:
        hover_extra = ["Subtotal / Base" if m != "relative" else "Dedução" for m in steps_df["measure"]]

    if "step_key" in steps_df.columns:
        x_labels = [
            _WATERFALL_KEY_MAP.get(str(k), _WATERFALL_LABEL_MAP.get(str(lbl), str(lbl)))
            for k, lbl in zip(steps_df["step_key"], steps_df["label"], strict=False)
        ]
    else:
        x_labels = [_WATERFALL_LABEL_MAP.get(str(lbl), str(lbl)) for lbl in steps_df["label"].tolist()]

    fig = go.Figure(
        go.Waterfall(
            name="Waterfall",
            orientation="v",
            measure=steps_df["measure"].tolist(),
            x=x_labels,
            y=steps_df["amount"].tolist(),
            text=text_values,
            customdata=hover_extra,
            textposition="outside",
            textfont={"size": 11, "color": tokens["text_primary"]},
            outsidetextfont={"size": 11, "color": tokens["text_primary"]},
            cliponaxis=False,
            hovertemplate="<b>%{x}</b><br>Valor: R$ %{y:,.2f}<br>%{customdata}<extra></extra>",
            connector={"line": {"color": tokens["border_subtle"], "width": 1.5, "dash": "dot"}},
            increasing={"marker": {"color": tokens["teal_500"]}},
            decreasing={"marker": {"color": tokens["negative"]}},
            totals={"marker": {"color": tokens["brass_500"]}},
        )
    )

    fig.update_layout(
        template=template_name,
        title=None,
        showlegend=False,
        height=250,
        margin={"l": 16, "r": 16, "t": 22, "b": 34},
        xaxis={"tickangle": 0, "tickfont": {"size": 10}, "automargin": True},
        yaxis={"showgrid": False, "showticklabels": False, "title": ""},
        waterfallgap=0.25,
    )
    return fig


def dual_trend(
    monthly_df: pd.DataFrame,
    theme_mode: str = "light",
    target_margin_pct: float | None = 26.0,
    comp_monthly_df: pd.DataFrame | None = None,
    comparison_mode: str = "pop",
) -> go.Figure:
    """Gera o gráfico de Tendência Dupla: Faturamento Bruto (Barras) x Margem % (Linha).

    Quando `comp_monthly_df` é fornecido, exibe barras e linha tracejada comparativas do
    período anterior (YoY/PoP) lado a lado com o período atual.
    """
    tokens = get_theme_tokens(theme_mode)
    template_name = "kyberna_dark" if theme_mode == "dark" else "kyberna_light"

    if monthly_df.empty:
        fig = go.Figure()
        fig.update_layout(template=template_name, title="Sem dados de tendência")
        return fig

    x_vals = monthly_df["month_label"].tolist()
    has_comp = comp_monthly_df is not None and not comp_monthly_df.empty
    comp_tag = "Ano Ant." if comparison_mode == "yoy" else "Per. Ant."

    # Barra: Faturamento Bruto Atual (Eixo Primário Y1)
    bar_trace = go.Bar(
        x=x_vals,
        y=monthly_df["gross_revenue"].tolist(),
        name="Fat. Bruto (Atual)" if has_comp else "Faturamento Bruto (R$)",
        marker_color=tokens["teal_500"],
        opacity=0.88,
        yaxis="y",
        hovertemplate="<b>%{x}</b><br>Faturamento: R$ %{y:,.2f}<extra></extra>",
    )

    traces: list[go.BaseTraceType] = [bar_trace]
    max_comp_gross = 0.0
    comp_m_min = 999.0
    comp_m_max = -999.0

    if has_comp and comp_monthly_df is not None:
        n_cur = len(x_vals)
        comp_sub = comp_monthly_df.tail(n_cur).reset_index(drop=True)
        n_pair = min(n_cur, len(comp_sub))
        if n_pair > 0:
            x_pair = x_vals[-n_pair:]
            comp_rev = [float(v) for v in comp_sub["gross_revenue"].iloc[-n_pair:]]
            comp_mc = [float(v) for v in comp_sub["margin_pct"].iloc[-n_pair:]]
            comp_lbls = [str(v) for v in comp_sub["month_label"].iloc[-n_pair:]]
            max_comp_gross = max(comp_rev, default=0.0)
            comp_m_min = min(comp_mc, default=999.0)
            comp_m_max = max(comp_mc, default=-999.0)
            traces.append(
                go.Bar(
                    x=x_pair,
                    y=comp_rev,
                    customdata=comp_lbls,
                    name=f"Fat. ({comp_tag})",
                    marker_color="rgba(148, 163, 184, 0.42)",
                    yaxis="y",
                    hovertemplate="<b>%{customdata}</b><br>Fat. Base: R$ %{y:,.2f}<extra></extra>",
                )
            )
            traces.append(
                go.Scatter(
                    x=x_pair,
                    y=comp_mc,
                    customdata=comp_lbls,
                    name=f"MC % ({comp_tag})",
                    mode="lines",
                    line={"color": "rgba(148, 163, 184, 0.78)", "width": 2, "dash": "dot"},
                    yaxis="y2",
                    hovertemplate="<b>%{customdata}</b><br>MC % Base: %{y:.1f}%<extra></extra>",
                )
            )

    # Linha: Margem de Contribuição % Atual (Eixo Secundário Y2)
    has_disc = "avg_discount_pct" in monthly_df.columns
    hover_line = (
        "<b>%{x}</b><br>MC %: %{y:.1f}%<br>Desconto Médio: %{customdata:.1f}%<extra></extra>"
        if has_disc
        else "<b>%{x}</b><br>MC %: %{y:.1f}%<extra></extra>"
    )
    custom_d = monthly_df["avg_discount_pct"].tolist() if has_disc else None

    line_trace = go.Scatter(
        x=x_vals,
        y=monthly_df["margin_pct"].tolist(),
        customdata=custom_d,
        name="MC % (Atual)" if has_comp else "Margem de Contribuição (%)",
        mode="lines+markers",
        line={"color": tokens["brass_500"], "width": 3},
        marker={"size": 7 if has_comp else 8, "color": tokens["brass_500"]},
        yaxis="y2",
        hovertemplate=hover_line,
    )
    traces.append(line_trace)

    fig = go.Figure(data=traces)

    if target_margin_pct is not None:
        fig.add_hline(
            y=target_margin_pct,
            yref="y2",
            line_dash="dash",
            line_color=tokens["warning"],
            line_width=2,
            annotation_text=f"Meta: {target_margin_pct:.1f}%",
            annotation_position="top left",
            annotation_yshift=8,
            annotation_bgcolor=tokens["surface_card"],
            annotation_borderpad=2,
            annotation_font_color=tokens["warning"],
        )

    m_min = min(float(monthly_df["margin_pct"].min()), comp_m_min)
    m_max = max(float(monthly_df["margin_pct"].max()), comp_m_max)
    y2_low = min(15.0, m_min - 3.0)
    y2_high = max(35.0, m_max + 3.0)
    max_gross = max(float(monthly_df["gross_revenue"].max()), max_comp_gross)
    yaxis_cfg: dict[str, object] = {
        "title": {"text": "Faturamento (R$)", "standoff": 8},
        "side": "left",
        "showgrid": True,
        "automargin": True,
    }
    if max_gross > 0.0:
        yaxis_cfg["range"] = [0.0, max_gross * 1.15]

    fig.update_layout(
        template=template_name,
        title=None,
        barmode="group",
        xaxis={"automargin": True},
        yaxis=yaxis_cfg,
        yaxis2={
            "title": {"text": "Margem (%)", "standoff": 8},
            "side": "right",
            "overlaying": "y",
            "range": [y2_low, y2_high],
            "tickformat": ".1f",
            "ticksuffix": "%",
            "showgrid": False,
            "automargin": True,
        },
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "xanchor": "right", "x": 1},
        height=245,
        margin={"l": 24, "r": 32, "t": 28, "b": 18},
    )
    return fig


def family_margin_chart(
    skus_df: pd.DataFrame,
    theme_mode: str = "light",
) -> go.Figure:
    """Gera barras horizontais de Margem de Contribuição (R$ e %) por Família (Tela 1)."""
    tokens = get_theme_tokens(theme_mode)
    template_name = "kyberna_dark" if theme_mode == "dark" else "kyberna_light"
    if skus_df.empty or "family" not in skus_df.columns:
        fig = go.Figure()
        fig.update_layout(template=template_name, title=None, height=245)
        return fig

    agg = skus_df.groupby("family", as_index=False).agg(
        gross_revenue=("gross_revenue", "sum"),
        contribution_margin=("contribution_margin", "sum"),
    )
    agg["margin_pct"] = (
        agg["contribution_margin"] / agg["gross_revenue"].replace(0.0, float("nan")) * 100.0
    ).fillna(0.0)
    agg = agg.sort_values("contribution_margin", ascending=True).reset_index(drop=True)

    texts = [
        f"{format_brl(float(cm), compact=True, decimals=1)} ({float(mp):.1f}%)"
        for cm, mp in zip(agg["contribution_margin"], agg["margin_pct"], strict=False)
    ]
    fig = go.Figure(
        go.Bar(
            y=agg["family"].tolist(),
            x=agg["contribution_margin"].tolist(),
            orientation="h",
            marker_color=tokens["teal_500"],
            text=texts,
            textposition="outside",
            cliponaxis=False,
            customdata=agg["gross_revenue"].tolist(),
            hovertemplate=(
                "<b>%{y}</b><br>Margem Contrib.: R$ %{x:,.2f}"
                "<br>Fat. Bruto: R$ %{customdata:,.2f}<extra></extra>"
            ),
        )
    )
    max_x = max(float(agg["contribution_margin"].max()) * 1.32, 1.0)
    fig.update_layout(
        template=template_name,
        title=None,
        height=245,
        margin={"l": 16, "r": 24, "t": 14, "b": 18},
        xaxis={
            "title": {"text": "Margem de Contribuição (R$)", "standoff": 8},
            "range": [0, max_x],
            "automargin": True,
        },
        yaxis={"title": None, "automargin": True},
    )
    return fig
