"""
SOLUSDT Aggressive Trade Analysis Pipeline
==========================================

WARNING: This script is a quantitative research and diagnostic tool. It does not
constitute financial or investment advice. Cryptocurrency markets are highly
volatile and subject to exchange counterparty risk. Past performance of
microstructure signals is not indicative of future results. Algorithmic trading
involves significant risk of capital loss. Ensure rigorous out-of-sample testing
and Transaction Cost Analysis (TCA) before any live deployment.

Architecture:
    - PipelineConfig:   Pydantic-settings based configuration from config.yaml
    - DataIngestor:     Memory-efficient aggTrades ingestion with gap handling
    - MacroDataIngestor: BTC/USDT data for macro correlation overlay
    - MicrostructureCalculator: Seasonality-adjusted features and thresholds
    - SignalGenerator:  Dual-timeframe signals with macro filter and TCA proxy
    - Visualizer:       Multi-panel chart generation
    - Pipeline:         Orchestrator
"""

from __future__ import annotations

import gc
import io
import logging
import sys
import time as time_mod
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import numpy as np
import pandas as pd
import yaml
from pydantic import BaseModel

# ---------------------------------------------------------------------------
# Logging Setup
# ---------------------------------------------------------------------------

def _setup_logging(cfg: "PipelineConfig") -> logging.Logger:
    logger = logging.getLogger("aggressive_trades")
    logger.setLevel(getattr(logging, cfg.log_level))
    formatter = logging.Formatter(
        cfg.log_format, datefmt=cfg.log_date_format
    )
    if cfg.log_file:
        fh = logging.FileHandler(cfg.log_file)
        fh.setFormatter(formatter)
        logger.addHandler(fh)
    else:
        sh = logging.StreamHandler(sys.stdout)
        sh.setFormatter(formatter)
        logger.addHandler(sh)
    return logger


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

class PathsConfig(BaseModel):
    agg_trades_dir: str = "SOLUSDT/aggTrades"
    klines_dir: str = "SOLUSDT/klines"
    open_interest_dir: str = "SOLUSDT/open_interest/daily"
    btc_klines_dir: str = "BTCUSDT/klines"
    output_dir: str = "SOLUSDT/analysis/aggressive"


class DataConfig(BaseModel):
    year: int = 2024
    base_timeframe: str = "1min"
    macro_timeframe: str = "1h"
    aggregate_timeframe: str = "5min"
    chunk_size: int = 500_000


class MemoryConfig(BaseModel):
    use_polars: bool = False
    gc_frequency: int = 1
    max_dataframe_mb: int = 2048


class GapHandlingConfig(BaseModel):
    method: str = "ffill_bfill"
    max_gap_bars: int = 6
    fill_value: Optional[float] = None


class ThresholdsConfig(BaseModel):
    percentile: float = 99.0
    rolling_window_days: int = 30
    min_samples: int = 100
    use_notional: bool = True


class SeasonalityConfig(BaseModel):
    enabled: bool = True
    volume_zscore_method: str = "hour_dow"
    min_history_bars: int = 50
    spike_sigma_threshold: float = 2.5


class DualTimeframeConfig(BaseModel):
    signal_timeframe: str = "1min"
    macro_filter_timeframe: str = "1h"
    output_timeframe: str = "5min"


class MacroFilterConfig(BaseModel):
    enabled: bool = True
    auto_download: bool = True
    btc_drop_sigma: float = 2.0
    btc_lookback_hours: int = 24
    suppression_duration_bars: int = 12


class ExecutionConfig(BaseModel):
    taker_fee_pct: float = 0.04
    slippage_bps: float = 5.0
    min_expected_move_bps: float = 15.0
    round_trip_multiplier: int = 2


class SignalsConfig(BaseModel):
    volume_spike_sigma: float = 2.5
    large_trade_min_notional: Optional[float] = None
    imbalance_threshold: float = 0.3
    aggression_score_min: float = 70.0


class VisualizationConfig(BaseModel):
    chart_dpi: int = 150
    default_span_days: int = 7
    chart_style: str = "dark"
    background_color: str = "#0e0e1a"
    panel_background: str = "#1a1a2e"
    color_buy: str = "#00ff88"
    color_sell: str = "#ff4444"
    color_neutral: str = "#00ccff"
    color_spike: str = "#ffaa00"
    color_btc: str = "#f7931a"


class PipelineConfig(BaseModel):
    """Root configuration loaded from config.yaml with env-var overrides."""
    symbol: str = "SOLUSDT"
    btc_symbol: str = "BTCUSDT"
    paths: PathsConfig = PathsConfig()
    data: DataConfig = DataConfig()
    memory: MemoryConfig = MemoryConfig()
    gap_handling: GapHandlingConfig = GapHandlingConfig()
    thresholds: ThresholdsConfig = ThresholdsConfig()
    seasonality: SeasonalityConfig = SeasonalityConfig()
    dual_timeframe: DualTimeframeConfig = DualTimeframeConfig()
    macro_filter: MacroFilterConfig = MacroFilterConfig()
    execution: ExecutionConfig = ExecutionConfig()
    signals: SignalsConfig = SignalsConfig()
    visualization: VisualizationConfig = VisualizationConfig()
    log_level: str = "INFO"
    log_format: str = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
    log_date_format: str = "%Y-%m-%d %H:%M:%S"
    log_file: Optional[str] = None

    @classmethod
    def from_yaml(cls, path: Union[str, Path]) -> "PipelineConfig":
        path = Path(path)
        if path.exists():
            with open(path, "r") as f:
                raw = yaml.safe_load(f) or {}
            return cls(**_flatten_yaml(raw))
        return cls()

    def resolve_paths(self, project_root: Path) -> "ResolvedPaths":
        return ResolvedPaths(
            agg_trades_dir=project_root / self.paths.agg_trades_dir,
            klines_dir=project_root / self.paths.klines_dir,
            open_interest_dir=project_root / self.paths.open_interest_dir,
            btc_klines_dir=project_root / self.paths.btc_klines_dir,
            output_dir=project_root / self.paths.output_dir,
            project_root=project_root,
        )


