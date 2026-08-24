import pandas as pd
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from pathlib import Path
import zipfile
import io
import gc
import sys

BASE_DIR = Path(r"C:\Users\Sandeep\Documents\Trading project\SOLUSDT")
AGG_DIR = BASE_DIR / "aggTrades"
OI_DIR = BASE_DIR / "open_interest" / "daily"
OUTPUT_DIR = BASE_DIR / "analysis"
OUTPUT_DIR.mkdir(exist_ok=True)

DTYPES = {
    "agg_trade_id": "int64",
    "price": "float32",
    "quantity": "float32",
    "first_trade_id": "int64",
    "last_trade_id": "int64",
    "transact_time": "int64",
    "is_buyer_maker": "bool",
}

def resample_month(month_file, interval="5min"):
    with zipfile.ZipFile(month_file) as zf:
        raw = zf.read(zf.namelist()[0])
    df = pd.read_csv(io.BytesIO(raw), dtype=DTYPES)
    df["time"] = pd.to_datetime(df["transact_time"], unit="ms", utc=True).dt.tz_convert("UTC")
    df["buy_vol"] = np.where(~df["is_buyer_maker"], df["quantity"], 0.0).astype("float32")
    df["sell_vol"] = np.where(df["is_buyer_maker"], df["quantity"], 0.0).astype("float32")

    agg = df.set_index("time").resample(interval).agg(
        open=("price", "first"),
        high=("price", "max"),
        low=("price", "min"),
        close=("price", "last"),
        total_vol=("quantity", "sum"),
        buy_vol=("buy_vol", "sum"),
        sell_vol=("sell_vol", "sum"),
        trades=("agg_trade_id", "count"),
    )
    del df
    gc.collect()
    agg["net_vol"] = agg["buy_vol"] - agg["sell_vol"]
    agg["buy_pct"] = np.where(agg["total_vol"] > 0, agg["buy_vol"] / agg["total_vol"] * 100, 50)
    return agg

def resample_all(interval="5min"):
    frames = []
    for m in range(1, 13):
        fp = AGG_DIR / f"SOLUSDT-aggTrades-2024-{m:02d}.zip"
        print(f"  [{m:02d}/12] {fp.name} ...", end=" ", flush=True)
        agg = resample_month(fp, interval)
        frames.append(agg)
        print(f"{agg['trades'].sum():,.0f} trades -> {len(agg)} bars")
    all_agg = pd.concat(frames)
    all_agg = all_agg[~all_agg.index.duplicated(keep="first")]
    all_agg = all_agg.sort_index()

    vol_mean = all_agg["total_vol"].rolling("24h", min_periods=12).mean()
    vol_std = all_agg["total_vol"].rolling("24h", min_periods=12).std()
    all_agg["vol_spike"] = (all_agg["total_vol"] - vol_mean) / vol_std.clip(lower=1e-10)
    all_agg["is_spike"] = all_agg["vol_spike"] > 2.5
    return all_agg

def detect_large_trades_all(percentile=99):
    all_large = []
    for m in range(1, 13):
        fp = AGG_DIR / f"SOLUSDT-aggTrades-2024-{m:02d}.zip"
        with zipfile.ZipFile(fp) as zf:
            df = pd.read_csv(io.BytesIO(zf.read(zf.namelist()[0])), dtype=DTYPES)
        df["time"] = pd.to_datetime(df["transact_time"], unit="ms", utc=True).dt.tz_convert("UTC")
        if m == 1:
            global_threshold = df["quantity"].quantile(percentile / 100)
        big = df[df["quantity"] >= global_threshold].copy()
        if len(big) > 0:
            big["direction"] = np.where(~big["is_buyer_maker"], "BUY", "SELL")
            all_large.append(big[["time", "price", "quantity", "direction"]])
        del df
        gc.collect()
        print(f"    month {m:02d}: {len(big)} large trades")
    return pd.concat(all_large) if all_large else pd.DataFrame(), global_threshold

def load_metrics():
    frames = []
    for fp in sorted(OI_DIR.glob("SOLUSDT-metrics-*.zip")):
        with zipfile.ZipFile(fp) as zf:
            frames.append(pd.read_csv(io.BytesIO(zf.read(zf.namelist()[0]))))
    m = pd.concat(frames, ignore_index=True)
    m["create_time"] = pd.to_datetime(m["create_time"])
    return m

