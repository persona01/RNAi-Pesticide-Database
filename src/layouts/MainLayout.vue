<template>
  <q-layout view="lHh Lpr lFf">

    <q-header class="app-header fixed-top" :class="{ 'toolbar-hidden': !toolbarVisible }">
      <q-toolbar class="app-toolbar">

        <q-toolbar-title class="toolbar-title">
          <span class="full-title">
            <span class="brand">PESTAID</span><span class="tagline">: LLM-driven RNA Pesticide Co-Scientist</span>
          </span>
        </q-toolbar-title>

        <q-space />

        <nav class="nav-row" aria-label="Main navigation">
          <template v-for="item in navItems" :key="item.label">
            <q-btn
              v-if="item.children"
              flat
              class="nav-btn"
              :label="item.label"
              :class="{ 'nav-active': isNavActive(item) }"
              @mouseenter="handleSearchMouseEnter"
              @mouseleave="handleSearchMouseLeave"
            >
              <q-icon name="arrow_drop_down" size="sm" class="q-ml-xs" />
              <q-menu
                v-model="searchMenuOpen"
                auto-close
                transition-show="jump-down"
                @mouseenter="handleMenuMouseEnter"
                @mouseleave="handleMenuMouseLeave"
              >
                <q-list style="min-width: 120px">
                  <q-item
                    v-for="child in item.children"
                    :key="child.to"
                    clickable
                    :to="child.to"
                    :class="{ 'nav-active': route.path === child.to }"
                  >
                    <q-item-section>{{ child.label }}</q-item-section>
                  </q-item>
                </q-list>
              </q-menu>
            </q-btn>
            <q-btn
              v-else-if="!item.requiresDownloads || downloadsEnabled"
              flat
              class="nav-btn"
              :label="item.label"
              :to="item.to"
              :class="{ 'nav-active': isNavActive(item) }"
            />
          </template>
        </nav>

        <q-btn
          flat
          class="nav-toggle"
          icon="menu"
          aria-label="Open navigation"
          :class="{ 'nav-active': navMenuOpen }"
        >
          <q-menu v-model="navMenuOpen" fit>
            <q-list class="nav-menu-list">
              <template v-for="item in navItems" :key="`m-${item.label}`">
                <q-expansion-item
                  v-if="item.children"
                  :label="item.label"
                  expand-separator
                >
                  <q-item
                    v-for="child in item.children"
                    :key="child.to"
                    clickable
                    v-close-popup
                    :to="child.to"
                    :class="{ 'nav-active': route.path === child.to }"
                  >
                    <q-item-section class="q-pl-md">{{ child.label }}</q-item-section>
                  </q-item>
                </q-expansion-item>
                <q-item
                  v-else-if="!item.requiresDownloads || downloadsEnabled"
                  clickable
                  v-close-popup
                  :to="item.to"
                  :class="{ 'nav-active': isNavActive(item) }"
                >
                  <q-item-section>{{ item.label }}</q-item-section>
                </q-item>
              </template>
            </q-list>
          </q-menu>
        </q-btn>
      </q-toolbar>
    </q-header>

    <div class="page-shell">
      <q-page-container>
        <router-view v-slot="{ Component, route }">
          <RoutePerfFrame :key="route.path" scope="page">
            <component :is="Component" />
          </RoutePerfFrame>
        </router-view>
      </q-page-container>
    </div>

    <!-- Chat Widget AI Assistant -->
    <button
      v-if="!route.meta.hideChatWidget && !chatWidgetRequested"
      class="chat-launcher"
      type="button"
      @click="openChatWidget"
      aria-label="Open AI Assistant"
    >
      <q-icon name="smart_toy" size="22px" />
    </button>
    <ChatWidget
      v-else-if="!route.meta.hideChatWidget && chatWidgetRequested"
      :initial-open="true"
    />
  </q-layout>
</template>

<script setup lang="ts">
import { ref, onMounted, onBeforeUnmount } from 'vue'
import { useRoute } from 'vue-router'
import RoutePerfFrame from 'src/components/perf/RoutePerfFrame.vue'
import { timedAsyncComponent } from 'src/utils/perfTracker.js'
import { downloadsEnabled } from 'src/api/api.js'

const ChatWidget = timedAsyncComponent('ChatWidget', () => import('src/components/AIassistant/ChatWidget.vue'), {
  route: 'layout',
  scope: 'shell-widget',
})

const toolbarVisible = ref(true)
const route = useRoute()
const chatWidgetRequested = ref(false)
const navMenuOpen = ref(false)

const lastScrollPosition = ref(0)

const searchMenuOpen = ref(false)

const isMouseOverMenu = ref(false)
const isMouseOverButton = ref(false)
const menuCloseTimer = ref(null)

const navItems = [
  { label: 'Home', to: '/' },
  {
    label: 'Browse',
    children: [
      { label: 'SIGS', to: '/sigs' },
      { label: 'HIGS', to: '/higs' },
      { label: 'MIGS', to: '/migs' },
      { label: 'VIGS', to: '/vigs' },
      { label: 'Others', to: '/others' },
    ],
  },
  { label: 'Workbench', to: '/ai-workbench' },
  { label: 'BLAST', to: '/blast' },
  { label: 'Timeline', to: '/history' },
  { label: 'Help', to: '/help' },
  { label: 'About', to: '/about' },
  { label: 'Download', to: '/download', requiresDownloads: true },
]

