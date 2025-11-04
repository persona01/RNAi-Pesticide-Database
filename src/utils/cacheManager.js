/**
 * 缓存管理工具
 * 用于在页面切换时清理缓存以提升运行速度
 */

// 存储定时器引用以便清理
const timeouts = new Set();
const intervals = new Set();

// 重写 setTimeout 和 setInterval 以便管理
const originalSetTimeout = window.setTimeout;
const originalClearTimeout = window.clearTimeout;
const originalSetInterval = window.setInterval;
const originalClearInterval = window.clearInterval;

window.setTimeout = function(callback, delay, ...args) {
  const timeoutId = originalSetTimeout.call(this, callback, delay, ...args);
  timeouts.add(timeoutId);
  return timeoutId;
};

window.clearTimeout = function(timeoutId) {
  originalClearTimeout.call(this, timeoutId);
  timeouts.delete(timeoutId);
};

window.setInterval = function(callback, delay, ...args) {
  const intervalId = originalSetInterval.call(this, callback, delay, ...args);
  intervals.add(intervalId);
  return intervalId;
};

window.clearInterval = function(intervalId) {
  originalClearInterval.call(this, intervalId);
  intervals.delete(intervalId);
};

// 提供清理所有定时器的方法
window.clearAllTimeouts = function() {
  timeouts.forEach(id => originalClearTimeout(id));
  timeouts.clear();
  
  intervals.forEach(id => originalClearInterval(id));
  intervals.clear();
};

/**
 * 清理缓存和释放内存
 */
export function clearCache() {
  // 清理定时器
  window.clearAllTimeouts();
  
  // 触发垃圾回收（如果可用）
  if (window.gc) {
    try {
      window.gc();
    } catch (e) {
      console.debug('垃圾回收不可用');
    }
  }
}

/**
 * 为组件提供缓存清理功能
 * @param {import('vue').ComponentPublicInstance} component 
 */
export function setupComponentCacheManagement(component) {
  // 在组件卸载时清理缓存
  const originalBeforeUnmount = component.beforeUnmount;
  component.beforeUnmount = function(...args) {
    clearCache();
    if (originalBeforeUnmount) {
      originalBeforeUnmount.apply(this, args);
    }
  };
}

export default {
  clearCache,
  setupComponentCacheManagement
};