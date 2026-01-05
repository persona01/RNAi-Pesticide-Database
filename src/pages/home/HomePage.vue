<template>
  <q-page class="home-page">
    <!-- 主视觉区域 -->
    <section class="hero">
      <div class="card-switch-container">
        <CardSwitch ref="cardSwitch" />
      </div>

      <div class="hero-content-container">
        <div class="hero-title-wrapper">
          <div class="hero-title-line1">RNA Pesticide Database</div>
          <div class="hero-title-line2">An Integrated Multi-Strategy RNA Pesticide Database Targeting Agricultural Arthropoda Pests</div>
        </div>
        <div class="hero-button-container">
          <q-btn
            :label="`Click To View ${currentCardTitle}`"
            class="hero-button"
            @click="goToSearchPage"
          >
            <q-icon name="arrow_forward" size="sm" class="q-ml-sm" />
          </q-btn>
        </div>
      </div>

      <div class="container">
        <div class="hero-content q-mx-auto">
        </div>
      </div>
    </section>

    <!-- 物种区域和图表区域 -->
<section class="species-and-chart q-py-xl bg-white">
  <div class="container">
    <div class="section-title text-center q-mb-xl">
      <h2 class="text-h4 text-weight-bold" style="margin-bottom: 20px">Pest Species & Distribution</h2>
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
            <h3 class="text-h6 text-primary q-mb-xs">{{ specie.name }}</h3>
            <div class="species-count text-accent text-weight-bold q-mb-xs">
              {{ specie.count }}
            </div>
            <div class="species-name text-italic text-dark text-caption">{{ specie.examples }}</div>
          </div>
        </div>
      </div>
    </div>

    <!-- 害虫分布图表 - 单独一行 -->
    <div class="row">
      <div class="col-12">
        <div class="chart-container">
          <PestDistributionChart />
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
  </q-page>
</template>

<script>
import { ref, onMounted, computed } from 'vue';
import { useRouter } from 'vue-router';
import PestDistributionChart from '../../components/charts/sunburst.vue';
import CardSwitch from '../../components/CardSwitch.vue';