class ResolvedPaths(BaseModel):
    agg_trades_dir: Path
    klines_dir: Path
    open_interest_dir: Path
    btc_klines_dir: Path
    output_dir: Path
    project_root: Path


def _flatten_yaml(raw: Dict[str, Any]) -> Dict[str, Any]:
    """Flatten nested YAML sections for Pydantic, respecting model structure."""
    flat: Dict[str, Any] = {}
    for key, value in raw.items():
        if key == "logging" and isinstance(value, dict):
            flat["log_level"] = value.get("level", "INFO")
            flat["log_format"] = value.get("format", "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s")
            flat["log_date_format"] = value.get("date_format", "%Y-%m-%d %H:%M:%S")
            flat["log_file"] = value.get("file")
        elif isinstance(value, dict) and key in PipelineConfig.model_fields:
            flat[key] = value
        else:
            flat[key] = value
    return flat


# ---------------------------------------------------------------------------
# AggTrade CSV Column Types (memory-optimized)
# ---------------------------------------------------------------------------

AGGTRADE_DTYPES: Dict[str, str] = {
    "agg_trade_id": "int64",
    "price": "float32",
    "quantity": "float32",
    "first_trade_id": "int64",
    "last_trade_id": "int64",
    "transact_time": "int64",
    "is_buyer_maker": "bool",
}

KLINE_DTYPES: Dict[str, str] = {
    "open": "float32",
    "high": "float32",
    "low": "float32",
    "close": "float32",
    "volume": "float32",
    "quote_volume": "float32",
    "taker_buy_volume": "float32",
    "taker_buy_quote_volume": "float32",
    "count": "int32",
}


# ---------------------------------------------------------------------------
# Data Ingestor
# ---------------------------------------------------------------------------

class DataIngestor:
    """Memory-efficient ingestion of monthly aggTrade ZIP files."""

    TF_MAP: Dict[str, str] = {
        "1min": "1min",
        "5min": "5min",
        "15min": "15min",
        "1h": "1h",
        "4h": "4h",
    }

    def __init__(
        self,
        paths: ResolvedPaths,
        config: PipelineConfig,
        logger: logging.Logger,
    ) -> None:
        self.paths = paths
        self.config = config
        self.logger = logger

    def load_month(self, month: int, timeframe: str = "1min") -> pd.DataFrame:
        fp = self.paths.agg_trades_dir / f"{self.config.symbol}-aggTrades-{self.config.data.year}-{month:02d}.zip"
        if not fp.exists():
            self.logger.warning("Missing month file: %s", fp)
            return pd.DataFrame()

        with zipfile.ZipFile(fp) as zf:
            raw = zf.read(zf.namelist()[0])

        df = pd.read_csv(io.BytesIO(raw), dtype=AGGTRADE_DTYPES)
        df["time"] = pd.to_datetime(df["transact_time"], unit="ms", utc=True)

        df["buy_vol"] = np.where(~df["is_buyer_maker"], df["quantity"], 0.0).astype("float32")
        df["sell_vol"] = np.where(df["is_buyer_maker"], df["quantity"], 0.0).astype("float32")
        df["notional_usd"] = (df["price"] * df["quantity"]).astype("float32")

        agg = df.set_index("time").resample(timeframe).agg(
            open=("price", "first"),
            high=("price", "max"),
            low=("price", "min"),
            close=("price", "last"),
            total_vol=("quantity", "sum"),
            buy_vol=("buy_vol", "sum"),
            sell_vol=("sell_vol", "sum"),
            notional_usd=("notional_usd", "sum"),
            trades=("agg_trade_id", "count"),
        )

        del df
        gc.collect()

        agg["net_vol"] = (agg["buy_vol"] - agg["sell_vol"]).astype("float32")
        agg["buy_pct"] = np.where(
            agg["total_vol"] > 0,
            agg["buy_vol"] / agg["total_vol"] * 100,
            50.0,
        ).astype("float32")

        return agg

    def load_all(self, timeframe: str = "1min") -> pd.DataFrame:
        frames: List[pd.DataFrame] = []
        months = range(1, 13)
        for m in months:
            self.logger.info("[%02d/12] Loading month %02d...", m, m)
            agg = self.load_month(m, timeframe)
            if not agg.empty:
                frames.append(agg)
                self.logger.info(
                    "  %s: %s trades -> %s bars",
                    f"{self.config.symbol}-aggTrades-{self.config.data.year}-{m:02d}.zip",
                    f"{agg['trades'].sum():,.0f}",
                    len(agg),
                )
            if self.config.memory.gc_frequency > 0 and m % self.config.memory.gc_frequency == 0:
                gc.collect()

        if not frames:
            self.logger.error("No data loaded for any month!")
            return pd.DataFrame()

        all_data = pd.concat(frames)
        all_data = all_data[~all_data.index.duplicated(keep="first")]
        all_data = all_data.sort_index()

        self.logger.info("Total bars loaded: %s", f"{len(all_data):,}")
        mem_mb = all_data.memory_usage(deep=True).sum() / (1024 * 1024)
        self.logger.info("DataFrame memory usage: %.1f MB", mem_mb)
        if mem_mb > self.config.memory.max_dataframe_mb:
            self.logger.warning(
                "Memory usage (%.1f MB) exceeds threshold (%d MB)",
                mem_mb,
                self.config.memory.max_dataframe_mb,
            )

        return all_data

    def load_large_trades(
        self,
    ) -> List[pd.DataFrame]:
        """Detect large individual trades using a rolling 30-day percentile.

        The percentile is computed on INDIVIDUAL trade notionals (price x qty),
        not bar aggregates. Threshold(t) = median of daily p99 values over the
        trailing 30 days, shifted by one day (strictly historical, no lookahead).
        Days before the minimum-history warmup produce no detections.
        """
        pct = self.config.thresholds.percentile / 100.0
        window_days = self.config.thresholds.rolling_window_days
        min_days = max(3, min(self.config.thresholds.min_samples, 30))
        use_notional = self.config.thresholds.use_notional

        all_large: List[pd.DataFrame] = []
        daily_p99_frames: List[pd.Series] = []
        total_detected = 0
        warmup_skipped = 0

        for m in range(1, 13):
            fp = self.paths.agg_trades_dir / f"{self.config.symbol}-aggTrades-{self.config.data.year}-{m:02d}.zip"
            if not fp.exists():
                continue

            with zipfile.ZipFile(fp) as zf:
                df = pd.read_csv(io.BytesIO(zf.read(zf.namelist()[0])), dtype=AGGTRADE_DTYPES)

            df["time"] = pd.to_datetime(df["transact_time"], unit="ms", utc=True)
            df["notional_usd"] = (df["price"].astype("float64") * df["quantity"].astype("float64"))
            df["direction"] = np.where(~df["is_buyer_maker"], "BUY", "SELL")
            df["size_metric"] = df["notional_usd"] if use_notional else df["quantity"].astype("float64")

            # Daily p99 of individual trade sizes (cheap: groupby on ~31 keys).
            day_key = df["time"].dt.floor("D")
            daily_p99_frames.append(
                df.groupby(day_key)["size_metric"].quantile(pct).rename("p99")
            )

            # Build strictly-historical threshold series from all daily p99s so far.
            daily = pd.concat(daily_p99_frames)
            daily = daily[~daily.index.duplicated(keep="last")].sort_index()
            full_days = pd.date_range(daily.index.min(), daily.index.max(), freq="D", tz="UTC")
            p99_full = daily.reindex(full_days).ffill()
            thr_daily = (
                p99_full.rolling(f"{window_days}D", min_periods=min_days).median().shift(1)
            )

            df["_day"] = day_key
            df = df.merge(thr_daily.rename("threshold"), left_on="_day", right_index=True, how="left")

            warmup_mask = df["threshold"].isna()
            warmup_skipped += int(warmup_mask.sum())

            big = df[(~warmup_mask) & (df["size_metric"] >= df["threshold"])].copy()
            big["threshold_at_time"] = big["threshold"]

            if len(big) > 0:
                total_detected += len(big)
                all_large.append(
                    big[[
                        "time", "price", "quantity", "notional_usd",
                        "direction", "size_metric", "threshold_at_time",
                    ]]
                )

            thr_min = float(thr_daily.dropna().min()) if thr_daily.notna().any() else 0.0
            thr_max = float(thr_daily.dropna().max()) if thr_daily.notna().any() else 0.0
            if use_notional:
                self.logger.info(
                    "  Month %02d: %d large trades (thr range $%s - $%s)",
                    m, len(big), f"{thr_min:,.0f}", f"{thr_max:,.0f}",
                )
            else:
                self.logger.info(
                    "  Month %02d: %d large trades (thr range %.1f - %.1f SOL)",
                    m, len(big), thr_min, thr_max,
                )

            del df, big
            gc.collect()

        metric_label = "USD notional" if use_notional else "base quantity"
        self.logger.info(
            "Large-trade detection: %d trades >= rolling %d-day p%.0f (%s); %d trades skipped during warmup",
            total_detected,
            window_days,
            self.config.thresholds.percentile,
            metric_label,
            warmup_skipped,
        )

        return all_large


