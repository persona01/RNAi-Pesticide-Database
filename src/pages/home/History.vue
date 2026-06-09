<template>
  <q-page class="history-page q-pa-lg">
    <Timeline
      :items="historyData"
      :tracksRef="tracksDef"
    />
  </q-page>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import Timeline from 'src/components/Timeline.vue'
import { measureAsync } from 'src/utils/perfTracker.js'

const PALETTE = [
  '#00897B',
  '#E65100',
  '#1565C0',
  '#FF8F00',
  '#6A1B9A',
  '#880E4F'
]

const GROUP_NAME_REPLACEMENTS = {
  'MON87411 product': 'first plant product',
  'Ledprona product': 'first spray product',
}

const rawEvents = ref([])
const tracksDef = ref([])

const historyData = computed(() => {
  return rawEvents.value.map((event, index) => {
    const trackStates = tracksDef.value.map((track, tIndex) => {
      if (tIndex === tracksDef.value.length - 1) return true
      return event.group === track.name
    })

    return {
      ...event,
      color: PALETTE[index % PALETTE.length],
      trackStates
    }
  })
})

const loadTimelineData = async () => {
  try {
    const response = await measureAsync('timeline data load', () => fetch('/data/RNAi_Pesticide_Timeline.json'), {
      metric: 'dataRequest',
      route: '/history',
      scope: 'history-init',
      label: 'timeline data load',
      detail: 'timeline JSON fetched',
    })
    if (!response.ok) {
      throw new Error(`Failed to load timeline data: ${response.status}`)
    }
    const data = await response.json()

    const eventList = []
    const groupsMap = new Map()
    let lastEvent = null

    data.forEach(row => {
      const rawGroupName = (row.Group || row.col0 || '').toString().trim()
      const groupName = GROUP_NAME_REPLACEMENTS[rawGroupName] || rawGroupName
      const date = (row.Time || row.col1 || '').toString().trim()
      const title = (row.Title || row.col2 || '').toString().trim()
      const text = (row.Event || row.col3 || '').toString().trim()
      const link = (row.Link || row.col4 || '').toString().trim()

      if (date || title) {
        lastEvent = {
          group: groupName,
          date,
          title,
          sections: [],
          color: '#000'
        }

        if (text || link) {
          lastEvent.sections.push({ text, link })
        }

        eventList.push(lastEvent)

        if (groupName) {
          groupsMap.set(groupName, (groupsMap.get(groupName) || 0) + 1)
        }
      } else if (lastEvent && (text || link)) {
        lastEvent.sections.push({ text, link })
      }
    })

    const sortedSubGroups = Array.from(groupsMap.entries())
      .sort((a, b) => a[1] - b[1])
      .map(([name], index) => ({
        name,
        color: PALETTE[index % PALETTE.length],
        firstIndex: -1,
        lastIndex: -1
      }))

    const finalTracks = [
      ...sortedSubGroups,
      { name: 'Landscape', color: '#000', firstIndex: -1, lastIndex: -1 }
    ]

    finalTracks.forEach((track, tIndex) => {
      eventList.forEach((ev, rowIdx) => {
        const isActive = tIndex === finalTracks.length - 1 || ev.group === track.name
        if (isActive) {
          if (track.firstIndex === -1) track.firstIndex = rowIdx
          track.lastIndex = rowIdx
        }
      })
    })

    tracksDef.value = finalTracks
    rawEvents.value = eventList
  } catch (error) {
    console.error('Error loading timeline data:', error)
  }
}

onMounted(() => {
  loadTimelineData()
})
</script>

<style scoped>
.history-page {
  min-height: 100vh;
  background: #ffffff;
}
</style>
