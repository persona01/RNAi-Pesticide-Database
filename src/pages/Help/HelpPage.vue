<template>
  <div class="q-pa-md">
    <q-drawer show-if-above side="left" bordered class="bg-grey-1" width="280">
      <q-card flat bordered class="q-pa-sm">
        <q-card-section>
          <h4>Contents</h4>
          <q-list bordered separator>
            <q-expansion-item expand-icon="keyboard_arrow_down" label="1. Introduction" dense header-class="text-h6">
              <q-item clickable v-ripple @click="scrollTo('introduction')"><q-item-section>1. Introduction</q-item-section></q-item>
              <q-item clickable v-ripple @click="scrollTo('about')"><q-item-section>1.1 About RNA Pesticide Database</q-item-section></q-item>
              <q-item clickable v-ripple @click="scrollTo('processing')"><q-item-section>1.2 Data processing</q-item-section></q-item>
              <q-item clickable v-ripple @click="scrollTo('cite')"><q-item-section>1.3 How to cite</q-item-section></q-item>
              <q-item clickable v-ripple @click="scrollTo('contact')"><q-item-section>1.4 Contact us</q-item-section></q-item>
            </q-expansion-item>

            <q-expansion-item expand-icon="keyboard_arrow_down" label="2. User Tutorial" dense header-class="text-h6">
              <q-item clickable v-ripple @click="scrollTo('tutorial')"><q-item-section>2. User Tutorial</q-item-section></q-item>
              <q-item clickable v-ripple @click="scrollTo('sigs')"><q-item-section>2.1 SIGS</q-item-section></q-item>
              <q-item clickable v-ripple @click="scrollTo('higs')"><q-item-section>2.2 HIGS</q-item-section></q-item>
              <q-item clickable v-ripple @click="scrollTo('migs')"><q-item-section>2.3 MIGS</q-item-section></q-item>
              <q-item clickable v-ripple @click="scrollTo('vigs')"><q-item-section>2.4 VIGS</q-item-section></q-item>
              <q-item clickable v-ripple @click="scrollTo('others')"><q-item-section>2.5 Others</q-item-section></q-item>
              <q-item clickable v-ripple @click="scrollTo('resources')"><q-item-section>2.6 Related Resources</q-item-section></q-item>
              <q-item clickable v-ripple @click="scrollTo('search')"><q-item-section>2.7 Search</q-item-section></q-item>
              <q-item clickable v-ripple @click="scrollTo('faq')"><q-item-section>2.8 FAQ</q-item-section></q-item>
            </q-expansion-item>

            <q-expansion-item expand-icon="keyboard_arrow_down" label="3. Updates and News" dense header-class="text-h6">
              <q-item clickable v-ripple @click="scrollTo('news')"><q-item-section>3. Updates and News</q-item-section></q-item>
            </q-expansion-item>
          </q-list>
        </q-card-section>
      </q-card>
    </q-drawer>

    <q-card flat bordered class="my-card text-left">
      <q-card-section>
        <div id="introduction"></div>
        <h4>1. Introduction</h4>
        <p>This section provides a brief introduction to RNA Pesticide Database, including what data it contains, how to cite it, and how to contact us.</p>
      </q-card-section>

      <q-card-section>
        <div id="about"></div>
        <h5>1.1 About RNA Pesticide Database</h5>
        <p>This database focuses on the application of RNA interference (RNAi) in agricultural pest control and is a comprehensive RNA pesticide database.</p>
        <p>The database is organized into five sections: SIGS, HIGS, MIGS, VIGS, and Others.</p>
      </q-card-section>

      <q-card-section ref="processingSectionRef">
        <div id="processing"></div>
        <h5>1.2 Data processing</h5>
        <div v-if="processingReady">
          <img src="/picture/workflow.svg" alt="Data processing workflow" class="image-placeholder" loading="lazy" decoding="async" />
        </div>
        <div v-else class="image-loading-placeholder flex flex-center">
          <q-spinner-gears size="32px" color="primary" />
        </div>
      </q-card-section>

      <q-card-section>
        <div id="cite"></div>
        <h5>1.3 How to cite the RNA pesticide database</h5>
        <p>The article is being submitted.</p>
      </q-card-section>

      <q-card-section>
        <div id="contact"></div>
        <h5>1.4 How to contact us</h5>
        <p>For any inquiries or concerns regarding RNA Pesticide Database, please reach us at <em>fengf53@mail2.sysu.edu.cn</em>.</p>
      </q-card-section>
    </q-card>

    <q-card flat bordered class="my-card text-left">
      <q-card-section>
        <div id="tutorial"></div>
        <h4>2. User Tutorial</h4>
        <p>This section explains how to navigate and search the database. Screenshots are loaded lazily when this block becomes visible.</p>
      </q-card-section>

      <q-card-section ref="tutorialSectionRef">
        <template v-if="tutorialReady">
          <img src="/picture/Help Tutorial (1).png" alt="Tutorial" class="image-placeholder" loading="lazy" decoding="async" />
          <img src="/picture/Help Tutorial (2).png" alt="Tutorial" class="image-placeholder" loading="lazy" decoding="async" />
          <img src="/picture/Help Tutorial (3).png" alt="Tutorial" class="image-placeholder" loading="lazy" decoding="async" />
        </template>
        <div v-else class="image-loading-placeholder flex flex-center">
          <q-spinner-gears size="32px" color="primary" />
        </div>
      </q-card-section>

      <q-card-section>
        <div id="sigs"></div>
        <h5>2.1 SIGS (Spray-induced gene silencing)</h5>
        <p>SIGS directly delivers RNA-based pesticides onto plant surfaces.</p>
      </q-card-section>

      <q-card-section>
        <div id="higs"></div>
        <h5>2.2 HIGS (Host-induced gene silencing)</h5>
        <p>HIGS transfers dsRNA into host plants to express pest-targeting dsRNA.</p>
      </q-card-section>

      <q-card-section>
        <div id="migs"></div>
        <h5>2.3 MIGS (Microbial-induced gene silencing)</h5>
        <p>MIGS uses engineered microorganisms as RNA delivery systems.</p>
      </q-card-section>

      <q-card-section>
        <div id="vigs"></div>
        <h5>2.4 VIGS (Virus-induced gene silencing)</h5>
        <p>VIGS is based on engineered viral vectors for RNA delivery.</p>
      </q-card-section>

      <q-card-section>
        <div id="others"></div>
        <h5>2.5 Others application methods</h5>
        <p>Other application methods include injection, feeding, and soaking.</p>
      </q-card-section>

      <q-card-section>
        <div id="resources"></div>
        <h5>2.6 Related Resources</h5>
        <p>Users can find recent and classic papers in related resources sections on the main pages.</p>
      </q-card-section>

      <q-card-section ref="searchSectionRef">
        <div id="search"></div>
        <h5>2.7 Search</h5>
        <div class="text-subtitle2">Users can search for required data through different filters.</div>
        <q-card-section>
          <p>1. How do I search for information based on pest orders?</p>
          <p>Method 1: Select Pest Order from the dropdown next to the search bar and enter the target pest.</p>
          <template v-if="searchReady">
            <img src="/picture/HelpSearch (1).png" alt="Tutorial" class="image-placeholder" loading="lazy" decoding="async" />
          </template>
          <p>Method 2: Use the Pest Order column header filter in the data table on any subpage.</p>
        </q-card-section>
        <template v-if="searchReady">
          <img src="/picture/HelpSearch (2).png" alt="Tutorial" class="image-placeholder" loading="lazy" decoding="async" />
          <img src="/picture/HelpSearch (3).png" alt="Tutorial" class="image-Verticalplaceholder" loading="lazy" decoding="async" />
        </template>
        <div v-else class="image-loading-placeholder flex flex-center">
          <q-spinner-gears size="32px" color="primary" />
        </div>
        <q-card-section>
          <p>2. How do I search for information about specific target genes?</p>
          <p>Select Target Gene in the search filter and enter the gene name.</p>
        </q-card-section>
        <q-card-section>
          <p>3. How to select efficient RNAi data?</p>
          <p>Select Efficiency and use "High" as the query value.</p>
        </q-card-section>
      </q-card-section>

      <q-card-section>
        <div id="faq"></div>
        <h5>2.8 FAQ</h5>
        <p>1. How can I submit new RNA pesticide data? We welcome submissions by email.</p>
        <p>2. How often is the database updated? The database is updated monthly and major findings are added as soon as possible.</p>
        <p>3. Can I export specific data? Yes, use the Download button to export search results.</p>
      </q-card-section>
    </q-card>

    <q-card flat bordered class="my-card text-left">
      <q-card-section>
        <div id="news"></div>
        <h4>3. Updates and News</h4>
        <p>2025-4-9: Started to build RNA pesticide database and collect RNAi articles related to agricultural pests.</p>
        <p>2025-4-23: Completed SIGS data collation and initial construction of the webpage framework.</p>
        <p>2025-5-7: Completed HIGS data collation and construction of the HOME page.</p>
        <p>2025-5-21: Integrate MIGS and VIGS datasets and establish a standardized data format.</p>
        <p>2025-6-4: Completed OTHERS data collation and construction of the ABOUT page.</p>
        <p>2025-6-18: Added Search and Download functions, and designed illustrations such as statistical data and schematic diagrams.</p>
        <p>2025-6-30: The website interface optimization has been completed and the RNA pesticide database is launched.</p>
      </q-card-section>
    </q-card>
  </div>