# ---------------------------------------------------------------------------
# Macro Data Ingestor (BTC/USDT)
# ---------------------------------------------------------------------------

class MacroDataIngestor:
    """Load (and optionally auto-download) BTC/USDT klines for macro overlay."""

    VISION_BASE_URL = "https://data.binance.vision/data/futures/um/monthly/klines"

    def __init__(
        self,
        paths: ResolvedPaths,
        config: PipelineConfig,
        logger: logging.Logger,
    ) -> None:
        self.paths = paths
        self.config = config
        self.logger = logger

    @property
    def _btc_dir(self) -> Path:
        return self.paths.btc_klines_dir / self.config.dual_timeframe.macro_filter_timeframe

    def _month_file(self, month: int) -> Path:
        symbol = self.config.btc_symbol
        tf = self.config.dual_timeframe.macro_filter_timeframe
        name = f"{symbol}-{tf}-{self.config.data.year}-{month:02d}.zip"
        return self._btc_dir / name

    def ensure_btc_data(self) -> None:
        """Download missing monthly kline ZIPs from Binance Vision."""
        if not self.config.macro_filter.enabled or not self.config.macro_filter.auto_download:
            return

        tf = self.config.dual_timeframe.macro_filter_timeframe
        self._btc_dir.mkdir(parents=True, exist_ok=True)

        for m in range(1, 13):
            dest = self._month_file(m)
            if dest.exists():
                continue
            url = (
                f"{self.VISION_BASE_URL}/{self.config.btc_symbol}/{tf}/{dest.name}"
            )
            self.logger.info("  Downloading %s ...", dest.name)
            if self._download_file(url, dest):
                size_mb = dest.stat().st_size / (1024 * 1024)
                self.logger.info("  [OK] %.1f MB", size_mb)
            else:
                self.logger.warning("  [FAIL] Could not download %s", url)

    @staticmethod
    def _download_file(url: str, dest: Path, retries: int = 2, timeout_s: int = 60) -> bool:
        tmp = dest.with_suffix(".zip.part")
        for attempt in range(1, retries + 1):
            try:
                with urllib.request.urlopen(url, timeout=timeout_s) as resp, open(tmp, "wb") as out:
                    while True:
                        chunk = resp.read(1024 * 256)
                        if not chunk:
                            break
                        out.write(chunk)
                tmp.replace(dest)
                return True
            except (urllib.error.URLError, OSError) as exc:
                if attempt < retries:
                    time_mod.sleep(2)
                else:
                    logging.getLogger("aggressive_trades").debug("Download error: %s", exc)
        if tmp.exists():
            tmp.unlink()
        return False

    def load_btc_klines(self) -> pd.DataFrame:
        btc_dir = self._btc_dir
        if not btc_dir.exists():
            self.logger.warning("BTC klines directory not found: %s", btc_dir)
            return pd.DataFrame()

        year = self.config.data.year
        frames: List[pd.DataFrame] = []

        for m in range(1, 13):
            fp = self._month_file(m)
            if not fp.exists():
                self.logger.warning("Missing BTC kline: %s", fp)
                continue
            try:
                with zipfile.ZipFile(fp) as zf:
                    raw = zf.read(zf.namelist()[0])
                df = pd.read_csv(io.BytesIO(raw))
                if len(df.columns) >= 12:
                    df.columns = [
                        "open_time", "open", "high", "low", "close", "volume",
                        "close_time", "quote_volume", "count",
                        "taker_buy_volume", "taker_buy_quote_volume", "ignore",
                    ]
                    for col in ["open", "high", "low", "close", "volume"]:
                        df[col] = pd.to_numeric(df[col], errors="coerce").astype("float32")
                    df["time"] = pd.to_datetime(df["open_time"], unit="ms", utc=True)
                    df = df.set_index("time").sort_index()
                    df = df[["open", "high", "low", "close", "volume"]].copy()
                    frames.append(df)
                self.logger.info("  Month %02d: %d BTC bars loaded", m, len(df))
            except Exception as e:
                self.logger.error("Error loading BTC data for month %02d: %s", m, e)

        if not frames:
            return pd.DataFrame()

        btc = pd.concat(frames)
        btc = btc[~btc.index.duplicated(keep="first")]
        btc = btc.sort_index()
        return btc


