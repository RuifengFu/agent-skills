// 增强版图表 - 高级技术分析功能
// 包含：多时间周期、MACD/RSI/KDJ 指标、画线工具

class EnhancedStockChart {
  constructor(containerId) {
    this.container = document.getElementById(containerId);
    this.charts = {}; // 多个图表实例
    this.mainSeries = {};
    this.indicatorSeries = {};
    this.currentSymbol = null;
    this.currentTimeframe = '1D';
    this.historyData = null; // 缓存历史数据
    
    // 技术指标面板配置
    this.panels = {
      main: { height: 0.55, visible: true },    // 主图 (K线+MA+布林带)
      volume: { height: 0.15, visible: true },  // 成交量
      macd: { height: 0.15, visible: false },   // MACD
      rsi: { height: 0.15, visible: false },    // RSI
      kdj: { height: 0.15, visible: false }     // KDJ
    };
    
    // 激活的指标
    this.activeIndicators = {
      ma: true,
      boll: false,
      macd: false,
      rsi: false,
      kdj: false
    };
    
    // 时间周期配置
    this.timeframes = {
      '1D': { days: 90, label: '日线', interval: 'daily' },
      '1W': { days: 180, label: '周线', interval: 'weekly' },
      '1M': { days: 365, label: '月线', interval: 'monthly' }
    };
    
    // 画线工具
    this.drawingTools = [];
    this.activeDrawingTool = null;
    this.isDrawing = false;
    this.drawingStartPoint = null;
  }

  // 初始化图表
  init() {
    if (!this.container) {
      console.error('Chart container not found');
      return;
    }

    // 创建图表容器结构
    this._createLayout();
    
    // 初始化主图表
    this._initMainChart();
    
    // 初始化成交量图表
    this._initVolumeChart();
    
    // 绑定事件
    this._bindEvents();
    
    return this;
  }

  // 创建布局
  _createLayout() {
    this.container.innerHTML = `
      <div class="enhanced-chart-wrapper">
        <div id="main-chart-panel" class="chart-panel"></div>
        <div id="volume-chart-panel" class="chart-panel indicator-panel"></div>
        <div id="macd-chart-panel" class="chart-panel indicator-panel" style="display:none;"></div>
        <div id="rsi-chart-panel" class="chart-panel indicator-panel" style="display:none;"></div>
        <div id="kdj-chart-panel" class="chart-panel indicator-panel" style="display:none;"></div>
      </div>
    `;
    
    // 添加样式
    if (!document.getElementById('enhanced-chart-styles')) {
      const style = document.createElement('style');
      style.id = 'enhanced-chart-styles';
      style.textContent = `
        .enhanced-chart-wrapper {
          display: flex;
          flex-direction: column;
          gap: 4px;
          height: 100%;
        }
        .chart-panel {
          position: relative;
          border-radius: 4px;
        }
        #main-chart-panel { height: 55%; min-height: 200px; }
        .indicator-panel { height: 15%; min-height: 80px; }
        .chart-panel:not(:first-child) {
          border-top: 1px solid #e0e0e0;
        }
      `;
      document.head.appendChild(style);
    }
  }

  // 初始化主图表 (K线+指标)
  _initMainChart() {
    const container = document.getElementById('main-chart-panel');
    if (!container) return;

    this.charts.main = LightweightCharts.createChart(container, {
      width: container.clientWidth,
      height: container.clientHeight,
      layout: {
        background: { color: '#ffffff' },
        textColor: '#333',
        fontSize: 11,
      },
      grid: {
        vertLines: { color: '#f0f0f0' },
        horzLines: { color: '#f0f0f0' },
      },
      crosshair: {
        mode: LightweightCharts.CrosshairMode.Normal,
        vertLine: {
          color: '#757575',
          width: 1,
          style: LightweightCharts.LineStyle.Dashed,
          labelBackgroundColor: '#26a69a',
        },
        horzLine: {
          color: '#757575',
          width: 1,
          style: LightweightCharts.LineStyle.Dashed,
          labelBackgroundColor: '#26a69a',
        },
      },
      rightPriceScale: {
        borderColor: '#ccc',
        scaleMargins: { top: 0.1, bottom: 0.1 },
      },
      timeScale: {
        borderColor: '#ccc',
        timeVisible: true,
        secondsVisible: false,
        tickMarkFormatter: (time) => {
          const date = new Date(time * 1000);
          return `${date.getMonth() + 1}/${date.getDate()}`;
        },
      },
      handleScroll: true,
      handleScale: true,
    });

    // K线系列
    this.mainSeries.candlestick = this.charts.main.addCandlestickSeries({
      upColor: '#ef4444',
      downColor: '#22c55e',
      borderUpColor: '#ef4444',
      borderDownColor: '#22c55e',
      wickUpColor: '#ef4444',
      wickDownColor: '#22c55e',
      priceFormat: { type: 'price', precision: 2, minMove: 0.01 },
    });

    // 响应式
    window.addEventListener('resize', () => {
      Object.values(this.charts).forEach(chart => {
        if (chart && chart.applyOptions) {
          chart.applyOptions({ width: chart.canvas.parentElement.clientWidth });
        }
      });
    });
  }

