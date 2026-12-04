"""Basic statistics and validation for each feature (numeric or categorical)."""
import numpy as np
import pandas as pd


def is_categorical(v):
    return not pd.api.types.is_numeric_dtype(pd.Series(v).infer_objects())


def describe(v):
    v = pd.Series(v)
    if is_categorical(v):
        x = v.dropna().astype(str)
        vc = x.value_counts()
        return {"count": int(x.size), "missing_pct": round(100 * v.isna().mean(), 2),
                "n_classes": int(vc.size), "top": vc.index[0] if vc.size else None,
                "top_pct": round(100 * vc.iloc[0] / x.size, 2) if vc.size else None}
    v = pd.to_numeric(v, errors="coerce")
    x = v.dropna()
    f = lambda z: None if pd.isna(z) else round(float(z), 4)
    return {"count": int(x.size), "missing_pct": round(100 * v.isna().mean(), 2) if len(v) else None,
            "mean": f(x.mean()), "median": f(x.median()), "std": f(x.std()), "min": f(x.min()),
            "q25": f(x.quantile(0.25)), "q75": f(x.quantile(0.75)), "max": f(x.max()),
            "zero_pct": round(100 * float((x == 0).mean()), 2) if x.size else None}


def validate(v, valid):
    """Range check: values outside the physically possible range -> WARN."""
    if valid is None or is_categorical(v):
        return {"check": "none (category)", "status": "OK", "out_of_range": 0}
    x = pd.to_numeric(pd.Series(v), errors="coerce").dropna()
    lo, hi = valid
    bad = int(((x < lo) | (x > hi)).sum())
    return {"check": f"values within [{lo}, {hi}]", "status": "OK" if bad == 0 else "WARN", "out_of_range": bad}