# ---------------------------------------------------------------------------
# Microstructure Calculator
# ---------------------------------------------------------------------------

class MicrostructureCalculator:
    """Compute seasonality-adjusted microstructure features."""

    def __init__(self, config: PipelineConfig, logger: logging.Logger) -> None:
        self.config = config
        self.logger = logger

    def handle_gaps(self, agg: pd.DataFrame) -> pd.DataFrame:
        """Forward-fill/backfill missing bars to prevent zero-volume interpretation."""
        method = self.config.gap_handling.method
        max_gap = self.config.gap_handling.max_gap_bars

        numeric_cols = agg.select_dtypes(include=[np.number]).columns
        nan_counts_before = agg[numeric_cols].isna().sum().sum()

        if method == "ffill":
            agg[numeric_cols] = agg[numeric_cols].ffill(limit=max_gap)
        elif method == "bfill":
            agg[numeric_cols] = agg[numeric_cols].bfill(limit=max_gap)
        elif method == "ffill_bfill":
            agg[numeric_cols] = agg[numeric_cols].ffill(limit=max_gap)
            agg[numeric_cols] = agg[numeric_cols].bfill(limit=max_gap)
        elif method == "interpolate":
            agg[numeric_cols] = agg[numeric_cols].interpolate(method="linear", limit=max_gap)
            agg[numeric_cols] = agg[numeric_cols].bfill(limit=max_gap)

        nan_counts_after = agg[numeric_cols].isna().sum().sum()
        filled = nan_counts_before - nan_counts_after
        self.logger.info(
            "Gap handling (%s): filled %d NaN values (%d remaining)",
            method,
            filled,
            nan_counts_after,
        )

        if nan_counts_after > 0:
            self.logger.warning(
                "%d NaN values remain after gap handling. "
                "Consider increasing max_gap_bars or checking data quality.",
                nan_counts_after,
            )

        return agg

    def compute_seasonal_volume_zscore(self, agg: pd.DataFrame) -> pd.DataFrame:
        """Compute volume Z-score adjusted for intraday seasonality.

        Instead of comparing current volume against a simple 24h rolling mean,
        compare against the historical mean and std for this specific
        hour-of-day and day-of-week combination.
        """
        if not self.config.seasonality.enabled:
            self.logger.info("Seasonality disabled, using rolling 24h Z-score")
            return self._compute_rolling_zscore(agg)

        method = self.config.seasonality.volume_zscore_method
        min_bars = self.config.seasonality.min_history_bars

        agg = agg.copy()
        agg["hour"] = agg.index.hour
        agg["dow"] = agg.index.dayofweek

        vol = agg["total_vol"].copy()
        shifted_vol = vol.shift(1)

        if method == "hour_dow":
            agg["vol_mean"] = shifted_vol.groupby([agg["hour"], agg["dow"]]).transform(
                lambda x: x.expanding(min_periods=min_bars).mean()
            )
            agg["vol_std"] = shifted_vol.groupby([agg["hour"], agg["dow"]]).transform(
                lambda x: x.expanding(min_periods=min_bars).std()
            )
        elif method == "hour":
            agg["vol_mean"] = shifted_vol.groupby(agg["hour"]).transform(
                lambda x: x.expanding(min_periods=min_bars).mean()
            )
            agg["vol_std"] = shifted_vol.groupby(agg["hour"]).transform(
                lambda x: x.expanding(min_periods=min_bars).std()
            )
        elif method == "dow":
            agg["vol_mean"] = shifted_vol.groupby(agg["dow"]).transform(
                lambda x: x.expanding(min_periods=min_bars).mean()
            )
            agg["vol_std"] = shifted_vol.groupby(agg["dow"]).transform(
                lambda x: x.expanding(min_periods=min_bars).std()
            )
        else:
            return self._compute_rolling_zscore(agg)

        agg["vol_std"] = agg["vol_std"].clip(lower=1e-10)
        agg["vol_spike"] = ((vol - agg["vol_mean"]) / agg["vol_std"]).astype("float32")
        agg["is_spike"] = agg["vol_spike"] > self.config.seasonality.spike_sigma_threshold

        spike_count = agg["is_spike"].sum()
        self.logger.info(
            "Seasonal Z-score (%s): %d spike bars (%.1f%%)",
            method,
            spike_count,
            spike_count / len(agg) * 100,
        )

        agg.drop(columns=["hour", "dow", "vol_mean", "vol_std"], inplace=True, errors="ignore")
        return agg

    def _compute_rolling_zscore(self, agg: pd.DataFrame) -> pd.DataFrame:
        agg = agg.copy()
        vol = agg["total_vol"]
        vol_mean = vol.rolling("24h", min_periods=12).mean()
        vol_std = vol.rolling("24h", min_periods=12).std()
        agg["vol_spike"] = ((vol - vol_mean) / vol_std.clip(lower=1e-10)).astype("float32")
        agg["is_spike"] = agg["vol_spike"] > self.config.seasonality.spike_sigma_threshold
        return agg

    def compute_aggression_features(self, agg: pd.DataFrame) -> pd.DataFrame:
        """Compute taker aggression metrics on output timeframe."""
        agg = agg.copy()
        vol = agg["total_vol"].replace(0, np.nan)

        agg["taker_buy_pct"] = (
            agg["buy_vol"] / vol
        ).fillna(0.5).clip(0.0, 1.0).astype("float32")

        agg["taker_sell_pct"] = (
            agg["sell_vol"] / vol
        ).fillna(0.5).clip(0.0, 1.0).astype("float32")

        agg["net_imbalance"] = (
            (agg["buy_vol"] - agg["sell_vol"]) / vol
        ).fillna(0.0).clip(-1.0, 1.0).astype("float32")

        agg["abs_imbalance"] = agg["net_imbalance"].abs()

        agg["candle_return"] = (
            agg["close"] / agg["open"] - 1.0
        ).astype("float32")

        agg["notional_per_trade"] = (
            agg["notional_usd"] / agg["trades"].replace(0, np.nan)
        ).fillna(0).astype("float32")

        return agg

    def compute_btc_features(self, btc: pd.DataFrame) -> pd.DataFrame:
        """Compute BTC drop Z-score for macro filter."""
        if btc.empty:
            return btc

        btc = btc.copy()
        btc["return_1h"] = btc["close"].pct_change()

        lookback = self.config.macro_filter.btc_lookback_hours
        btc["btc_ret_mean"] = btc["return_1h"].rolling(lookback, min_periods=6).mean()
        btc["btc_ret_std"] = btc["return_1h"].rolling(lookback, min_periods=6).std()
        btc["btc_drop_zscore"] = (
            (btc["return_1h"] - btc["btc_ret_mean"]) / btc["btc_ret_std"].clip(lower=1e-10)
        ).astype("float32")

        btc["btc_liquidation_cascade"] = (
            btc["btc_drop_zscore"] < -self.config.macro_filter.btc_drop_sigma
        )

        self.logger.info(
            "BTC macro: %d bars in liquidation cascade (>%d sigma drop)",
            btc["btc_liquidation_cascade"].sum(),
            self.config.macro_filter.btc_drop_sigma,
        )

        return btc


