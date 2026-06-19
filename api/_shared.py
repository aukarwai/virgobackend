"""
VIRGO v7.5 — Shared model + feature computation for Vercel serverless
Loaded once at cold start, cached across invocations.
"""
import os, sys, json, pickle, warnings, numpy as np, pandas as pd, requests
from http.server import BaseHTTPRequestHandler

warnings.filterwarnings("ignore")

# ── LOAD MODELS (once, cached) ───────────────────────
_MODELS = None

def load_models():
    global _MODELS
    if _MODELS is not None:
        return _MODELS
    # Model file is in the same directory (api/)
    model_path = os.path.join(os.path.dirname(__file__), "virgo_deploy.pkl")
    with open(model_path, "rb") as f:
        pkg = pickle.load(f)
    _MODELS = {
        "trend_cols": pkg["trend_cols"],
        "mr_cols": pkg["mr_cols"],
        "t3_long": pkg["t3_long"],
        "t3_short": pkg["t3_short"],
        "mr_long": pkg["mr_long"],
        "mr_short": pkg["mr_short"],
        "tiers": pkg["tiers"],
        "mr_cfg": pkg["mr_config"],
    }
    return _MODELS

# ── FETCH + COMPUTE ──────────────────────────────────

def fetch_klines(limit=100):
    url = "https://fapi.binance.com/fapi/v1/klines"
    params = {"symbol": "1000PEPEUSDT", "interval": "1h", "limit": limit}
    r = requests.get(url, params=params, timeout=10)
    data = r.json()
    return (
        [float(x[1]) for x in data],
        [float(x[2]) for x in data],
        [float(x[3]) for x in data],
        [float(x[4]) for x in data],
        [float(x[5]) for x in data],
    )

def compute_features(o, h, l, c, v):
    c_s = pd.Series(c)
    h_s = pd.Series(h)
    l_s = pd.Series(l)
    v_s = pd.Series(v)
    d = c_s.diff()
    n = len(c_s)
    f = {}

    tr = pd.concat([h_s - l_s, (h_s - c_s.shift(1)).abs(), (l_s - c_s.shift(1)).abs()], axis=1).max(axis=1)
    for w in [7, 14, 21]: f[f"a{w}"] = tr.rolling(w, min_periods=1).mean().iloc[-1]
    for w in [5, 8, 13, 21, 34]: f[f"e{w}"] = ((c_s - c_s.ewm(span=w, adjust=False).mean()) / c_s).iloc[-1]
    for w in [14, 21]:
        g = d.clip(lower=0); lo = (-d).clip(lower=0)
        rs = g.ewm(span=w, adjust=False).mean() / lo.ewm(span=w, adjust=False).mean().replace(0, 1e-9)
        f[f"r{w}"] = (100 - 100 / (1 + rs)).iloc[-1]
    ml = c_s.ewm(span=12, adjust=False).mean() - c_s.ewm(span=26, adjust=False).mean()
    f["macd"] = (ml - ml.ewm(span=9, adjust=False).mean()).iloc[-1]
    f["bb20"] = ((c_s - c_s.rolling(20).mean()) / c_s.rolling(20).std().replace(0, 1e-9)).iloc[-1]
    f["bb50"] = ((c_s - c_s.rolling(50).mean()) / c_s.rolling(50).std().replace(0, 1e-9)).iloc[-1]
    f["roc"] = (c_s / c_s.shift(10) - 1).iloc[-1]
    f["vma"] = (v_s / v_s.rolling(20).mean().replace(0, 1e-9)).iloc[-1]
    tp = (h_s + l_s + c_s) / 3
    vwap = (tp * v_s).cumsum() / v_s.cumsum().replace(0, 1e-9)
    f["vwd"] = ((c_s - vwap) / c_s).iloc[-1]
    pc = c_s.pct_change().fillna(0)
    f["R50"] = pc.rolling(50, min_periods=10).apply(
        lambda x: np.abs(np.mean(np.exp(1j * np.angle(np.fft.fft(x.values))[:7]))), raw=False
    ).fillna(0.5).iloc[-1]
    jumps = np.abs(pc) > 0.005
    ji = np.where(jumps.values)[0]
    hawkes = np.zeros(n)
    for i in range(n):
        recent = ji[(ji < i) & (ji >= i - 50)]
        for j in recent: hawkes[i] += 0.8 * np.exp(-0.2 * (i - j))
    f["hawkes"] = hawkes[-1]

    for w in [20, 50]:
        m = c_s.rolling(w).mean(); s = c_s.rolling(w).std().replace(0, 1e-9)
        f[f"bbz{w}"] = ((c_s - m) / s).iloc[-1]
    f["vwap_z"] = ((c_s - vwap) / c_s).iloc[-1]
    for w in [7, 14, 21]:
        g = d.clip(lower=0); lo = (-d).clip(lower=0)
        rsi = 100 - 100 / (1 + g.ewm(span=w, adjust=False).mean() / lo.ewm(span=w, adjust=False).mean().replace(0, 1e-9))
        f[f"rsi_d{w}"] = (rsi - 50).iloc[-1]
        f[f"rsi_x{w}"] = np.abs(rsi - 50).iloc[-1]
    for w in [10, 20]:
        m = c_s.rolling(w).mean(); s = c_s.rolling(w).std().replace(0, 1e-9)
        f[f"z{w}"] = ((c_s - m) / s).iloc[-1]
    for w in [3, 5, 10]: f[f"roc{w}"] = (c_s / c_s.shift(w) - 1).iloc[-1]
    for w in [7, 14]: f[f"atr{w}"] = (tr.rolling(w).mean() / c_s).iloc[-1]
    a5 = pc.rolling(20).apply(lambda x: np.corrcoef(x[:-1], x[1:])[0, 1] if len(x) > 1 else 0, raw=False).fillna(0)
    f["choppy"] = (1 - np.abs(a5)).iloc[-1]
    f["bar_pos"] = ((c_s - l_s) / (h_s - l_s + 1e-9)).iloc[-1]
    f["v_z"] = ((v_s - v_s.rolling(20).mean()) / v_s.rolling(20).std().replace(0, 1e-9)).iloc[-1]
    ema20 = c_s.ewm(span=20, adjust=False).mean()
    f["ema_e"] = ((c_s - ema20) / c_s).iloc[-1]

    return f

