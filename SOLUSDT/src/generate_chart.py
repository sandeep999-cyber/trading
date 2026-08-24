from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from config import (
    ANALYSIS_DIR,
    BASE_TF,
    CHART_DIR,
    CHART_DEFAULT_SPAN,
    TIMEFRAMES,
)

LABEL_COLORS = {
    "extreme_buy": "#00c853",
    "extreme_sell": "#ff1744",
    "high_balanced": "#ffd600",
    "high_activity": "#2979ff",
}


def _filter_span(df: pd.DataFrame, span: str) -> pd.DataFrame:
    if df.empty or not span:
        return df

    cutoff = df["open_time"].max() - pd.Timedelta(span)
    return df[df["open_time"] >= cutoff].copy()


def _add_event_markers(
    fig,
    df: pd.DataFrame,
    row: int,
    showlegend: bool = True,
) -> None:
    for label, color in LABEL_COLORS.items():
        sub = df[df["activity_label"] == label]

        if sub.empty:
            continue

        if "sell" in label:
            y = sub["high"]
            symbol = "triangle-down"
        elif "buy" in label:
            y = sub["low"]
            symbol = "triangle-up"
        else:
            y = sub["close"]
            symbol = "circle"

        fig.add_trace(
            go.Scatter(
                x=sub["open_time"],
                y=y,
                mode="markers",
                name=label,
                marker=dict(
                    color=color,
                    size=8,
                    symbol=symbol,
                    opacity=0.85,
                ),
                showlegend=showlegend,
            ),
            row=row,
            col=1,
        )


def _add_5m_overlay(
    fig,
    tf: str,
    df: pd.DataFrame,
    span: str,
    row: int = 1,
) -> None:
    """
    Add small overlay markers showing where extreme 5m events
    occurred inside higher-timeframe candles.
    """
    if tf == BASE_TF:
        return

    overlay_path = ANALYSIS_DIR / tf / "overlay_from_5m.csv"

    if not overlay_path.exists():
        return

    overlay = pd.read_csv(overlay_path, parse_dates=["open_time"])

    overlay = overlay.merge(
        df[["open_time", "high", "low", "close"]],
        on="open_time",
        how="inner",
    )

    overlay = _filter_span(overlay, span)

    if overlay.empty:
        return

    buy_overlay = overlay[overlay["n_extreme_buy_5m"] > 0]
    sell_overlay = overlay[overlay["n_extreme_sell_5m"] > 0]
    balanced_overlay = overlay[overlay["n_high_balanced_5m"] > 0]

    if not buy_overlay.empty:
        fig.add_trace(
            go.Scatter(
                x=buy_overlay["open_time"],
                y=buy_overlay["low"],
                mode="markers",
                name="5m extreme buy overlay",
                marker=dict(
                    color="#00c853",
                    size=5,
                    symbol="circle",
                    opacity=0.45,
                ),
                showlegend=False,
            ),
            row=row,
            col=1,
        )

    if not sell_overlay.empty:
        fig.add_trace(
            go.Scatter(
                x=sell_overlay["open_time"],
                y=sell_overlay["high"],
                mode="markers",
                name="5m extreme sell overlay",
                marker=dict(
                    color="#ff1744",
                    size=5,
                    symbol="circle",
                    opacity=0.45,
                ),
                showlegend=False,
            ),
            row=row,
            col=1,
        )

    if not balanced_overlay.empty:
        fig.add_trace(
            go.Scatter(
                x=balanced_overlay["open_time"],
                y=balanced_overlay["close"],
                mode="markers",
                name="5m high balanced overlay",
                marker=dict(
                    color="#ffd600",
                    size=4,
                    symbol="circle",
                    opacity=0.35,
                ),
                showlegend=False,
            ),
            row=row,
            col=1,
        )


def generate_tf_chart(tf: str, span: str = CHART_DEFAULT_SPAN) -> Path:
    feature_path = ANALYSIS_DIR / tf / "activity_features.csv"

    if not feature_path.exists():
        raise FileNotFoundError(feature_path)

    df = pd.read_csv(feature_path, parse_dates=["open_time"])
    df = _filter_span(df, span)

    fig = make_subplots(
        rows=4,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.04,
        row_heights=[0.45, 0.18, 0.18, 0.19],
        subplot_titles=[
            f"{tf} Price",
            "Volume Percentile",
            "Taker Buy / Sell Volume",
            "Activity Scores",
        ],
    )

    # Panel 1: Price.
    fig.add_trace(
        go.Candlestick(
            x=df["open_time"],
            open=df["open"],
            high=df["high"],
            low=df["low"],
            close=df["close"],
            name="price",
        ),
        row=1,
        col=1,
    )

    _add_event_markers(fig, df, row=1, showlegend=True)
    _add_5m_overlay(fig, tf, df, span, row=1)

    # Panel 2: Total activity percentile.
    fig.add_trace(
        go.Scatter(
            x=df["open_time"],
            y=df["volume_pct"],
            name="volume_pct",
            line=dict(color="#90a4ae", width=1.2),
        ),
        row=2,
        col=1,
    )

    fig.add_hline(y=90, line_dash="dot", row=2, col=1)
    fig.add_hline(y=75, line_dash="dot", row=2, col=1)
    fig.add_hline(y=50, line_dash="dot", row=2, col=1)

    # Panel 3: Taker buy vs sell volume.
    fig.add_trace(
        go.Bar(
            x=df["open_time"],
            y=df["taker_buy_volume"],
            name="taker_buy_volume",
            marker_color="#00c853",
            opacity=0.7,
        ),
        row=3,
        col=1,
    )

    fig.add_trace(
        go.Bar(
            x=df["open_time"],
            y=-df["taker_sell_volume"],
            name="taker_sell_volume",
            marker_color="#ff1744",
            opacity=0.7,
        ),
        row=3,
        col=1,
    )

    # Panel 4: Activity scores.
    fig.add_trace(
        go.Scatter(
            x=df["open_time"],
            y=df["buy_activity_score"],
            name="buy_activity_score",
            line=dict(color="#00c853", width=1.2),
        ),
        row=4,
        col=1,
    )

    fig.add_trace(
        go.Scatter(
            x=df["open_time"],
            y=df["sell_activity_score"],
            name="sell_activity_score",
            line=dict(color="#ff1744", width=1.2),
        ),
        row=4,
        col=1,
    )

    fig.add_hline(y=90, line_dash="dot", row=4, col=1)
    fig.add_hline(y=75, line_dash="dot", row=4, col=1)
    fig.add_hline(y=50, line_dash="dot", row=4, col=1)

    fig.update_layout(
        height=1000,
        title=f"SOLUSDT {tf} Market Activity Indicator",
        xaxis_rangeslider_visible=False,
        legend=dict(orientation="h", yanchor="bottom", y=1.02),
    )

    fig.update_yaxes(range=[0, 105], row=2, col=1)
    fig.update_yaxes(range=[0, 105], row=4, col=1)

    out_dir = CHART_DIR / tf
    out_dir.mkdir(parents=True, exist_ok=True)

    out_path = out_dir / "market_activity.html"
    fig.write_html(str(out_path))

    print(f"Saved {out_path}")
    return out_path


