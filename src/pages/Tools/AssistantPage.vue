<template>
  <q-page class="assistant-page flex flex-center bg-white">
    <div class="content-wrapper text-center">
      <!-- Welcome Header -->
      <div class="welcome-header q-mb-xl">
        <h2 class="text-h3 text-weight-bold q-my-none font-outfit">Do you know about RNA pesticide?</h2>
      </div>

      <!-- Centered Chat Container -->
      <div class="search-container-wrapper">
        <div class="search-box-card rounded-borders shadow-4">
          <div class="chat-display q-pa-md" v-if="messages.length > 0">
             <div 
              v-for="(msg, index) in messages" 
              :key="index" 
              :class="['message-row', msg.role === 'user' ? 'user-msg' : 'ai-msg']"
            >
              <div class="msg-bubble">
                <template v-for="(part, pIdx) in (msg.parts || parseMessageContent(msg.content))" :key="pIdx">
                  <div v-if="part.type === 'text'" v-html="formatMessage(part.content)"></div>
                  
                  <div v-else-if="part.type === 'sql'" class="sql-block q-mt-sm">
                    <pre class="bg-grey-2 q-pa-sm rounded-borders text-caption" style="overflow-x: auto; margin: 0; margin-bottom: 8px;"><code>{{ part.content }}</code></pre>
                    
                    <div v-if="part.loading" class="row items-center q-gutter-x-sm text-grey-7 q-pa-sm">
                      <q-spinner size="20px" />
                      <span>Executing database query...</span>
                    </div>

                    <div v-if="part.error" class="text-negative text-caption q-pa-sm rounded-borders bg-red-1" style="border: 1px solid #ffcdd2;">
                      <q-icon name="error" /> {{ part.error }}
                    </div>

                    <div v-if="part.data" class="sql-result-table q-mt-sm bg-white rounded-borders overflow-hidden">
                      <q-table
                        dense
                        flat
                        bordered
                        :rows="part.data.rows"
                        :columns="part.data.columns.map(c => ({ name: c, label: c, field: c, sortable: true, align: 'left' }))"
                        :rows-per-page-options="[5, 10, 20]"
                        class="text-caption"
                        style="max-height: 300px;"
                      />
                    </div>
                  </div>

                  <div v-else-if="part.type === 'json' && part.intents" class="routing-intent-block q-mt-sm">
                    <div class="q-pa-sm bg-green-1 rounded-borders" style="border: 1px solid #a2d149;">
                      <div class="text-caption text-weight-bold text-green-9 q-mb-sm">
                        <q-icon name="find_in_page" size="16px" class="q-mr-xs"/>
                        Found relevant databases:
                      </div>
                      <div v-for="(intent, iIdx) in part.intents" :key="iIdx" class="q-mb-xs text-caption">
                         • <span class="text-weight-bold">{{ String(intent.route).toUpperCase() }}</span> 
                           (Search: <i>"{{ intent.search }}"</i>)
                      </div>
                      <div class="q-mt-sm">
                        <q-btn 
                          size="sm" 
                          color="primary" 
                          icon="open_in_new" 
                          :label="`Open ${part.intents.length} Page(s)`"
                          @click="openRoutingIntents(part.intents)" 
                        />
                      </div>
                    </div>
                  </div>
                </template>
              </div>
            </div>
          </div>

          <div class="input-section q-pa-sm">
            <q-input
              v-model="inputQuery"
              placeholder="Ask AI Assistant"
              borderless
              class="full-width query-input"
              @keyup.enter="handleSearch"
              :loading="isSearching"
            >
              <template v-slot:append>
                <q-icon 
                  name="send" 
                  size="24px" 
                  class="cursor-pointer text-primary" 
                  @click="handleSearch"
                />
              </template>
            </q-input>
          </div>
        </div>
      </div>
    </div>
  </q-page>
</template>

<script setup>
import { ref, markRaw } from 'vue'
import { sendAiChatMessage, executeAiSql } from 'src/api/api.js'

const inputQuery = ref('')
const isSearching = ref(false)
const messages = ref([])

const handleSearch = async () => {
  const query = inputQuery.value.trim()
  if (!query || isSearching.value) return

  messages.value.push({ role: 'user', content: query })
  inputQuery.value = ''
  isSearching.value = true

  try {
    const response = await sendAiChatMessage(
      messages.value.map(m => ({ role: m.role, content: m.content }))
    )
    const messageObj = buildAssistantMessage(response)
    messages.value.push(messageObj)

    for (const part of messageObj.parts || []) {
      if (part.type === 'sql' && !part.data && !part.error) {
        part.loading = true;
        try {
          const result = await executeAiSql(part.content);
          part.data = markRaw(result);
        } catch (e) {
          console.error('SQL Execution failed:', e);
          part.error = 'Failed to execute query: ' + (e.response?.data?.error || e.message);
        } finally {
          part.loading = false;
        }
      }
    }
  } catch (err) {
    console.error('Search failed:', err)
  } finally {
    isSearching.value = false
  }
}

