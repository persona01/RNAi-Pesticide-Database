import { defineRouter } from '#q-app/wrappers'
import { createRouter, createMemoryHistory, createWebHistory, createWebHashHistory } from 'vue-router'
import routes from './routes'
import { markRouteTransitionEnd, markRouteTransitionStart } from 'src/utils/perfTracker.js'

/*
 * If not building with SSR mode, you can
 * directly export the Router instantiation;
 *
 * The function below can be async too; either use
 * async/await or return a Promise which resolves
 * with the Router instance.
 */

export default defineRouter(function (/* { store, ssrContext } */) {
  const createHistory = process.env.SERVER
    ? createMemoryHistory
    : (process.env.VUE_ROUTER_MODE === 'history' ? createWebHistory : createWebHashHistory)

  const Router = createRouter({
    scrollBehavior: () => ({ left: 0, top: 0 }),
    routes,

    // Keep these settings in quasar.conf.js
    // quasar.conf.js -> build -> vueRouterMode
    // quasar.conf.js -> build -> publicPath
    history: createHistory(process.env.VUE_ROUTER_BASE)
  })

  // Add a router guard to clear cached timers/state
  Router.beforeEach((to, from, next) => {
    markRouteTransitionStart(to, from)

    // Trigger garbage collection on route changes
    if (window.gc) {
      window.gc()
    }

    // Clear all timers
    if (window.clearAllTimeouts) {
      window.clearAllTimeouts()
    }

    next()
  })

  Router.afterEach((to, from, failure) => {
    if (!failure) {
      markRouteTransitionEnd(to)
    }
  })

  return Router
})