const isNavActive = (item) => {
  const targets = item.children ? item.children.map((child) => child.to) : [item.to]
  return targets.some((target) => target === '/' ? route.path === '/' : route.path === target || route.path.startsWith(`${target}/`))
}

const handleScroll = () => {
  const currentScrollPosition = window.scrollY || document.documentElement.scrollTop

  if (currentScrollPosition < 50) {
    toolbarVisible.value = true
    lastScrollPosition.value = currentScrollPosition
    return
  }

  if (currentScrollPosition > lastScrollPosition.value) {
    toolbarVisible.value = false
  } else {
    toolbarVisible.value = true
  }

  lastScrollPosition.value = currentScrollPosition
}

const openChatWidget = () => {
  chatWidgetRequested.value = true
}

const handleSearchMouseEnter = () => {
  isMouseOverButton.value = true
  searchMenuOpen.value = true
  if (menuCloseTimer.value) clearTimeout(menuCloseTimer.value)
}

const handleSearchMouseLeave = () => {
  isMouseOverButton.value = false
  if (menuCloseTimer.value) clearTimeout(menuCloseTimer.value)
  menuCloseTimer.value = setTimeout(() => {
    if (!isMouseOverMenu.value && !isMouseOverButton.value) {
      searchMenuOpen.value = false
    }
  }, 300)
}

const handleMenuMouseEnter = () => {
  isMouseOverMenu.value = true
  if (menuCloseTimer.value) clearTimeout(menuCloseTimer.value)
}

const handleMenuMouseLeave = () => {
  isMouseOverMenu.value = false
  if (menuCloseTimer.value) clearTimeout(menuCloseTimer.value)
  menuCloseTimer.value = setTimeout(() => {
    if (!isMouseOverMenu.value && !isMouseOverButton.value) {
      searchMenuOpen.value = false
    }
  }, 300)
}

onMounted(() => {
  window.addEventListener('scroll', handleScroll)
})

onBeforeUnmount(() => {
  window.removeEventListener('scroll', handleScroll)
  if (menuCloseTimer.value) {
    clearTimeout(menuCloseTimer.value)
  }
})
</script>

<style scoped>
@font-face {
  font-family: 'Outfit';
  src: url('/fonts/Outfit-400.ttf') format('truetype');
  font-weight: 400;
  font-style: normal;
  font-display: swap;
}
@font-face {
  font-family: 'Outfit';
  src: url('/fonts/Outfit-700.ttf') format('truetype');
  font-weight: 700;
  font-style: normal;
  font-display: swap;
}

.app-header {
  background: var(--ui-surface);
  color: var(--ui-text);
  border-bottom: 1px solid var(--ui-border);
  transition: transform 0.3s ease-in-out;
}

.toolbar-hidden {
  transform: translateY(-100%);
}

.q-page-container {
  transition: margin-top 0.3s ease-in-out;
}

.page-shell {
  position: relative;
}

.toolbar-title {
  display: flex;
  /* Quasar 给 .q-toolbar-title 设的是 flex: 1 1 0%，标题只会分到剩余空间的一半，
     标题再长也会被截断；这里改成按内容宽度排，把多余空间让给 q-space */
  flex: 0 1 auto;
  min-width: 0;
  align-items: center;
  font-family: 'Outfit', var(--ui-font);
  font-size: 1.5rem;
  font-weight: 700;
}

.full-title {
  display: block;
  min-width: 0;
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.brand {
  letter-spacing: 0.01em;
}


.tagline {
  color: var(--ui-text-muted);
}

.nav-row {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  gap: 2px;
  margin-right: 8px;
  white-space: nowrap;
}

.nav-btn {
  min-height: 34px;
  padding: 0 12px;
  border-radius: var(--ui-radius-sm);
  color: var(--ui-text-muted);
  font-size: 0.9rem;
  font-weight: 500;
  letter-spacing: 0;
}

.nav-btn:hover {
  background: transparent;
  color: var(--ui-primary-dark);
}

.nav-active,
.nav-btn.nav-active:hover {
  background: var(--ui-primary-tint);
  color: var(--ui-primary-dark);
  font-weight: 600;
}

.nav-toggle {
  display: none;
  min-height: 34px;
  padding: 0 8px;
  border-radius: var(--ui-radius-sm);
  color: var(--ui-text-muted);
}

.nav-menu-list {
  min-width: 200px;
}

.chat-launcher {
  position: fixed;
  right: 16px;
  bottom: 16px;
  z-index: 2000;
  display: flex;
  align-items: center;
  justify-content: center;
  width: 52px;
  height: 52px;
  border: 2px solid var(--ui-surface);
  border-radius: 50%;
  background: var(--ui-primary);
  color: #fff;
  cursor: pointer;
  box-shadow: 0 6px 16px rgba(27, 94, 32, 0.28);
  transition: transform 0.2s ease, box-shadow 0.2s ease;
}

.chat-launcher:hover {
  transform: translateY(-1px);
  box-shadow: 0 10px 22px rgba(27, 94, 32, 0.32);
}

/* 标题在 24px 下约 550px 宽，加上导航后 1240 以下就会挤到截断，
   所以在这个宽度就换成折叠菜单 */
@media (max-width: 1240px) {
  .nav-row {
    display: none;
  }

  .nav-toggle {
    display: inline-flex;
  }
}

@media (max-width: 768px) {
  .app-toolbar {
    padding-left: 16px;
    padding-right: 12px;
  }

  .toolbar-title {
    font-size: 1.3rem;
  }
}
</style>
