<template>
  <q-page class="home-page">
    <!-- 主视觉区域 -->
    <section class="hero">
    <!-- Left Top Chart -->
    <div class="hero-chart-container left-top gt-sm">
      <h3 class="chart-title text-uppercase">Statistics</h3>
      <div class="chart-row" v-for="item in heroChartData" :key="item.label">
        <div class="chart-label">{{ item.label }}</div>
        <div class="chart-bar-area">
          <div class="chart-bar" :style="{ width: item.width }"></div>
          <span class="chart-value">{{ item.count }}</span>
        </div>
      </div>
    </div>

    <!-- Right Bottom Chart -->
    <div class="hero-chart-container right-bottom gt-sm">
       <div class="chart-rows-wrapper">
          <div class="chart-row reverse" v-for="item in heroChartData" :key="'r-'+item.label">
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
          <!-- Left: Column Selector -->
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

          <!-- Divider -->
          <div class="search-divider"></div>

          <!-- Middle: Search Input -->
          <div 
            class="search-input-wrapper-inner"
            @mouseenter="isSearchHovered = true"
            @mouseleave="isSearchHovered = false"
          >
             <!-- Autocomplete Overlay -->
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
              @focus="isSearchHovered = true" 
              @blur="isSearchHovered = false"
              @keyup.enter="goToSearchPage"
            />

            <!-- Custom Dropdown Menu -->
            <transition name="fade">
              <div v-show="showDropdown" class="search-dropdown shadow-4">
                 <!-- Fuzzy Suggestion Tags -->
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

          <!-- Right: Search Button -->
          <div class="search-btn-wrapper">
             <!-- Camera Icon (Optional placeholder) -->
             <button class="taobao-search-btn" @click="goToSearchPage">View</button>
          </div>
        </div>
      </div>
    </div>
    </section>

    <!-- New Section for Scrolling Cards -->
    <section class="card-display-section q-py-xl">
      <div class="container">
        <CardSwitch ref="cardSwitch" />
      </div>
    </section>

    <!-- 物种区域和图表区域 -->
<section class="species-and-chart q-py-xl">
  <div class="container">
    <div class="section-title text-center q-mb-xl">
      <h2 class="text-h4 text-weight-bold" style="margin-bottom: 20px; color: #1b5e20;">Pest Species & Distribution</h2>
      <p style="margin-bottom: 30px" class="text-grey">Database covers diverse agricultural pests with RNAi solutions</p>
    </div>

    <!-- 物种卡片网格 - 一行显示 -->
    <div class="species-grid row q-col-gutter-md q-mb-lg">
      <div
        v-for="(specie, index) in species"
        :key="specie.name"
        class="col"
      >
        <div class="species-card bg-grey-1 shadow-3 rounded-borders overflow-hidden column">
          <!-- 物种图片轮播 -->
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
              <img
                :src="img"
                :alt="`${specie.name} image ${imgIndex + 1}`"
                class="species-svg"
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

    <!-- 害虫分布图表与分布图 -->
    <div class="row q-col-gutter-lg q-mb-xl">
      <div class="col-12 col-md-6">
        <div class="chart-container" style="width: 100%;">
          <PestDistributionChart ref="pestChart" />
        </div>
      </div>
      <div class="col-12 col-md-6">
        <div class="chart-container flex flex-center" style="overflow: hidden; width: 100%;">
          <img 
            src="/picture/PestDistribution.svg" 
            alt="Pest Distribution Map" 
            class="clickable-chart"
            style="max-width: 100%; max-height: 750px; transform: scale(1.5); transform-origin: center; cursor: pointer;" 
            @click="openLightbox('/picture/PestDistribution.svg')"
          />
        </div>
      </div>
    </div>
    
    <!-- 全局关系桑基图 -->
    <div class="row">
      <div class="col-12">
        <div class="section-title text-center q-mb-lg">
          <h2 class="text-h4 text-weight-bold" style="margin-bottom: 20px; color: #1b5e20;">Data Relationship Flow</h2>
          <p class="text-grey">Explore correlations across specific properties via interactive sankey</p>
        </div>
        <div class="chart-container" style="height: auto; min-height: 600px;">
          <PestSankeyChart />
        </div>
      </div>
    </div>
  </div>
