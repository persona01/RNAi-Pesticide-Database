<template>
  <q-page class="home-page">
    
    <section class="hero">
    <picture class="hero-bg" aria-hidden="true">
      <source srcset="/picture/optimized/HomepageIntroduction_3.webp" type="image/webp" />
      <img
        src="/picture/optimized/HomepageIntroduction_3.webp"
        alt=""
        fetchpriority="high"
        decoding="async"
      />
    </picture>
    <!-- 左上统计条 -->
      <div class="hero-chart-container left-top gt-sm">
      <h3 class="chart-title text-uppercase">Statistics</h3>
      <div class="chart-row" v-for="item in leftTopChartData" :key="item.label">
        <div class="chart-label">{{ item.label }}</div>
        <div class="chart-bar-area">
          <div class="chart-bar" :style="{ width: item.width }"></div>
          <span class="chart-value">{{ item.count }}</span>
        </div>
      </div>
    </div>

    <!-- 右下分布条 -->
    <div class="hero-chart-container right-bottom gt-sm">
       <div class="chart-rows-wrapper">
          <div class="chart-row reverse" v-for="item in rightBottomChartData" :key="'r-'+item.label">
            <div class="chart-bar-area reverse">
              <span class="chart-value">{{ item.count }}</span>
              <div class="chart-bar" :style="{ width: item.width }"></div>
            </div>
            <div class="chart-label text-right">{{ item.label }}</div>
          </div>
       </div>
       <h3 class="chart-title text-right text-uppercase q-mt-md">Distribution</h3>
    </div>

    <div class="hero-content-container centered-hero-content">
      <div class="taobao-search-wrapper">
        <div class="taobao-search-container" :class="{ 'is-hovered': isSearchHovered }">
          <!-- 左侧栏目选择 -->
          <div class="search-type-wrapper">
            <q-select
              v-model="selectedColumn"
              :options="searchColumns"
              option-label="label"
              borderless
              dense
              options-dense
              class="search-type-select"
              popup-content-class="search-type-dropdown"
              behavior="menu"
              @update:model-value="() => {}"
            />
          </div>

          <!-- 分隔线 -->
          <div class="search-divider"></div>

          <!-- 中间搜索框 -->
          <div 
            class="search-input-wrapper-inner"
            @mouseenter="showSearchDropdown"
            @mouseleave="hideSearchDropdown"
          >
             <div v-if="selectedCategory" class="selected-category-chip">
               <span>{{ selectedCategory.label }}</span>
               <button
                 type="button"
                 class="selected-category-clear"
                 aria-label="Clear selected category"
                 @mousedown.prevent
                 @click.stop="clearSelectedCategory"
               >
                 x
               </button>
             </div>

             <div class="search-text-field">
               <!-- 自动补全提示层 -->
               <div class="autocomplete-overlay" v-if="completionSuggestion">
                 <span class="invisible-text">{{ searchKeyword }}</span>
                 <span class="suggestion-text">{{ completionSuggestion.slice(searchKeyword.length) }}</span>
               </div>

               <q-input
                v-model="searchKeyword"
                placeholder="Search..."
                borderless
                dense
                class="search-keyword-input"
                debounce="300"
                @keydown.tab.prevent="handleTab"
                @focus="showSearchDropdown"
                @blur="hideSearchDropdown"
                @keyup.enter="goToSearchPage"
              />
             </div>

            <!-- 搜索下拉面板 -->
            <transition name="fade">
              <div v-show="showDropdown" class="search-dropdown shadow-4">
                 <!-- 模糊建议标签 -->
                 <div v-if="topSuggestions.length" class="fuzzy-suggestions-bar">
                   <span class="fuzzy-label">Did you mean:</span>
                   <span
                     v-for="(s, i) in topSuggestions"
                     :key="i"
                     class="fuzzy-tag"
                     @mousedown.prevent="fillSuggestion(s)"
                   >{{ s }}</span>
                 </div>
                  <template v-for="(count, category) in searchCounts" :key="category">
                    <div 
                      v-if="count > 0"
                      class="search-result-row"
                      @mousedown.prevent="selectCategory(category)"
                    >
                       <div class="category-tag">{{ category }}</div>
                       <div class="result-count">{{ count }} results found</div>
                    </div>
                  </template>
              </div>
            </transition>
          </div>

          <!-- 右侧搜索按钮 -->
          <div class="search-btn-wrapper">
             <button class="taobao-search-btn" @click="goToSearchPage">View</button>
          </div>
        </div>
      </div>
    </div>
    </section>

    <!-- 方法介绍卡片区 -->
    <section class="card-display-section q-py-xl">
      <div class="container">
        <CardSwitch ref="cardSwitch" />
      </div>
    </section>

    
    <section class="species-and-chart q-py-xl" ref="speciesSectionRef">
  <div class="container">
    <div class="section-title text-center q-mb-xl">
      <h2 class="text-h4 text-weight-bold" style="margin-bottom: 20px; color: #1b5e20;">Pest Species & Distribution</h2>
      <p style="margin-bottom: 30px" class="text-grey">Database covers diverse agricultural pests with RNAi solutions</p>
    </div>

    <div v-if="speciesSectionReady" class="species-grid row q-col-gutter-md q-mb-lg">
      <div
        v-for="specie in species"
        :key="specie.name"
        class="col"
      >
        <div class="species-card bg-grey-1 shadow-3 rounded-borders overflow-hidden column">
          <q-carousel
            v-model="specie.currentSlide"
            animated
            arrows
            navigation
            infinite
            autoplay
            height="150px"
            class="species-image-carousel"
            :autoplay-interval="3000"
          >
            <q-carousel-slide
              v-for="(img, imgIndex) in specie.images"
              :key="imgIndex"
              :name="imgIndex"
              class="flex flex-center"
            >
              <LazyImage
                :src="img"
                :alt="`${specie.name} image ${imgIndex + 1}`"
                class="species-svg"
                root-margin="150px 0px"
                aspect-ratio="4 / 3"
                :key="img"
              />
            </q-carousel-slide>
          </q-carousel>

          <div class="species-content q-pa-md column flex-center">
            <h3 class="text-h6 q-mb-xs" style="color: #4caf50;">{{ specie.name }}</h3>
            <div class="species-count text-weight-bold q-mb-xs" style="color: #1b5e20;">
              {{ specie.count }}
            </div>
            <div class="species-name text-italic text-caption" style="color: #2e7d32;">{{ specie.examples }}</div>
          </div>
        </div>
      </div>
    </div>
    <div
      v-else
      class="species-loading-placeholder flex flex-center q-mb-lg"
    >
      <div class="text-center text-grey-6">
        <q-spinner-gears size="42px" color="primary" />
        <div class="q-mt-md">Loading pest species section...</div>
      </div>
    </div>

    
    <div class="row q-col-gutter-lg q-mb-xl">
      <div class="col-12 col-md-6">
        <div class="chart-container" style="width: 100%;">
          <template v-if="distributionChartReady">
            <PestDistributionChart
              :data-loader="loadPestStats"
              perf-label="PestDistributionChart"
            />
          </template>
          <div v-else class="flex flex-center full-width full-height text-grey-6">
            Loading distribution chart...
          </div>
        </div>
      </div>
      <div class="col-12 col-md-6">
        <div class="chart-container" style="width: 100%;">
          <template v-if="distributionChartReady">
            <GeneDistributionChart
              :data-loader="loadGeneStats"
              :clockwise="true"
              perf-label="GeneDistributionChart"
            />
          </template>
          <div v-else class="flex flex-center full-width full-height text-grey-6">
            Loading gene distribution chart...
          </div>
        </div>
      </div>
    </div>
    
    
    <div class="row">
      <div class="col-12">
        <div class="section-title text-center q-mb-lg">
          <h2 class="text-h4 text-weight-bold" style="margin-bottom: 20px; color: #1b5e20;">Data Relationship Flow</h2>
          <p class="text-grey">Explore correlations across specific properties via interactive sankey</p>
        </div>
        <div class="chart-container" style="height: auto; min-height: 600px;" ref="sankeySectionRef">
          <template v-if="sankeyChartReady">
            <PestSankeyChart />
          </template>
          <div v-else class="flex flex-center full-width full-height text-grey-6" style="min-height: 600px;">
            Loading relationship chart...
          </div>
        </div>
      </div>
    </div>
  </div>