# ---------------------------------------------------------------------------
# Signal Generator
# ---------------------------------------------------------------------------

@dataclass
class Signal:
    timestamp: datetime
    price: float
    direction: str
    notional_usd: float
    volume_spike_sigma: float
    net_imbalance: float
    aggression_score: float
    large_trade: bool
    large_trade_size: float
    btc_suppressed: bool
    slippage_cost_pct: float
    net_expected_move_bps: float
    cost_viable: bool


class SignalGenerator:
    """Generate order-flow signals with macro filter and TCA proxy."""

    def __init__(self, config: PipelineConfig, logger: logging.Logger) -> None:
        self.config = config
        self.logger = logger

    def merge_macro_filter(
        self,
        agg: pd.DataFrame,
        btc: pd.DataFrame,
    ) -> pd.DataFrame:
        """Merge BTC liquidation cascade flag into SOL bars."""
        if not self.config.macro_filter.enabled or btc.empty:
            agg["btc_suppressed"] = False
            return agg

        agg = agg.copy()
        agg["btc_suppressed"] = False

        cascade_times = btc[btc["btc_liquidation_cascade"]].index
        if len(cascade_times) == 0:
            return agg

        suppress_dur = pd.Timedelta(
            minutes=self._timeframe_to_minutes(self.config.dual_timeframe.output_timeframe)
            * self.config.macro_filter.suppression_duration_bars
        )

        for t in cascade_times:
            mask = (agg.index >= t) & (agg.index <= t + suppress_dur)
            agg.loc[mask, "btc_suppressed"] = True

        suppressed_count = agg["btc_suppressed"].sum()
        self.logger.info(
            "Macro filter: %d bars (%.1f%%) suppressed by BTC cascade",
            suppressed_count,
            suppressed_count / len(agg) * 100,
        )

        return agg

    def compute_tca_cost_bps(self) -> float:
        """Round-trip taker cost in basis points (fee + slippage, both ways)."""
        fee_bps = self.config.execution.taker_fee_pct * 100.0
        slip_bps = self.config.execution.slippage_bps
        return (fee_bps + slip_bps) * self.config.execution.round_trip_multiplier

    def generate_signals(
        self,
        agg: pd.DataFrame,
        large_trades: List[pd.DataFrame],
    ) -> pd.DataFrame:
        """Generate signals combining volume spikes, aggression, and large trades."""
        agg = agg.copy()

        agg["has_large_trade"] = False
        agg["large_trade_size"] = 0.0

        out_tf = self.config.dual_timeframe.output_timeframe
        for lt_df in large_trades:
            bar_key = lt_df["time"].dt.floor(out_tf)
            per_bar_max = lt_df.groupby(bar_key)["size_metric"].max()
            common = per_bar_max.index.intersection(agg.index)
            if common.empty:
                continue
            agg.loc[common, "has_large_trade"] = True
            agg.loc[common, "large_trade_size"] = np.maximum(
                agg.loc[common, "large_trade_size"].astype("float64"),
                per_bar_max.loc[common].to_numpy(),
            )

        buy_edge = (
            agg["taker_buy_pct"].clip(lower=0.5) - 0.5
        ).mul(200).clip(lower=0)
        sell_edge = (
            0.5 - agg["taker_sell_pct"].clip(upper=0.5)
        ).mul(200).clip(lower=0)

        agg["raw_aggression_score"] = (
            agg["abs_imbalance"] * 50
            + np.maximum(buy_edge, sell_edge)
            + agg["has_large_trade"].astype("float64") * 20
        ).clip(0, 100)

        spike_flag = agg.get("is_spike", pd.Series(False, index=agg.index))
        agg["spike_bonus"] = np.where(spike_flag, 15.0, 0.0)

        agg["aggression_score"] = (
            agg["raw_aggression_score"] + agg["spike_bonus"]
        ).clip(0, 100).astype("float32")

        # TCA in true basis points: imbalance x 10000 = expected edge in bps.
        rt_cost_bps = self.compute_tca_cost_bps()
        min_move_bps = self.config.execution.min_expected_move_bps

        agg["direction"] = np.where(
            agg["net_imbalance"] > 0, "BUY",
            np.where(agg["net_imbalance"] < 0, "SELL", "NEUTRAL"),
        )

        agg["slippage_cost_pct"] = rt_cost_bps / 100.0
        agg["gross_expected_move_bps"] = agg["abs_imbalance"] * 10_000.0
        agg["net_expected_move_bps"] = agg["gross_expected_move_bps"] - rt_cost_bps
        agg["cost_viable"] = agg["net_expected_move_bps"] > min_move_bps

        agg["signal_active"] = (
            (agg["aggression_score"] >= self.config.signals.aggression_score_min)
            & (~agg["btc_suppressed"])
            & (agg["cost_viable"])
        )

        signal_count = int(agg["signal_active"].sum())
        self.logger.info(
            "Signals generated: %d active out of %d bars (%.2f%%)",
            signal_count,
            len(agg),
            signal_count / len(agg) * 100,
        )
        self.logger.info(
            "TCA proxy: round-trip cost %.1f bps (%.1f%%), min viable edge %.1f bps",
            rt_cost_bps,
            rt_cost_bps / 100.0,
            min_move_bps,
        )

        return agg

    @staticmethod
    def _timeframe_to_minutes(tf: str) -> int:
        mapping = {"1min": 1, "5min": 5, "15min": 15, "1h": 60, "4h": 240}
        return mapping.get(tf, 5)


