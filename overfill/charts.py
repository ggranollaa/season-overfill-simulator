"""Plotly charts shared by the pages. Colors are validated slots from the reference palette."""
from __future__ import annotations

import plotly.graph_objects as go

from . import config

BLUE, BLUE_LIGHT, ORANGE, GRAY, RED, GREEN = "#257de0", "#9cc3f0", "#f47230", "#8a8a8a", "#d93a3b", "#008a17"


def _base(fig: go.Figure, height: int, ytitle: str, weeks) -> go.Figure:
    fig.update_layout(height=height, margin=dict(l=10, r=10, t=30, b=10), plot_bgcolor="white",
                      legend=dict(orientation="h", y=-0.18), yaxis_title=ytitle, hovermode="x unified",
                      xaxis=dict(tickmode="array", tickvals=list(weeks), ticktext=[f"W{w}" for w in weeks]))
    fig.update_yaxes(gridcolor="#eeeeee", rangemode="tozero")
    return fig


def _events(fig: go.Figure, r, current_week: int | None = None) -> None:
    july4_ok = r.covers_season or (r.runout_week or 0) >= config.JULY4_PROMO_WEEK
    fig.add_vrect(x0=config.JULY4_ORDER_WEEKS[0] - 0.5, x1=config.JULY4_PROMO_WEEK + 0.5,
                  fillcolor=GREEN if july4_ok else RED, opacity=0.08, line_width=0,
                  annotation_text="July 4th sale", annotation_position="top left")
    fig.add_vrect(x0=config.MEMORIAL_DAY_WEEK - 0.5, x1=config.MEMORIAL_DAY_WEEK + 0.5, fillcolor=GRAY,
                  opacity=0.06, line_width=0, annotation_text="Memorial Day", annotation_position="top left")
    if current_week:
        fig.add_vline(x=current_week + 0.5, line=dict(color=GRAY, width=1, dash="dot"))
        fig.add_annotation(x=current_week + 0.5, y=1.06, yref="paper", text="today", showarrow=False,
                           font=dict(color=GRAY))
    if r.runout_week is not None:
        fig.add_vline(x=r.runout_week + 0.5, line=dict(color=RED, width=2))
        fig.add_annotation(x=r.runout_week + 0.5, y=0.97, yref="paper", text="out of stock", showarrow=False,
                           font=dict(color=RED), xanchor="right")


def weekly_detail(r, fill: float, current_week: int) -> go.Figure:
    """Analyst chart: actual + scenario shipments, orders and plan by week."""
    wk = r.weekly
    labels = [config.week_label(w) for w in wk.week]
    act, fut = wk[wk.type == "actual"], wk[wk.type == "scenario"]
    fig = go.Figure()
    fig.add_bar(x=act.week, y=act.shipped, name="Shipped (actual)", marker_color=BLUE,
                hovertemplate="Shipped %{y:,.0f}<extra></extra>")
    fig.add_bar(x=fut.week, y=fut.shipped, name=f"Shipped at {fill:.1%} fill", marker_color=BLUE_LIGHT,
                hovertemplate="Ship %{y:,.0f}<extra></extra>")
    fig.add_scatter(x=wk.week, y=wk.orders, name="Orders (actual + booked)", mode="lines+markers",
                    line=dict(color=ORANGE, width=2), marker=dict(size=8), customdata=labels,
                    hovertemplate="%{customdata}<br>Orders %{y:,.0f}<extra></extra>")
    fig.add_scatter(x=wk.week, y=wk.forecast, name="Forecast (plan)", mode="lines",
                    line=dict(color=GRAY, width=2, dash="dash"), hovertemplate="Plan %{y:,.0f}<extra></extra>")
    _events(fig, r, current_week)
    fig.update_layout(barmode="overlay", bargap=0.25)
    return _base(fig, 400, "Units per week", wk.week)


def overall(r, fill: float) -> go.Figure:
    """Stakeholder chart: what we planned to sell vs what we can supply, with the gap in red."""
    wk = r.weekly
    covered = wk.shipped.clip(upper=wk.forecast)
    gap = (wk.forecast - wk.shipped).clip(lower=0).where(wk.week >= (r.stockout_week or 99), 0)
    fig = go.Figure()
    fig.add_bar(x=wk.week, y=covered, name="Product we can supply", marker_color=BLUE,
                hovertemplate="Supplied %{y:,.0f}<extra></extra>")
    fig.add_bar(x=wk.week, y=gap, name="Planned sales with no product", marker_color=RED,
                hovertemplate="No product %{y:,.0f}<extra></extra>")
    fig.add_scatter(x=wk.week, y=wk.forecast, name="What we planned to sell", mode="lines",
                    line=dict(color=GRAY, width=2, dash="dash"), hovertemplate="Plan %{y:,.0f}<extra></extra>")
    fig.add_scatter(x=wk.week, y=wk.orders, name="What retailers ordered", mode="lines+markers",
                    line=dict(color=ORANGE, width=2), marker=dict(size=8),
                    hovertemplate="Ordered %{y:,.0f}<extra></extra>")
    _events(fig, r)
    fig.update_layout(barmode="stack", bargap=0.25)
    return _base(fig, 380, "Units per week", wk.week)


def promo_split(p: dict) -> go.Figure:
    pw = p["weekly"]
    fig = go.Figure()
    fig.add_bar(x=pw.week, y=pw.baseline, name="Baseline demand", marker_color=BLUE,
                hovertemplate="Baseline %{y:,.0f}<extra></extra>")
    fig.add_bar(x=pw.week, y=pw.lift, name=f"Promo lift ({p['driver']})", marker_color=ORANGE,
                hovertemplate="Promo lift %{y:,.0f}<extra></extra>")
    fig.add_scatter(x=pw.week, y=pw.forecast, name="Forecast", mode="lines", line=dict(color=GRAY, width=2, dash="dash"),
                    hovertemplate="Forecast %{y:,.0f}<extra></extra>")
    fig.update_layout(barmode="stack", bargap=0.25)
    return _base(fig, 320, "Units ordered", pw.week)


def orders_vs_pos(df) -> go.Figure:
    fig = go.Figure()
    fig.add_bar(x=df.Product, y=df["Orders vs plan"] * 100, name="Orders vs plan", marker_color=ORANGE,
                hovertemplate="%{x}<br>Orders %{y:+.1f}% vs plan<extra></extra>")
    fig.add_bar(x=df.Product, y=df["POS vs plan"] * 100, name="Shoppers (POS) vs plan", marker_color=BLUE,
                hovertemplate="%{x}<br>POS %{y:+.1f}% vs plan<extra></extra>")
    fig.add_hline(y=0, line=dict(color="#999", width=1))
    fig.update_layout(barmode="group", height=320, margin=dict(l=10, r=10, t=10, b=10), plot_bgcolor="white",
                      yaxis_title="% vs plan", legend=dict(orientation="h", y=-0.25), bargap=0.3, bargroupgap=0.08)
    fig.update_yaxes(gridcolor="#eeeeee", ticksuffix="%")
    return fig
