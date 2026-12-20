import os
import datetime
import pandas as pd
import yfinance as yf
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from fyers_apiv3 import fyersModel

app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

FYERS_CLIENT_ID = os.getenv("FYERS_CLIENT_ID", "")
FYERS_SECRET_KEY = os.getenv("FYERS_SECRET_KEY", "")
FYERS_REDIRECT_URI = os.getenv("FYERS_REDIRECT_URI", "https://127.0.0")
TOKEN_STORAGE = {"access_token": os.getenv("FYERS_ACCESS_TOKEN", "")}

def parse_tf(tf: str):
    tf = tf.strip()
    num = int("".join(filter(str.isdigit, tf)) or 1)
    unit = "".join(filter(str.isalpha, tf)).lower() or "d"
    return num, unit

def fetch_series(symbol: str, tf: str = "1D") -> pd.DataFrame:
    symbol = symbol.strip()
    # Map common spot aliases to reliable Yahoo tickers
    alias_map = {"XAUUSD=X": "GC=F", "XAGUSD=X": "SI=F", "DOW": "^DJI", "NIFTY": "^NSEI"}
    symbol = alias_map.get(symbol.upper(), symbol)

    num, unit = parse_tf(tf)
    end_dt = datetime.datetime.now()

    # Route Indian symbols (NSE:, BSE:, MCX:) to Fyers API
    if ":" in symbol:
        if not TOKEN_STORAGE["access_token"]:
            raise HTTPException(status_code=401, detail="Fyers Access Token not set yet.")
        fyers = fyersModel.FyersModel(
            client_id=FYERS_CLIENT_ID,
            token=TOKEN_STORAGE["access_token"],
            is_async=False,
            log_path=""
        )
        if unit == "m":
            res_str, days_back = str(num), 60
        elif unit == "h":
            res_str, days_back = str(num * 60), 180
        else:
            res_str, days_back = "D", 1825

        start_dt = end_dt - datetime.timedelta(days=days_back)
        res = fyers.history(data={
            "symbol": symbol,
            "resolution": res_str if res_str in ["1","2","3","5","10","15","20","30","45","60","120","240","D"] else ("5" if unit in ["m","h"] else "D"),
            "date_format": "1",
            "range_from": start_dt.strftime("%Y-%m-%d"),
            "range_to": end_dt.strftime("%Y-%m-%d"),
            "cont_flag": "1"
        })
        if res.get("s") != "ok":
            raise HTTPException(status_code=400, detail=f"Fyers error for {symbol}: {res}")
        df = pd.DataFrame(res["candles"], columns=["timestamp", "open", "high", "low", "close", "volume"])
        df["dt"] = pd.to_datetime(df["timestamp"], unit="s")
        df = df.set_index("dt")[["open", "high", "low", "close", "volume"]]
    else:
        # Yahoo Finance routing
        if unit in ["m", "h"]:
            yf_interval = "5m" if unit == "m" else "60m"
            yf_period = "60d"
        else:
            yf_interval = "1d"
            yf_period = "5y"
        yf_df = yf.download(symbol, period=yf_period, interval=yf_interval, progress=False)
        if yf_df.empty:
            raise HTTPException(status_code=400, detail=f"No Yahoo data for {symbol}")
        if isinstance(yf_df.columns, pd.MultiIndex):
            yf_df.columns = yf_df.columns.get_level_values(0)
        yf_df.index = pd.to_datetime(yf_df.index).tz_localize(None)
        df = yf_df.rename(columns={"Open": "open", "High": "high", "Low": "low", "Close": "close", "Volume": "volume"})[["open", "high", "low", "close", "volume"]]

    # Resample to ANY custom timeframe (e.g., 7m, 75m, 3D, 1W, 1M)
    rule_map = {"m": f"{num}min", "h": f"{num}h", "d": f"{num}D", "w": f"{num}W", "mo": f"{num}ME"}
    rule = rule_map.get(unit, "1D")
    df = df.resample(rule).agg({"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}).dropna()
    return df

def apply_chart_style(df: pd.DataFrame, style: str) -> pd.DataFrame:
    if style == "heikin_ashi" and len(df) > 0:
        ha = df.copy()
        ha["close"] = (df["open"] + df["high"] + df["low"] + df["close"]) / 4
        ha_open = [df["open"].iloc[0]]
        for i in range(1, len(df)):
            ha_open.append((ha_open[i - 1] + ha["close"].iloc[i - 1]) / 2)
        ha["open"] = ha_open
        ha["high"] = ha[["open", "close", "high"]].max(axis=1)
        ha["low"] = ha[["open", "close", "low"]].min(axis=1)
        return ha

    if style == "renko" and len(df) > 2:
        # ATR-based automatic brick size (~1.5% of recent price range)
        brick = float((df["high"] - df["low"]).tail(30).mean()) or (float(df["close"].iloc[-1]) * 0.01)
        bricks = []
        last_close = float(df["close"].iloc[0])
        for ts, row in df.iterrows():
            price = float(row["close"])
            diff = price - last_close
            while abs(diff) >= brick:
                step = brick if diff > 0 else -brick
                new_close = last_close + step
                bricks.append({
                    "dt": ts,
                    "open": last_close,
                    "high": max(last_close, new_close),
                    "low": min(last_close, new_close),
                    "close": new_close,
                    "volume": float(row["volume"])
                })
                last_close = new_close
                diff = price - last_close
        if bricks:
            renko_df = pd.DataFrame(bricks)
            # Ensure strictly increasing timestamps for KLineChart
            renko_df["dt"] = pd.date_range(end=df.index[-1], periods=len(renko_df), freq="1min")
            return renko_df.set_index("dt")
    return df

@app.get("/api/fyers-login-url")
def get_fyers_login_url():
    session = fyersModel.SessionModel(
        client_id=FYERS_CLIENT_ID,
        secret_key=FYERS_SECRET_KEY,
        redirect_uri=FYERS_REDIRECT_URI,
        response_type="code",
        grant_type="authorization_code"
    )
    return {"url": session.generate_authcode()}

@app.post("/api/set-auth-code")
def set_auth_code(auth_code: str):
    session = fyersModel.SessionModel(
        client_id=FYERS_CLIENT_ID,
        secret_key=FYERS_SECRET_KEY,
        redirect_uri=FYERS_REDIRECT_URI,
        response_type="code",
        grant_type="authorization_code"
    )
    session.set_token(auth_code.strip())
    res = session.generate_token()
    if "access_token" in res:
        TOKEN_STORAGE["access_token"] = res["access_token"]
        return {"status": "ok", "message": "Fyers connected!"}
    raise HTTPException(status_code=400, detail=f"Token generation failed: {res}")

@app.get("/api/candles")
def get_candles(symbol: str = "^DJI / GC=F", tf: str = "1D", style: str = "standard"):
    if "/" in symbol:
        left, right = symbol.split("/", 1)
        df_a = fetch_series(left, tf)
        df_b = fetch_series(right, tf)
        # Align timestamps cleanly (normalize to date if daily/weekly)
        if tf.lower().endswith(("d", "w", "mo")):
            df_a.index = df_a.index.normalize()
            df_b.index = df_b.index.normalize()
        joined = df_a.join(df_b, lsuffix="_a", rsuffix="_b", how="inner").dropna()
        out = pd.DataFrame(index=joined.index)
        out["open"] = joined["open_a"] / joined["open_b"]
        out["high"] = joined["high_a"] / joined["low_b"]
        out["low"] = joined["low_a"] / joined["high_b"]
        out["close"] = joined["close_a"] / joined["close_b"]
        out["volume"] = joined["volume_a"]
    else:
        out = fetch_series(symbol, tf)

    out = apply_chart_style(out, style)

    candles = []
    for ts_idx, row in out.iterrows():
        candles.append({
            "timestamp": int(ts_idx.timestamp() * 1000),
            "open": round(float(row["open"]), 4),
            "high": round(float(row["high"]), 4),
            "low": round(float(row["low"]), 4),
            "close": round(float(row["close"]), 4),
            "volume": float(row["volume"])
        })
    return candles

if os.path.exists("public"):
    app.mount("/", StaticFiles(directory="public", html=True), name="static")