</section>

    
    <footer class="bg-dark text-white q-pt-xl q-pb-lg">
      <div class="container">
        <div class="footer-content row q-col-gutter-xl q-mb-lg">
          <div class="col">
            <h3 class="text-h6 q-mb-md">RNA Pesticide Database</h3>
            <p class="text-grey-5">
              A comprehensive resource for RNAi-based pesticide research targeting agricultural
              pests.
            </p>
          </div>
         <div class="col">
        <h3 class="text-h6 q-mb-md">Resources</h3>
        <ul class="footer-links q-gutter-y-sm">
          <li v-for="(link, index) in footerLinks" :key="index">
            <a :href="link.url" target="_blank" rel="noopener noreferrer" class="text-grey-5">
              {{ link.name }}
            </a>
          </li>
        </ul>
      </div>

      <div class="col">
        <h3 class="text-h6 q-mb-md">Tools</h3>
        <ul class="footer-links q-gutter-y-sm">
          <li v-for="(link, index) in tollsLinks" :key="index">
            <a :href="link.url" target="_blank" rel="noopener noreferrer" class="text-grey-5">
              {{ link.name }}
            </a>
          </li>
        </ul>
      </div>

        </div>
        <div
          class="copyright text-center text-grey q-pt-lg"
          style="border-top: 1px solid rgba(255, 255, 255, 0.1)"
        >
          <p>&copy; 2025 RNA Pesticide Database | All Rights Reserved</p>
        </div>
      </div>
    </footer>
    
    <!-- Custom Pure Lightbox Overlay -->
    <transition name="fade">
      <div v-if="lightboxVisible" class="pure-lightbox" @click="lightboxVisible = false">
        <q-btn
          icon="close"
          flat
          round
          dense
          class="fixed-top-right q-ma-md"
          style="z-index: 10000; color: #1b5e20;"
          size="lg"
          @click="lightboxVisible = false"
        />
        <img :src="lightboxImage" class="pure-lightbox-img" @click.stop />
      </div>
    </transition>
  </q-page>