  // 初始化成交量图表
  _initVolumeChart() {
    const container = document.getElementById('volume-chart-panel');
    if (!container) return;

    this.charts.volume = LightweightCharts.createChart(container, {
      width: container.clientWidth,
      height: container.clientHeight,
      layout: {
        background: { color: '#fafbfc' },
        textColor: '#666',
        fontSize: 10,
      },
      grid: {
        vertLines: { color: '#f0f0f0' },
        horzLines: { color: '#f0f0f0' },
      },
      crosshair: {
        mode: LightweightCharts.CrosshairMode.Normal,
        vertLine: { labelBackgroundColor: '#26a69a' },
        horzLine: { labelBackgroundColor: '#26a69a' },
      },
      rightPriceScale: {
        borderColor: '#ccc',
        scaleMargins: { top: 0.2, bottom: 0 },
      },
      timeScale: {
        visible: false, // 隐藏时间轴，与主图同步
      },
      handleScroll: false,
      handleScale: false,
    });

    // 成交量系列
    this.mainSeries.volume = this.charts.volume.addHistogramSeries({
      color: '#26a69a',
      priceFormat: { type: 'volume' },
      priceScaleId: 'right',
    });

    // 同步时间轴
    if (this.charts.main) {
      this.charts.main.timeScale().subscribeVisibleTimeRangeChange((timeRange) => {
        // 只在 timeRange 有效且有数据时同步
        if (!timeRange || !timeRange.from || !timeRange.to) return;
        
        try {
          if (this.charts.volume && this.mainSeries.volume) {
            const volumeData = this.mainSeries.volume.data();
            if (volumeData && volumeData.length > 0) {
              this.charts.volume.timeScale().setVisibleRange(timeRange);
            }
          }
          if (this.charts.macd && this.indicatorSeries.macdLine) {
            const macdData = this.indicatorSeries.macdLine.data();
            if (macdData && macdData.length > 0) {
              this.charts.macd.timeScale().setVisibleRange(timeRange);
            }
          }
          if (this.charts.rsi && this.indicatorSeries.rsi) {
            const rsiData = this.indicatorSeries.rsi.data();
            if (rsiData && rsiData.length > 0) {
              this.charts.rsi.timeScale().setVisibleRange(timeRange);
            }
          }
          if (this.charts.kdj && this.indicatorSeries.kdjK) {
            const kdjData = this.indicatorSeries.kdjK.data();
            if (kdjData && kdjData.length > 0) {
              this.charts.kdj.timeScale().setVisibleRange(timeRange);
            }
          }
        } catch (e) {
          // 忽略同步错误
        }
      });
    }
  }

