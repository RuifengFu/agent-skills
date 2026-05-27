// TradingView Lightweight Charts 集成
// 提供专业的 K 线图表和技术指标展示

class StockChart {
  constructor(containerId) {
    this.container = document.getElementById(containerId);
    this.chart = null;
    this.candlestickSeries = null;
    this.volumeSeries = null;
    this.indicatorSeries = {};
    this.currentSymbol = null;
    this.currentTimeframe = '1D';
  }

  // 初始化图表
  init() {
    if (!this.container) return;

    // 创建图表实例
    this.chart = LightweightCharts.createChart(this.container, {
      width: this.container.clientWidth,
      height: 400,
      layout: {
        background: { color: '#ffffff' },
        textColor: '#333',
      },
      grid: {
        vertLines: { color: '#f0f0f0' },
        horzLines: { color: '#f0f0f0' },
      },
      crosshair: {
        mode: LightweightCharts.CrosshairMode.Normal,
      },
      rightPriceScale: {
        borderColor: '#ccc',
      },
      timeScale: {
        borderColor: '#ccc',
        timeVisible: true,
      },
    });

    // 添加 K 线系列
    this.candlestickSeries = this.chart.addCandlestickSeries({
      upColor: '#ef4444',
      downColor: '#22c55e',
      borderUpColor: '#ef4444',
      borderDownColor: '#22c55e',
      wickUpColor: '#ef4444',
      wickDownColor: '#22c55e',
    });

    // 添加成交量（底部面板）
    this.volumeSeries = this.chart.addHistogramSeries({
      color: '#26a69a',
      priceFormat: { type: 'volume' },
      priceScaleId: '',
      scaleMargins: {
        top: 0.8,
        bottom: 0,
      },
    });

    // 响应式调整
    window.addEventListener('resize', () => {
      this.chart.applyOptions({
        width: this.container.clientWidth,
      });
    });
  }

  // 加载股票数据
  async loadData(symbol, timeframe = '1D') {
    this.currentSymbol = symbol;
    this.currentTimeframe = timeframe;

    try {
      const response = await fetch(`/api/stock/${symbol}/history?timeframe=${timeframe}`);
      const data = await response.json();

      if (!data.ok || !data.data) {
        throw new Error(data.error || 'Failed to load data');
      }

      const candles = data.data.map(item => ({
        time: item.timestamp,
        open: item.open,
        high: item.high,
        low: item.low,
        close: item.close,
      }));

      const volumes = data.data.map(item => ({
        time: item.timestamp,
        value: item.volume,
        color: item.close >= item.open ? '#ef4444' : '#22c55e',
      }));

      this.candlestickSeries.setData(candles);
      this.volumeSeries.setData(volumes);

      // 加载技术指标
      await this.loadIndicators(symbol);

      this.chart.timeScale().fitContent();
    } catch (error) {
      console.error('Failed to load chart data:', error);
      this.container.innerHTML = `<div class="text-danger p-4">Failed to load chart: ${error.message}</div>`;
    }
  }

  // 加载并显示技术指标
  async loadIndicators(symbol) {
    try {
      // 清除旧指标
      this.clearIndicators();

      const response = await fetch(`/api/analyze/${symbol}`);
      const data = await response.json();

      if (!data.ok || !data.indicators) return;

      // 获取历史数据计算移动平均线
      const historyResponse = await fetch(`/api/stock/${symbol}/history?days=90`);
      const historyData = await historyResponse.json();

      if (historyData.ok && historyData.data) {
        // 添加 MA 线
        this.addMovingAverage(historyData.data, 5, '#ff9800', 'MA5');
        this.addMovingAverage(historyData.data, 10, '#2196f3', 'MA10');
        this.addMovingAverage(historyData.data, 20, '#9c27b0', 'MA20');
        this.addMovingAverage(historyData.data, 60, '#4caf50', 'MA60');
      }

      // 添加布林带（如果有数据）
      if (data.indicators.boll_upper) {
        this.addBollingerBands(historyData.data);
      }
    } catch (error) {
      console.error('Failed to load indicators:', error);
    }
  }

  // 添加移动平均线
  addMovingAverage(data, period, color, name) {
    const maData = this.calculateMA(data, period);
    const series = this.chart.addLineSeries({
      color: color,
      lineWidth: 1,
      title: name,
    });
    series.setData(maData);
    this.indicatorSeries[name] = series;
  }

  // 计算移动平均线
  calculateMA(data, period) {
    const result = [];
    for (let i = period - 1; i < data.length; i++) {
      let sum = 0;
      for (let j = 0; j < period; j++) {
        sum += data[i - j].close;
      }
      result.push({
        time: data[i].timestamp,
        value: sum / period,
      });
    }
    return result;
  }

  // 添加布林带
  addBollingerBands(data) {
    // 简化版布林带计算（20日MA ± 2倍标准差）
    const period = 20;
    const multiplier = 2;
    const upper = [];
    const lower = [];
    const middle = [];

    for (let i = period - 1; i < data.length; i++) {
      const slice = data.slice(i - period + 1, i + 1);
      const closes = slice.map(d => d.close);
      const ma = closes.reduce((a, b) => a + b, 0) / period;
      const variance = closes.reduce((sum, price) => sum + Math.pow(price - ma, 2), 0) / period;
      const std = Math.sqrt(variance);

      upper.push({ time: data[i].timestamp, value: ma + multiplier * std });
      lower.push({ time: data[i].timestamp, value: ma - multiplier * std });
      middle.push({ time: data[i].timestamp, value: ma });
    }

    this.indicatorSeries['BOLL_UPPER'] = this.chart.addLineSeries({
      color: '#ff6d00',
      lineWidth: 1,
      title: 'BOLL Upper',
      lineStyle: LightweightCharts.LineStyle.Dashed,
    });
    this.indicatorSeries['BOLL_UPPER'].setData(upper);

    this.indicatorSeries['BOLL_LOWER'] = this.chart.addLineSeries({
      color: '#ff6d00',
      lineWidth: 1,
      title: 'BOLL Lower',
      lineStyle: LightweightCharts.LineStyle.Dashed,
    });
    this.indicatorSeries['BOLL_LOWER'].setData(lower);
  }

  // 清除所有技术指标
  clearIndicators() {
    Object.values(this.indicatorSeries).forEach(series => {
      this.chart.removeSeries(series);
    });
    this.indicatorSeries = {};
  }

  // 切换时间周期
  setTimeframe(timeframe) {
    this.loadData(this.currentSymbol, timeframe);
  }

  // 销毁图表
  destroy() {
    if (this.chart) {
      this.chart.remove();
      this.chart = null;
    }
  }
}

// 导出
window.StockChart = StockChart;