</template>

<script>
import { defineComponent, ref, onMounted, onBeforeUnmount } from 'vue'

export default defineComponent({
  name: 'RNAPesticideHelpPage',
  setup() {
    const processingSectionRef = ref(null)
    const tutorialSectionRef = ref(null)
    const searchSectionRef = ref(null)
    const processingReady = ref(false)
    const tutorialReady = ref(false)
    const searchReady = ref(false)
    const observers = []

    const observeOnce = (targetRef, readyRef) => {
      if (!targetRef.value) return

      if (typeof IntersectionObserver === 'undefined') {
        readyRef.value = true
        return
      }

      const observer = new IntersectionObserver((entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          readyRef.value = true
          observer.disconnect()
        }
      }, { rootMargin: '200px 0px' })

      observer.observe(targetRef.value)
      observers.push(observer)
    }

    const scrollTo = (id) => {
      const el = document.getElementById(id)
      if (el) {
        el.scrollIntoView({ behavior: 'smooth' })
      }
    }

    onMounted(() => {
      observeOnce(processingSectionRef, processingReady)
      observeOnce(tutorialSectionRef, tutorialReady)
      observeOnce(searchSectionRef, searchReady)
    })

    onBeforeUnmount(() => {
      observers.forEach((observer) => observer.disconnect())
      observers.length = 0
    })

    return {
      processingSectionRef,
      tutorialSectionRef,
      searchSectionRef,
      processingReady,
      tutorialReady,
      searchReady,
      scrollTo,
    }
  },
})
</script>