</template>

<script>
import { ref, onMounted, onBeforeUnmount, computed, nextTick } from 'vue';
import CardSwitch from '../../components/CardSwitch.vue';
import LazyImage from 'src/components/LazyImage.vue'
import { useHomeSearch } from './useHomeSearch';
import { fetchHomepageStats } from '../../api/api.js';
import { measureAsync, timedAsyncComponent } from 'src/utils/perfTracker.js'
import {
  stats,
  species as staticSpecies,
  publications,
  industryTrends,
  features,
  footerLinks,
  tollsLinks,
  rnaFeatures,
  chemicalFeatures,
  methods,
  searchColumns,
} from './home-static-data';

const PestDistributionChart = timedAsyncComponent(
  'PestDistributionChart',
  () => import('../../components/charts/sunburst.vue'),
  { route: '/', scope: 'home-chart' },
);
const GeneDistributionChart = timedAsyncComponent(
  'GeneDistributionChart',
  () => import('../../components/charts/sunburst.vue'),
  { route: '/', scope: 'home-chart' },
);
const PestSankeyChart = timedAsyncComponent(
  'PestSankeyChart',
  () => import('../../components/charts/sankey.vue'),
  { route: '/', scope: 'home-chart' },
);

const now = () => (typeof performance !== 'undefined' ? performance.now() : Date.now());
const logPerf = (label, startTime) => {
  const duration = now() - startTime;
  console.log(`[HomePage][perf] ${label}: ${duration.toFixed(1)}ms`);
};