const buildAssistantMessage = (response) => {
  const content = response?.content || response?.choices?.[0]?.message?.content || ''
  const parts = []

  if (response?.mode === 'sql_result') {
    if (content) {
      parts.push({ type: 'text', content })
    }
    if (response.sql_query) {
      parts.push({
        type: 'sql',
        content: response.sql_query,
        loading: false,
        error: null,
        data: response.sql_result ? markRaw(response.sql_result) : null
      })
    }
  } else if (response?.mode === 'sql_error') {
    if (content) {
      parts.push({ type: 'text', content })
    }
    if (response.sql_query) {
      parts.push({
        type: 'sql',
        content: response.sql_query,
        loading: false,
        data: null,
        error: response.sql_error || 'SQL execution failed'
      })
    }
  } else {
    parts.push(...parseMessageContent(content))
  }

  return {
    role: 'assistant',
    content,
    parts
  }
}

const formatMessage = (text) => text.replace(/\n/g, '<br>')

const parseMessageContent = (content) => {
  if (!content) return [];
  const parts = [];
  const regex = /```(sql|json)\s*\n([\s\S]*?)\n\s*```/gi;
  let lastIndex = 0;
  let match;
  
  while ((match = regex.exec(content)) !== null) {
    if (match.index > lastIndex) {
      parts.push({ type: 'text', content: content.substring(lastIndex, match.index) });
    }
    const lang = match[1].toLowerCase();
    const code = match[2].trim();
    
    if (lang === 'json') {
      try {
        const intents = JSON.parse(code);
        if (Array.isArray(intents) && intents.length > 0 && intents[0].route) {
          parts.push({ type: 'json', content: code, intents });
        } else {
          parts.push({ type: 'text', content: match[0] });
        }
      } catch (e) {
        parts.push({ type: 'text', content: match[0] });
      }
    } else {
      parts.push({ type: 'sql', content: code });
    }
    
    lastIndex = regex.lastIndex;
  }
  
  if (lastIndex < content.length) {
    parts.push({ type: 'text', content: content.substring(lastIndex) });
  }
  
  return parts;
};

const openRoutingIntents = (intents) => {
  intents.forEach(intent => {
    const url = `/${intent.route}?search=${encodeURIComponent(intent.search)}`;
    window.open(url, '_blank');
  });
};
</script>

<style scoped>
.font-outfit {
  font-family: 'Outfit', sans-serif;
}

.assistant-page {
  background-color: #fafafa;
}

.content-wrapper {
  width: 100%;
  max-width: 850px;
  padding: 0 20px;
}

.gemini-sparkle {
  background: linear-gradient(45deg, #4285f4, #9b72cb, #d96570, #f4af42);
  -webkit-background-clip: text;
  background-clip: text;
  -webkit-text-fill-color: transparent;
  animation: shimmer 10s infinite linear;
}

@keyframes shimmer {
  0% { filter: hue-rotate(0deg); }
  100% { filter: hue-rotate(360deg); }
}

.search-container-wrapper {
  margin-top: 40px;
}

.search-box-card {
  background: white;
  border-radius: 32px !important;
  border: 1px solid #e0e0e0;
  transition: box-shadow 0.3s ease;
  overflow: hidden;
}

.search-box-card:focus-within {
  box-shadow: 0 4px 20px rgba(0,0,0,0.08) !important;
}

.query-input {
  font-size: 1.25rem;
  padding: 10px 16px;
}

.rounded-pill {
  border-radius: 20px;
  border: 1px solid #e0e0e0;
}

.pro-selector {
  border: 1px solid #e0e0e0;
  border-radius: 12px;
  height: 32px;
}

.pro-selector:hover {
  background: #f5f5f5;
}

/* Chat display styles */
.chat-display {
  max-height: 40vh;
  overflow-y: auto;
  text-align: left;
  border-bottom: 1px solid #f0f0f0;
}

.message-row {
  margin-bottom: 16px;
  display: flex;
}

.user-msg { justify-content: flex-end; }
.ai-msg { justify-content: flex-start; }

.msg-bubble {
  padding: 12px 20px;
  border-radius: 20px;
  max-width: 80%;
  line-height: 1.6;
}

.user-msg .msg-bubble {
  background: #f0f0f0;
  color: #333;
}

.ai-msg .msg-bubble {
  color: #1a1a1a;
}
</style>