def plot(agg, large, threshold, metrics):
    fig, axes = plt.subplots(5, 1, figsize=(22, 18), sharex=True,
                             gridspec_kw={"height_ratios": [3, 1.2, 1, 1, 1]})
    fig.patch.set_facecolor("#0e0e1a")
    fig.suptitle("SOLUSDT Aggressive Trade Analysis - 2024", fontsize=16, fontweight="bold", color="white", y=0.98)

    # Price + large trades
    ax = axes[0]
    ax.plot(agg.index, agg["close"], color="white", linewidth=0.4, alpha=0.9)
    ax.fill_between(agg.index, agg["low"], agg["high"], alpha=0.08, color="gray")
    if len(large) > 0:
        buys = large[large["direction"] == "BUY"]
        sells = large[large["direction"] == "SELL"]
        ax.scatter(buys["time"], buys["price"], color="#00ff88", marker="^", s=6, alpha=0.7, label=f"Large Buy (>{threshold:.0f} SOL)")
        ax.scatter(sells["time"], sells["price"], color="#ff4444", marker="v", s=6, alpha=0.7, label=f"Large Sell")
        ax.legend(loc="upper left", fontsize=8, facecolor="#1a1a2e", edgecolor="gray", labelcolor="white")
    ax.set_ylabel("Price (USDT)", color="white")
    ax.set_facecolor("#1a1a2e")
    ax.tick_params(colors="white")
    ax.grid(True, alpha=0.15)

    # Volume colored by aggression
    ax = axes[1]
    colors = np.where(agg["net_vol"] > 0, "#00ff88", "#ff4444")
    ax.bar(agg.index, agg["total_vol"], color=colors, width=0.004, alpha=0.5)
    ax.set_ylabel("Vol (SOL)", color="white")
    ax.set_facecolor("#1a1a2e")
    ax.tick_params(colors="white")
    ax.grid(True, alpha=0.15)

    # Net aggression
    ax = axes[2]
    colors = np.where(agg["net_vol"] > 0, "#00ff88", "#ff4444")
    ax.bar(agg.index, agg["net_vol"], color=colors, width=0.004, alpha=0.6)
    ax.axhline(0, color="gray", linewidth=0.5)
    ax.set_ylabel("Net Vol (SOL)", color="white")
    ax.set_facecolor("#1a1a2e")
    ax.tick_params(colors="white")
    ax.grid(True, alpha=0.15)

    # Buy %
    ax = axes[3]
    ax.plot(agg.index, agg["buy_pct"], color="#00ccff", linewidth=0.4)
    ax.axhline(50, color="gray", linewidth=0.5, linestyle="--")
    ax.fill_between(agg.index, 50, agg["buy_pct"], where=agg["buy_pct"] > 50, alpha=0.25, color="#00ff88")
    ax.fill_between(agg.index, 50, agg["buy_pct"], where=agg["buy_pct"] < 50, alpha=0.25, color="#ff4444")
    ax.set_ylabel("Buy %", color="white")
    ax.set_ylim(0, 100)
    ax.set_facecolor("#1a1a2e")
    ax.tick_params(colors="white")
    ax.grid(True, alpha=0.15)

    # Spike
    ax = axes[4]
    ax.plot(agg.index, agg["vol_spike"], color="#ffaa00", linewidth=0.4)
    ax.axhline(2.5, color="red", linewidth=0.7, linestyle="--", label="2.5 sigma")
    sp = agg[agg["is_spike"]]
    if len(sp) > 0:
        ax.scatter(sp.index, sp["vol_spike"], color="red", s=6, zorder=5)
    ax.set_ylabel("Spike (sigma)", color="white")
    ax.set_facecolor("#1a1a2e")
    ax.tick_params(colors="white")
    ax.grid(True, alpha=0.15)
    ax.legend(loc="upper left", fontsize=8, facecolor="#1a1a2e", edgecolor="gray", labelcolor="white")

    for a in axes:
        a.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
        a.xaxis.set_major_locator(mdates.MonthLocator())
    plt.tight_layout()
    out = OUTPUT_DIR / "aggressive_analysis.png"
    fig.savefig(out, dpi=150, facecolor="#0e0e1a", bbox_inches="tight")
    plt.close()
    return out

if __name__ == "__main__":
    print("=== SOLUSDT Aggressive Trade Detector ===\n")

    print("[1/4] Resampling aggTrades to 5min bars...")
    agg = resample_all("5min")
    print(f"  Total bars: {len(agg):,}\n")

    print("[2/4] Detecting large trades...")
    large, threshold = detect_large_trades_all(percentile=99)
    print(f"  Threshold: {threshold:.1f} SOL | Found: {len(large):,}\n")

    print("[3/4] Loading metrics...")
    metrics = load_metrics()

    total_buy = agg["buy_vol"].sum()
    total_sell = agg["sell_vol"].sum()
    total = total_buy + total_sell
    avg_taker = metrics["sum_taker_long_short_vol_ratio"].mean()
    avg_oi = metrics["sum_open_interest_value"].mean()

    print(f"""
{'='*60}
  SOLUSDT 2024 - AGGRESSIVE TRADE SUMMARY
{'='*60}
  Total Volume:      {total:,.0f} SOL
  Buy (taker):       {total_buy:,.0f} SOL ({total_buy/total*100:.1f}%)
  Sell (taker):      {total_sell:,.0f} SOL ({total_sell/total*100:.1f}%)
  Net Buy:           {total_buy - total_sell:+,.0f} SOL
  Total Bars:        {len(agg):,} (5min)
  Vol Spike Bars:    {agg['is_spike'].sum():,}
  Avg Taker B/S:     {avg_taker:.4f}
  Avg OI (USD):      ${avg_oi:,.0f}
{'='*60}""")

    print("\n  TOP 10 VOLUME SPIKES:")
    for _, r in agg.nlargest(10, "vol_spike").iterrows():
        d = "BUY" if r["net_vol"] > 0 else "SELL"
        print(f"    {r.name.strftime('%Y-%m-%d %H:%M')} | {r['total_vol']:>10,.0f} SOL | {d} | {r['vol_spike']:.1f}sigma | ${r['close']:,.2f}")

    print("\n  TOP 10 LARGEST TRADES:")
    for _, r in large.nlargest(10, "quantity").iterrows():
        print(f"    {r['time'].strftime('%Y-%m-%d %H:%M:%S')} | {r['quantity']:>8,.1f} SOL | {r['direction']} @ ${r['price']:,.2f}")

    print("\n[4/4] Generating chart...")
    out = plot(agg, large, threshold, metrics)
    print(f"  Saved: {out}")
    print("\nDone!")