export default {
  name: 'HomePage',
  components: {
    PestDistributionChart,
    GeneDistributionChart,
    PestSankeyChart,
    CardSwitch,
    LazyImage,
  },
  setup() {
    const cardSwitch = ref(null);
    const speciesSectionRef = ref(null);
    const speciesSectionReady = ref(false);
    const sankeySectionRef = ref(null);
    const distributionChartReady = ref(false);
    const sankeyChartReady = ref(false);
    const sectionObservers = [];
    const pageStart = now();
    const leftTopChartData = ref([
      { label: 'Target Pest', count: 0, width: '20%' },
      { label: 'Pest Order', count: 0, width: '20%' },
      { label: 'Target Gene', count: 0, width: '20%' },
      { label: 'Entry', count: 0, width: '20%' },
      { label: 'Reference', count: 0, width: '20%' }
    ]);
    const rightBottomChartData = ref([
      { label: 'SIGS', count: 0, width: '20%' },
      { label: 'HIGS', count: 0, width: '20%' },
      { label: 'MIGS', count: 0, width: '20%' },
      { label: 'VIGS', count: 0, width: '20%' },
      { label: 'Others', count: 0, width: '20%' }
    ]);

    // 轻量图预览
    const lightboxVisible = ref(false);
    const lightboxImage = ref('');

    // 复用首页搜索逻辑
    const { 
      searchKeyword, selectedColumn, inputOptions, isSearchHovered,
      completionSuggestion, searchCounts, showDropdown,
      handleTab, selectCategory, selectedCategory, clearSelectedCategory,
      showSearchDropdown, hideSearchDropdown, goToSearchPage
    } = useHomeSearch();

    // 下拉面板仅展示前三条建议
    const topSuggestions = computed(() => {
      return (inputOptions.value || []).slice(0, 3);
    });

    const fillSuggestion = (value) => {
      searchKeyword.value = value;
    };

    // 仅保留视图层相关状态

    const applyHomeStats = (payload) => {
      if (!payload) return;

      if (Array.isArray(payload.leftTopChartData) && payload.leftTopChartData.length) {
        leftTopChartData.value = payload.leftTopChartData.map((item) => ({
          ...item,
          width: item.width || '20%',
        }));
      }

      if (Array.isArray(payload.rightBottomChartData) && payload.rightBottomChartData.length) {
        rightBottomChartData.value = payload.rightBottomChartData.map((item) => ({
          ...item,
          width: item.width || '20%',
        }));
      }

      if (Array.isArray(payload.speciesData) && payload.speciesData.length) {
        const speciesCounts = new Map(payload.speciesData.map((item) => [item.name, item.value]));
        species.value = staticSpecies.map((item) => {
          const matched = speciesCounts.get(item.name);
          if (typeof matched === 'number') {
            return { ...item, count: `${matched} species` };
          }

          if (item.name !== 'Other') {
            return { ...item, count: '0 species' };
          }

          const otherCount = payload.speciesData
            .filter((entry) => !['Lepidoptera', 'Coleoptera', 'Hemiptera', 'Thysanoptera'].includes(entry.name))
            .reduce((sum, entry) => sum + Number(entry.value || 0), 0);
          return { ...item, count: `${otherCount} species` };
        });
      }
    };

    const loadHomeStats = async () => {
      const start = now();
      try {
        const payload = await measureAsync('homepage stats request', () => fetchHomepageStats(), {
          metric: 'dataRequest',
          route: '/',
          scope: 'home-init',
          label: 'homepage stats request',
          detail: 'homepage stats loaded',
        });
        applyHomeStats(payload?.home || payload);
        logPerf('homepage stats request finished', start);
      } catch (err) {
        console.error('Failed to load homepage stats:', err);
        logPerf('homepage stats request failed', start);
      }
    };

    // Both charts read from the same prefetched payload, so the landing page
    // makes one request instead of three.
    const loadPestStats = async () => ({ data: (await fetchHomepageStats())?.pests || [] });
    const loadGeneStats = async () => ({ data: (await fetchHomepageStats())?.genes || [] });

    const observeOnce = (targetRef, readyRef) => {
      if (!targetRef.value) return;

      if (typeof IntersectionObserver === 'undefined') {
        readyRef.value = true;
        console.log('[HomePage][perf] IntersectionObserver unavailable, chart activated immediately');
        return;
      }

      const observer = new IntersectionObserver((entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          readyRef.value = true;
          console.log('[HomePage][perf] lazy section became visible and is now rendering');
          observer.disconnect();
        }
      }, {
        rootMargin: '0px 0px 120px 0px',
      });

      observer.observe(targetRef.value);
      sectionObservers.push(observer);
    };

    const species = ref(staticSpecies.map(s => ({ ...s })));

    onMounted(() => {
      loadHomeStats();
      observeOnce(speciesSectionRef, speciesSectionReady);
      observeOnce(speciesSectionRef, distributionChartReady);
      observeOnce(sankeySectionRef, sankeyChartReady);

      nextTick(() => {
        requestAnimationFrame(() => {
          logPerf('initial render and first paint callback', pageStart);
        });
      });
    });

    onBeforeUnmount(() => {
      sectionObservers.forEach((observer) => observer.disconnect());
      sectionObservers.length = 0;
    });

    return {
      // 组件引用
      cardSwitch,
      speciesSectionRef,
      speciesSectionReady,
      sankeySectionRef,
      distributionChartReady,
      sankeyChartReady,
            
      // 静态数据
      searchColumns,
      stats,
      species,
      publications,
      industryTrends,
      features,
      footerLinks,
      tollsLinks,
      rnaFeatures,
      chemicalFeatures,
      methods,
      leftTopChartData,
      rightBottomChartData,
      loadPestStats,
      loadGeneStats,
      
      // 响应式状态

      // 搜索逻辑
      searchKeyword,
      selectedColumn,
      selectedCategory,
      inputOptions,
      isSearchHovered,
      completionSuggestion,
      searchCounts,
      showDropdown,
      handleTab,
      selectCategory,
      clearSelectedCategory,
      showSearchDropdown,
      hideSearchDropdown,
      topSuggestions,
      fillSuggestion,
      
      
      // 方法
      goToSearchPage,
      lightboxVisible,
      lightboxImage
    };
  },
};
</script>

