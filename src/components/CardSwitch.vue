<template>
  <div class="card-carousel-wrapper">
    <q-carousel
      v-model="slide"
      transition-prev="slide-right"
      transition-next="slide-left"
      swipeable
      animated
      navigation
      padding
      arrows
      control-color="grey-9"
      height="450px"
      class="bg-white shadow-1 rounded-borders mb-xl"
    >
      <q-carousel-slide
        v-for="(card, index) in cards"
        :key="index"
        :name="index"
        class="column no-wrap" 
      >
        <div class="card-content-wrapper relative-position full-width full-height">
          <!-- 1. Content: Left Aligned, Grid Pyramid, Larger Font -->
          <div class="card-content-lines q-mb-md">
            <div 
              v-for="(line, lIndex) in getPyramidLines(card.content)" 
              :key="lIndex"
              class="text-left"
              style="font-size: 1.5rem; color: #333; line-height: 1.5; font-weight: 500;"
            >
              {{ line }}
            </div>
          </div>
          
          <!-- 2. Title: Bottom Left (Aligned with Content left padding: 60px) & Moved Up -->
          <div class="absolute-bottom-left" style="left: 60px; bottom: 60px;">
             <h2 class="card-title text-h2 text-weight-bolder q-ma-none text-grey-9 text-left">{{ card.title }}</h2>
          </div>
             
          <!-- 3. Button: Bottom Right & Scaled 1.5x -->
          <div class="absolute-bottom-right q-pa-lg">
            <q-btn
              :label="`View ${card.title}`"
              class="hero-button"
              style="transform: scale(1.5); transform-origin: bottom right;"
              @click="goToRoute(card.route)"
            >
              <q-icon name="arrow_forward" size="sm" class="q-ml-sm" />
            </q-btn>
          </div>
        </div>
      </q-carousel-slide>
    </q-carousel>
  </div>
</template>

<script>
import { ref } from 'vue'
import { useRouter } from 'vue-router'

export default {
  name: 'CardSwitch',
  setup() {
    const router = useRouter()
    const slide = ref(0)
    
    const goToRoute = (path) => {
      router.push(path)
    }

    const cards = [
      {
        title: 'SIGS',
        content: 'A non-transgenic RNA pesticide technology that delivers double-stranded RNA (dsRNA) directly to target pests via foliar sprays.',
        route: '/sigs'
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
        title: 'HIGS',
        content: 'Host-Induced Gene Silencing leverages transgenic or gene-edited crops to produce pest-targeting dsRNA.',
        route: '/higs'
      }
    ]

    // Smart Segmentation: Split text into lines of decreasing length
    const getPyramidLines = (text) => {
      const words = text.split(' ')
      const lines = []
      
      let maxLineChars = 80 // Start wide
      let currentLine = []
      let currentLength = 0
      
      words.forEach(word => {
        if (currentLength + word.length + 1 <= maxLineChars) {
          currentLine.push(word)
          currentLength += word.length + 1
        } else {
          lines.push(currentLine.join(' '))
          currentLine = [word]
          currentLength = word.length
          maxLineChars = Math.max(20, maxLineChars - 15) // Decrease width
        }
      })
      if (currentLine.length > 0) {
        lines.push(currentLine.join(' '))
      }
      return lines
    }

    return { 
      slide,
      cards,
      goToRoute,
      getPyramidLines
    }
  }
}
</script>

<style scoped>
.card-carousel-wrapper {
  width: 100%;
  max-width: 100%; 
  margin: 0 auto;
}

.card-content-wrapper {
  padding: 20px 60px; /* More padding for aesthetics */
}

/* Align left */
.card-content-lines {
  display: flex;
  flex-direction: column;
  align-items: flex-start; /* Key for left alignment */
  width: 100%;
}

/* Copied Hero Button Styles */
.hero-button {
  font-size: 1rem;
  padding: 10px 20px;
  border-radius: 30px;
  text-transform: none;
  font-weight: bold;
  box-shadow: 0 4px 8px rgba(0, 0, 0, 0.2);
  transition: all 0.3s ease;
  border: 2px solid black;
  color: black;
  background: transparent;
}

.hero-button:hover {
  box-shadow: 0 6px 12px rgba(0, 0, 0, 0.3);
  transform: translateY(-2px);
  background: rgba(0, 0, 0, 0.05);
}
</style>