# ---------------------------------------------------------------------------
# Visualizer
# ---------------------------------------------------------------------------

class Visualizer:
    """Generate multi-panel analysis charts."""

    MAX_LARGE_MARKERS = 20_000

    def __init__(self, config: PipelineConfig, logger: logging.Logger) -> None:
        self.config = config
        self.logger = logger
        self.viz = config.visualization

    def plot_analysis(
        self,
        agg: pd.DataFrame,
        large: List[pd.DataFrame],
        btc: pd.DataFrame,
        output_dir: Path,
    ) -> Path:
        fig, axes = plt.subplots(
            6, 1, figsize=(22, 22), sharex=True,
            gridspec_kw={"height_ratios": [3, 1.2, 1, 1, 1, 1.5]},
        )
        fig.patch.set_facecolor(self.viz.background_color)
        fig.suptitle(
            f"{self.config.symbol} Aggressive Trade Analysis - {self.config.data.year}",
            fontsize=16, fontweight="bold", color="white", y=0.98,
        )

        # Panel 1: Price + Large Trades + Signals
        ax = axes[0]
        ax.plot(agg.index, agg["close"], color="white", linewidth=0.4, alpha=0.9)
        ax.fill_between(agg.index, agg["low"], agg["high"], alpha=0.08, color="gray")

        all_large = pd.concat(large) if large else pd.DataFrame()
        if not all_large.empty and len(all_large) > self.MAX_LARGE_MARKERS:
            all_large = all_large.nlargest(self.MAX_LARGE_MARKERS, "size_metric")
            self.logger.info(
                "Plotting top %d of large trades (downsampled for rendering)",
                self.MAX_LARGE_MARKERS,
            )
        if not all_large.empty:
            buys = all_large[all_large["direction"] == "BUY"]
            sells = all_large[all_large["direction"] == "SELL"]
            metric_label = "Notional (USD)" if self.config.thresholds.use_notional else "SOL"
            if not buys.empty:
                ax.scatter(buys["time"], buys["price"], color=self.viz.color_buy, marker="^", s=6, alpha=0.7, label=f"Large Buy (>{metric_label})")
            if not sells.empty:
                ax.scatter(sells["time"], sells["price"], color=self.viz.color_sell, marker="v", s=6, alpha=0.7, label=f"Large Sell")

        signals = agg[agg.get("signal_active", pd.Series(False, index=agg.index))]
        if not signals.empty:
            buy_sigs = signals[signals["direction"] == "BUY"]
            sell_sigs = signals[signals["direction"] == "SELL"]
            if not buy_sigs.empty:
                ax.scatter(buy_sigs.index, buy_sigs["close"], color="lime", marker="*", s=30, alpha=0.9, zorder=5, label="Signal BUY")
            if not sell_sigs.empty:
                ax.scatter(sell_sigs.index, sell_sigs["close"], color="red", marker="*", s=30, alpha=0.9, zorder=5, label="Signal SELL")

        ax.legend(loc="upper left", fontsize=8, facecolor=self.viz.panel_background, edgecolor="gray", labelcolor="white")
        ax.set_ylabel("Price (USDT)", color="white")
        ax.set_facecolor(self.viz.panel_background)
        ax.tick_params(colors="white")
        ax.grid(True, alpha=0.15)

        # Panel 2: Volume colored by aggression
        ax = axes[1]
        colors = np.where(agg["net_vol"] > 0, self.viz.color_buy, self.viz.color_sell)
        ax.bar(agg.index, agg["total_vol"], color=colors, width=0.004, alpha=0.5)
        ax.set_ylabel("Vol (SOL)", color="white")
        ax.set_facecolor(self.viz.panel_background)
        ax.tick_params(colors="white")
        ax.grid(True, alpha=0.15)

        # Panel 3: Net aggression
        ax = axes[2]
        colors = np.where(agg["net_vol"] > 0, self.viz.color_buy, self.viz.color_sell)
        ax.bar(agg.index, agg["net_vol"], color=colors, width=0.004, alpha=0.6)
        ax.axhline(0, color="gray", linewidth=0.5)
        ax.set_ylabel("Net Vol (SOL)", color="white")
        ax.set_facecolor(self.viz.panel_background)
        ax.tick_params(colors="white")
        ax.grid(True, alpha=0.15)

        # Panel 4: Buy %
        ax = axes[3]
        ax.plot(agg.index, agg["buy_pct"], color=self.viz.color_neutral, linewidth=0.4)
        ax.axhline(50, color="gray", linewidth=0.5, linestyle="--")
        ax.fill_between(agg.index, 50, agg["buy_pct"], where=agg["buy_pct"] > 50, alpha=0.25, color=self.viz.color_buy)
        ax.fill_between(agg.index, 50, agg["buy_pct"], where=agg["buy_pct"] < 50, alpha=0.25, color=self.viz.color_sell)
        ax.set_ylabel("Buy %", color="white")
        ax.set_ylim(0, 100)
        ax.set_facecolor(self.viz.panel_background)
        ax.tick_params(colors="white")
        ax.grid(True, alpha=0.15)

        # Panel 5: Volume Spike (seasonality-adjusted)
        ax = axes[4]
        sigma_thresh = self.config.seasonality.spike_sigma_threshold
        ax.plot(agg.index, agg["vol_spike"], color=self.viz.color_spike, linewidth=0.4)
        ax.axhline(sigma_thresh, color="red", linewidth=0.7, linestyle="--", label=f"{sigma_thresh} sigma (seasonal)")
        sp = agg[agg.get("is_spike", pd.Series(False, index=agg.index))]
        if not sp.empty:
            ax.scatter(sp.index, sp["vol_spike"], color="red", s=6, zorder=5)
        ax.set_ylabel("Spike (sigma)", color="white")
        ax.set_facecolor(self.viz.panel_background)
        ax.tick_params(colors="white")
        ax.grid(True, alpha=0.15)
        ax.legend(loc="upper left", fontsize=8, facecolor=self.viz.panel_background, edgecolor="gray", labelcolor="white")

        # Panel 6: BTC overlay (if available)
        ax = axes[5]
        if not btc.empty and "btc_drop_zscore" in btc.columns:
            btc_aligned = btc.reindex(agg.index, method="ffill")
            ax.plot(agg.index, btc_aligned["btc_drop_zscore"], color=self.viz.color_btc, linewidth=0.4, alpha=0.8)
            cascade = btc_aligned[btc_aligned["btc_liquidation_cascade"]]
            if not cascade.empty:
                ax.fill_between(agg.index, -sigma_thresh, btc_aligned["btc_drop_zscore"],
                                where=btc_aligned["btc_drop_zscore"] < -sigma_thresh,
                                alpha=0.3, color="red", label="BTC Cascade")
            ax.axhline(-self.config.macro_filter.btc_drop_sigma, color="red", linewidth=0.7, linestyle=":")
            ax.axhline(0, color="gray", linewidth=0.3)
            ax.set_ylabel("BTC Drop Z", color="white")
            ax.legend(loc="upper left", fontsize=8, facecolor=self.viz.panel_background, edgecolor="gray", labelcolor="white")
        else:
            ax.plot(agg.index, agg["aggression_score"], color=self.viz.color_neutral, linewidth=0.4)
            ax.axhline(self.config.signals.aggression_score_min, color="cyan", linewidth=0.7, linestyle="--", label="Min Score")
            ax.set_ylabel("Aggression Score", color="white")
            ax.legend(loc="upper left", fontsize=8, facecolor=self.viz.panel_background, edgecolor="gray", labelcolor="white")

        ax.set_facecolor(self.viz.panel_background)
        ax.tick_params(colors="white")
        ax.grid(True, alpha=0.15)

        for a in axes:
            a.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
            a.xaxis.set_major_locator(mdates.MonthLocator())

        plt.tight_layout()

        output_dir.mkdir(parents=True, exist_ok=True)
        out = output_dir / "aggressive_analysis.png"
        fig.savefig(out, dpi=self.viz.chart_dpi, facecolor=self.viz.background_color, bbox_inches="tight")
        plt.close(fig)
        self.logger.info("Chart saved: %s", out)
        return out


