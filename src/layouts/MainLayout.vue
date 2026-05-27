<template>
  <q-layout view="lHh Lpr lFf">
    
    <q-header
      elevated
      class="bg-white text-dark fixed-top"
      :class="{ 'toolbar-hidden': !toolbarVisible }"
    >
      <q-toolbar>
        
        <q-toolbar-title class="toolbar-title">
          <span class="full-title">RNA Pesticide Database</span>
        </q-toolbar-title>

        <q-space />

        
        <div class="row q-gutter-x-lg" style="margin-right: 20px">
          <q-btn
            flat
            label="Home"
            to="/"
          />
          <q-btn
            flat
            label="Browse"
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
              <q-list style="min-width: 100px">
                <q-item clickable to="/sigs">
                  <q-item-section>SIGS</q-item-section>
                </q-item>
                <q-item clickable to="/higs">
                  <q-item-section>HIGS</q-item-section>
                </q-item>
                <q-item clickable to="/migs">
                  <q-item-section>MIGS</q-item-section>
                </q-item>
                <q-item clickable to="/vigs">
                  <q-item-section>VIGS</q-item-section>
                </q-item>
                <q-item clickable to="/potential-target-genes">
                  <q-item-section>Others</q-item-section>
                </q-item>
              </q-list>
            </q-menu>
          </q-btn>
          <q-btn
            flat
            label="AI"
            @mouseenter="handleToolMouseEnter"
            @mouseleave="handleToolMouseLeave"
          >
            <q-icon name="arrow_drop_down" size="sm" class="q-ml-xs" />
            <q-menu
              v-model="toolMenuOpen"
              auto-close
              transition-show="jump-down"
              @mouseenter="handleToolMenuMouseEnter"
              @mouseleave="handleToolMenuMouseLeave"
            >
              <q-list style="min-width: 100px">
                <q-item clickable to="/reference-extraction" class="blast-menu-item">
                  <q-item-section>AI Reader</q-item-section>
                </q-item>
                <q-item clickable to="/assistant" class="blast-menu-item">
                  <q-item-section>AI assistant</q-item-section>
                </q-item>
              </q-list>
            </q-menu>
          </q-btn>
          <q-btn
            flat
            label="BLAST"
            to="/blast"
          />
          <q-btn
            flat
            label="Timeline"
            to="/history"
          />
          <q-btn
            flat
            label="Help"
            to="/help"
          />
          <q-btn
            flat
            label="About"
            to="/about"
          />
          <q-btn
            flat
            label="Download"
            to="/download"
          />
        </div>



      </q-toolbar>
    </q-header>

    <div class="page-shell">
      <q-page-container>
        <router-view />
      </q-page-container>
    </div>
    
    <!-- Chat Widget AI Assistant -->
    <button
      v-if="!chatWidgetRequested"
      class="chat-launcher"
      type="button"
      @click="openChatWidget"
      aria-label="Open AI Assistant"
    >
      <q-icon name="smart_toy" size="24px" />
    </button>
    <ChatWidget
      v-else
      :initial-open="true"
    />
  </q-layout>
</template>

<script setup lang="ts">
import { ref, onMounted, onBeforeUnmount, defineAsyncComponent } from 'vue'

const ChatWidget = defineAsyncComponent(() => import('src/components/AIassistant/ChatWidget.vue'))

const toolbarVisible = ref(true)
const chatWidgetRequested = ref(false)

const lastScrollPosition = ref(0)

const searchMenuOpen = ref(false)

const toolMenuOpen = ref(false)

const homeMenuOpen = ref(false)

const isMouseOverHomeMenu = ref(false)
const isMouseOverHomeButton = ref(false)
const isMouseOverMenu = ref(false)
const isMouseOverButton = ref(false)
const isMouseOverToolMenu = ref(false)
const isMouseOverToolButton = ref(false)
const homeMenuCloseTimer = ref(null)
const menuCloseTimer = ref(null)
const toolMenuCloseTimer = ref(null)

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

const handleHomeMouseEnter = () => {
  isMouseOverHomeButton.value = true
  homeMenuOpen.value = true
  if (homeMenuCloseTimer.value) clearTimeout(homeMenuCloseTimer.value)
}

const handleHomeMouseLeave = () => {
  isMouseOverHomeButton.value = false
  if (homeMenuCloseTimer.value) clearTimeout(homeMenuCloseTimer.value)
  homeMenuCloseTimer.value = setTimeout(() => {
    if (!isMouseOverHomeMenu.value && !isMouseOverHomeButton.value) {
      homeMenuOpen.value = false
    }
  }, 300)
}

const handleHomeMenuMouseEnter = () => {
  isMouseOverHomeMenu.value = true
  if (homeMenuCloseTimer.value) clearTimeout(homeMenuCloseTimer.value)
}