def get_signal():
    m = load_models()
    o, h, l, c, v = fetch_klines(100)
    price = c[-1]
    feats = compute_features(o, h, l, c, v)

    X_t3 = np.array([[feats[col] for col in m["trend_cols"]]])
    X_mr = np.array([[feats[col] for col in m["mr_cols"]]])

    t3_l = float(m["t3_long"].predict_proba(X_t3)[:, 1][0])
    t3_s = float(m["t3_short"].predict_proba(X_t3)[:, 1][0])
    mr_l = float(m["mr_long"].predict_proba(X_mr)[:, 1][0])
    mr_s = float(m["mr_short"].predict_proba(X_mr)[:, 1][0])

    signals = []
    for tier in m["tiers"]:
        if t3_l >= tier["prob_min"] and t3_l > t3_s:
            signals.append({"engine": "T3", "side": "LONG", "confidence": round(t3_l, 3), "target": tier["target"], "sl": tier["sl"], "price": price})
            break
    if not signals:
        for tier in m["tiers"]:
            if t3_s >= tier["prob_min"] and t3_s > t3_l:
                signals.append({"engine": "T3", "side": "SHORT", "confidence": round(t3_s, 3), "target": tier["target"], "sl": tier["sl"], "price": price})
                break
    if not signals:
        if mr_l >= m["mr_cfg"]["threshold"] and mr_l > mr_s:
            signals.append({"engine": "MR", "side": "LONG", "confidence": round(mr_l, 3), "target": m["mr_cfg"]["target"], "sl": m["mr_cfg"]["sl"], "price": price})
        elif mr_s >= m["mr_cfg"]["threshold"] and mr_s > mr_l:
            signals.append({"engine": "MR", "side": "SHORT", "confidence": round(mr_s, 3), "target": m["mr_cfg"]["target"], "sl": m["mr_cfg"]["sl"], "price": price})

    return signals, price, {"t3_l": round(t3_l, 3), "t3_s": round(t3_s, 3), "mr_l": round(mr_l, 3), "mr_s": round(mr_s, 3)}

# ── RESPONSE HELPERS ─────────────────────────────────

def send_json(handler, data, status=200):
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json")
    handler.send_header("Access-Control-Allow-Origin", "*")
    handler.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
    handler.send_header("Access-Control-Allow-Headers", "Content-Type")
    handler.end_headers()
    handler.wfile.write(json.dumps(data).encode())

def send_text(handler, text, status=200):
    handler.send_response(status)
    handler.send_header("Content-Type", "text/plain")
    handler.send_header("Access-Control-Allow-Origin", "*")
    handler.end_headers()
    handler.wfile.write(text.encode())
