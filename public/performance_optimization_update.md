# 前端性能优化学习文档 (Performance Optimization Update)

本文档整理了针对 `BaseDetailPage.vue`、`RNAStructureTable.vue` 和 `AssistantPage.vue` 出现卡顿假死现象的性能优化细节，包含代码级比对与底层原理分析，供您学习参考。

---

## 优化一：解决海量 DOM 节点渲染导致的页面假死

**目标组件**：`src/components/Search/composables/RNAStructureTable.vue`
**问题表现**：当 `mRNA Sequence` 长度达到几万字符时，打开详情页瞬间浏览器假死。

### 🚨 旧代码 (存在性能问题)
在旧代码中，Vue 为序列中的**每一个字符**都渲染了一对 `<td>` 标签。如果序列长达 20,000 个字符，三个序列（mRNA, MFE, Centroid）加起来就会导致浏览器在瞬间生成 **60,000+ 个物理 DOM 节点**。DOM 的重排（Reflow）和重绘（Repaint）开销极大，直接击穿了浏览器的渲染能力。

```vue
<!-- 旧写法：为每个字符循环创建 TD 节点 -->
<td
  v-for="(char, index) in sequence"
  :key="`seq-${index}`"
  class="seq-char"
>
  {{ char }}
</td>
```

### ✨ 新代码 (极致优化)
我们引入了 `<pre>` 标签（预格式化文本），只用 1 个 DOM 节点就能容纳这 20,000 个字符。为了让长序列上下对齐，我们应用了 `letter-spacing` 配合等宽字体（Monospace）。

```vue
<!-- 新写法：单个 PRE 节点渲染整个字符串 -->
<pre class="seq-data">{{ sequence }}</pre>

<style scoped>
.seq-data {
  /* 关键点：使用等宽字体并拉开字间距，保证上下对齐 */
  font-family: 'Consolas', 'Courier New', Courier, monospace;
  letter-spacing: 2px;
  white-space: pre; 
}
</style>
```

**💡 优化原理**：
将复杂度从 **O(N) 的 DOM 生成** 降维打击到 **O(1) 的纯文本渲染**。浏览器处理纯文本流的速度比处理独立的 DOM 节点快成百上千倍。

---

## 优化二：切断冗余的深层响应式代理 (Reactivity Proxy)

Vue 3 默认使用 ES6 Proxy 拦截对象的读写操作以实现响应式（Reactivity）。但当我们将庞大的数据（如后端的 SQL 返回结果、具有巨大文本属性的详情记录）赋值给 `ref` 时，Vue 会递归遍历其所有嵌套属性。这种深层扫描在处理非常庞大的 JSON 对象时不仅毫无必要，还会大量消耗 CPU 和内存。

### 1. BaseDetailPage.vue 数据层优化
**应用场景**：详情页数据挂载，序列文本非常庞大，且挂载后基本只是**只读展示**。

**旧代码**：
```typescript
import { ref } from 'vue'

// 这里的 ref 会去递归监听 record 内的每一个嵌套属性
const record = ref<DataType>({} as DataType)

// 赋值操作触发 Vue 漫长的深度代理包装
record.value = { key, ...result.data }
```

**新代码**：
```typescript
import { shallowRef } from 'vue'

// shallowRef 只监听 record.value 本身的替换，不关心它内部属性的变化
const record = shallowRef<DataType>({} as DataType)

record.value = { key, ...result.data }
```

### 2. AssistantPage.vue 动态表格数据优化
**应用场景**：AI 自动执行并调用后端 SQL，有时会直接 SELECT 返回四五千条甚至上万条 JSON 表格记录。

**旧代码**：
```javascript
// 直接将查询到的海量数据赋值给局部的响应式状态
part.data = result;
```

**新代码**：
```javascript
import { markRaw } from 'vue'

// markRaw 会给 result 打上一个不可追踪的标记
// 告诉 Vue："这是一个极为庞大且只读的对象，请停止深层响应式包装，直接拿去渲染即可"
part.data = markRaw(result);
```

**💡 优化原理**：
`shallowRef` 和 `markRaw` 是 Vue 3 对付“大数据量、低变化率”场景的两大神器。它们通过**放弃深层状态追踪**，替框架省去了数以万计的 getter/setter 绑定开销，让组件几乎没有逻辑损耗即可进入渲染管线。

---

**总结**：在做前端数据重度呈现（如生物信息系统）时，遵循两个铁律：**压缩物理 DOM 树的深度和广度**，以及**对免变更大数据使用非响应式方案（shallowRef/markRaw）**。