<style scoped>
.my-card {
  margin-top: 20px;
  margin-bottom: 20px;
  width: 80%;
  margin-left: auto;
  margin-right: auto;
  box-shadow: 0 2px 5px rgba(0, 0, 0, 0.1);
}

h2,
h3,
h4,
h5 {
  color: #086ed4;
  margin-bottom: 20px;
  margin-left: 30px;
  margin-right: 30px;
}

h3 {
  border-bottom: 2px solid #889aa8;
  padding-bottom: 10px;
}

p {
  margin-left: 30px;
  margin-right: 30px;
  font-size: 16px;
  line-height: 1.6;
}

em {
  font-style: italic;
  color: #086ed4;
}

.image-placeholder {
  max-width: 90%;
  display: block;
  margin: 20px auto;
  border: 1px solid #ddd;
  border-radius: 4px;
}

.image-Verticalplaceholder {
  max-width: 50%;
  display: block;
  margin: 20px auto;
  border: 1px solid #ddd;
  border-radius: 4px;
}

.image-loading-placeholder {
  min-height: 240px;
  margin: 20px auto;
  border: 1px dashed #d8e3f0;
  border-radius: 4px;
  background: #f8fbff;
}

.text-left {
  text-align: left;
}

@media (max-width: 768px) {
  .my-card {
    width: 95%;
  }

  h2,
  h3,
  h4,
  p {
    margin-left: 15px;
    margin-right: 15px;
  }
}
</style>
