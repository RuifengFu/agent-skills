/**
 * Client-Side API Cache with TTL and Request Deduplication
 * Reduces redundant API calls and improves response times
 */

class APICache {
  constructor(options = {}) {
    this.ttl = options.ttl || 60000;           // Default TTL: 60 seconds
    this.maxSize = options.maxSize || 100;      // Max cache entries
    this.cache = new Map();                      // Cache storage
    this.pendingRequests = new Map();            // Deduplication: pending request promises
    
    // Stats for monitoring
    this.stats = {
      hits: 0,
      misses: 0,
      deduplicated: 0
    };
  }

  /**
   * Generate cache key from URL and params
   */
  _makeKey(url, params = {}) {
    const paramStr = Object.keys(params)
      .sort()
      .map(k => `${k}=${JSON.stringify(params[k])}`)
      .join('&');
    return paramStr ? `${url}?${paramStr}` : url;
  }

  /**
   * Check if cache entry is valid
   */
  _isValid(entry) {
    return entry && (Date.now() - entry.timestamp) < entry.ttl;
  }

  /**
   * Get item from cache
   */
  get(url, params = {}) {
    const key = this._makeKey(url, params);
    const entry = this.cache.get(key);
    
    if (this._isValid(entry)) {
      this.stats.hits++;
      return Promise.resolve(entry.data);
    }
    
    return null;
  }

  /**
   * Set item in cache
   */
  set(url, params = {}, data, ttl = this.ttl) {
    const key = this._makeKey(url, params);
    
    // Evict oldest if at capacity
    if (this.cache.size >= this.maxSize && !this.cache.has(key)) {
      const oldestKey = this.cache.keys().next().value;
      this.cache.delete(oldestKey);
    }
    
    this.cache.set(key, {
      data,
      timestamp: Date.now(),
      ttl
    });
  }

  /**
   * Delete specific entry
   */
  delete(url, params = {}) {
    const key = this._makeKey(url, params);
    this.cache.delete(key);
  }

  /**
   * Clear entire cache
   */
  clear() {
    this.cache.clear();
    this.pendingRequests.clear();
  }

  /**
   * Fetch with cache and deduplication
   * If same request is in flight, returns the existing promise
   */
  async fetch(url, options = {}) {
    const {
      params = {},
      ttl = this.ttl,
      skipCache = false
    } = options;
    
    const key = this._makeKey(url, params);
    
    // Check cache first (unless skipCache)
    if (!skipCache) {
      const cached = this.get(url, params);
      if (cached !== null) {
        return cached;
      }
    }
    
    // Check if request is already pending (deduplication)
    if (this.pendingRequests.has(key)) {
      this.stats.deduplicated++;
      return this.pendingRequests.get(key);
    }
    
    // Create new request
    const fetchPromise = this._doFetch(url, params, ttl, key);
    
    // Store promise for deduplication
    this.pendingRequests.set(key, fetchPromise);
    
    try {
      const result = await fetchPromise;
      return result;
    } finally {
      // Remove from pending after completion
      this.pendingRequests.delete(key);
    }
  }

  /**
   * Internal fetch implementation
   */
  async _doFetch(url, params, ttl, key) {
    const queryString = new URLSearchParams(params).toString();
    const fullUrl = queryString ? `${url}?${queryString}` : url;
    
    try {
      const response = await fetch(fullUrl);
      
      if (!response.ok) {
        throw new Error(`HTTP ${response.status}: ${response.statusText}`);
      }
      
      const data = await response.json();
      
      // Cache successful response
      this.set(url, params, data, ttl);
      
      return data;
    } catch (error) {
      // Don't cache errors, but still throw
      throw error;
    }
  }

  /**
   * Get cache statistics
   */
  getStats() {
    const total = this.stats.hits + this.stats.misses;
    return {
      ...this.stats,
      hitRate: total > 0 ? (this.stats.hits / total * 100).toFixed(1) + '%' : '0%',
      size: this.cache.size,
      pending: this.pendingRequests.size
    };
  }

  /**
   * Prefetch data into cache
   */
  async prefetch(url, paramsList = [], ttl = this.ttl) {
    const promises = paramsList.map(params => 
      this.fetch(url, { params, ttl, skipCache: false })
        .catch(err => {
          console.warn(`Prefetch failed for ${url}:`, err.message);
          return null;
        })
    );
    
    return Promise.all(promises);
  }
}

/**
 * Debounce utility for search/filter inputs
 */
function debounce(fn, delay = 300) {
  let timeoutId;
  
  return function (...args) {
    clearTimeout(timeoutId);
    timeoutId = setTimeout(() => {
      fn.apply(this, args);
    }, delay);
  };
}

/**
 * Throttle utility for scroll/resize handlers
 */
function throttle(fn, limit = 16) {
  let inThrottle;
  let lastRan;
  
  return function (...args) {
    if (!inThrottle) {
      fn.apply(this, args);
      lastRan = Date.now();
      inThrottle = true;
      
      setTimeout(() => {
        inThrottle = false;
      }, limit);
    }
  };
}

/**
 * RequestAnimationFrame wrapper for smooth UI updates
 */
class RAFQueue {
  constructor() {
    this.rafId = null;
    this.queue = [];
    this.isProcessing = false;
  }

  add(fn) {
    this.queue.push(fn);
    this._schedule();
  }

  _schedule() {
    if (this.rafId) return;
    
    this.rafId = requestAnimationFrame(() => {
      this.rafId = null;
      this._process();
    });
  }

  _process() {
    const queue = this.queue;
    this.queue = [];
    
    for (const fn of queue) {
      try {
        fn();
      } catch (e) {
        console.error('RAFQueue error:', e);
      }
    }
  }

  clear() {
    this.queue = [];
    if (this.rafId) {
      cancelAnimationFrame(this.rafId);
      this.rafId = null;
    }
  }
}

// Global API cache instance
const apiCache = new APICache({
  ttl: 60000,      // 1 minute default
  maxSize: 100
});

// Global RAF queue for batched UI updates
const uiUpdateQueue = new RAFQueue();

// Export for use in other modules
if (typeof module !== 'undefined' && module.exports) {
  module.exports = { APICache, debounce, throttle, RAFQueue, apiCache, uiUpdateQueue };
}
