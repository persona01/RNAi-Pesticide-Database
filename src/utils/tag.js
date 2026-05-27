import { ref } from 'vue'

const tagTypeMap = ref({})

const tagColors = ['danger', 'success', 'warning', 'primary', 'info']

export const getTagType = (tag) => {
  if (!tagTypeMap.value[tag]) {
    const randomColor = tagColors[Math.floor(Math.random() * tagColors.length)]
    tagTypeMap.value[tag] = randomColor
  }
  return tagTypeMap.value[tag]
}
