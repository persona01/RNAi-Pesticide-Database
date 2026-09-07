<template>
  <div class="card-grid-wrapper row q-col-gutter-md">
    <div
      v-for="(card, index) in cards"
      :key="index"
      class="col"
    >
      <div class="method-card bg-grey-1 shadow-3 rounded-borders overflow-hidden column full-height">
        
        
        <div class="method-image-placeholder bg-white flex flex-center" style="height: 180px; overflow: hidden;">
          <LazyImage
            :src="card.img"
            :alt="card.title"
            class="method-img"
            root-margin="150px 0px"
            aspect-ratio="16 / 9"
          />
        </div>

        
        <div class="method-content q-pa-md column flex-center flex-1" style="flex-grow: 1;">
          
          <!-- 3.2. Title -->
          <h3 class="text-h6 q-mb-xs text-center" style="color: #4caf50; margin-top: 0;">{{ card.title }}</h3>
          
          
          <div class="method-desc text-caption text-center q-mb-md" style="line-height: 1.4; flex-grow: 1; color: #1b5e20;">
            {{ card.content }}
          </div>
          
          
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
import { onMounted, nextTick } from 'vue'
import { measureAsync } from 'src/utils/perfTracker.js'
import LazyImage from 'src/components/LazyImage.vue'

export default {
  name: 'CardSwitch',
  components: {
    LazyImage,
  },
  setup() {
    const router = useRouter()
    
    const goToRoute = (path) => {
      router.push(path)
    }

    const cards = [
      {
        title: 'SIGS',
        img: '/picture/optimized/Introduction_SIGS.webp',
        content: 'A non-transgenic RNA pesticide technology that delivers double-stranded RNA (dsRNA) directly to target pests via foliar sprays.',
        route: '/sigs'
      },
      {
        title: 'HIGS',
        img: '/picture/optimized/Introduction_HIGS.webp',
        content: 'Host-Induced Gene Silencing leverages transgenic or gene-edited crops to produce pest-targeting dsRNA.',
        route: '/higs'
      },
      {
        title: 'MIGS',
        img: '/picture/optimized/Introduction_MIGS.webp',
        content: 'Microbe-Induced Gene Silencing employs beneficial microorganisms (e.g., bacteria, fungi) as "biological factories".',
        route: '/migs'
      },
      {
        title: 'VIGS',
        img: '/picture/optimized/Introduction_VIGS.webp',
        content: 'Virus-Induced Gene Silencing uses modified, non-pathogenic viruses as vectors to deliver dsRNA into host plants.',
        route: '/vigs'
      },
      {
        title: 'Others',
        img: '/picture/optimized/Introduction_OTHERS.webp',
        content: 'Other related RNAi technologies and applications for pest control and agricultural improvements.',
        route: '/others'
      }
    ]

    onMounted(() => {
      void measureAsync('card section rendered', async () => {
        await nextTick()
      }, {
        metric: 'pageRender',
        route: '/',
        scope: 'home-card',
        label: 'card section rendered',
        detail: 'home card section ready',
      })
    })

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
.method-img {
  width: 100%;
  height: 100%;
  object-fit: contain;
  padding: 10px;
  transition: transform 0.5s ease;
}

.method-card:hover .method-img {
  transform: scale(1.1);
}
</style>
