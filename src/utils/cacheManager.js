const timeouts = new Set()
const intervals = new Set()

const originalSetTimeout = window.setTimeout
const originalClearTimeout = window.clearTimeout
const originalSetInterval = window.setInterval
const originalClearInterval = window.clearInterval

window.setTimeout = function (callback, delay, ...args) {
  const timeoutId = originalSetTimeout.call(this, callback, delay, ...args)
  timeouts.add(timeoutId)
  return timeoutId
}

window.clearTimeout = function (timeoutId) {
  originalClearTimeout.call(this, timeoutId)
  timeouts.delete(timeoutId)
}

window.setInterval = function (callback, delay, ...args) {
  const intervalId = originalSetInterval.call(this, callback, delay, ...args)
  intervals.add(intervalId)
  return intervalId
}

window.clearInterval = function (intervalId) {
  originalClearInterval.call(this, intervalId)
  intervals.delete(intervalId)
}

window.clearAllTimeouts = function () {
  timeouts.forEach(id => originalClearTimeout(id))
  timeouts.clear()

  intervals.forEach(id => originalClearInterval(id))
  intervals.clear()
}

export function clearCache() {
  window.clearAllTimeouts()

  if (window.gc) {
    try {
      window.gc()
    } catch (error) {
      console.debug('Garbage collection is unavailable in this runtime.', error)
    }
  }
}

export function setupComponentCacheManagement(component) {
  const originalBeforeUnmount = component.beforeUnmount
  component.beforeUnmount = function (...args) {
    clearCache()
    if (originalBeforeUnmount) {
      originalBeforeUnmount.apply(this, args)
    }
  }
}

export default {
  clearCache,
  setupComponentCacheManagement,
}