<style lang="scss" scoped>

:global(:root) {
  --primary: #3596b7;
  --secondary: #4c8e95;
  --accent: #d68c45;
  --light: #fefee3;
  --dark: #1d3523;
  --gray: #6c757d;
  --light-gray: #f8f9fa;
}

.container {
  width: 100%;
  max-width: 1300px;
  margin: 0 auto;
  padding: 0 20px;
}

.hero {
  position: relative;
  height: 100vh; /* Fill the entire viewport height */
  width: 100%;
  display: flex;
  align-items: center; /* Center Vertically */
  justify-content: center; /* Center Horizontally */
  overflow: hidden;
  padding: 0;
  
}

.hero-bg {
  position: absolute;
  inset: 0;
  z-index: 0;
  display: block;
  overflow: hidden;
  pointer-events: none;
}

.hero-bg img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  object-position: center center;
}

// Hero Charts
.hero-chart-container {
  position: absolute;
  color: white;
  width: 300px;
  z-index: 2;
  font-family: 'Roboto', sans-serif;
  
  &.left-top {
    top: 40px;
    left: 4%;
  }
  
  &.right-bottom {
    bottom: 40px;
    right: 4%;
  }
}

.chart-title {
  font-size: 1.2rem;
  font-weight: 700;
  margin-bottom: 15px;
  border-bottom: 1px solid rgba(255,255,255,0.3);
  padding-bottom: 5px;
  margin-top: 0;
  display: inline-block;
}

.chart-row {
  display: flex;
  align-items: center;
  margin-bottom: 8px;
  font-size: 0.9rem;
  
  &.reverse {
     flex-direction: row; /* Flex direction is normal, but content order is swapped manually in HTML or via order */
     justify-content: flex-end;
  }
}

.chart-label {
  width: 90px;
  font-weight: 500;
  text-transform: uppercase;
  font-size: 0.75rem;
  letter-spacing: 0.5px;
  opacity: 0.9;
  
  &.text-right {
    text-align: right;
  }
}

.chart-bar-area {
  flex: 1;
  display: flex;
  align-items: center;
  padding-left: 10px;
  
  &.reverse {
    padding-left: 0;
    padding-right: 10px;
    justify-content: flex-end;
  }
}

.chart-bar {
  height: 6px;
  background: rgba(255, 255, 255, 0.8);
  border-radius: 3px;
  transition: width 0.5s ease-out;
  box-shadow: 0 0 5px rgba(255,255,255,0.2);
}

.chart-value {
  margin-left: 8px;
  font-size: 0.8rem;
  font-weight: bold;
  opacity: 0.9;
  
  .reverse & {
    margin-left: 0;
    margin-right: 8px;
  }
}


.hero-content-container {
  position: relative;
  z-index: 3;
  text-align: center;
  width: 100%; /* Ensure full width for centering */
  max-width: 900px; /* Increased slightly to accommodate larger inputs */
}

// Search Interface Styles
.taobao-search-wrapper {
  width: 100%;
  max-width: 740px;
  margin: 0 auto;
}

.taobao-search-container {
  display: flex;
  align-items: center;
  background: white;
  border: 1px solid #ddd;
  border-radius: 24px;
  padding: 2px;
  position: relative;
  height: 46px;
  box-shadow: 0 4px 10px rgba(0,0,0,0.1);
}

.search-type-wrapper {
  width: 140px;
  padding-left: 10px;
  display: flex;
  align-items: center;
}

.search-type-select {
  width: 100%;
  font-size: 16px;
}

:deep(.search-type-select .q-field__control) {
  min-height: 36px !important;
  height: 36px !important;
}