const handleHomeMenuMouseLeave = () => {
  isMouseOverHomeMenu.value = false
  if (homeMenuCloseTimer.value) clearTimeout(homeMenuCloseTimer.value)
  homeMenuCloseTimer.value = setTimeout(() => {
    if (!isMouseOverHomeMenu.value && !isMouseOverHomeButton.value) {
      homeMenuOpen.value = false
    }
  }, 300)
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

const handleToolMouseEnter = () => {
  isMouseOverToolButton.value = true
  toolMenuOpen.value = true
  if (toolMenuCloseTimer.value) clearTimeout(toolMenuCloseTimer.value)
}

const handleToolMouseLeave = () => {
  isMouseOverToolButton.value = false
  if (toolMenuCloseTimer.value) clearTimeout(toolMenuCloseTimer.value)
  toolMenuCloseTimer.value = setTimeout(() => {
    if (!isMouseOverToolMenu.value && !isMouseOverToolButton.value) {
      toolMenuOpen.value = false
    }
  }, 300)
}

const handleToolMenuMouseEnter = () => {
  isMouseOverToolMenu.value = true
  if (toolMenuCloseTimer.value) clearTimeout(toolMenuCloseTimer.value)
}

const handleToolMenuMouseLeave = () => {
  isMouseOverToolMenu.value = false
  if (toolMenuCloseTimer.value) clearTimeout(toolMenuCloseTimer.value)
  toolMenuCloseTimer.value = setTimeout(() => {
    if (!isMouseOverToolMenu.value && !isMouseOverToolButton.value) {
      toolMenuOpen.value = false
    }
  }, 300)
}

onMounted(() => {
  window.addEventListener('scroll', handleScroll)
})

onBeforeUnmount(() => {
  window.removeEventListener('scroll', handleScroll)
  if (homeMenuCloseTimer.value) {
    clearTimeout(homeMenuCloseTimer.value)
  }
  if (menuCloseTimer.value) {
    clearTimeout(menuCloseTimer.value)
  }
  if (toolMenuCloseTimer.value) {
    clearTimeout(toolMenuCloseTimer.value)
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
  src: url('/fonts/Outfit-500.ttf') format('truetype');
  font-weight: 500;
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


.q-header {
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

.chat-launcher {
  position: fixed;
  right: 20px;
  bottom: 20px;
  width: 62px;
  height: 62px;
  border-radius: 50%;
  border: none;
  background: radial-gradient(circle at 30% 30%, #a2d149, #4a7c2c);
  color: white;
  box-shadow:
    0 10px 20px rgba(0, 0, 0, 0.15),
    inset 0 -5px 15px rgba(0, 0, 0, 0.2),
    inset 0 5px 10px rgba(255, 255, 255, 0.4);
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  z-index: 2000;
  transition: transform 0.2s ease, box-shadow 0.2s ease;
}

.chat-launcher:hover {
  transform: scale(1.06);
  box-shadow:
    0 12px 24px rgba(0, 0, 0, 0.18),
    inset 0 -5px 15px rgba(0, 0, 0, 0.2),
    inset 0 5px 10px rgba(255, 255, 255, 0.45);
}


.row .q-btn {
  position: relative;
}

.row .q-btn::after {
  content: '';
  position: absolute;
  bottom: 0;
  left: 0;
  width: 100%;
  height: 2px;
  background: linear-gradient(90deg, #2e7d32, #4caf50);
  transform: scaleX(0);
  transform-origin: right;
  transition: transform 0.3s ease-in-out;
}

.row .q-btn:hover::after {
  transform: scaleX(1);
  transform-origin: left;
}


.q-item {
  position: relative;
}

.q-item::after {
  content: '';
  position: absolute;
  bottom: 0;
  left: 0;
  width: 100%;
  height: 2px;
  background: linear-gradient(90deg, #2e7d32, #4caf50);
  transform: scaleX(0);
  transform-origin: right;
  transition: transform 0.3s ease-in-out;
}

.q-item:hover::after {
  transform: scaleX(1);
  transform-origin: left;
}


.blast-menu-item {
  color: #000 !important;
}


.toolbar-title {
  font-family: 'Outfit', sans-serif; /* Applied Outfit font */
  font-size: 1.25rem;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  flex: 0 1 auto;
  min-width: 0;
}

.full-title {
  display: inline-block;
  white-space: nowrap;
  font-weight: bold;
}


@media (max-width: 1200px) {
  .toolbar-title {
    font-size: 1.1rem;
  }
}

@media (max-width: 992px) {
  .toolbar-title {
    font-size: 1rem;
  }
}

@media (max-width: 768px) {
  .toolbar-title {
    font-size: 0.9rem;
  }
}

@media (max-width: 576px) {
  .toolbar-title {
    font-size: 0.8rem; 
  }
}
</style>
