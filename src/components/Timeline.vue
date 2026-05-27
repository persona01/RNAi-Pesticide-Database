<template>
  <div class="custom-timeline">
    <!-- Rows -->
    <div v-for="(item, index) in items" :key="index" class="timeline-row">
      <!-- Left Multi-Track Markers -->
      <div class="timeline-marker-container">
        <div 
          v-for="(track, tIndex) in tracksRef" 
          :key="tIndex" 
          class="track-column"
        >
          <!-- Vertical Line segment (trimmed to [firstIndex, lastIndex]) -->
          <div 
            v-if="index >= track.firstIndex && index <= track.lastIndex && track.firstIndex !== track.lastIndex"
            class="track-line" 
            :class="{ 
              'line-start': index === track.firstIndex,
              'line-end': index === track.lastIndex
            }"
          ></div>
          
          <!-- Diamond Marker -->
          <div class="marker-spot">
            <div 
              v-if="item.trackStates?.[tIndex]" 
              class="diamond" 
              :style="{ backgroundColor: track.color || item.color || '#000' }"
            >
              <!-- QTooltip for Group Name -->
              <q-tooltip 
                anchor="top middle" 
                self="bottom middle" 
                :offset="[0, 10]"
                :style="{ backgroundColor: track.color || item.color || '#000', color: '#fff', fontSize: '13px' }"
              >
                {{ track.name }}
              </q-tooltip>
            </div>
          </div>
        </div>
      </div>
      
      <!-- Right Content -->
      <div class="timeline-content">
        <div class="date-badge" :style="{ backgroundColor: item.color || '#000' }">
          {{ item.date }}
        </div>
        
        <div class="title-group">
          <h2 class="title">{{ normalizeTitle(item.title) }}</h2>
        </div>
        
        <div class="sections" v-if="item.sections && item.sections.length">
          <div v-for="(sec, secIndex) in item.sections" :key="secIndex" class="section-item">
            <p class="section-text" v-if="sec.text">{{ sec.text }}</p>
            
            <a 
              v-if="sec.link" 
              :href="sec.link" 
              target="_blank" 
              class="link-button" 
              :style="{ backgroundColor: item.color || '#000' }"
            >
              <svg 
                class="arrow-icon" 
                width="30" 
                height="24" 
                viewBox="0 0 30 24" 
                fill="none" 
                xmlns="http://www.w3.org/2000/svg"
              >
                <line x1="0" y1="12" x2="28" y2="12" stroke="white" stroke-width="1.5" stroke-linecap="round" />
                <path d="M22 6L28 12L22 18" stroke="white" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" />
              </svg>
            </a>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
const TITLE_REPLACEMENTS = {
  'MON87411 product': 'first plant product',
  'Ledprona product': 'first spray product',
}

const normalizeTitle = (title) => {
  return TITLE_REPLACEMENTS[title] || title
}

defineProps({
  items: {
    type: Array,
    default: () => []
  },
  // trackRef: [{ name: 'Group A', color: '#...' }, ...]
  tracksRef: {
    type: Array,
    default: () => [{ name: 'All', color: '#000' }]
  }
})
</script>

<style scoped>
.custom-timeline {
  display: flex;
  flex-direction: column;
  padding: 40px 0;
  max-width: 1000px;
  margin: 0 auto;
}

.timeline-row {
  display: flex;
  position: relative;
}

/* Marker Tracks Section */
.timeline-marker-container {
  display: flex;
  padding-left: 20px;
  flex-shrink: 0;
}

.track-column {
  width: 40px; /* Matches track width */
  display: flex;
  flex-direction: column;
  align-items: center;
  position: relative;
}

.track-line {
  position: absolute;
  top: 0;
  bottom: 0;
  width: 1.5px;
  background-color: #ddd;
  z-index: 1;
}

.track-line.line-start {
  top: 14px; /* Start at the center of the first diamond */
}

.track-line.line-end {
  bottom: calc(100% - 14px); /* End at the center of the last diamond */
}

.marker-spot {
  height: 28px; /* Alignment with date-badge */
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 2;
  background: transparent;
  width: 100%;
}

.diamond {
  width: 12px;
  height: 12px;
  transform: rotate(45deg);
  background-color: #000;
  box-shadow: 0 0 0 3px #fff; /* Border to clear the line */
}

/* Content Column */
.timeline-content {
  padding-left: 30px;
  padding-bottom: 60px;
  flex-grow: 1;
}

.date-badge {
  display: inline-block;
  color: #fff;
  padding: 4px 12px;
  font-size: 12px;
  font-weight: 500;
  background-color: #000;
  margin-bottom: 24px;
  letter-spacing: 0.5px;
  box-shadow: 0 1px 3px rgba(0,0,0,0.1);
}

.title-group {
  margin-bottom: 30px;
}

.title {
  margin: 0;
  font-size: 32px;
  font-weight: 300;
  color: #444;
  line-height: 1.2;
}

.sections {
  display: flex;
  flex-direction: column;
  gap: 25px;
}

.section-item {
  display: flex;
  flex-direction: column;
}

.section-text {
  margin: 0 0 16px 0;
  color: #666;
  font-size: 16.5px;
  line-height: 1.6;
  letter-spacing: 0.2px;
  white-space: pre-line;
  overflow-wrap: anywhere;
}

.link-button {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  width: 130px; /* Smaller button */
  height: 36px;
  border-radius: 18px;
  padding: 0 15px;
  text-decoration: none;
  transition: all 0.2s ease;
  cursor: pointer;
  box-shadow: 0 2px 8px rgba(0,0,0,0.1);
  align-self: flex-end; /* Move button to the right */
}

.link-button:hover {
  opacity: 0.9;
  transform: translateY(-1px);
  box-shadow: 0 4px 12px rgba(0,0,0,0.15);
}

.arrow-icon {
  transition: transform 0.3s cubic-bezier(0.4, 0, 0.2, 1);
}

.link-button:hover .arrow-icon {
  transform: translateX(5px);
}
</style>