</section>

    <!-- 页脚 -->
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
import { ref, onMounted, computed } from 'vue';
import { useRouter } from 'vue-router';
import PestDistributionChart from '../../components/charts/sunburst.vue';
import PestSankeyChart from '../../components/charts/sankey.vue';
import CardSwitch from '../../components/CardSwitch.vue';
import { useHomeSearch } from './useHomeSearch';
import { fetchPestStats } from '../../api/api.js';
import { 
  stats, species as staticSpecies, visualizations, publications, industryTrends, 
  features, footerLinks, tollsLinks, 
  rnaFeatures, chemicalFeatures, methods, searchColumns, heroChartData 
} from './home-static-data';

export default {
  name: 'HomePage',
  components: {
    PestDistributionChart,
    PestSankeyChart,
    CardSwitch
  },
  setup() {
    const router = useRouter();
    const pestChart = ref(null);
    const cardSwitch = ref(null);
    const carouselSlide = ref(0);
    const imageDialogVisible = ref(false);
    const currentImage = ref('');
    const imagePath = ref('/picture/rna_pesticide_mechanism.png');

    // Lightbox for PestDistribution.svg
    const lightboxVisible = ref(false);
    const lightboxImage = ref('');
    const openLightbox = (url) => {
      lightboxImage.value = url;
      lightboxVisible.value = true;
    };

    // Use extracted search logic
    const { 
      searchKeyword, selectedColumn, inputOptions, isSearchHovered,
      completionSuggestion, searchCounts, showDropdown,
      handleTab, selectCategory 
    } = useHomeSearch();

    // Top 3 fuzzy suggestions for the dropdown
    const topSuggestions = computed(() => {
      return (inputOptions.value || []).slice(0, 3);
    });

    const fillSuggestion = (value) => {
      searchKeyword.value = value;
    };

    // Logic remaining in component (View-specific)
    // CardSwitch is now static, so we can just use a default route or handle search locally
    const currentCardTitle = ref('SIGS');

    const goToSearchPage = () => {
      // For the search input on the hero section
      let path = '/potential-target-genes'; // default fallback
      if (searchKeyword.value) {
          // You might want to handle global search here instead
          path = `/potential-target-genes?q=${searchKeyword.value}`;
      }
      router.push(path);
    };

    const openImageDialog = (index) => {
      currentImage.value = visualizations[index].icon;
      imageDialogVisible.value = true;
    };

    const goToMethodPage = (route) => {
      router.push(route);
    };

    const species = ref(staticSpecies.map(s => ({ ...s })));

    const loadSpeciesStats = async () => {
      try {
        const res = await fetchPestStats();
        if (res && res.data) {
          const apiData = res.data; // Array<{name: string, value: number}>
          
          let otherCount = 0;
          const targetOrders = ['Lepidoptera', 'Coleoptera', 'Hemiptera', 'Thysanoptera'];
          
          // Map counts to our categories
          species.value.forEach(s => {
            const match = apiData.find(d => d.name === s.name);
            if (match) {
              s.count = `${match.value} species`;
            } else if (s.name !== 'Other') {
              s.count = '0 species';
            }
          });

          // Calculate "Other"
          apiData.forEach(d => {
            if (!targetOrders.includes(d.name)) {
              otherCount += d.value;
            }
          });
          
          const otherItem = species.value.find(s => s.name === 'Other');
          if (otherItem) {
            otherItem.count = `${otherCount} species`;
          }
        }
      } catch (err) {
        console.error('Failed to load species stats:', err);
      }
    };

     onMounted(() => {
      loadSpeciesStats();
      // Re-init chart logic
      setTimeout(() => {
        if (pestChart.value && typeof pestChart.value.reinitChart === 'function') {
          pestChart.value.reinitChart();
        }
      }, 500);
    });

    return {
      // Components refs
      cardSwitch,
      pestChart,
            
      // Static Data
      searchColumns,
      stats,
      species,
      visualizations,
      publications,
      industryTrends,
      features,
      footerLinks,
      tollsLinks,
      rnaFeatures,
      chemicalFeatures,
      methods,
      imagePath,
      heroChartData,
      
      // Reactive State
      carouselSlide,
      imageDialogVisible,
      currentImage,
      currentCardTitle,

      // Search Logic (Composable)
      searchKeyword,
      selectedColumn,
      inputOptions,
      isSearchHovered,
      completionSuggestion,
      searchCounts,
      showDropdown,
      handleTab,
      selectCategory,
      topSuggestions,
      fillSuggestion,
      
      
      // Methods
      goToSearchPage,
      openImageDialog,
      openLightbox,
      goToMethodPage,
      lightboxVisible,
      lightboxImage
    };
  },
};
</script>