# ---------------------------------------------------------------------------
# Pipeline Orchestrator
# ---------------------------------------------------------------------------

class Pipeline:
    """Orchestrates the full aggressive trade analysis pipeline."""

    def __init__(self, config: PipelineConfig, project_root: Path) -> None:
        self.config = config
        self.project_root = project_root
        self.paths = config.resolve_paths(project_root)
        self.logger = _setup_logging(config)

        self.ingestor = DataIngestor(self.paths, config, self.logger)
        self.macro_ingestor = MacroDataIngestor(self.paths, config, self.logger)
        self.calculator = MicrostructureCalculator(config, self.logger)
        self.signal_gen = SignalGenerator(config, self.logger)
        self.visualizer = Visualizer(config, self.logger)

    def run(self) -> None:
        self.logger.info("=" * 60)
        self.logger.info("SOLUSDT AGGRESSIVE TRADE ANALYSIS PIPELINE")
        self.logger.info("=" * 60)

        # Phase 1: Ingest signal timeframe data
        self.logger.info("")
        self.logger.info("[1/7] Ingesting aggTrades at %s timeframe...", self.config.dual_timeframe.signal_timeframe)
        agg = self.ingestor.load_all(self.config.dual_timeframe.signal_timeframe)
        if agg.empty:
            self.logger.error("No data loaded. Aborting.")
            return

        # Phase 1: Handle gaps
        self.logger.info("")
        self.logger.info("[2/7] Handling data gaps...")
        agg = self.calculator.handle_gaps(agg)

        # Aggregate to output timeframe for features/signals
        self.logger.info("")
        self.logger.info("[3/7] Aggregating to output timeframe (%s)...", self.config.dual_timeframe.output_timeframe)
        agg_output = self._resample_to_output(agg)
        del agg
        gc.collect()
        self.logger.info("  Output bars: %s", f"{len(agg_output):,}")

        # Phase 2: Seasonality-adjusted volume Z-score + aggression features
        self.logger.info("")
        self.logger.info("[4/7] Computing seasonality-adjusted volume Z-scores...")
        agg_output = self.calculator.compute_seasonal_volume_zscore(agg_output)
        agg_output = self.calculator.compute_aggression_features(agg_output)

        # BTC macro overlay (auto-downloads missing months if enabled)
        self.logger.info("")
        self.logger.info("[5/7] Loading BTC macro data...")
        self.macro_ingestor.ensure_btc_data()
        btc = self.macro_ingestor.load_btc_klines()
        if not btc.empty:
            btc = self.calculator.compute_btc_features(btc)

        # Large trades with dynamic per-trade thresholds, then signals
        self.logger.info("")
        self.logger.info("[6/7] Detecting large trades (rolling %d-day p%.0f)...",
                         self.config.thresholds.rolling_window_days,
                         self.config.thresholds.percentile)
        large_raw = self.ingestor.load_large_trades()
        all_large = pd.concat(large_raw) if large_raw else pd.DataFrame()

        self.logger.info("")
        self.logger.info("[7/7] Merging macro filter and generating signals...")
        agg_output = self.signal_gen.merge_macro_filter(agg_output, btc)
        agg_output = self.signal_gen.generate_signals(agg_output, large_raw)

        # Summary
        self._print_summary(agg_output, all_large, btc)

        # Visualization
        self.logger.info("")
        self.logger.info("Generating chart...")
        self.visualizer.plot_analysis(agg_output, large_raw, btc, self.paths.output_dir)

        # Save features
        self.paths.output_dir.mkdir(parents=True, exist_ok=True)
        out_csv = self.paths.output_dir / "aggressive_features.csv"
        save_cols = [
            "open", "high", "low", "close", "total_vol", "buy_vol", "sell_vol",
            "net_vol", "buy_pct", "notional_usd", "trades", "vol_spike",
            "is_spike", "taker_buy_pct", "net_imbalance", "aggression_score",
            "has_large_trade", "direction", "btc_suppressed", "slippage_cost_pct",
            "net_expected_move_bps", "cost_viable", "signal_active",
        ]
        existing_cols = [c for c in save_cols if c in agg_output.columns]
        agg_output[existing_cols].to_csv(out_csv, index=True)
        self.logger.info("Features saved: %s", out_csv)

        self.logger.info("")
        self.logger.info("Pipeline complete.")

    def _resample_to_output(self, agg: pd.DataFrame) -> pd.DataFrame:
        tf = self.config.dual_timeframe.output_timeframe
        agg = agg.copy()
        agg["notional_usd"] = agg["notional_usd"].astype("float32")

        resampled = agg.resample(tf).agg({
            "open": "first",
            "high": "max",
            "low": "min",
            "close": "last",
            "total_vol": "sum",
            "buy_vol": "sum",
            "sell_vol": "sum",
            "notional_usd": "sum",
            "trades": "sum",
        })

        resampled["net_vol"] = (resampled["buy_vol"] - resampled["sell_vol"]).astype("float32")
        resampled["buy_pct"] = np.where(
            resampled["total_vol"] > 0,
            resampled["buy_vol"] / resampled["total_vol"] * 100,
            50.0,
        ).astype("float32")

        return resampled

    def _print_summary(
        self,
        agg: pd.DataFrame,
        large: pd.DataFrame,
        btc: pd.DataFrame,
    ) -> None:
        # float64 accumulation avoids float32 rounding drift on yearly sums.
        total_buy = agg["buy_vol"].astype("float64").sum()
        total_sell = agg["sell_vol"].astype("float64").sum()
        total = total_buy + total_sell

        self.logger.info("")
        self.logger.info("=" * 60)
        self.logger.info("  %s %d - AGGRESSIVE TRADE SUMMARY", self.config.symbol, self.config.data.year)
        self.logger.info("=" * 60)
        if total > 0:
            self.logger.info("  Total Volume:        %s SOL", f"{total:,.0f}")
            self.logger.info("  Buy (taker):         %s SOL (%.1f%%)", f"{total_buy:,.0f}", total_buy / total * 100)
            self.logger.info("  Sell (taker):        %s SOL (%.1f%%)", f"{total_sell:,.0f}", total_sell / total * 100)
            self.logger.info("  Net Buy:             %s SOL", f"{total_buy - total_sell:+,.0f}")
        self.logger.info("  Total Bars:          %s", f"{len(agg):,}")
        spike_count = agg["is_spike"].sum() if "is_spike" in agg.columns else 0
        self.logger.info("  Vol Spike Bars:      %s (seasonality-adj.)", f"{spike_count:,}")
        if not large.empty:
            self.logger.info("  Large Trades:        %s", f"{len(large):,}")
        signal_count = agg["signal_active"].sum() if "signal_active" in agg.columns else 0
        self.logger.info("  Active Signals:      %s", f"{signal_count:,}")
        self.logger.info("=" * 60)

        if "is_spike" in agg.columns:
            self.logger.info("")
            self.logger.info("  TOP 10 VOLUME SPIKES (seasonality-adjusted):")
            top_spikes = agg.nlargest(10, "vol_spike")
            for _, r in top_spikes.iterrows():
                d = "BUY" if r.get("net_vol", 0) > 0 else "SELL"
                self.logger.info(
                    "    %s | %s SOL | %s | %.1f sigma | $%s",
                    r.name.strftime("%Y-%m-%d %H:%M") if hasattr(r.name, "strftime") else str(r.name),
                    f"{r['total_vol']:>10,.0f}",
                    d,
                    r.get("vol_spike", 0),
                    f"{r['close']:,.2f}",
                )

        if not large.empty:
            self.logger.info("")
            self.logger.info("  TOP 10 LARGEST TRADES:")
            top_trades = large.nlargest(10, "size_metric")
            for _, r in top_trades.iterrows():
                self.logger.info(
                    "    %s | %s SOL ($%s) | %s @ $%s",
                    r["time"].strftime("%Y-%m-%d %H:%M:%S"),
                    f"{r['quantity']:>8,.1f}",
                    f"{r['notional_usd']:,.0f}",
                    r["direction"],
                    f"{r['price']:,.2f}",
                )


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------

def find_project_root() -> Path:
    """Walk up from this script's directory to find config.yaml."""
    current = Path(__file__).resolve().parent
    for parent in [current] + list(current.parents):
        if (parent / "config.yaml").exists():
            return parent
    return current


def main() -> None:
    project_root = find_project_root()
    config_path = project_root / "config.yaml"

    if config_path.exists():
        config = PipelineConfig.from_yaml(config_path)
    else:
        config = PipelineConfig()

    pipeline = Pipeline(config, project_root)
    pipeline.run()


if __name__ == "__main__":
    main()
