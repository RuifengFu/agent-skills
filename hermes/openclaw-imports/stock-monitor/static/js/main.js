      const state = {
        page: 1,
        pageSize: 30,
        total: 0,
        query: "",
        sortKey: "code",
        sortDirection: "asc",
        items: [],
        allItems: [],        // Cache all items for virtual scrolling
        selectedStock: null,
        watchedStocks: new Set(),
      };

      let virtualScroller = null;
      let currentSearchTimeout = null;

      const stockTableBody = document.getElementById("stockTableBody");
      const stockTableContainer = document.getElementById("stockTableContainer");
      const pageInfo = document.getElementById("pageInfo");
      const wsStatus = document.getElementById("wsStatus");
      const marketStatus = document.getElementById("marketStatus");
      const tableLoading = document.getElementById("tableLoading");

      // Debounced search
      const debouncedSearch = debounce(async (query) => {
        state.query = query;
        state.page = 1;
        await fetchStocks();
      }, 300);

      // WebSocket connection
      let socket = null;
      let reconnectAttempts = 0;
      const MAX_RECONNECT_ATTEMPTS = 5;

      function connectWebSocket() {
        if (socket) return;

        const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
        socket = io(window.location.origin, {
          transports: ['polling'],
          reconnection: true,
          reconnectionAttempts: MAX_RECONNECT_ATTEMPTS,
        });

        socket.on('connect', () => {
          console.log('WebSocket connected:', socket.id);
          wsStatus.textContent = 'Connected';
          wsStatus.className = 'badge bg-success';
          marketStatus.textContent = 'Live market data';
          reconnectAttempts = 0;

          if (state.watchedStocks.size > 0) {
            socket.emit('subscribe', { codes: Array.from(state.watchedStocks) });
          }
        });

        socket.on('disconnect', () => {
          wsStatus.textContent = 'Disconnected';
          wsStatus.className = 'badge bg-secondary';
          marketStatus.textContent = 'Offline';
        });

        socket.on('error', (data) => {
          console.error('WebSocket error:', data);
          wsStatus.textContent = 'Error';
          wsStatus.className = 'badge bg-danger';
        });

        socket.on('market_snapshot', (data) => {
          updateMarketOverview(data);
        });

        socket.on('quotes_update', (data) => {
          updateQuotes(data.quotes);
        });
      }

      function updateMarketOverview(data) {
        // Use RAF for smooth updates
        uiUpdateQueue.add(() => {
          document.getElementById('totalStocks').textContent = data.total_stocks || '--';
          document.getElementById('upDownCount').textContent = `${data.up_count || 0} / ${data.down_count || 0}`;
          document.getElementById('limitUp').textContent = data.limit_up || 0;
          document.getElementById('limitDown').textContent = data.limit_down || 0;

          if (data.top_gainers) {
            const gainersHtml = data.top_gainers.map(s =>
              `<div class="d-flex justify-content-between">
                <span>${s.code} ${s.name}</span>
                <span class="text-danger">+${toDisplayNumber(s.change_percent)}%</span>
              </div>`
            ).join('');
            document.getElementById('topGainers').innerHTML = gainersHtml || '<div class="text-muted">No data</div>';
          }
        });
      }

      function updateQuotes(quotes) {
        // Batch updates using RAF
        uiUpdateQueue.add(() => {
          const quotesMap = new Map(quotes.map(q => [q.code, q]));
          
          // Update virtual scroller items
          if (virtualScroller) {
            quotes.forEach(quote => {
              const index = state.items.findIndex(item => item.code === quote.code);
              if (index !== -1) {
                state.items[index] = { ...state.items[index], ...quote };
                virtualScroller.updateItem(index, state.items[index]);
              }
            });
          }

          // Update watch list
          updateWatchList(quotes);
        });
      }

      function updateWatchList(quotes) {
        const watchListEl = document.getElementById('watchList');
        const clearBtn = document.getElementById('clearWatchBtn');
        
        if (state.watchedStocks.size === 0) {
          watchListEl.innerHTML = '<div class="text-muted">Select stocks to watch real-time updates</div>';
          clearBtn.disabled = true;
          return;
        }
        
        clearBtn.disabled = false;
        const quotesMap = new Map(quotes.map(q => [q.code, q]));

        const html = Array.from(state.watchedStocks).map(code => {
          const q = quotesMap.get(code);
          if (!q) return `<div class="d-flex justify-content-between align-items-center py-1">
            <span>${code}</span>
            <button class="btn btn-xs btn-outline-danger" onclick="unsubscribeStock('${code}')">X</button>
          </div>`;
          const color = (q.change_percent || 0) >= 0 ? 'text-danger' : 'text-success';
          const sign = (q.change_percent || 0) >= 0 ? '+' : '';
          return `<div class="d-flex justify-content-between align-items-center py-1">
            <span>${q.code} ${q.name || ''}</span>
            <span>
              <span class="fw-bold">${toDisplayNumber(q.price)}</span>
              <span class="${color}">${sign}${toDisplayNumber(q.change_percent)}%</span>
              <button class="btn btn-xs btn-outline-danger ms-2" onclick="unsubscribeStock('${code}')">X</button>
            </span>
          </div>`;
        }).join('');

        watchListEl.innerHTML = html;
      }

      function subscribeStock(code) {
        if (!socket || !socket.connected) return;
        if (state.watchedStocks.has(code)) return;

        state.watchedStocks.add(code);
        socket.emit('subscribe', { codes: [code] });
        updateWatchList([]);
      }

      function unsubscribeStock(code) {
        if (!socket || !socket.connected) return;

        state.watchedStocks.delete(code);
        socket.emit('unsubscribe', { codes: [code] });
        updateWatchList([]);
      }

      function toDisplayNumber(value, digits = 2) {
        if (value === null || value === undefined || Number.isNaN(Number(value))) {
          return "-";
        }
        return Number(value).toFixed(digits);
      }

      function initVirtualScroller() {
        if (virtualScroller) {
          virtualScroller.destroy();
        }

        virtualScroller = new VirtualScroller({
          container: stockTableContainer,
          items: state.items,
          itemHeight: 40,
          bufferSize: 15,
          renderItem: (item, index, isUpdate = false) => {
            const el = document.createElement('tr');
            el.dataset.code = item.code;
            el.className = state.selectedStock === item.code ? 'table-active' : '';
            el.innerHTML = `
              <td>${item.code}</td>
              <td>${item.name}</td>
              <td>${item.market}</td>
              <td>${toDisplayNumber(item.last_price)}</td>
              <td class="${(item.change_percent || 0) >= 0 ? 'text-danger' : 'text-success'}">
                ${toDisplayNumber(item.change_percent)}
              </td>
            `;
            return el;
          }
        });

        // Add click handler to scroller
        stockTableContainer.addEventListener('click', async (event) => {
          const row = event.target.closest('tr[data-code]');
          if (row) {
            const code = row.dataset.code;
            await loadStockDetail(code);
          }
        });
      }

      function renderTable() {
        // Update virtual scroller data
        if (virtualScroller) {
          virtualScroller.setItems(state.items);
        } else {
          // Fallback for initial render
          stockTableBody.innerHTML = state.items
            .map((item) => `
              <tr data-code="${item.code}" class="${state.selectedStock === item.code ? 'table-active' : ''}">
                <td>${item.code}</td>
                <td>${item.name}</td>
                <td>${item.market}</td>
                <td>${toDisplayNumber(item.last_price)}</td>
                <td class="${(item.change_percent || 0) >= 0 ? 'text-danger' : 'text-success'}">
                  ${toDisplayNumber(item.change_percent)}
                </td>
              </tr>`)
            .join('');
        }

        const maxPage = Math.max(1, Math.ceil(state.total / state.pageSize));
        pageInfo.textContent = `Page ${state.page} / ${maxPage} (${state.total.toLocaleString()} stocks)`;
        
        // Update pagination buttons
        document.getElementById('prevPageBtn').disabled = state.page <= 1;
        document.getElementById('nextPageBtn').disabled = state.page >= maxPage;
      }

      function showTableLoading(show) {
        tableLoading.style.display = show ? 'block' : 'none';
      }

      async function fetchStocks() {
        showTableLoading(true);
        
        try {
          // Use API cache for deduplication
          const data = await apiCache.fetch('/api/stocks', {
            params: {
              page: state.page,
              page_size: state.pageSize,
              q: state.query
            },
            ttl: 60000,  // 1 minute cache
            skipCache: false
          });

          if (!data.ok) {
            throw new Error(data.error || 'Failed to load stocks');
          }
          
          state.items = data.items;
          state.total = data.pagination.total;
          
          // Initialize virtual scroller on first load
          if (!virtualScroller) {
            initVirtualScroller();
          }
          
          renderTable();
          
          document.getElementById('totalStocks').textContent = state.total.toLocaleString();
        } catch (error) {
          stockTableBody.innerHTML = `<tr><td colspan="5" class="text-danger">${error.message}</td></tr>`;
        } finally {
          showTableLoading(false);
        }
      }

      async function loadStockDetail(code) {
        state.selectedStock = code;
        renderTable(); // Update selection highlight

        const detailPlaceholder = document.getElementById("detailPlaceholder");
        const detailContent = document.getElementById("detailContent");
        const title = document.getElementById("detailTitle");
        const price = document.getElementById("detailPrice");
        const indicatorsBox = document.getElementById("detailIndicators");
        const analysisBox = document.getElementById("detailAnalysis");

        detailPlaceholder.textContent = "Loading...";
        detailPlaceholder.classList.remove("d-none");
        detailContent.classList.add("d-none");

        try {
          // Use cached API call
          const detail = await apiCache.fetch(`/api/stock/${code}`, {
            ttl: 60000
          });
          
          if (!detail.ok) {
            detailPlaceholder.textContent = detail.error || "Failed to load detail.";
            return;
          }

          const quote = detail.quote || {};
          
          title.innerHTML = `${quote.name || ""} (${code}) 
            <button class="btn btn-sm btn-outline-primary ms-2" onclick="toggleWatch('${code}')">
              ${state.watchedStocks.has(code) ? 'Unwatch' : 'Watch'}
            </button>`;
          price.textContent = `${toDisplayNumber(quote.last_price)}`;
          
          indicatorsBox.innerHTML = '<div class="text-muted">Loading indicators...</div>';
          analysisBox.innerHTML = '<div class="text-muted">Analyzing...</div>';
          
          detailPlaceholder.classList.add("d-none");
          detailContent.classList.remove("d-none");
          
          subscribeStock(code);
          
          // Load analysis (cached)
          const analysis = await apiCache.fetch(`/api/analyze/${code}`, {
            ttl: 900000  // 15 minutes for analysis
          });
          
          if (!analysis.ok) {
            analysisBox.innerHTML = `<div class="text-warning">WARNING: ${analysis.error || 'Analysis unavailable'}</div>`;
            return;
          }
          
          const result = analysis.result || {};
          const indicators = result.indicators || {};
          
          indicatorsBox.innerHTML = [
            `MA5: ${toDisplayNumber(indicators.ma5)}`,
            `MA10: ${toDisplayNumber(indicators.ma10)}`,
            `MA20: ${toDisplayNumber(indicators.ma20)}`,
            `MA60: ${toDisplayNumber(indicators.ma60)}`,
            `MACD: ${toDisplayNumber(indicators.macd_hist)}`,
            `RSI14: ${toDisplayNumber(indicators.rsi14)}`,
            `KDJ-J: ${toDisplayNumber(indicators.j)}`,
            `BOLL U/M/L: ${toDisplayNumber(indicators.boll_upper)} / ${toDisplayNumber(indicators.boll_middle)} / ${toDisplayNumber(indicators.boll_lower)}`,
            `Volume Ratio: ${toDisplayNumber(indicators.volume_ratio)}`,
          ].map((line) => `<div>${line}</div>`).join("");

          const signals = (result.signals || []).map(
            (signal) => `<li class="${signal.signal === 'buy' ? 'text-danger' : signal.signal === 'sell' ? 'text-success' : ''}">[${(signal.signal || '-').toUpperCase()}] ${signal.message || ''}</li>`
          );
          analysisBox.innerHTML = `
            <div class="mb-1">Recommendation: <strong class="${result.recommendation === 'buy' ? 'text-danger' : result.recommendation === 'sell' ? 'text-success' : ''}">${(result.recommendation || "-").toUpperCase()}</strong></div>
            <div class="mb-1">Score: <strong>${result.score ?? "-"}</strong></div>
            <ul class="mb-0">${signals.join("") || "<li>No signals</li>"}</ul>
          `;
          
        } catch (err) {
          detailPlaceholder.textContent = `Error: ${err.message}`;
        }
      }

      function toggleWatch(code) {
        if (state.watchedStocks.has(code)) {
          unsubscribeStock(code);
        } else {
          subscribeStock(code);
        }
        
        const title = document.getElementById("detailTitle");
        if (title && state.selectedStock === code) {
          const name = title.textContent.split('(')[0]?.trim() || '';
          title.innerHTML = `${name} (${code}) 
            <button class="btn btn-sm btn-outline-primary ms-2" onclick="toggleWatch('${code}')">
              ${state.watchedStocks.has(code) ? 'Unwatch' : 'Watch'}
            </button>`;
        }
        updateWatchList([]);
      }

      async function runScreen(event) {
        event.preventDefault();
        const params = new URLSearchParams({
          golden_cross: document.getElementById("fGoldenCross").checked,
          death_cross: document.getElementById("fDeathCross").checked,
          oversold: document.getElementById("fOversold").checked,
          overbought: document.getElementById("fOverbought").checked,
          volume_spike: document.getElementById("fVolumeSpike").checked,
          breakout: document.getElementById("fBreakout").checked,
          breakdown: document.getElementById("fBreakdown").checked,
          volume_ratio_threshold: document.getElementById("fVolumeRatio").value,
          page: 1,
          page_size: 10,
          scan_limit: 200,
        });

        const box = document.getElementById("screenResult");
        box.textContent = "Screening...";

        const resp = await apiCache.fetch(`/api/screen?${params.toString()}`, {
          ttl: 60000,
          skipCache: true  // Always get fresh results for screening
        });
        
        if (!resp.ok) {
          box.textContent = resp.error || "Screening failed.";
          return;
        }

        const rows = (resp.items || []).map(
          (item) => `<li><strong>${item.stock.code}</strong> ${item.stock.name} - ${item.analysis.recommendation} (score ${item.analysis.score})</li>`
        );

        box.innerHTML = `
          <div class="mb-1">Scanned: ${resp.scanned}, Matched: ${resp.matched}</div>
          <ul class="mb-0">${rows.join("") || "<li>No matches</li>"}</ul>
        `;
      }

      // Debounced search input
      document.getElementById("stockSearch").addEventListener("input", (e) => {
        debouncedSearch(e.target.value.trim());
      });

      document.getElementById("searchBtn").addEventListener("click", async () => {
        state.query = document.getElementById("stockSearch").value.trim();
        state.page = 1;
        await fetchStocks();
      });

      document.getElementById("prevPageBtn").addEventListener("click", async () => {
        if (state.page > 1) {
          state.page -= 1;
          await fetchStocks();
        }
      });

      document.getElementById("nextPageBtn").addEventListener("click", async () => {
        const maxPage = Math.max(1, Math.ceil(state.total / state.pageSize));
        if (state.page < maxPage) {
          state.page += 1;
          await fetchStocks();
        }
      });

      document.getElementById("jumpPageBtn").addEventListener("click", async () => {
        const input = document.getElementById("jumpPageInput");
        const page = parseInt(input.value);
        const maxPage = Math.max(1, Math.ceil(state.total / state.pageSize));
        if (page >= 1 && page <= maxPage) {
          state.page = page;
          await fetchStocks();
          input.value = '';
        }
      });

      document.getElementById("jumpPageInput").addEventListener("keypress", async (e) => {
        if (e.key === 'Enter') {
          document.getElementById("jumpPageBtn").click();
        }
      });

      document.getElementById("clearWatchBtn").addEventListener("click", () => {
        const codes = Array.from(state.watchedStocks);
        codes.forEach(code => unsubscribeStock(code));
        updateWatchList([]);
      });

      document.querySelectorAll("th.sortable").forEach((header) => {
        header.addEventListener("click", () => {
          const nextKey = header.dataset.sort;
          if (state.sortKey === nextKey) {
            state.sortDirection = state.sortDirection === "asc" ? "desc" : "asc";
          } else {
            state.sortKey = nextKey;
            state.sortDirection = "asc";
          }
          renderTable();
        });
      });

      document.getElementById("screenForm").addEventListener("submit", runScreen);

      // Cleanup on page unload
      window.addEventListener('beforeunload', () => {
        if (virtualScroller) {
          virtualScroller.destroy();
        }
        uiUpdateQueue.clear();
        apiCache.clear();
      });

      // Initialize
      async function init() {
        await fetchStocks();
        connectWebSocket();
      }

      init().catch((error) => {
        stockTableBody.innerHTML = `<tr><td colspan="5" class="text-danger">${error.message}</td></tr>`;
        showTableLoading(false);
      });
