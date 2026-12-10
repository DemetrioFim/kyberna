from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

from src.ui.formatting import format_brl
from src.ui.theme import get_theme_tokens

_PVM_LABEL_MAP: dict[str, str] = {
    "mc_base": "MC Base<br>(Ant.)",
    "volume": "Efeito<br>Volume",
    "price": "Preço<br>Tabela",
    "mix": "Mix<br>Produtos",
    "disc_cost": "Desc. &<br>Custos",
    "mc_final": "MC<br>Atual",
}

_AXIS_PT_BR: dict[str, str] = {
    "gross_revenue": "Faturamento Bruto (R$)",
    "revenue": "Faturamento Bruto (R$)",
    "net_revenue": "Receita Líquida (R$)",
    "contribution_margin": "Margem de Contribuição (R$)",
    "margin_pct": "Margem de Contribuição (%)",
    "avg_discount_pct": "Desconto Médio (%)",
    "revenue_at_risk_brl": "Risco de Carteira (R$)",
    "positivation_pct": "Positivação (%)",
}


def _build_quadrant_annotations(
    work: pd.DataFrame,
    *,
    x_col: str,
    y_col: str,
    label_col: str,
    size_col: str | None,
    med_x: float,
    med_y: float,
    tokens: dict[str, str],
) -> tuple[list[go.layout.Annotation], list[float], list[float]]:
    """Constroi anotacoes dos 4 quadrantes, callouts extremos sem colisao e limites de eixos."""
    text_color = tokens.get("text_muted", "#64748b")
    quadrant_labels = (
        (0.98, 0.98, "right", "top", "Estrela", "Alto Vol. · Alta Margem"),
        (0.98, 0.02, "right", "bottom", "Volume sem Margem", "Alto Vol. · Baixa Margem"),
        (0.02, 0.98, "left", "top", "Margem sem Volume", "Baixo Vol. · Alta Margem"),
        (0.02, 0.02, "left", "bottom", "Atenção", "Baixo Vol. · Baixa Margem"),
    )
    annotations: list[go.layout.Annotation] = [
        go.layout.Annotation(
            xref="paper",
            yref="paper",
            x=qx,
            y=qy,
            xanchor=x_anchor,
            yanchor=y_anchor,
            text=f"<b>{q_title}</b><br><span style='font-size:10px;'>{q_sub}</span>",
            showarrow=False,
            opacity=0.72,
            bgcolor=tokens["surface_card"],
            borderpad=1,
            font={"size": 10.5, "color": text_color},
        )
        for qx, qy, x_anchor, y_anchor, q_title, q_sub in quadrant_labels
    ]

    x_arr = work[x_col].to_numpy(dtype=float)
    y_arr = work[y_col].to_numpy(dtype=float)
    pos_candidates = [int(x_arr.argmax()), int(y_arr.argmax()), int(y_arr.argmin())]
    if size_col and size_col in work.columns:
        pos_candidates.append(int(work[size_col].to_numpy(dtype=float).argmax()))

    extreme_positions = list(dict.fromkeys(pos_candidates))
    labels_list = work[label_col].astype(str).tolist()
    for pos in extreme_positions:
        px_val = float(x_arr[pos])
        py_val = float(y_arr[pos])
        annotations.append(
            go.layout.Annotation(
                x=px_val,
                y=py_val,
                text=labels_list[pos][:18],
                showarrow=True,
                arrowhead=0,
                arrowwidth=1,
                arrowcolor=tokens["text_muted"],
                ax=-36 if px_val >= med_x else 36,
                ay=24 if py_val >= med_y else -24,
                bgcolor=tokens["surface_card"],
                bordercolor=tokens["border_subtle"],
                borderpad=2,
                font={"size": 9.5, "color": tokens["text_primary"]},
            )
        )

    x_min, x_max = float(x_arr.min()), float(x_arr.max())
    y_min, y_max = float(y_arr.min()), float(y_arr.max())
    x_span = max(x_max - x_min, x_max * 0.25, 1.0)
    y_span = max(y_max - y_min, 5.0)
    return (
        annotations,
        [max(0.0, x_min - x_span * 0.14), x_max + x_span * 0.16],
        [y_min - y_span * 0.24, y_max + y_span * 0.28],
    )