  // 初始化 MACD 图表
  _initMACDChart() {
    const container = document.getElementById('macd-chart-panel');
    if (!container || this.charts.macd) return;

    container.style.display = 'block';
    this.charts.macd = LightweightCharts.createChart(container, {
      width: container.clientWidth,
      height: container.clientHeight,
      layout: {
        background: { color: '#fafbfc' },
        textColor: '#666',
        fontSize: 10,
      },
      grid: {
        vertLines: { color: '#f0f0f0' },
        horzLines: { color: '#f0f0f0' },
      },
      crosshair: {
        mode: LightweightCharts.CrosshairMode.Normal,
        vertLine: { labelBackgroundColor: '#26a69a' },
        horzLine: { labelBackgroundColor: '#26a69a' },
      },
      rightPriceScale: { borderColor: '#ccc' },
      timeScale: { visible: false },
      handleScroll: false,
      handleScale: false,
    });

    // MACD 线
    this.indicatorSeries.macdLine = this.charts.macd.addLineSeries({
      color: '#2196f3',
      lineWidth: 1.5,
      title: 'DIF',
    });

    // Signal 线
    this.indicatorSeries.macdSignal = this.charts.macd.addLineSeries({
      color: '#ff9800',
      lineWidth: 1.5,
      title: 'DEA',
    });

    // Histogram
    this.indicatorSeries.macdHistogram = this.charts.macd.addHistogramSeries({
      title: 'MACD',
    });
  }

  // 初始化 RSI 图表
  _initRSIChart() {
    const container = document.getElementById('rsi-chart-panel');
    if (!container || this.charts.rsi) return;

    container.style.display = 'block';
    this.charts.rsi = LightweightCharts.createChart(container, {
      width: container.clientWidth,
      height: container.clientHeight,
      layout: {
        background: { color: '#fafbfc' },
        textColor: '#666',
        fontSize: 10,
      },
      grid: {
        vertLines: { color: '#f0f0f0' },
        horzLines: { color: '#f0f0f0' },
      },
      crosshair: {
        mode: LightweightCharts.CrosshairMode.Normal,
        vertLine: { labelBackgroundColor: '#26a69a' },
        horzLine: { labelBackgroundColor: '#26a69a' },
      },
      rightPriceScale: {
        borderColor: '#ccc',
        scaleMargins: { top: 0.1, bottom: 0.1 },
      },
      timeScale: { visible: false },
      handleScroll: false,
      handleScale: false,
    });

    // RSI 线
    this.indicatorSeries.rsi = this.charts.rsi.addLineSeries({
      color: '#9c27b0',
      lineWidth: 1.5,
      title: 'RSI',
    });

    // 超买线 (70)
    this.indicatorSeries.rsiOverbought = this.charts.rsi.addLineSeries({
      color: '#ef4444',
      lineWidth: 1,
      lineStyle: LightweightCharts.LineStyle.Dashed,
      lastValueVisible: false,
      title: '70',
    });

    // 超卖线 (30)
    this.indicatorSeries.rsiOversold = this.charts.rsi.addLineSeries({
      color: '#22c55e',
      lineWidth: 1,
      lineStyle: LightweightCharts.LineStyle.Dashed,
      lastValueVisible: false,
      title: '30',
    });
  }

  // 初始化 KDJ 图表
  _initKDJChart() {
    const container = document.getElementById('kdj-chart-panel');
    if (!container || this.charts.kdj) return;

    container.style.display = 'block';
    this.charts.kdj = LightweightCharts.createChart(container, {
      width: container.clientWidth,
      height: container.clientHeight,
      layout: {
        background: { color: '#fafbfc' },
        textColor: '#666',
        fontSize: 10,
      },
      grid: {
        vertLines: { color: '#f0f0f0' },
        horzLines: { color: '#f0f0f0' },
      },
      crosshair: {
        mode: LightweightCharts.CrosshairMode.Normal,
        vertLine: { labelBackgroundColor: '#26a69a' },
        horzLine: { labelBackgroundColor: '#26a69a' },
      },
      rightPriceScale: { borderColor: '#ccc' },
      timeScale: { visible: false },
      handleScroll: false,
      handleScale: false,
    });

    // K 线
    this.indicatorSeries.kdjK = this.charts.kdj.addLineSeries({
      color: '#2196f3',
      lineWidth: 1.5,
      title: 'K',
    });

    // D 线
    this.indicatorSeries.kdjD = this.charts.kdj.addLineSeries({
      color: '#ff9800',
      lineWidth: 1.5,
      title: 'D',
    });

    // J 线
    this.indicatorSeries.kdjJ = this.charts.kdj.addLineSeries({
      color: '#9c27b0',
      lineWidth: 1.5,
      title: 'J',
    });
  }

  // 绑定事件
  _bindEvents() {
    // 画线工具事件
    if (this.charts.main) {
      this.charts.main.subscribeClick((param) => {
        if (this.isDrawing && param.point && param.time) {
          this._handleDrawingClick(param);
        }
      });
    }
  }

