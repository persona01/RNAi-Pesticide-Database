<template>
  <div class="card-grid-wrapper row q-col-gutter-md">
    <div
      v-for="(card, index) in cards"
      :key="index"
      class="col"
    >
      <div class="method-card bg-grey-1 shadow-3 rounded-borders overflow-hidden column full-height">
        
        <!-- 3.1. Picture (留出空白, 与HomePage的species carousel高度150px一致) -->
        <div class="method-image-placeholder bg-white flex flex-center" style="height: 150px;">
          <!-- 预留图片位置，暂时用一个图标代替完全空白 -->
          <q-icon name="image" size="xl" color="grey-3" />
        </div>

        <!-- Content Area (与 HomePage 类似使用 q-pa-md column flex-center) -->
        <div class="method-content q-pa-md column flex-center flex-1" style="flex-grow: 1;">
          
          <!-- 3.2. Title -->
          <h3 class="text-h6 q-mb-xs text-center" style="color: #4caf50; margin-top: 0;">{{ card.title }}</h3>
          
          <!-- 3.3. Introduction (以较小的字体呈现, text-caption) -->
          <div class="method-desc text-caption text-center q-mb-md" style="line-height: 1.4; flex-grow: 1; color: #1b5e20;">
            {{ card.content }}
          </div>
          
          <!-- 3.4. Button (原CardSwitch的button样式, 去除scale以适应较窄的列宽) -->
          <button
            class="hero-button"
            @click="goToRoute(card.route)"
          >
            View {{ card.title }}
            <q-icon name="arrow_forward" size="xs" class="q-ml-xs" />
          </button>
          
        </div>
      </div>
    </div>
  </div>
</template>

<script>
import { useRouter } from 'vue-router'

export default {
  name: 'CardSwitch',
  setup() {
    const router = useRouter()
    
    const goToRoute = (path) => {
      router.push(path)
    }

    const cards = [
      {
        title: 'SIGS',
        content: 'A non-transgenic RNA pesticide technology that delivers double-stranded RNA (dsRNA) directly to target pests via foliar sprays.',
        // "/sigs" in routes.js
        route: '/sigs'
      },
      {
        title: 'HIGS',
        content: 'Host-Induced Gene Silencing leverages transgenic or gene-edited crops to produce pest-targeting dsRNA.',
        route: '/higs'
      },
      {
        title: 'MIGS',
        content: 'Microbe-Induced Gene Silencing employs beneficial microorganisms (e.g., bacteria, fungi) as "biological factories".',
        route: '/migs'
      },
      {
        title: 'VIGS',
        content: 'Virus-Induced Gene Silencing uses modified, non-pathogenic viruses as vectors to deliver dsRNA into host plants.',
        route: '/vigs'
      },
      {
        title: 'Others',
        content: 'Other related RNAi technologies and applications for pest control and agricultural improvements.',
        // corresponding path to OthersSearchPage in routes.js
        route: '/potential-target-genes'
      }
    ]

    return { 
      cards,
      goToRoute
    }
  }
}
</script>

<style scoped>
.card-grid-wrapper {
  width: 100%;
  max-width: 100%;
  margin: 0 auto;
}

.method-card {
  transition: all 0.3s ease;
}

.method-card:hover {
  box-shadow: 0 8px 15px rgba(0, 0, 0, 0.1) !important;
  transform: translateY(-5px);
}

.method-content {
  display: flex;
  flex-direction: column;
}

/* Original hero-button styles, slightly reduced padding/font to fit the 5-column grid better */
.hero-button {
  font-size: 0.9rem;
  padding: 8px 16px;
  border-radius: 30px;
  text-transform: none;
  font-weight: bold;
  box-shadow: 0 4px 8px rgba(0, 0, 0, 0.2);
  transition: all 0.3s ease;
  border: 2px solid #1b5e20;
  color: #1b5e20;
  background: transparent;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
}

.hero-button:hover {
  box-shadow: 0 6px 12px rgba(27, 94, 32, 0.2);
  transform: translateY(-2px);
  background: rgba(27, 94, 32, 0.05);
}
</style>
