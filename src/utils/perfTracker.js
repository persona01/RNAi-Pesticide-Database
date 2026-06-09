import { defineAsyncComponent, nextTick } from 'vue'

const STORE_KEY = '__RNAI_DB_PERF__'

const now = () => (typeof performance !== 'undefined' ? performance.now() : Date.now())

const hasWindow = () => typeof window !== 'undefined'

const getStore = () => {
  if (!hasWindow()) {
    return null
  }

  if (!window[STORE_KEY]) {
    window[STORE_KEY] = {
      events: [],
      activeTransitions: {},
      lastSummary: [],
    }
  }

  return window[STORE_KEY]
}

const normalizeRoute = (routeLike) => {
  if (!routeLike) return 'unknown'
  if (typeof routeLike === 'string') return routeLike
  return routeLike.fullPath || routeLike.path || routeLike.name || 'unknown'
}

const percentile = (values, p) => {
  if (!values.length) return 0
  const sorted = [...values].sort((a, b) => a - b)
  const index = Math.min(sorted.length - 1, Math.max(0, Math.ceil((p / 100) * sorted.length) - 1))
  return sorted[index]
}

const classifyDuration = (metric, duration) => {
  const thresholds = {
    routeTransition: [500, 900, 1800],
    pageRender: [350, 800, 1500],
    dataRequest: [350, 1000, 2500],
    asyncChunk: [250, 700, 1500],
    generic: [400, 1000, 2000],
  }

  const [normal, warn, bad] = thresholds[metric] || thresholds.generic

  if (duration <= normal) return 'normal'
  if (duration <= warn) return 'light-slow'
  if (duration <= bad) return 'bottleneck'
  return 'split-needed'
}

const logEvent = (event) => {
  const store = getStore()
  const record = {
    ts: Date.now(),
    ...event,
  }

  if (typeof record.duration === 'number') {
    record.duration = Number(record.duration.toFixed(1))
    record.severity = classifyDuration(record.metric || 'generic', record.duration)
  }

  if (store) {
    store.events.push(record)
  }

  const route = record.route ? ` route=${record.route}` : ''
  const scope = record.scope ? ` scope=${record.scope}` : ''
  const label = record.label ? ` ${record.label}` : ''
  const detail = record.detail ? ` ${record.detail}` : ''
  const duration = typeof record.duration === 'number' ? ` ${record.duration.toFixed(1)}ms` : ''
  const severity = record.severity ? ` ${record.severity}` : ''

  console.log(`[Perf][${record.metric || 'event'}]${route}${scope}${label}${duration}${severity}${detail}`)

  return record
}

const createTimer = (metric, meta = {}) => ({
  metric,
  meta,
  startedAt: now(),
})

const finishTimer = (timer, extra = {}) => logEvent({
  metric: timer.metric,
  ...timer.meta,
  ...extra,
  duration: now() - timer.startedAt,
})

export const measureAsync = async (label, fn, meta = {}) => {
  const timer = createTimer(meta.metric || 'generic', {
    ...meta,
    label,
  })

  try {
    const result = await fn()
    finishTimer(timer, {
      status: 'ok',
      detail: meta.detail || 'completed',
    })
    return result
  } catch (error) {
    finishTimer(timer, {
      status: 'error',
      detail: error?.message || String(error),
    })
    throw error
  }
}

export const timedAsyncComponent = (componentName, loader, meta = {}) =>
  defineAsyncComponent(async () => {
    const timer = createTimer('asyncChunk', {
      ...meta,
      component: componentName,
      label: `${componentName} chunk`,
    })

    try {
      const component = await loader()
      finishTimer(timer, {
        status: 'ok',
        detail: 'loaded',
      })
      return component
    } catch (error) {
      finishTimer(timer, {
        status: 'error',
        detail: error?.message || String(error),
      })
      throw error
    }
  })

