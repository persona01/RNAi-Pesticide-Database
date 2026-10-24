import { createApp, h, ref } from 'vue'
import { Quasar, QBtn } from 'quasar'
import 'quasar/dist/quasar.css'
import EvidenceNetwork from '../../../src/components/DataAssociation/EvidenceNetwork.vue'
import EvidenceValue from '../../../src/components/DataAssociation/EvidenceValue.vue'
import artifact from './artifact.json'

// This fixture host is outside application routes and owns no saved materials.
const app = createApp({
  setup() {
    const selectedIds = ref([])
    const selectedObject = ref('')
    const comparison = ref(null)
    return () =>
      h(
        'main',
        {
          style: 'max-width:1200px;margin:24px auto;padding:16px;font-family:system-ui',
        },
        [
          h('h1', { style: 'font-size:26px' }, '子规划 C · 合成契约示例'),
          h('p', { role: 'note' }, '所有数据均为演示值，未进行模型、数据库或真实序列计算。'),
          h(
            'section',
            { 'aria-label': '报告五部分' },
            artifact.sections.map((section) =>
              h('article', [
                h('h2', { style: 'font-size:18px' }, section.title),
                ...(section.items ?? section.content?.conclusions ?? []).map((item) =>
                  h('div', [
                    h('p', item.statement ?? item.title ?? ''),
                    ...(item.evidence_unit_ids ?? []).map((id) =>
                      h(
                        'button',
                        {
                          style: `margin:4px;padding:6px;border:1px solid #788;background:${selectedIds.value.includes(id) ? '#b9ebd9' : '#fff'}`,
                          onClick: () => {
                            selectedIds.value = [id]
                          },
                        },
                        `正文引用 ${id}`,
                      ),
                    ),
                  ]),
                ),
                section.id === 'overview' ? h('p', section.content.scope_summary) : null,
              ]),
            ),
          ),
          h(EvidenceNetwork, {
            view: artifact,
            selectedIds: selectedIds.value,
            'onSelect-evidence': (ids) => {
              selectedIds.value = ids
            },
            'onSelect-node': (id) => {
              selectedObject.value = id
            },
            'onSelect-edge': (id) => {
              selectedObject.value = id
            },
            'onAdd-comparison': (value) => {
              comparison.value = value
            },
          }),
          h(
            'aside',
            {
              'aria-label': '同一证据详情',
              style: 'padding:16px;background:#f6f8fa;margin-top:20px',
            },
            [
              h('h2', { style: 'font-size:18px' }, '同一证据详情'),
              h('p', `选中对象：${selectedObject.value}`),
              ...selectedIds.value.map((id) =>
                h('section', [h('h3', id), h(EvidenceValue, { value: artifact.evidence[id] })]),
              ),
              comparison.value
                ? h('p', `显式加入对照事件：${JSON.stringify(comparison.value)}`)
                : null,
            ],
          ),
        ],
      )
  },
})
app.use(Quasar)
app.component('QBtn', QBtn)
app.mount('#app')
