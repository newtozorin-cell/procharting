import { SymbolInfo, Period, DatafeedSubscribeCallback } from './types'
import { KLineData } from 'klinecharts'

export default class DefaultDatafeed {
  async searchSymbols (search?: string): Promise<SymbolInfo[]> {
    const query = (search || 'NSE:NIFTY50-INDEX / XAUUSD=X').trim()
    const presets: SymbolInfo[] = [
      { ticker: 'NSE:NIFTY50-INDEX / XAUUSD=X', name: 'Nifty 50 / Spot Gold (XAU)', exchange: 'RATIO', market: 'index', pricePrecision: 4, volumePrecision: 0 },
      { ticker: 'NSE:NIFTY50-INDEX / NSE:GOLDBEES-EQ', name: 'Nifty 50 / Gold BeES ETF', exchange: 'NSE', market: 'index', pricePrecision: 4, volumePrecision: 0 },
      { ticker: '^DJI / XAUUSD=X', name: 'Dow Jones / Spot Gold (XAU)', exchange: 'GLOBAL', market: 'index', pricePrecision: 4, volumePrecision: 0 },
      { ticker: 'NSE:NIFTY50-INDEX / ^DJI', name: 'Nifty 50 / Dow Jones', exchange: 'RATIO', market: 'index', pricePrecision: 4, volumePrecision: 0 },
      { ticker: 'NSE:NIFTYBANK-INDEX / NSE:NIFTY50-INDEX', name: 'Bank Nifty / Nifty 50', exchange: 'NSE', market: 'index', pricePrecision: 4, volumePrecision: 0 }
    ]

    if (!search) return presets

    // Allow typing ANY custom ratio expression (e.g., NSE:RELIANCE-EQ / NSE:TCS-EQ)
    const exists = presets.some(p => p.ticker.toLowerCase() === query.toLowerCase())
    if (!exists) {
      return [
        { ticker: query, name: `Custom Ratio: ${query}`, exchange: 'CUSTOM', market: 'index', pricePrecision: 4, volumePrecision: 0 },
        ...presets
      ]
    }
    return presets
  }

  async getHistoryKLineData (symbol: SymbolInfo, period: Period, from: number, to: number): Promise<KLineData[]> {
    try {
      const encoded = encodeURIComponent(symbol.ticker)
      const res = await fetch(`/api/candles?symbol=${encoded}&days=1825`)
      if (!res.ok) return []
      const data = await res.json()
      return Array.isArray(data) ? data : []
    } catch (e) {
      console.error('Failed to fetch ratio candles:', e)
      return []
    }
  }

  subscribe (symbol: SymbolInfo, period: Period, callback: DatafeedSubscribeCallback): void {
    // Daily EOD ratio chart; live tick stream not needed
  }

  unsubscribe (symbol: SymbolInfo, period: Period): void {
    // Cleanup placeholder
  }
}
