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
FYERS_REDIRECT_URI = os.getenv("FYERS_REDIRECT_URI", "https://127.0.0.1:8080/")
TOKEN_STORAGE = {"access_token": os.getenv("FYERS_ACCESS_TOKEN", "")}


def fetch_series(symbol: str, days: int = 1825) -> pd.DataFrame:
    symbol = symbol.strip()
    end_dt = datetime.datetime.now()
    start_dt = end_dt - datetime.timedelta(days=days)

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
        data = {
            "symbol": symbol,
            "resolution": "D",
            "date_format": "1",
            "range_from": start_dt.strftime("%Y-%m-%d"),
            "range_to": end_dt.strftime("%Y-%m-%d"),
            "cont_flag": "1"
        }
        res = fyers.history(data=data)
        if res.get("s") != "ok":
            raise HTTPException(status_code=400, detail=f"Fyers error for {symbol}: {res}")
        df = pd.DataFrame(res["candles"], columns=["timestamp", "open", "high", "low", "close", "volume"])
        df["date"] = pd.to_datetime(df["timestamp"], unit="s").dt.strftime("%Y-%m-%d")
        return df.set_index("date")[["open", "high", "low", "close", "volume"]]

    # Route global symbols (e.g., ^DJI, XAUUSD=X, GC=F) to Yahoo Finance
    yf_df = yf.download(symbol, start=start_dt.strftime("%Y-%m-%d"), end=end_dt.strftime("%Y-%m-%d"), progress=False)
    if yf_df.empty:
        raise HTTPException(status_code=400, detail=f"No Yahoo Finance data found for {symbol}")
    if isinstance(yf_df.columns, pd.MultiIndex):
        yf_df.columns = yf_df.columns.get_level_values(0)
    yf_df.index = pd.to_datetime(yf_df.index).strftime("%Y-%m-%d")
    yf_df = yf_df.rename(columns={"Open": "open", "High": "high", "Low": "low", "Close": "close", "Volume": "volume"})
    return yf_df[["open", "high", "low", "close", "volume"]]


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
def get_candles(symbol: str = "NSE:NIFTY50-INDEX / XAUUSD=X", days: int = 1825):
    if "/" in symbol:
        left, right = symbol.split("/", 1)
        df_a = fetch_series(left, days)
        df_b = fetch_series(right, days)
        joined = df_a.join(df_b, lsuffix="_a", rsuffix="_b", how="inner").dropna()
        out = pd.DataFrame(index=joined.index)
        out["open"] = joined["open_a"] / joined["open_b"]
        out["high"] = joined["high_a"] / joined["low_b"]
        out["low"] = joined["low_a"] / joined["high_b"]
        out["close"] = joined["close_a"] / joined["close_b"]
        out["volume"] = joined["volume_a"]
    else:
        out = fetch_series(symbol, days)

    candles = []
    for date_str, row in out.iterrows():
        ts = int(datetime.datetime.strptime(date_str, "%Y-%m-%d").timestamp() * 1000)
        candles.append({
            "timestamp": ts,
            "open": round(float(row["open"]), 4),
            "high": round(float(row["high"]), 4),
            "low": round(float(row["low"]), 4),
            "close": round(float(row["close"]), 4),
            "volume": float(row["volume"])
        })
    return candles


if os.path.exists("dist"):
    app.mount("/", StaticFiles(directory="dist", html=True), name="static")