:deep(.search-type-select .q-field__native) {
  padding-top: 0;
  padding-bottom: 0;
  min-height: 36px;
  line-height: 36px;
  color: #1b5e20;
  font-weight: 600;
}

.search-divider {
  width: 1px;
  height: 18px;
  background-color: #e5e5e5;
  margin: 0 5px;
}

.search-input-wrapper-inner {
  flex: 1;
  position: relative;
  height: 100%;
  display: flex;
  align-items: center;
  min-width: 0;
  gap: 8px;
}

.selected-category-chip {
  display: inline-flex;
  align-items: center;
  flex: 0 0 auto;
  gap: 6px;
  max-width: 112px;
  height: 28px;
  margin-left: 8px;
  padding: 0 8px 0 10px;
  border: 1px solid #1b5e20;
  border-radius: 14px;
  color: #1b5e20;
  background: transparent;
  font-size: 13px;
  font-weight: 700;
  line-height: 1;
  white-space: nowrap;
}

.selected-category-clear {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 16px;
  height: 16px;
  padding: 0;
  border: none;
  border-radius: 50%;
  background: transparent;
  color: #1b5e20;
  cursor: pointer;
  font-size: 12px;
  font-weight: 700;
  line-height: 1;
  transition: background-color 0.2s ease;

  &:hover {
    background-color: rgba(27, 94, 32, 0.1);
  }
}

.search-text-field {
  position: relative;
  flex: 1 1 auto;
  min-width: 0;
  height: 100%;
  display: flex;
  align-items: center;
}

.search-keyword-input {
  width: 100%;
  font-size: 16px;
}

:deep(.search-keyword-input .q-field__control) {
  min-height: 40px !important;
  height: 40px !important;
}

:deep(.search-keyword-input .q-field__native) {
  padding-top: 0;
  padding-bottom: 0;
  padding-left: 10px; // Indent text slightly
  min-height: 40px;
  line-height: 40px;
}

.search-btn-wrapper {
  display: flex;
  align-items: center;
  padding-right: 2px;
  height: 100%;
}

.taobao-search-btn {
  background: #1b5e20;
  color: white;
  border: none;
  border-radius: 20px;
  padding: 0 32px;
  height: 38px;
  font-size: 16px;
  font-weight: 700;
  cursor: pointer;
  transition: all 0.2s;
  white-space: nowrap;
  
  &:hover {
    background: #2e7d32;
    box-shadow: 0 2px 6px rgba(46, 125, 50, 0.3);
  }
}

.camera-icon {
  opacity: 0.5;
  transition: opacity 0.2s;
  
  &:hover {
    opacity: 0.8;
  }
}

// Autocomplete Overlay Styles
.autocomplete-overlay {
  position: absolute;
  top: 0;
  left: 0;
  width: 100%;
  height: 100%;
  pointer-events: none;
  display: flex;
  align-items: center;
  padding-left: 10px; // Match input padding
  
  /* Font Matching Exact Definition above */
  font-family: 'Roboto', sans-serif;
  font-size: 16px;
  z-index: 2;
  color: transparent; 
}

.invisible-text {
  opacity: 0;
  white-space: pre;
  color: transparent;
  font-family: inherit;
  font-size: inherit;
}

.suggestion-text {
  color: #ccc; 
  font-style: normal;
  font-family: inherit;
  font-size: inherit;
}

.search-dropdown {
  position: absolute;
  top: calc(100% - 1px); /* Match bottom of container with slight overlap */
  left: 0;
  width: 100%;
  background: white;
  border-radius: 12px;
  overflow: hidden;
  z-index: 100;
  padding: 8px 0;
  text-align: left;
  border: 1px solid #eee;
  margin-top: 3px; /* Add visual gap */

  /* Bridge pseudo-element to prevent hover loss in the gap */
  &::before {
    content: '';
    position: absolute;
    top: -5px;
    left: 0;
    right: 0;
    height: 5px;
    background: transparent;
  }
}

// Fuzzy Suggestion Tags
.fuzzy-suggestions-bar {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 20px;
  border-bottom: 1px solid #f0f0f0;
  flex-wrap: wrap;
}

.fuzzy-label {
  font-size: 0.8em;
  color: #999;
  white-space: nowrap;
}

