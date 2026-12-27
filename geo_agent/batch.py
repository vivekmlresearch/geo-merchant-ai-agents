"""Batch-only unit forecasts. Requires contiguous observations, never interpolates gaps."""
from datetime import date, timedelta
from functools import lru_cache
import os
from pathlib import Path


@lru_cache(maxsize=1)
def model(directory):
    if not Path(directory).is_dir():
        raise ValueError("Set MV_TIMESFM_DIR to an existing local model directory")
    os.environ["HF_HUB_OFFLINE"] = "1"
    import timesfm
    predictor = timesfm.TimesFM_2p5_200M_torch.from_pretrained(directory, torch_compile=False)
    predictor.compile(timesfm.ForecastConfig(max_context=128, max_horizon=128,
                      normalize_inputs=True, use_continuous_quantile_head=True,
                      force_flip_invariance=True, infer_is_positive=True, fix_quantile_crossing=True))
    return predictor


def forecast(days, *, baseline=False):
    rows = sorted(days, key=lambda r: r["day"], reverse=True)
    values = []
    for i, row in enumerate(rows):
        if row.get("units") is None or date.fromisoformat(rows[0]["day"])-timedelta(days=i) != date.fromisoformat(row["day"]):
            break
        values.append(row["units"])
    if len(values) < 14:
        return {}
    values.reverse()
    out = {"day": rows[0]["day"], "observations": len(values)}
    if not baseline and (directory := os.getenv("MV_TIMESFM_DIR")):
        import numpy as np
        point, quantiles = model(directory).forecast(horizon=7, inputs=[np.asarray(values, dtype=np.float32)])
        if not np.isfinite(point).all() or not np.isfinite(quantiles).all():
            raise ValueError("Non-finite forecast")
        out.update(engine="TimesFM 2.5", values=[max(0, round(float(x))) for x in point[0]],
                   p10=[max(0, round(float(x))) for x in quantiles[0, :, 1]],
                   p90=[max(0, round(float(x))) for x in quantiles[0, :, 9]])
    else:
        out.update(engine="Weekday average", values=[round(sum(values[-7+i::-7])/len(values[-7+i::-7])) for i in range(7)])
    return out


def refresh(uid):
    from server import merchant
    result = forecast(merchant.history(uid))
    merchant.record(uid, "forecast", result)
    return result


if __name__ == "__main__":
    import sys
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python -m geo_agent.batch MERCHANT_UID")
    print(refresh(sys.argv[1]))