export default {
  name: 'HomePage',
  components: {
    PestDistributionChart,
    CardSwitch
  },
  setup() {
    const router = useRouter();
    const pestChart = ref(null);
    const cardSwitch = ref(null);
    // 添加轮播相关的响应式数据
    const carouselSlide = ref(0);

    // 获取当前 CardSwitch 组件显示的卡片标题
    const currentCardTitle = computed(() => {
      if (cardSwitch.value && cardSwitch.value.$data) {
        const currentIndex = cardSwitch.value.$data.currentIndex;
        const cards = cardSwitch.value.$data.cards;
        if (cards && cards[currentIndex]) {
          return cards[currentIndex].title;
        }
      }
      return 'SIGS'; // 默认值
    });

    // 跳转到对应的搜索页面
    const goToSearchPage = () => {
      const title = currentCardTitle.value;
      switch (title) {
        case 'SIGS':
          router.push('/sigs');
          break;
        case 'MIGS':
          router.push('/migs');
          break;
        case 'VIGS':
          router.push('/vigs');
          break;
        case 'HIGS':
          router.push('/higs');
          break;
        default:
          router.push('/sigs');
      }
    };

    // 搜索相关数据
    const searchField = ref('');
    const searchOptions = ref([
      { label: 'Pest', value: 'pest' },
      { label: 'Target Gene', value: 'gene' },
      { label: 'Plant', value: 'plant' }
    ]);
    const searchKeyword = ref('');
    const searchResults = ref([]);
    const showAdvanced = ref(false);

    const resultColumns = ref([
      { name: 'type', label: 'Type', field: 'type', align: 'center' },
      { name: 'pest', label: 'Pest', field: 'pest', align: 'left' },
      { name: 'gene', label: 'Target Gene', field: 'gene', align: 'left' },
      { name: 'plant', label: 'Plant', field: 'plant', align: 'left' }
    ]);

    const typeColors = ref({
      SIGS: 'green',
      HIGS: 'blue',
      VIGS: 'purple',
      MIGS: 'orange',
      OTHER: 'grey'
    });

    // 统计数据
    const stats = ref([
      {
        icon: 'pest_control',
        title: 'Pest Species',
        number: '76',
        description: 'Covering major agricultural pests'
      },
      {
        icon: 'science',
        title: 'RNA Pesticides',
        number: '150+',
        description: 'Effective RNAi-based pesticides'
      },
      {
        icon: 'description',
        title: 'Research Papers',
        number: '2000+',
        description: 'Related research publications'
      },
      {
        icon: 'local_florist',
        title: 'Plant Species',
        number: '40+',
        description: 'Important crop plants protected'
      }
    ]);

    // RNA农药介绍图片路径
    const imagePath = ref('/picture/rna_pesticide_mechanism.png');

    // 特性对比数据
    const rnaFeatures = ref([
      { title: 'Highly Specific' },
      { title: 'Environmentally Friendly' },
      { title: 'Target Gene Silencing' }
    ]);

    const chemicalFeatures = ref([
      { title: 'Non-specific Toxicity' },
      { title: 'Environmental Pollution' },
      { title: 'Broad Spectrum' }
    ]);

    // 应用方法数据
    const methods = ref([
      {
        title: 'SIGS',
        subtitle: 'Spray-Induced Gene Silencing',
        description: 'Direct spray application of dsRNA to plant leaves for pest control.',
        image: '/picture/sigs_method.png',
        buttonLabel: 'Learn SIGS',
        route: '/sigs'
      },
      {
        title: 'HIGS',
        subtitle: 'Host-Induced Gene Silencing',
        description: 'Genetic modification of host plants to produce dsRNA targeting pest genes.',
        image: '/picture/higs_method.png',
        buttonLabel: 'Learn HIGS',
        route: '/higs'
      },
      {
        title: 'VIGS',
        subtitle: 'Virus-Induced Gene Silencing',
        description: 'Using viral vectors to deliver dsRNA for pest gene silencing.',
        image: '/picture/vigs_method.png',
        buttonLabel: 'Learn VIGS',
        route: '/vigs'
      }
    ]);

    // 物种数据
    const species = ref([
      {
        name: 'Lepidoptera',
        count: '17 species',
        examples: 'Chilo suppressalis, Helicoverpa armigera, Spodoptera frugiperda...',
        images: [
          '/picture/Lepidoptera1.svg',
          '/picture/Lepidoptera2.svg',
          '/picture/Lepidoptera3.svg',
          '/picture/Lepidoptera4.svg'
        ],
        currentSlide: 0
      },
      {
        name: 'Coleoptera',
        count: '15 species',
        examples: 'Leptinotarsa decemlineata, Diabrotica virgifera...',
        images: [
          '/picture/Coleoptera1.svg',
          '/picture/Coleoptera2.svg',
          '/picture/Coleoptera3.svg',
          '/picture/Coleoptera4.svg'
        ],
        currentSlide: 0
      },
      {
        name: 'Hemiptera',
        count: '20 species',
        examples: 'Bemisia tabaci, Myzus persicae, Aphis gossypii...',
        images: [
          '/picture/Hemiptera1.svg',
          '/picture/Hemiptera2.svg',
          '/picture/Hemiptera3.svg',
          '/picture/Hemiptera4.svg'
        ],
        currentSlide: 0
      },
      {
        name: 'Thysanoptera',
        count: '2 species',
        examples: 'Frankliniella occidentalis, Thrips palmi...',
        images: [
          '/picture/Thysanoptera1.svg',
          '/picture/Thysanoptera2.svg',
          '/picture/Thysanoptera3.svg',
          '/picture/Thysanoptera4.svg'
        ],
        currentSlide: 0
      },
      {
        name: 'Other',
        count: '22 species',
        examples: 'Tetranychus urticae, Drosophila melanogaster...',
        images: [
          '/picture/other1.svg',
          '/picture/other2.svg',
          '/picture/other3.svg',
          '/picture/other4.svg'
        ],
        currentSlide: 0
      }
    ]);

    // 可视化数据
    const visualizations = ref([
      {
        title: 'Pest Distribution',
        icon: '/picture/pest_distribution.png'
      },
      {
        title: 'Research Trends',
        icon: '/picture/research_trends.png'
      },
      {
        title: 'Application Methods',
        icon: '/picture/application_methods.png'
      }
    ]);

    const imageDialogVisible = ref(false);
    const currentImage = ref('');

    // 出版物数据
    const publications = ref([
      {
        pmid: '1',
        title: 'Advances in RNAi-based pesticides for agricultural pest control',
        abstract: 'This review summarizes recent progress in the development of RNAi-based pesticides...',
        date: '2025-01-15',
        journal: 'Nature Biotechnology',
        image: '/picture/pub1.jpg',
        link: '#'
      },
      {
        pmid: '2',
        title: 'Environmental safety assessment of RNA pesticides',
        abstract: 'Comprehensive analysis of the environmental impact and safety of RNAi-based pesticides...',
        date: '2024-11-30',
        journal: 'Environmental Science & Technology',
        image: '/picture/pub2.jpg',
        link: '#'
      },
      {
        pmid: '3',
        title: 'Delivery systems for RNAi-based pesticides',
        abstract: 'Novel delivery methods to improve the efficacy and stability of RNA pesticides...',
        date: '2024-10-22',
        journal: 'Journal of Agricultural and Food Chemistry',
        image: '/picture/pub3.jpg',
        link: '#'
      }
    ]);

    // 行业动态数据
    const industryTrends = ref([
      {
        id: '1',
        title: 'First RNA Pesticide Approved by EPA',
        description: 'The U.S. Environmental Protection Agency has approved the first RNA-based pesticide...',
        date: '2025-03-10',
        source: 'EPA News',
        image: '/picture/trend1.jpg',
        link: '#'
      },
      {
        id: '2',
        title: 'Major Investment in RNA Pesticide Startups',
        description: 'Several biotech companies have received significant funding for RNA pesticide development...',
        date: '2025-02-18',
        source: 'Biotech Investing',
        image: '/picture/trend2.jpg',
        link: '#'
      },
      {
        id: '3',
        title: 'International Symposium on RNA Pesticides',
        description: 'Leading researchers from around the world gathered to discuss the future of RNA pesticides...',
        date: '2025-01-25',
        source: 'Research Conference',
        image: '/picture/trend3.jpg',
        link: '#'
      }
    ]);

    // 数据库特性
    const features = ref([
      {
        icon: 'database',
        title: 'Comprehensive Data',
        description: 'Extensive collection of RNAi-based pesticide information covering various pest species and target genes.'
      },
      {
        icon: 'search',
        title: 'Powerful Search',
        description: 'Advanced search functionality to quickly find relevant information on RNA pesticides and research.'
      },
      {
        icon: 'bar_chart',
        title: 'Data Visualization',
        description: 'Interactive charts and visualizations to help understand trends and patterns in RNA pesticide research.'
      },
      {
        icon: 'update',
        title: 'Regular Updates',
        description: 'Continuously updated with the latest research findings and developments in RNA pesticide technology.'
      }
    ]);

    // 页脚链接
    const footerLinks = [
      { name: 'PubMed', url: 'https://pubmed.ncbi.nlm.nih.gov/' },
      { name: 'CABI', url: 'https://www.cabi.org/' },
      { name: 'Web of Science', url: 'https://www.webofscience.com/' },
      { name: 'NCBI', url: 'https://www.ncbi.nlm.nih.gov/' },
      { name: 'Agropages', url: 'https://www.agropages.com/' },
      { name: 'EPA', url: 'https://www.epa.gov/pesticides' }
    ];

    const tollsLinks = [
      { name: 'siDirect', url: 'http://sidirect2.rnai.jp/' },
      { name: 'dsRNAEngineer', url: 'https://dsrna-engineer.cn/' },
      { name: 'RNAi Designer', url: 'https://rnaidesigner.thermofisher.com/rnaiexpress/setOption.do?designO' },
      { name: 'DSIR', url: 'http://biodev.extra.cea.fr/DSIR/DSIR.html' },
      { name: 'dsOMG', url: 'https://dsomg.sysu.edu.cn/home' }
    ];

    // 方法函数
    const performSearch = () => {
      // 搜索功能实现
      console.log('Performing search:', searchKeyword.value);
    };

    const clearSearch = () => {
      searchResults.value = [];
      searchKeyword.value = '';
    };

    const onRowClick = (evt, row) => {
      // 行点击处理
      console.log('Row clicked:', row);
    };

    const goToMethodPage = (route) => {
      router.push(route);
    };

    const openImageDialog = (index) => {
      currentImage.value = visualizations.value[index].icon;
      imageDialogVisible.value = true;
    };

    const goToPubMedSearch = () => {
      window.open('https://pubmed.ncbi.nlm.nih.gov/', '_blank');
    };

    // 页面挂载后确保图表正确显示
    onMounted(() => {
      // 延迟一小段时间后重新调整图表大小，确保容器已经正确渲染
      setTimeout(() => {
        if (pestChart.value && typeof pestChart.value.reinitChart === 'function') {
          pestChart.value.reinitChart();
        }
      }, 500);
    });

    return {
      // 响应式数据
      cardSwitch,
      currentCardTitle,
      carouselSlide,
      searchField,
      searchOptions,
      searchKeyword,
      searchResults,
      showAdvanced,
      resultColumns,
      typeColors,
      stats,
      imagePath,
      rnaFeatures,
      chemicalFeatures,
      methods,
      species,
      visualizations,
      imageDialogVisible,
      currentImage,
      publications,
      industryTrends,
      features,
      footerLinks,
      tollsLinks,
      pestChart,

      // 方法
      goToSearchPage,
      performSearch,
      clearSearch,
      onRowClick,
      goToMethodPage,
      openImageDialog,
      goToPubMedSearch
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

// 主视觉区域
.hero {
  position: relative;
  min-height: 550px;
  display: flex;
  align-items: flex-start;
  overflow: hidden;
  padding: 40px 0;

  // 创建流动背景
  &::before {
    content: '';
    position: absolute;
    top: 0;
    left: -100%;
    width: 200%;
    height: 100%;
    background-image: url('/picture/home.png');
    background-size: auto 100%;
    background-repeat: repeat-x;
    opacity: 0.4;
    z-index: 1;
    animation: flowBackground 60s linear infinite;
  }

  .container {
    position: relative;
    z-index: 2;
    width: 100%;
  }
}

// Hero内容容器
.hero-content-container {
  position: absolute;
  top: 40%;
  right: 200px;
  transform: translateY(-50%);
  z-index: 3;
  text-align: center;
  max-width: 500px;
}

// Hero标题包装器
.hero-title-wrapper {
  display: inline-block;
  text-align: center;
}

// Hero标题第一行
.hero-title-line1 {
  font-size: 2.5rem;
  font-weight: bold;
  color: black;
  margin-bottom: 10px;
  text-align: center;
  text-shadow: 0 2px 4px rgba(0, 0, 0, 0.5);
  white-space: nowrap;
  line-height: 1.2;
}

// Hero标题第二行
.hero-title-line2 {
  font-size: 1.5rem;
  font-weight: bold;
  color: black;
  margin-bottom: 30px;
  text-align: center;
  white-space: normal;
  line-height: 1.2;
  word-wrap: break-word;
  word-break: break-word;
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
  border: 2px solid black; /* 黑边框 */
  color: black; /* 黑字 */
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
  background: linear-gradient(to bottom, #f8f9fa, #ffffff);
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

  .card-switch-container {
    position: relative;
    top: 0;
    left: 0;
    max-width: 100%;
    margin-bottom: 20px;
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
</style>