  // 加载股票数据
  async loadData(symbol, timeframe = '1D') {
    this.currentSymbol = symbol;
    this.currentTimeframe = timeframe;

    const config = this.timeframes[timeframe] || this.timeframes['1D'];

    try {
      // 获取历史数据
      const response = await fetch(`/api/stock/${symbol}/history?days=${config.days}`);
      const data = await response.json();

      if (!data.ok || !data.data || data.data.length === 0) {
        throw new Error(data.error || 'No historical data available');
      }

      this.historyData = data.data;

      // 转换数据格式
      const candles = this.historyData.map(item => ({
        time: this._parseTime(item.timestamp || item.date),
        open: item.open,
        high: item.high,
        low: item.low,
        close: item.close,
      }));

      const volumes = this.historyData.map(item => ({
        time: this._parseTime(item.timestamp || item.date),
        value: item.volume,
        color: item.close >= item.open ? '#ef4444' : '#22c55e',
      }));

      // 设置主图数据
      if (this.mainSeries.candlestick) {
        this.mainSeries.candlestick.setData(candles);
      }
      if (this.mainSeries.volume) {
        this.mainSeries.volume.setData(volumes);
      }

      // 加载指标
      await this._loadIndicators();

      // 调整视图
      if (this.charts.main) {
        this.charts.main.timeScale().fitContent();
      }

      return true;
    } catch (error) {
      console.error('Failed to load chart data:', error);
      return false;
    }
  }

  // 解析时间
  _parseTime(timeValue) {
    if (typeof timeValue === 'number') {
      return timeValue;
    }
    if (typeof timeValue === 'string') {
      // 处理 "2024-01-15" 格式
      if (timeValue.includes('-')) {
        return new Date(timeValue).getTime() / 1000;
      }
      return parseInt(timeValue);
    }
    return Date.now() / 1000;
  }

  // 加载指标
  async _loadIndicators() {
    if (!this.historyData || this.historyData.length === 0) return;

    // 移动平均线
    if (this.activeIndicators.ma) {
      this._addMovingAverage(5, '#ff9800', 'MA5');
      this._addMovingAverage(10, '#2196f3', 'MA10');
      this._addMovingAverage(20, '#9c27b0', 'MA20');
      this._addMovingAverage(60, '#4caf50', 'MA60');
    }

    // 布林带
    if (this.activeIndicators.boll) {
      this._addBollingerBands();
    }

    // MACD
    if (this.activeIndicators.macd) {
      this._initMACDChart();
      this._addMACD();
    } else {
      this._hidePanel('macd-chart-panel');
    }

    // RSI
    if (this.activeIndicators.rsi) {
      this._initRSIChart();
      this._addRSI();
    } else {
      this._hidePanel('rsi-chart-panel');
    }

    // KDJ
    if (this.activeIndicators.kdj) {
      this._initKDJChart();
      this._addKDJ();
    } else {
      this._hidePanel('kdj-chart-panel');
    }

    // 更新布局
    this._updateLayout();
  }

  // 隐藏面板
  _hidePanel(panelId) {
    const panel = document.getElementById(panelId);
    if (panel) {
      panel.style.display = 'none';
    }
  }

  // 更新布局高度
  _updateLayout() {
    const activePanels = Object.entries(this.panels)
      .filter(([key, config]) => {
        if (key === 'main') return true;
        if (key === 'volume') return true;
        return this.activeIndicators[key];
      });

    const totalHeight = activePanels.reduce((sum, [, config]) => sum + (config.visible ? 1 : 0), 0);
    
    // 设置主图高度
    const mainPanel = document.getElementById('main-chart-panel');
    const volumePanel = document.getElementById('volume-chart-panel');
    
    if (mainPanel) {
      const macdVisible = this.activeIndicators.macd;
      const rsiVisible = this.activeIndicators.rsi;
      const kdjVisible = this.activeIndicators.kdj;
      const indicatorCount = (macdVisible ? 1 : 0) + (rsiVisible ? 1 : 0) + (kdjVisible ? 1 : 0);
      
      if (indicatorCount === 0) {
        mainPanel.style.height = '70%';
        volumePanel.style.height = '30%';
      } else {
        mainPanel.style.height = '50%';
        volumePanel.style.height = '15%';
      }
    }

    // 重绘所有图表
    Object.values(this.charts).forEach(chart => {
      if (chart && chart.applyOptions) {
        chart.applyOptions({ height: chart.canvas?.parentElement?.clientHeight || 100 });
      }
    });
  }

