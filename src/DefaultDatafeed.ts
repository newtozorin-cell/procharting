import { SymbolInfo, Period, DatafeedSubscribeCallback } from './types'
import { KLineData } from 'klinecharts'

export default class DefaultDatafeed {
  async searchSymbols (search?: string): Promise<SymbolInfo[]> {
    const query = (search || '^DJI / GC=F').trim()
    const presets: SymbolInfo[] = [
      { ticker: '^DJI / GC=F', name: 'Dow Jones / Gold Futures (XAU)', exchange: 'GLOBAL', market: 'index', pricePrecision: 4, volumePrecision: 0 },
      { ticker: 'NSE:NIFTY50-INDEX / GC=F', name: 'Nifty 50 / Gold (XAU)', exchange: 'RATIO', market: 'index', pricePrecision: 4, volumePrecision: 0 },
      { ticker: 'NSE:NIFTY50-INDEX / NSE:GOLDBEES-EQ', name: 'Nifty 50 / Gold BeES ETF', exchange: 'NSE', market: 'index', pricePrecision: 4, volumePrecision: 0 },
      { ticker: 'NSE:NIFTY50-INDEX / ^DJI', name: 'Nifty 50 / Dow Jones', exchange: 'RATIO', market: 'index', pricePrecision: 4, volumePrecision: 0 },
      { ticker: 'NSE:NIFTYBANK-INDEX / NSE:NIFTY50-INDEX', name: 'Bank Nifty / Nifty 50', exchange: 'NSE', market: 'index', pricePrecision: 4, volumePrecision: 0 }
    ]

    if (!search) return presets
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
      const customTf = (window as any).__CUSTOM_TF__
      const style = (window as any).__CHART_STYLE__ || 'standard'
      const tf = customTf || period.text || '1D'
      const url = `/api/candles?symbol=${encodeURIComponent(symbol.ticker)}&tf=${encodeURIComponent(tf)}&style=${encodeURIComponent(style)}`
      const res = await fetch(url)
      if (!res.ok) return []
      const data = await res.json()
      return Array.isArray(data) ? data : []
    } catch (e) {
      console.error('Failed to fetch candles:', e)
      return []
    }
  }

  subscribe (symbol: SymbolInfo, period: Period, callback: DatafeedSubscribeCallback): void {}
  unsubscribe (symbol: SymbolInfo, period: Period): void {}
}