<style lang="scss" scoped>
// 定义CSS变量
:root {
  --primary: #3596b7;
  --secondary: #4c8e95;
  --accent: #d68c45;
  --light: #fefee3;
  --dark: #1d3523;
  --gray: #6c757d;
  --light-gray: #f8f9fa;
}

// 通用样式
.container {
  width: 100%;
  max-width: 1300px;
  margin: 0 auto;
  padding: 0 20px;
}



// Hero 主视觉区域
.hero {
  position: relative;
  height: 100vh; /* Fill the entire viewport height */
  width: 100%;
  display: flex;
  align-items: center; /* Center Vertically */
  justify-content: center; /* Center Horizontally */
  overflow: hidden;
  padding: 0;
  
  /* Background specific to Hero */
  background-image: url('/picture/HomepageIntroduction_3.jpg');
  background-size: cover;
  background-position: center center;
  background-repeat: no-repeat;
  background-attachment: fixed; /* Optional: Keep fixed if parallax is desired, or remove for static */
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

// Hero内容容器
// Hero内容容器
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


// Hero按钮容器
.hero-button-container {
  display: flex;
  justify-content: flex-end;
}

// Hero按钮
.hero-button {
  font-size: 1.2rem;
  padding: 12px 24px;
  border-radius: 30px;
  text-transform: none; /* 不转换为大写 */
  font-weight: bold;
  box-shadow: 0 4px 8px rgba(0, 0, 0, 0.3);
  transition: all 0.3s ease;
  border: 2px solid #1b5e20; /* Dark Green border */
  color: #1b5e20; /* Dark Green text */
  background: transparent; /* 无填充色 */

  &:hover {
    box-shadow: 0 6px 12px rgba(0, 0, 0, 0.4);
    transform: translateY(-2px);
    background: rgba(0, 0, 0, 0.05); /* 悬停时轻微的背景色 */
  }
}

// CardSwitch 容器
.card-switch-container {
  position: absolute;
  top: 40%;
  left: 250px;
  transform: translateY(-50%);
  max-height: calc(100% - 40px);
  width: 400px;
  z-index: 3;
}

// 背景流动动画 - 从左向右循环移动，实现首尾相接效果
@keyframes flowBackground {
  0% {
    transform: translateX(-50%);
  }
  100% {
    transform: translateX(0);
  }
}

// 物种和图表区域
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

// 物种网格
.species-grid {
  display: flex;
  flex-wrap: nowrap;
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

.species-content {
  flex: 1;
  display: flex;
  flex-direction: column;
  justify-content: center;
}

.species-svg {
  max-width: 100%;
  max-height: 100%;
  object-fit: contain;
}

// 图表容器
.chart-container {
  height: 500px;
  background: white;
  border-radius: 12px;
  padding: 20px;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.05);
  position: relative;
  margin-bottom: 30px;
}

// 响应式设计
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