  // 添加移动平均线
  _addMovingAverage(period, color, name) {
    const data = this._calculateMA(period);
    if (!this.indicatorSeries[name]) {
      this.indicatorSeries[name] = this.charts.main.addLineSeries({
        color: color,
        lineWidth: period <= 10 ? 2 : 1,
        title: name,
        lastValueVisible: false,
      });
    }
    this.indicatorSeries[name].setData(data);
  }

  // 计算 MA
  _calculateMA(period) {
    const result = [];
    for (let i = period - 1; i < this.historyData.length; i++) {
      let sum = 0;
      for (let j = 0; j < period; j++) {
        sum += this.historyData[i - j].close;
      }
      result.push({
        time: this._parseTime(this.historyData[i].timestamp || this.historyData[i].date),
        value: sum / period,
      });
    }
    return result;
  }

  // 添加布林带
  _addBollingerBands() {
    const period = 20;
    const multiplier = 2;
    const upper = [], lower = [], middle = [];

    for (let i = period - 1; i < this.historyData.length; i++) {
      const slice = this.historyData.slice(i - period + 1, i + 1);
      const closes = slice.map(d => d.close);
      const ma = closes.reduce((a, b) => a + b, 0) / period;
      const variance = closes.reduce((sum, price) => sum + Math.pow(price - ma, 2), 0) / period;
      const std = Math.sqrt(variance);

      const time = this._parseTime(this.historyData[i].timestamp || this.historyData[i].date);
      upper.push({ time, value: ma + multiplier * std });
      lower.push({ time, value: ma - multiplier * std });
      middle.push({ time, value: ma });
    }

    // 上轨
    if (!this.indicatorSeries['BOLL_UPPER']) {
      this.indicatorSeries['BOLL_UPPER'] = this.charts.main.addLineSeries({
        color: '#ff6d00',
        lineWidth: 1,
        lineStyle: LightweightCharts.LineStyle.Dashed,
        lastValueVisible: false,
      });
    }
    this.indicatorSeries['BOLL_UPPER'].setData(upper);

    // 下轨
    if (!this.indicatorSeries['BOLL_LOWER']) {
      this.indicatorSeries['BOLL_LOWER'] = this.charts.main.addLineSeries({
        color: '#ff6d00',
        lineWidth: 1,
        lineStyle: LightweightCharts.LineStyle.Dashed,
        lastValueVisible: false,
      });
    }
    this.indicatorSeries['BOLL_LOWER'].setData(lower);
  }

  // 添加 MACD
  _addMACD() {
    const fastPeriod = 12, slowPeriod = 26, signalPeriod = 9;
    
    // 计算 EMA
    const emaFast = this._calculateEMA(this.historyData, fastPeriod);
    const emaSlow = this._calculateEMA(this.historyData, slowPeriod);

    // 计算 MACD 线
    const macdLine = [];
    for (let i = 0; i < emaFast.length; i++) {
      const slowIndex = i + (emaSlow.length - emaFast.length);
      if (slowIndex >= 0 && slowIndex < emaSlow.length) {
        macdLine.push({
          time: emaFast[i].time,
          value: emaFast[i].value - emaSlow[slowIndex].value
        });
      }
    }

    // 计算 Signal 线
    const signalLine = this._calculateSignalLine(macdLine, signalPeriod);

    // 计算 Histogram
    const histogram = [];
    for (let i = 0; i < macdLine.length; i++) {
      const sigIdx = i + (signalLine.length - macdLine.length);
      if (sigIdx >= 0 && sigIdx < signalLine.length) {
        const value = macdLine[i].value - signalLine[sigIdx].value;
        histogram.push({
          time: macdLine[i].time,
          value: value,
          color: value >= 0 ? '#ef4444' : '#22c55e'
        });
      }
    }

    // 设置数据
    if (this.indicatorSeries.macdLine) {
      this.indicatorSeries.macdLine.setData(macdLine);
    }
    if (this.indicatorSeries.macdSignal) {
      this.indicatorSeries.macdSignal.setData(signalLine);
    }
    if (this.indicatorSeries.macdHistogram) {
      this.indicatorSeries.macdHistogram.setData(histogram);
    }
  }