def quadrant_scatter(
    df: pd.DataFrame,
    x_col: str,
    y_col: str,
    *,
    label_col: str,
    size_col: str | None = None,
    x_title: str | None = None,
    y_title: str | None = None,
    theme_mode: str = "light",
) -> go.Figure:
    """Gera gráfico de dispersão em 4 quadrantes com cortes nas medianas e rótulos sem colisão."""
    tokens = get_theme_tokens(theme_mode)
    template_name = "kyberna_dark" if theme_mode == "dark" else "kyberna_light"

    if df.empty:
        fig = go.Figure()
        fig.update_layout(template=template_name, title="Sem dados para o quadrante")
        return fig

    work = df.reset_index(drop=True)
    med_x = float(work[x_col].median())
    med_y = float(work[y_col].median())

    final_x_title = x_title or _AXIS_PT_BR.get(x_col, x_col.replace("_", " ").title())
    final_y_title = y_title or _AXIS_PT_BR.get(y_col, y_col.replace("_", " ").title())

    x_vals = work[x_col].to_numpy()
    y_vals = work[y_col].to_numpy()

    c_star = tokens.get("positive", "#0d9488")
    c_vol_no_margin = tokens.get("negative", "#e11d48")
    c_margin_no_vol = tokens.get("brass_500", "#0284c7")
    c_warning = tokens.get("warning", "#f59e0b")

    point_colors = [
        c_star
        if (x >= med_x and y >= med_y)
        else c_vol_no_margin
        if (x >= med_x and y < med_y)
        else c_margin_no_vol
        if (x < med_x and y >= med_y)
        else c_warning
        for x, y in zip(x_vals, y_vals, strict=False)
    ]

    marker_kwargs: dict[str, object] = {
        "color": point_colors,
        "opacity": 0.90,
        "line": {"width": 1, "color": tokens.get("border_subtle", "#e2e8f0")},
    }
    if size_col and size_col in work.columns:
        max_s = float(work[size_col].max())
        marker_kwargs["size"] = work[size_col]
        marker_kwargs["sizemode"] = "area"
        marker_kwargs["sizeref"] = 2.0 * max_s / (36.0**2) if max_s > 0 else 1.0
        marker_kwargs["sizemin"] = 8
    else:
        marker_kwargs["size"] = 12

    scatter_trace = go.Scatter(
        x=work[x_col],
        y=work[y_col],
        mode="markers",
        customdata=work[label_col],
        marker=marker_kwargs,
        hovertemplate=(
            f"<b>%{{customdata}}</b><br>{final_x_title}: %{{x:,.2f}}"
            f"<br>{final_y_title}: %{{y:,.1f}}%<extra></extra>"
        ),
    )

    fig = go.Figure(data=[scatter_trace])
    fig.add_vline(x=med_x, line_dash="dash", line_color=tokens["chart_zero_line"], opacity=0.8)
    fig.add_hline(y=med_y, line_dash="dash", line_color=tokens["chart_zero_line"], opacity=0.8)

    annotations, xaxis_range, yaxis_range = _build_quadrant_annotations(
        work,
        x_col=x_col,
        y_col=y_col,
        label_col=label_col,
        size_col=size_col,
        med_x=med_x,
        med_y=med_y,
        tokens=tokens,
    )

    fig.update_layout(
        template=template_name,
        title=None,
        xaxis={"title": final_x_title, "range": xaxis_range},
        yaxis={"title": final_y_title, "range": yaxis_range},
        annotations=annotations,
        showlegend=False,
        height=245,
        margin={"l": 24, "r": 24, "t": 14, "b": 28},
    )
    return fig


def pvm_bridge_chart(
    pvm_df: pd.DataFrame,
    theme_mode: str = "light",
) -> go.Figure:
    """Gera o grafico Waterfall da Bridge PVM (Volume, Preco, Mix e Desc./Custos)."""
    tokens = get_theme_tokens(theme_mode)
    template_name = "kyberna_dark" if theme_mode == "dark" else "kyberna_light"
    if pvm_df.empty:
        fig = go.Figure()
        fig.update_layout(template=template_name, title=None, height=245)
        return fig

    x_labels = [
        _PVM_LABEL_MAP.get(str(k), str(lbl))
        for k, lbl in zip(pvm_df["step_key"], pvm_df["label"], strict=False)
    ]
    text_values = [
        (
            f"+{format_brl(float(val), compact=True, decimals=1)}"
            if m == "relative" and float(val) > 0.0
            else format_brl(float(val), compact=True, decimals=1)
        )
        for val, m in zip(pvm_df["amount"], pvm_df["measure"], strict=False)
    ]
    fig = go.Figure(
        go.Waterfall(
            name="Bridge PVM",
            orientation="v",
            measure=pvm_df["measure"].tolist(),
            x=x_labels,
            y=pvm_df["amount"].tolist(),
            text=text_values,
            textposition="outside",
            textfont={"size": 11, "color": tokens["text_primary"]},
            outsidetextfont={"size": 11, "color": tokens["text_primary"]},
            cliponaxis=False,
            hovertemplate="<b>%{x}</b><br>Impacto: R$ %{y:,.2f}<extra></extra>",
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
        height=245,
        margin={"l": 16, "r": 16, "t": 22, "b": 34},
        xaxis={"tickangle": 0, "tickfont": {"size": 10}, "automargin": True},
        yaxis={"showgrid": False, "showticklabels": False, "title": ""},
        waterfallgap=0.28,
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


def recovery_by_virtue_chart(
    actions_df: pd.DataFrame,
    *,
    theme_mode: str = "light",
) -> go.Figure:
    """Ranking horizontal do potencial de recuperação em R$ por Virtude (Tela 4 Aba 1)."""
    tokens = get_theme_tokens(theme_mode)
    template_name = "kyberna_dark" if theme_mode == "dark" else "kyberna_light"
    if actions_df.empty:
        fig = go.Figure()
        fig.update_layout(template=template_name, title=None, height=245)
        return fig

    df = actions_df.sort_values("recoverable_brl", ascending=True).copy()
    labels = df["owner_pillar"].astype(str).tolist()
    values = df["recoverable_brl"].to_numpy(dtype=float)
    initiatives = df["initiative"].astype(str).tolist()
    text_labels = [format_brl(v, compact=True) for v in values]

    fig = go.Figure(
        go.Bar(
            y=labels,
            x=values,
            orientation="h",
            customdata=initiatives,
            marker_color=tokens["teal_500"],
            text=text_labels,
            textposition="outside",
            cliponaxis=False,
            hovertemplate="<b>%{y}</b><br>%{customdata}<br>Potencial: R$ %{x:,.0f}<extra></extra>",
        )
    )
    max_val = float(max(values)) if len(values) else 100.0
    fig.update_layout(
        template=template_name,
        title=None,
        height=245,
        margin={"l": 16, "r": 58, "t": 12, "b": 16},
        xaxis={
            "title": {"text": "Potencial Estimado de Recuperação (R$)", "standoff": 8},
            "tickprefix": "R$ ",
            "tickformat": ",.0f",
            "range": [0, max(max_val * 1.24, 1.0)],
            "automargin": True,
        },
        yaxis={"title": None, "automargin": True},
    )
    return fig