.fuzzy-tag {
  display: inline-block;
  padding: 4px 14px;
  background-color: #2e7d32;
  color: white;
  border-radius: 20px;
  font-size: 0.85em;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.2s ease;
  white-space: nowrap;

  &:hover {
    background-color: #1b5e20;
    transform: translateY(-1px);
    box-shadow: 0 2px 6px rgba(27, 94, 32, 0.3);
  }
}

.search-result-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 20px;
  cursor: pointer;
  transition: background-color 0.2s;
  
  &:hover {
    background-color: #fff8f5; // Very light orange tint
  }
}

.category-tag {
  padding: 2px 10px;
  border-radius: 0;
  color: white;
  font-weight: bold;
  font-size: 0.85em;
  background-color: #1b5e20; 
}

.result-count {
  color: #999;
  font-size: 0.85em;
}

.hero-button-container {
  display: flex;
  justify-content: flex-end;
}

.hero-button {
  font-size: 1.2rem;
  padding: 12px 24px;
  border-radius: 30px;
  text-transform: none; 
  font-weight: bold;
  box-shadow: 0 4px 8px rgba(0, 0, 0, 0.3);
  transition: all 0.3s ease;
  border: 2px solid #1b5e20; /* Dark Green border */
  color: #1b5e20; /* Dark Green text */
  background: transparent; 

  &:hover {
    box-shadow: 0 6px 12px rgba(0, 0, 0, 0.4);
    transform: translateY(-2px);
    background: rgba(0, 0, 0, 0.05); 
  }
}

.card-switch-container {
  position: absolute;
  top: 40%;
  left: 250px;
  transform: translateY(-50%);
  max-height: calc(100% - 40px);
  width: 400px;
  z-index: 3;
}

@keyframes flowBackground {
  0% {
    transform: translateX(-50%);
  }
  100% {
    transform: translateX(0);
  }
}

.species-and-chart {
  /* Transparent to show global background */
  background: transparent;
}

.card-display-section {
  /* Transparent to show global background */
  background: transparent;
  min-height: 500px; /* Space for cards */
  display: flex;
  align-items: center;
}

.content-row {
  align-items: stretch;
}

.species-grid {
  display: flex;
  flex-wrap: nowrap;
}

.species-loading-placeholder {
  min-height: 420px;
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.75);
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.04);
}

.species-card {
  width: 100%;
  height: 100%;
  display: flex;
  flex-direction: column;

  &:hover {
    box-shadow: 0 8px 15px rgba(0, 0, 0, 0.1) !important;
  }
}

.species-image-carousel {
  width: 90%;
  margin: 0 auto;
  border-radius: 8px 8px 0 0;
  overflow: hidden;
}

.species-image-carousel :deep(.q-carousel__slides-container),
.species-image-carousel :deep(.q-carousel__slide) {
  width: 100%;
  height: 100%;
  min-width: 0;
  min-height: 0;
  overflow: hidden;
}

.species-content {
  flex: 1;
  display: flex;
  flex-direction: column;
  justify-content: center;
}

.species-svg {
  display: block;
  width: 100%;
  height: 100%;
  max-width: 100%;
  max-height: 100%;
  object-fit: contain;
}

.chart-container {
  height: 500px;
  background: white;
  border-radius: 12px;
  padding: 20px;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.05);
  position: relative;
  margin-bottom: 30px;
}

@media (max-width: 768px) {
  .species-grid {
    flex-wrap: wrap;
  }

  .chart-container {
    height: 450px;
    padding: 15px;
  }
}

@media (max-width: 576px) {
  .chart-container {
    height: 400px;
  }

  .species-content {
    padding: 10px !important;
  }
  
  .hero-content-container {
    right: 100px;
    max-width: 100%;
  }
  
  .hero-title-line1 {
    font-size: 2rem;
  }
  
  .hero-title-line2 {
    font-size: 1.2rem;
  }
}

/* Custom Pure Lightbox Overlay */
.pure-lightbox {
  position: fixed;
  top: 0;
  left: 0;
  width: 100vw;
  height: 100vh;
  background-color: #ffffff;
  z-index: 9999;
  display: flex;
  justify-content: center;
  align-items: center;
}

.pure-lightbox-img {
  max-width: 90vw;
  max-height: 90vh;
  object-fit: contain;
  box-shadow: 0 10px 30px rgba(0,0,0,0.1);
}

.clickable-chart:hover {
  filter: brightness(0.9);
  transition: filter 0.3s;
}
</style>