  // 计算 EMA
  _calculateEMA(data, period) {
    const result = [];
    const multiplier = 2 / (period + 1);
    
    let sum = 0;
    for (let i = 0; i < period && i < data.length; i++) {
      sum += data[i].close;
    }
    let ema = sum / period;

    for (let i = period - 1; i < data.length; i++) {
      if (i === period - 1) {
        result.push({ 
          time: this._parseTime(data[i].timestamp || data[i].date), 
          value: ema 
        });
      } else {
        ema = (data[i].close - ema) * multiplier + ema;
        result.push({ 
          time: this._parseTime(data[i].timestamp || data[i].date), 
          value: ema 
        });
      }
    }
    return result;
  }

  // 计算 Signal 线
  _calculateSignalLine(macdData, period) {
    const result = [];
    const multiplier = 2 / (period + 1);
    
    let sum = 0;
    for (let i = 0; i < period && i < macdData.length; i++) {
      sum += macdData[i].value;
    }
    let signal = sum / period;

    for (let i = period - 1; i < macdData.length; i++) {
      if (i === period - 1) {
        result.push({ time: macdData[i].time, value: signal });
      } else {
        signal = (macdData[i].value - signal) * multiplier + signal;
        result.push({ time: macdData[i].time, value: signal });
      }
    }
    return result;
  }

  // 添加 RSI
  _addRSI() {
    const period = 14;
    const rsiData = this._calculateRSI(period);

    if (this.indicatorSeries.rsi) {
      this.indicatorSeries.rsi.setData(rsiData);
    }

    // 设置超买超卖线
    if (this.indicatorSeries.rsiOverbought && rsiData.length > 0) {
      this.indicatorSeries.rsiOverbought.setData([
        { time: rsiData[0].time, value: 70 },
        { time: rsiData[rsiData.length - 1].time, value: 70 }
      ]);
    }
    if (this.indicatorSeries.rsiOversold && rsiData.length > 0) {
      this.indicatorSeries.rsiOversold.setData([
        { time: rsiData[0].time, value: 30 },
        { time: rsiData[rsiData.length - 1].time, value: 30 }
      ]);
    }
  }

  // 计算 RSI
  _calculateRSI(period) {
    const result = [];
    let gains = 0, losses = 0;

    // 初始平均涨跌幅
    for (let i = 1; i <= period && i < this.historyData.length; i++) {
      const change = this.historyData[i].close - this.historyData[i - 1].close;
      if (change > 0) gains += change;
      else losses -= change;
    }

    let avgGain = gains / period;
    let avgLoss = losses / period;

    for (let i = period + 1; i < this.historyData.length; i++) {
      const change = this.historyData[i].close - this.historyData[i - 1].close;
      const gain = change > 0 ? change : 0;
      const loss = change < 0 ? -change : 0;

      avgGain = (avgGain * (period - 1) + gain) / period;
      avgLoss = (avgLoss * (period - 1) + loss) / period;

      const rs = avgLoss === 0 ? 100 : avgGain / avgLoss;
      const rsi = 100 - (100 / (1 + rs));

      result.push({
        time: this._parseTime(this.historyData[i].timestamp || this.historyData[i].date),
        value: rsi
      });
    }

    return result;
  }

  // 添加 KDJ
  _addKDJ() {
    const kdjData = this._calculateKDJ();

    if (this.indicatorSeries.kdjK) {
      this.indicatorSeries.kdjK.setData(kdjData.map(d => ({ time: d.time, value: d.k })));
    }
    if (this.indicatorSeries.kdjD) {
      this.indicatorSeries.kdjD.setData(kdjData.map(d => ({ time: d.time, value: d.d })));
    }
    if (this.indicatorSeries.kdjJ) {
      this.indicatorSeries.kdjJ.setData(kdjData.map(d => ({ time: d.time, value: d.j })));
    }
  }