def generate_dashboard(span: str = CHART_DEFAULT_SPAN) -> Path:
    """
    Generate a simple aligned multi-timeframe dashboard.

    Each timeframe gets:
        one price row
        one score row
    """
    rows = len(TIMEFRAMES) * 2

    subplot_titles = []
    for tf in TIMEFRAMES:
        subplot_titles.append(f"{tf} price")
        subplot_titles.append(f"{tf} scores")

    fig = make_subplots(
        rows=rows,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.03,
        subplot_titles=subplot_titles,
    )

    for i, tf in enumerate(TIMEFRAMES):
        price_row = i * 2 + 1
        score_row = i * 2 + 2

        feature_path = ANALYSIS_DIR / tf / "activity_features.csv"

        if not feature_path.exists():
            continue

        df = pd.read_csv(feature_path, parse_dates=["open_time"])
        df = _filter_span(df, span)

        if df.empty:
            continue

        fig.add_trace(
            go.Candlestick(
                x=df["open_time"],
                open=df["open"],
                high=df["high"],
                low=df["low"],
                close=df["close"],
                name=f"{tf} price",
                showlegend=False,
            ),
            row=price_row,
            col=1,
        )

        _add_event_markers(
            fig,
            df,
            row=price_row,
            showlegend=False,
        )

        _add_5m_overlay(
            fig,
            tf,
            df,
            span,
            row=price_row,
        )

        fig.add_trace(
            go.Scatter(
                x=df["open_time"],
                y=df["buy_activity_score"],
                name=f"{tf} buy score",
                line=dict(color="#00c853", width=1),
                showlegend=False,
            ),
            row=score_row,
            col=1,
        )

        fig.add_trace(
            go.Scatter(
                x=df["open_time"],
                y=df["sell_activity_score"],
                name=f"{tf} sell score",
                line=dict(color="#ff1744", width=1),
                showlegend=False,
            ),
            row=score_row,
            col=1,
        )

        fig.add_hline(y=90, line_dash="dot", row=score_row, col=1)
        fig.add_hline(y=75, line_dash="dot", row=score_row, col=1)
        fig.add_hline(y=50, line_dash="dot", row=score_row, col=1)

        fig.update_yaxes(range=[0, 105], row=score_row, col=1)

    fig.update_layout(
        height=3000,
        title="SOLUSDT Multi-Timeframe Activity Dashboard",
        xaxis_rangeslider_visible=False,
    )

    CHART_DIR.mkdir(parents=True, exist_ok=True)
    out_path = CHART_DIR / "dashboard.html"
    fig.write_html(str(out_path))

    print(f"Saved {out_path}")
    return out_path


def generate_index() -> Path:
    CHART_DIR.mkdir(parents=True, exist_ok=True)

    items = []

    dashboard_path = CHART_DIR / "dashboard.html"
    if dashboard_path.exists():
        items.append(
            '<li><a href="dashboard.html">Multi-Timeframe Dashboard</a></li>'
        )

    for tf in TIMEFRAMES:
        chart_path = CHART_DIR / tf / "market_activity.html"

        if chart_path.exists():
            items.append(
                f'<li><a href="{tf}/market_activity.html">{tf} chart</a></li>'
            )

    html = f"""
    <html>
        <head>
            <title>SOLUSDT Market Activity Indicator</title>
        </head>
        <body>
            <h1>SOLUSDT Market Activity Indicator</h1>
            <ul>
                {''.join(items)}
            </ul>
        </body>
    </html>
    """

    out_path = CHART_DIR / "index.html"
    out_path.write_text(html)

    print(f"Saved {out_path}")
    return out_path


if __name__ == "__main__":
    for tf in TIMEFRAMES:
        try:
            generate_tf_chart(tf)
        except FileNotFoundError as exc:
            print(f"Skipped {tf}: {exc}")

    try:
        generate_dashboard()
    except Exception as exc:
        print(f"Dashboard generation skipped: {exc}")

    generate_index()
