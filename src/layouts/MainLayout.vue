<template>
  <q-layout view="lHh Lpr lFf">
    <!-- 顶部导航栏：包含所有主要导航项 -->
    <q-header
      elevated
      class="bg-white text-dark fixed-top"
      :class="{ 'toolbar-hidden': !toolbarVisible }"
    >
      <q-toolbar>
        <!-- Logo/标题 -->
        <q-toolbar-title class="toolbar-title">
          <span class="full-title">RNA Pesticide Database</span>
        </q-toolbar-title>

        <q-space />

        <!-- 主要导航链接 -->
        <div class="row q-gutter-x-lg" style="margin-right: 20px">
          <q-btn
            flat
            label="Home"
            to="/"
            exact
          />
          <q-btn
            flat
            label="Browse"
            @mouseover="searchMenuOpen = true"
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
            label="Tool"
            @mouseover="toolMenuOpen = true"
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
                <q-item clickable to="/blast" class="blast-menu-item">
                  <q-item-section>BLAST</q-item-section>
                </q-item>
                <q-item clickable to="/document" class="blast-menu-item">
                  <q-item-section>Document</q-item-section>
                </q-item>
                <q-item clickable to="/assistant" class="blast-menu-item">
                  <q-item-section>Assistant</q-item-section>
                </q-item>
              </q-list>
            </q-menu>
          </q-btn>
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

    <!-- 页面内容容器 -->
    <q-page-container>
      <router-view />
    </q-page-container>
    
    <!-- Chat Widget AI Assistant -->
    <ChatWidget />
  </q-layout>
</template>

<script setup lang="ts">
import { ref, onMounted, onBeforeUnmount } from 'vue'
import ChatWidget from 'src/components/AIassistant/ChatWidget.vue'

// 控制工具栏可见性的响应式变量
const toolbarVisible = ref(true)
// 记录上次滚动位置
const lastScrollPosition = ref(0)
// 控制Search菜单显示的响应式变量
const searchMenuOpen = ref(false)
// 控制Tool菜单显示的响应式变量
const toolMenuOpen = ref(false)
// 控制鼠标是否在菜单区域的变量
const isMouseOverMenu = ref(false)
const isMouseOverButton = ref(false)
const isMouseOverToolMenu = ref(false)
const isMouseOverToolButton = ref(false)
const menuCloseTimer = ref(null)
const toolMenuCloseTimer = ref(null)

// 滚动事件处理函数
const handleScroll = () => {
  const currentScrollPosition = window.scrollY || document.documentElement.scrollTop

  // 当滚动位置接近顶部时始终显示工具栏
  if (currentScrollPosition < 50) {
    toolbarVisible.value = true
    lastScrollPosition.value = currentScrollPosition
    return
  }

  // 向下滚动时隐藏工具栏，向上滚动时显示工具栏
  if (currentScrollPosition > lastScrollPosition.value) {
    toolbarVisible.value = false
  } else {
    toolbarVisible.value = true
  }

  lastScrollPosition.value = currentScrollPosition
}

// 处理Search按钮的鼠标移出事件
const handleSearchMouseLeave = () => {
  isMouseOverButton.value = false
  // 设置一个短暂的延迟以允许鼠标移动到菜单上
  if (menuCloseTimer.value) {
    clearTimeout(menuCloseTimer.value)
  }
  menuCloseTimer.value = setTimeout(() => {
    if (!isMouseOverMenu.value && !isMouseOverButton.value) {
      searchMenuOpen.value = false
    }
  }, 300)
}

// 处理菜单的鼠标进入事件
const handleMenuMouseEnter = () => {
  isMouseOverMenu.value = true
  if (menuCloseTimer.value) {
    clearTimeout(menuCloseTimer.value)
  }
}

// 处理菜单的鼠标移出事件
const handleMenuMouseLeave = () => {
  isMouseOverMenu.value = false
  if (menuCloseTimer.value) {
    clearTimeout(menuCloseTimer.value)
  }
  menuCloseTimer.value = setTimeout(() => {
    if (!isMouseOverMenu.value && !isMouseOverButton.value) {
      searchMenuOpen.value = false
    }
  }, 300)
}

// 处理Tool按钮的鼠标移出事件
const handleToolMouseLeave = () => {
  isMouseOverToolButton.value = false
  // 设置一个短暂的延迟以允许鼠标移动到菜单上
  if (toolMenuCloseTimer.value) {
    clearTimeout(toolMenuCloseTimer.value)
  }
  toolMenuCloseTimer.value = setTimeout(() => {
    if (!isMouseOverToolMenu.value && !isMouseOverToolButton.value) {
      toolMenuOpen.value = false
    }
  }, 300)
}

// 处理Tool菜单的鼠标进入事件
const handleToolMenuMouseEnter = () => {
  isMouseOverToolMenu.value = true
  if (toolMenuCloseTimer.value) {
    clearTimeout(toolMenuCloseTimer.value)
  }
}

// 处理Tool菜单的鼠标移出事件
const handleToolMenuMouseLeave = () => {
  isMouseOverToolMenu.value = false
  if (toolMenuCloseTimer.value) {
    clearTimeout(toolMenuCloseTimer.value)
  }
  toolMenuCloseTimer.value = setTimeout(() => {
    if (!isMouseOverToolMenu.value && !isMouseOverToolButton.value) {
      toolMenuOpen.value = false
    }
  }, 300)
}

// 组件挂载时添加滚动事件监听器
onMounted(() => {
  window.addEventListener('scroll', handleScroll)
})



// 组件卸载前移除滚动事件监听器
onBeforeUnmount(() => {
  window.removeEventListener('scroll', handleScroll)
  if (menuCloseTimer.value) {
    clearTimeout(menuCloseTimer.value)
  }
  if (toolMenuCloseTimer.value) {
    clearTimeout(toolMenuCloseTimer.value)
  }
})
</script>

<style scoped>
@import url('https://fonts.googleapis.com/css2?family=Outfit:wght@400;500;700&display=swap');

/* 工具栏隐藏时的动画效果 */
.q-header {
  transition: transform 0.3s ease-in-out;
}

.toolbar-hidden {
  transform: translateY(-100%);
}

/* 为页面内容添加上边距，避免被工具栏遮挡 */
.q-page-container {
  transition: margin-top 0.3s ease-in-out;
}

/* 导航按钮悬停效果 */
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

/* 下拉菜单项悬停效果 */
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

/* BLAST菜单项黑色文本 */
.blast-menu-item {
  color: #000 !important;
}

/* 标题响应式处理 */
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
}

/* 在小屏幕上减小字体大小以适应屏幕 */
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
