/**
 * Virtual Scrolling Implementation for Stock Lists
 * Handles 5000+ stocks efficiently by only rendering visible rows
 */

class VirtualScroller {
  constructor(options) {
    this.container = options.container;           // Scrollable container
    this.items = options.items || [];            // Full data array
    this.itemHeight = options.itemHeight || 40; // Height of each row in pixels
    this.bufferSize = options.bufferSize || 10; // Extra rows to render above/below viewport
    this.renderItem = options.renderItem;        // Function to render a single row
    this.onScroll = options.onScroll || null;   // Optional scroll callback
    
    this.scrollTop = 0;
    this.containerHeight = 0;
    this.visibleCount = 0;
    this.renderedItems = new Map(); // Cache rendered item elements
    
    this._init();
  }

  _init() {
    // Create virtual scroll structure
    this._createStructure();
    
    // Bind scroll event with passive listener for better performance
    this.container.addEventListener('scroll', this._handleScroll.bind(this), { passive: true });
    
    // Handle resize
    this.resizeObserver = new ResizeObserver(this._handleResize.bind(this));
    this.resizeObserver.observe(this.container);
    
    // Initial render
    this._handleResize();
  }

  _createStructure() {
    // Create inner wrapper for positioning
    this.innerWrapper = document.createElement('div');
    this.innerWrapper.className = 'virtual-scroll-inner';
    this.innerWrapper.style.cssText = 'position: relative; width: 100%;';
    
    // Create content container for rendered items
    this.contentEl = document.createElement('div');
    this.contentEl.className = 'virtual-scroll-content';
    
    // Create spacer for total scroll height
    this.spacerEl = document.createElement('div');
    this.spacerEl.className = 'virtual-scroll-spacer';
    
    this.innerWrapper.appendChild(this.spacerEl);
    this.innerWrapper.appendChild(this.contentEl);
    this.container.appendChild(this.innerWrapper);
  }

  _handleResize() {
    this.containerHeight = this.container.clientHeight;
    this.visibleCount = Math.ceil(this.containerHeight / this.itemHeight) + this.bufferSize * 2;
    this._updateSpacer();
    this._renderVisibleItems();
  }

  _handleScroll() {
    this.scrollTop = this.container.scrollTop;
    this._renderVisibleItems();
    
    if (this.onScroll) {
      // Use RAF for scroll callback to avoid jank
      if (!this._scrollRafId) {
        this._scrollRafId = requestAnimationFrame(() => {
          this.onScroll({
            scrollTop: this.scrollTop,
            visibleStart: this._getStartIndex(),
            visibleEnd: this._getEndIndex()
          });
          this._scrollRafId = null;
        });
      }
    }
  }

  _getStartIndex() {
    return Math.max(0, Math.floor(this.scrollTop / this.itemHeight) - this.bufferSize);
  }

  _getEndIndex() {
    return Math.min(this.items.length, this._getStartIndex() + this.visibleCount);
  }

  _updateSpacer() {
    const totalHeight = this.items.length * this.itemHeight;
    this.spacerEl.style.height = `${totalHeight}px`;
  }

  _renderVisibleItems() {
    const startIndex = this._getStartIndex();
    const endIndex = this._getEndIndex();
    
    // Track which items should be visible
    const neededIndices = new Set();
    for (let i = startIndex; i < endIndex; i++) {
      neededIndices.add(i);
    }
    
    // Remove items no longer visible (but keep them in cache for fast re-render)
    const toRemove = [];
    this.renderedItems.forEach((el, index) => {
      if (!neededIndices.has(index)) {
        el.style.display = 'none';
        el.classList.remove('visible-row');
      }
    });
    
    // Render needed items
    for (let i = startIndex; i < endIndex; i++) {
      const item = this.items[i];
      if (!item) continue;
      
      let el = this.renderedItems.get(i);
      
      if (!el) {
        el = this.renderItem(item, i);
        el.dataset.index = i;
        el.style.cssText = `position: absolute; top: ${i * this.itemHeight}px; left: 0; right: 0; height: ${this.itemHeight}px;`;
        this.contentEl.appendChild(el);
        this.renderedItems.set(i, el);
      } else {
        el.style.display = '';
        el.style.top = `${i * this.itemHeight}px`;
        
        // Update row data if item changed
        if (el._item !== item) {
          this._updateItem(el, item, i);
          el._item = item;
        }
      }
      
      el.classList.add('visible-row');
    }
  }

