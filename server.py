#!/usr/bin/env python3
"""
美股評價系統 - Web Server (Railway / 本地皆可)
"""

import io
import json
import os
import sys
import time

if sys.stdout.encoding and sys.stdout.encoding.lower() not in ("utf-8", "utf8"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

try:
    import yfinance as yf
except ImportError:
    import subprocess, sys
    subprocess.check_call([sys.executable, "-m", "pip", "install", "yfinance", "-q"])
    import yfinance as yf

PORT = int(os.environ.get("PORT", 8765))
HTML_FILE = Path(__file__).parent / "index.html"


class Handler(BaseHTTPRequestHandler):

    def log_message(self, format, *args):
        print(f"  [{self.address_string()}] {format % args}")

    def send_cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_cors()
        self.end_headers()

    def do_GET(self):
        parsed = urlparse(self.path)
        qs = parse_qs(parsed.query)

        if parsed.path in ("/", "/index.html"):
            self.serve_html()

        elif parsed.path == "/quote":
            ticker = qs.get("ticker", [""])[0].upper().strip()
            if not ticker:
                self.reply(400, {"error": "缺少 ticker 參數"})
                return
            self.handle_quote(ticker)

        elif parsed.path == "/history":
            ticker = qs.get("ticker", [""])[0].upper().strip()
            period = qs.get("period", ["3mo"])[0]
            if not ticker:
                self.reply(400, {"error": "缺少 ticker 參數"})
                return
            self.handle_history(ticker, period)

        elif parsed.path == "/ping":
            self.reply(200, {"status": "ok", "port": PORT})

        else:
            self.reply(404, {"error": "Not found"})

    def serve_html(self):
        try:
            body = HTML_FILE.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except FileNotFoundError:
            self.reply(404, {"error": "index.html not found"})

    def handle_quote(self, ticker):
        try:
            print(f"  抓取: {ticker}")
            t = yf.Ticker(ticker)
            info = t.info

            if not info or (
                info.get("trailingPegRatio") is None
                and info.get("currentPrice") is None
                and info.get("regularMarketPrice") is None
            ):
                fi = t.fast_info
                cur = fi.last_price if hasattr(fi, "last_price") else None
                if not cur:
                    self.reply(404, {"error": f"找不到 {ticker} 的數據，請確認代號是否正確"})
                    return

            # 分析師評級趨勢
            rec_trend = []
            try:
                rt = t.recommendations_summary
                if rt is not None and not rt.empty:
                    for _, row in rt.iterrows():
                        rec_trend.append({
                            "period":     str(row.get("period", "")),
                            "strongBuy":  int(row.get("strongBuy", 0)),
                            "buy":        int(row.get("buy", 0)),
                            "hold":       int(row.get("hold", 0)),
                            "sell":       int(row.get("sell", 0)),
                            "strongSell": int(row.get("strongSell", 0)),
                        })
            except Exception as e:
                print(f"  [warn] recommendations: {e}")

            # 近期評級異動
            upgrades = []
            try:
                upg = t.upgrades_downgrades
                if upg is not None and not upg.empty:
                    upg = upg.reset_index().head(8)
                    for _, row in upg.iterrows():
                        dt = row.get("GradeDate") or row.get("Date") or ""
                        upgrades.append({
                            "date":      str(dt)[:10] if dt else "",
                            "firm":      str(row.get("Firm", "")),
                            "toGrade":   str(row.get("ToGrade", "")),
                            "fromGrade": str(row.get("FromGrade", "")),
                            "action":    str(row.get("Action", "")),
                        })
            except Exception as e:
                print(f"  [warn] upgrades: {e}")

            def g(key, default=None):
                val = info.get(key, default)
                if val in (None, "N/A", "", "None", float("inf"), float("-inf")):
                    return None
                try:
                    if isinstance(val, float) and (val != val):
                        return None
                    return val
                except Exception:
                    return None

            data = {
                "ticker":      ticker,
                "companyName": g("longName") or g("shortName") or ticker,
                "sector":      g("sector"),
                "industry":    g("industry"),
                "exchange":    g("exchange"),
                "currentPrice":  g("currentPrice") or g("regularMarketPrice"),
                "previousClose": g("previousClose") or g("regularMarketPreviousClose"),
                "change":        g("regularMarketChange"),
                "changePct":     g("regularMarketChangePercent"),
                "marketCap":     g("marketCap"),
                "volume":        g("volume") or g("regularMarketVolume"),
                "avgVolume":     g("averageVolume"),
                "trailingPE":    g("trailingPE"),
                "forwardPE":     g("forwardPE"),
                "priceToBook":   g("priceToBook"),
                "beta":          g("beta"),
                "dividendYield": g("dividendYield"),
                "fiftyTwoWeekHigh": g("fiftyTwoWeekHigh"),
                "fiftyTwoWeekLow":  g("fiftyTwoWeekLow"),
                "profitMargins":    g("profitMargins"),
                "returnOnEquity":   g("returnOnEquity"),
                "earningsGrowth":   g("earningsGrowth"),
                "revenueGrowth":    g("revenueGrowth"),
                "debtToEquity":     g("debtToEquity"),
                "grossMargins":     g("grossMargins"),
                "operatingMargins": g("operatingMargins"),
                "freeCashflow":     g("freeCashflow"),
                "totalCash":        g("totalCash"),
                "totalDebt":        g("totalDebt"),
                "recommendationMean":        g("recommendationMean"),
                "recommendationKey":         g("recommendationKey"),
                "targetHighPrice":           g("targetHighPrice"),
                "targetLowPrice":            g("targetLowPrice"),
                "targetMeanPrice":           g("targetMeanPrice"),
                "targetMedianPrice":         g("targetMedianPrice"),
                "numberOfAnalystOpinions":   g("numberOfAnalystOpinions"),
                "recommendationTrend": rec_trend,
                "upgrades":            upgrades,
            }

            if data["change"] is None and data["currentPrice"] and data["previousClose"]:
                data["change"] = data["currentPrice"] - data["previousClose"]
            if data["changePct"] is None and data["change"] and data["previousClose"]:
                data["changePct"] = data["change"] / data["previousClose"]

            print(f"  ✓ {ticker}: ${data['currentPrice']} | 分析師:{data['numberOfAnalystOpinions']}")
            self.reply(200, data)

        except (KeyError, TypeError) as e:
            print(f"  ✗ 無效 ticker: {e}")
            self.reply(404, {"error": f"找不到 {ticker} 的數據，請確認代號是否正確"})
        except Exception as e:
            print(f"  ✗ 錯誤: {e}")
            self.reply(500, {"error": str(e)})

    def handle_history(self, ticker, period):
        try:
            t = yf.Ticker(ticker)
            hist = t.history(period=period, interval="1d", auto_adjust=True)

            if hist.empty:
                self.reply(404, {"error": f"找不到 {ticker} 的歷史數據"})
                return

            ohlcv = []
            for ts, row in hist.iterrows():
                t_unix = int(ts.timestamp())
                ohlcv.append({
                    "t": t_unix,
                    "o": round(float(row["Open"]),  4),
                    "h": round(float(row["High"]),  4),
                    "l": round(float(row["Low"]),   4),
                    "c": round(float(row["Close"]), 4),
                    "v": int(row.get("Volume", 0)),
                })

            print(f"  ✓ {ticker} 歷史: {len(ohlcv)} 根 K 線")
            self.reply(200, {"ticker": ticker, "period": period, "ohlcv": ohlcv})

        except Exception as e:
            print(f"  ✗ 歷史錯誤: {e}")
            self.reply(500, {"error": str(e)})

    def reply(self, code, data):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_cors()
        self.end_headers()
        self.wfile.write(body)


def main():
    print("=" * 50)
    print("  美股評價系統")
    print("=" * 50)
    print(f"\n✓ 伺服器啟動於 http://0.0.0.0:{PORT}")
    print("✓ 按 Ctrl+C 停止伺服器\n")

    server = HTTPServer(("0.0.0.0", PORT), Handler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n\n伺服器已停止。")
        server.server_close()


if __name__ == "__main__":
    main()
