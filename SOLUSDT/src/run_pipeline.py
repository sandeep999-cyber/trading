import json

import pandas as pd

from config import (
    ANALYSIS_DIR,
    BASE_TF,
    CHART_DIR,
    DROP_INCOMPLETE,
    EXTREME_RULE_VERSION,
    EXTREME_RULES,
    OVERLAY_ON_HTF,
    TIMEFRAMES,
    WINDOW,
)

from load_data import load_klines
from resample import resample_to_tf
from calculate_features import add_activity_features
from detect_activity import label_activity, extract_events
from overlay import build_5m_overlay, add_htf_context


def ensure_directories() -> None:
    ANALYSIS_DIR.mkdir(parents=True, exist_ok=True)
    CHART_DIR.mkdir(parents=True, exist_ok=True)

    for tf in TIMEFRAMES:
        (ANALYSIS_DIR / tf).mkdir(parents=True, exist_ok=True)


def main() -> None:
    ensure_directories()

    raw = load_klines()

    validation = raw.attrs.get("validation", {})
    (ANALYSIS_DIR / "data_validation.json").write_text(
        json.dumps(validation, indent=2, default=str)
    )

    features = {}
    events = {}

    for tf in TIMEFRAMES:
        tf_dir = ANALYSIS_DIR / tf

        # 1. Resample base 5m data into target timeframe.
        df_tf = resample_to_tf(raw, tf)

        # 2. Drop incomplete higher-TF candles for historical analysis.
        if DROP_INCOMPLETE:
            df_tf = df_tf[df_tf["is_complete"]].copy()

        # 3. Calculate features.
        df_tf = add_activity_features(df_tf, WINDOW)

        # 4. Detect and label activity.
        df_tf = label_activity(df_tf, tf)

        # 5. Save features.
        df_tf.to_csv(tf_dir / "activity_features.csv", index=False)

        # 6. Save events.
        ev = extract_events(df_tf)
        ev["extreme_rule_version"] = EXTREME_RULE_VERSION
        ev.to_csv(tf_dir / "activity_events.csv", index=False)

        # 7. Save stats.
        label_counts = df_tf["activity_label"].value_counts().to_dict()

        stats = {
            "timeframe": tf,
            "extreme_rule_version": EXTREME_RULE_VERSION,
            "extreme_rule": EXTREME_RULES[tf],
            "rows": int(len(df_tf)),
            "valid_rows": int((df_tf["activity_label"] != "warmup").sum()),
            "label_counts": {
                str(k): int(v)
                for k, v in label_counts.items()
            },
        }

        (tf_dir / "activity_stats.json").write_text(
            json.dumps(stats, indent=2, default=str)
        )

        features[tf] = df_tf
        events[tf] = ev

        print(f"Finished {tf}: {len(df_tf)} rows, {len(ev)} events")

    # Add higher-TF context to 5m events.
    ev5 = events.get(BASE_TF, pd.DataFrame()).copy()

    for tf in TIMEFRAMES:
        if tf == BASE_TF:
            continue

        # Build 5m overlay for higher TF charts.
        if OVERLAY_ON_HTF:
            overlay = build_5m_overlay(features[BASE_TF], tf)

            if overlay is not None and not overlay.empty:
                overlay.to_csv(
                    ANALYSIS_DIR / tf / "overlay_from_5m.csv",
                    index=False,
                )

        # Add previous completed higher-TF state to 5m events.
        if not ev5.empty:
            ev5 = add_htf_context(ev5, features[tf], tf)

    if not ev5.empty:
        ev5.to_csv(
            ANALYSIS_DIR / BASE_TF / "activity_events_with_context.csv",
            index=False,
        )

    print("Pipeline complete.")


if __name__ == "__main__":
    main()