  _updateItem(el, item, index) {
    // For performance, we call renderItem again with update mode
    // Subclasses or custom renderers can optimize this
    const newEl = this.renderItem(item, index, true);
    if (newEl !== el) {
      el.innerHTML = newEl.innerHTML;
    }
  }

  /**
   * Update items and re-render
   */
  setItems(items) {
    const oldLength = this.items.length;
    this.items = items || [];
    this._updateSpacer();
    
    // Only full re-render if count changed significantly
    if (Math.abs(this.items.length - oldLength) > this.visibleCount) {
      this._clearCache();
    }
    
    this._renderVisibleItems();
  }

  /**
   * Update a single item without full re-render
   */
  updateItem(index, item) {
    if (index >= 0 && index < this.items.length) {
      this.items[index] = item;
      
      const el = this.renderedItems.get(index);
      if (el && el.classList.contains('visible-row')) {
        // Re-render only this item
        const newEl = this.renderItem(item, index, true);
        el.innerHTML = newEl.innerHTML;
        el._item = item;
      }
    }
  }

  /**
   * Scroll to specific index
   */
  scrollToIndex(index) {
    const targetTop = index * this.itemHeight;
    this.container.scrollTop = targetTop;
  }

  /**
   * Clear rendered items cache
   */
  _clearCache() {
    this.renderedItems.forEach(el => el.remove());
    this.renderedItems.clear();
  }

  /**
   * Get current scroll state
   */
  getState() {
    return {
      scrollTop: this.scrollTop,
      visibleStart: this._getStartIndex(),
      visibleEnd: this._getEndIndex(),
      totalItems: this.items.length
    };
  }

  /**
   * Destroy instance and cleanup
   */
  destroy() {
    if (this._scrollRafId) {
      cancelAnimationFrame(this._scrollRafId);
    }
    this._clearCache();
    this.resizeObserver.disconnect();
    this.container.removeEventListener('scroll', this._handleScroll);
    if (this.innerWrapper && this.innerWrapper.parentNode) {
      this.innerWrapper.parentNode.removeChild(this.innerWrapper);
    }
  }
}

/**
 * Factory function to create a stock table virtual scroller
 */
function createStockTableScroller(container, items, options = {}) {
  const defaultOptions = {
    itemHeight: 40,
    bufferSize: 10,
    onScroll: null
  };
  
  const renderItem = (item, index, isUpdate = false) => {
    const el = document.createElement('tr');
    el.dataset.code = item.code;
    el.className = options.selectedStock === item.code ? 'table-active' : '';
    el.innerHTML = `
      <td>${item.code}</td>
      <td>${item.name}</td>
      <td>${item.market}</td>
      <td>${formatPrice(item.last_price)}</td>
      <td class="${(item.change_percent || 0) >= 0 ? 'text-danger' : 'text-success'}">
        ${formatPrice(item.change_percent)}
      </td>
    `;
    return el;
  };
  
  return new VirtualScroller({
    container,
    items,
    ...defaultOptions,
    ...options,
    renderItem
  });
}

/**
 * Format price/number for display
 */
function formatPrice(value, digits = 2) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) {
    return "-";
  }
  return Number(value).toFixed(digits);
}

// Export for use in other modules
if (typeof module !== 'undefined' && module.exports) {
  module.exports = { VirtualScroller, createStockTableScroller, formatPrice };
}