export const markRouteTransitionStart = (to, from, source = 'router.beforeEach') => {
  const route = normalizeRoute(to)
  const store = getStore()
  if (store) {
    store.activeTransitions[route] = {
      startedAt: now(),
      from: normalizeRoute(from),
      source,
    }
  }

  return logEvent({
    metric: 'routeTransition',
    route,
    from: normalizeRoute(from),
    source,
    status: 'start',
    label: 'route transition started',
  })
}

export const markRouteTransitionEnd = (to, status = 'completed') => {
  const route = normalizeRoute(to)
  const store = getStore()
  const active = store?.activeTransitions?.[route]

  if (!active) {
    return logEvent({
      metric: 'routeTransition',
      route,
      status,
      label: 'route transition finished',
      detail: 'no active transition',
    })
  }

  delete store.activeTransitions[route]

  return logEvent({
    metric: 'routeTransition',
    route,
    from: active.from,
    source: active.source,
    status,
    label: 'route transition finished',
    duration: now() - active.startedAt,
  })
}

export const markPageFrameRendered = async (routeLike, scope = 'page') => {
  const route = normalizeRoute(routeLike)
  const timer = createTimer('pageRender', {
    route,
    scope,
    label: `${scope} rendered`,
  })

  await nextTick()

  if (hasWindow() && typeof window.requestAnimationFrame === 'function') {
    await new Promise((resolve) => window.requestAnimationFrame(() => resolve()))
  }

  finishTimer(timer, {
    status: 'ok',
    detail: 'frame ready',
  })
}

export const printPerfSummary = () => {
  const store = getStore()
  if (!store) {
    return []
  }

  const grouped = new Map()
  for (const event of store.events) {
    if (typeof event.duration !== 'number') continue
    const key = [
      event.route || 'unknown',
      event.scope || 'global',
      event.metric || 'generic',
      event.label || 'event',
    ].join('::')
    if (!grouped.has(key)) {
      grouped.set(key, [])
    }
    grouped.get(key).push(event.duration)
  }

  const summary = [...grouped.entries()].map(([key, durations]) => {
    const [route, scope, metric, label] = key.split('::')
    const p75 = percentile(durations, 75)
    return {
      route,
      scope,
      metric,
      label,
      count: durations.length,
      avgMs: Number((durations.reduce((sum, value) => sum + value, 0) / durations.length).toFixed(1)),
      p75Ms: Number(p75.toFixed(1)),
      maxMs: Number(Math.max(...durations).toFixed(1)),
      severity: classifyDuration(metric, p75),
    }
  }).sort((a, b) => a.route.localeCompare(b.route) || a.metric.localeCompare(b.metric) || a.label.localeCompare(b.label))

  store.lastSummary = summary
  console.table(summary)
  return summary
}

export const getPerfSnapshot = () => {
  const store = getStore()
  if (!store) {
    return {
      events: [],
      activeTransitions: {},
      lastSummary: [],
    }
  }

  return {
    events: [...store.events],
    activeTransitions: { ...store.activeTransitions },
    lastSummary: [...store.lastSummary],
  }
}

export const clearPerfSnapshot = () => {
  const store = getStore()
  if (!store) {
    return
  }

  store.events = []
  store.activeTransitions = {}
  store.lastSummary = []
}

if (hasWindow()) {
  window[STORE_KEY] = window[STORE_KEY] || {
    events: [],
    activeTransitions: {},
    lastSummary: [],
  }

  window[STORE_KEY].printSummary = printPerfSummary
  window[STORE_KEY].getPerfSnapshot = getPerfSnapshot
  window[STORE_KEY].clearPerfSnapshot = clearPerfSnapshot
}

export const perfTracker = {
  measureAsync,
  timedAsyncComponent,
  markRouteTransitionStart,
  markRouteTransitionEnd,
  markPageFrameRendered,
  printPerfSummary,
  getPerfSnapshot,
  clearPerfSnapshot,
}