  // 计算 KDJ
  _calculateKDJ(n = 9, m1 = 3, m2 = 3) {
    const result = [];

    for (let i = n; i < this.historyData.length; i++) {
      // n 日最高价和最低价
      let high = this.historyData[i - n].high;
      let low = this.historyData[i - n].low;
      for (let j = i - n + 1; j <= i; j++) {
        high = Math.max(high, this.historyData[j].high);
        low = Math.min(low, this.historyData[j].low);
      }

      const close = this.historyData[i].close;
      const rsv = (high === low) ? 50 : (close - low) / (high - low) * 100;

      let k, d;
      if (i === n) {
        k = d = 50;
      } else {
        const prev = result[result.length - 1];
        k = (m1 - 1) / m1 * prev.k + 1 / m1 * rsv;
        d = (m2 - 1) / m2 * prev.d + 1 / m2 * k;
      }
      const j = 3 * k - 2 * d;

      result.push({
        time: this._parseTime(this.historyData[i].timestamp || this.historyData[i].date),
        k: k,
        d: d,
        j: j
      });
    }

    return result;
  }

  // 切换指标显示
  toggleIndicator(indicatorName, visible) {
    if (this.activeIndicators.hasOwnProperty(indicatorName)) {
      this.activeIndicators[indicatorName] = visible;
      this._loadIndicators();
    }
  }

  // 设置时间周期
  setTimeframe(timeframe) {
    if (this.timeframes[timeframe]) {
      this.loadData(this.currentSymbol, timeframe);
    }
  }

  // 添加趋势线
  addTrendLine(startPoint, endPoint, color = '#2196f3') {
    if (!this.charts.main) return;

    const line = this.charts.main.addLineSeries({
      color: color,
      lineWidth: 2,
      lineStyle: LightweightCharts.LineStyle.Dashed,
      lastValueVisible: false,
      title: 'Trend',
    });

    line.setData([
      { time: startPoint.time, value: startPoint.price },
      { time: endPoint.time, value: endPoint.price }
    ]);

    this.drawingTools.push({ type: 'trendline', series: line });
    return line;
  }

  // 添加水平线
  addHorizontalLine(price, color = '#ff9800', label = '') {
    if (!this.charts.main || !this.historyData) return;

    const line = this.charts.main.addLineSeries({
      color: color,
      lineWidth: 1,
      lineStyle: LightweightCharts.LineStyle.Dashed,
      lastValueVisible: true,
      title: label,
    });

    const firstTime = this._parseTime(this.historyData[0].timestamp || this.historyData[0].date);
    const lastTime = this._parseTime(this.historyData[this.historyData.length - 1].timestamp || this.historyData[this.historyData.length - 1].date);

    line.setData([
      { time: firstTime, value: price },
      { time: lastTime, value: price }
    ]);

    this.drawingTools.push({ type: 'horizontal', series: line });
    return line;
  }

  // 清除画线
  clearDrawings() {
    this.drawingTools.forEach(tool => {
      if (this.charts.main && tool.series) {
        this.charts.main.removeSeries(tool.series);
      }
    });
    this.drawingTools = [];
  }

  // 重置缩放
  resetZoom() {
    if (this.charts.main) {
      this.charts.main.timeScale().fitContent();
    }
  }

  // 获取当前指标数值
  getIndicatorValues() {
    if (!this.historyData || this.historyData.length === 0) {
      return null;
    }

    const lastIndex = this.historyData.length - 1;
    const result = {
      price: this.historyData[lastIndex].close,
      timestamp: this.historyData[lastIndex].timestamp || this.historyData[lastIndex].date
    };

    // 获取各指标最新值
    if (this.activeIndicators.macd && this.indicatorSeries.macdLine) {
      const macdData = this.indicatorSeries.macdLine.data();
      if (macdData.length > 0) {
        result.macd = macdData[macdData.length - 1].value;
      }
    }

    if (this.activeIndicators.rsi && this.indicatorSeries.rsi) {
      const rsiData = this.indicatorSeries.rsi.data();
      if (rsiData.length > 0) {
        result.rsi = rsiData[rsiData.length - 1].value;
      }
    }

    return result;
  }

  // 销毁
  destroy() {
    Object.values(this.charts).forEach(chart => {
      if (chart && chart.remove) {
        chart.remove();
      }
    });
    this.charts = {};
    this.indicatorSeries = {};
    this.mainSeries = {};
  }
}

// 导出
window.EnhancedStockChart = EnhancedStockChart;
