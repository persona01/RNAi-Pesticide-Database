<template>
  <q-page class="help-page">
    <section class="help-hero">
      <div>
        <div class="eyebrow">Help Center</div>
        <h1>RNA Pesticide Database User Guide</h1>
        <p>
          This guide introduces the RNA Pesticide Database, explains how the data are
          organized across SIGS, HIGS, MIGS, VIGS, and OTHERS, and shows how to browse,
          search, analyze, and download records. It is intended for researchers who want to
          move quickly from a biological question to traceable database evidence.
        </p>
      </div>
      <div class="support-card">
        <q-icon name="support_agent" size="34px" />
        <h2>Need data support?</h2>
        <p>
          For data corrections, new RNA pesticide records, or collaboration requests,
          please contact the database team at the address below.
        </p>
        <a href="mailto:fengf53@mail2.sysu.edu.cn">fengf53@mail2.sysu.edu.cn</a>
      </div>
    </section><main class="help-shell">
      <aside class="toc-panel">
        <div class="toc-title">Contents</div>
        <button
          v-for="item in tocItems"
          :key="item.id"
          class="toc-link"
          type="button"
          @click="scrollTo(item.id)"
        >
          {{ item.label }}
        </button>
      </aside>

      <div class="help-content">
        <section id="introduction" class="guide-section">
          <div class="section-heading">
            <q-icon name="info" size="26px" />
            <div>
              <div class="eyebrow">Introduction</div>
              <h2>Overview, data sources, citation, and contact</h2>
            </div>
          </div>
          <div class="content-card">
            <div v-for="section in introductionSections" :key="section.title" class="sub-section">
              <h5>{{ section.title }}</h5>
              <p>{{ section.body }}</p>
              <div v-if="section.images && section.images.length" class="help-image-group">
                <LazyImage
                  v-for="img in section.images"
                  :key="img.src"
                  :src="img.src"
                  :alt="img.alt"
                  class="help-image"
                  aspect-ratio="16 / 9"
                />
              </div>
            </div>
          </div>
        </section><section id="browse-tutorial" class="guide-section">
          <div class="section-heading">
            <q-icon name="table_view" size="26px" />
            <div>
              <div class="eyebrow">Browse Page User Tutorial</div>
              <h2>Use SIGS as the example for all browse pages</h2>
            </div>
          </div>
          <div class="content-card">
            <p>{{ browsePageIntro }}</p>
          </div>
          <div class="module-guide-grid">
            <article v-for="section in browseTutorials" :key="section.title" class="module-guide-card">
              <h3>{{ section.title }}</h3>
              <p>{{ section.body }}</p>
              <div v-if="section.images && section.images.length" class="help-image-group">
                <LazyImage
                  v-for="img in section.images"
                  :key="img.src"
                  :src="img.src"
                  :alt="img.alt"
                  class="help-image"
                  aspect-ratio="16 / 9"
                />
              </div>
            </article>
          </div>
        </section><section id="function-tutorial" class="guide-section">
          <div class="section-heading">
            <q-icon name="construction" size="26px" />
            <div>
              <div class="eyebrow">Function Module User Tutorial</div>
              <h2>Use BLAST, AI Reader, and AI Assistant</h2>
            </div>
          </div>
          <div class="module-guide-grid">
            <article v-for="section in functionTutorials" :key="section.title" class="module-guide-card">
              <h3>{{ section.title }}</h3>
              <p>{{ section.body }}</p>
              <div v-if="section.images && section.images.length" class="help-image-group">
                <LazyImage
                  v-for="img in section.images"
                  :key="img.src"
                  :src="img.src"
                  :alt="img.alt"
                  class="help-image"
                  aspect-ratio="16 / 9"
                />
              </div>
            </article>
          </div>
        </section><section id="search-download" class="guide-section">
          <div class="section-heading">
            <q-icon name="manage_search" size="26px" />
            <div>
              <div class="eyebrow">Search & Download</div>
              <h2>Search from different entry points and export data</h2>
            </div>
          </div>
          <div class="content-card">
            <div v-for="section in searchDownloadSections" :key="section.title" class="sub-section">
              <h5>{{ section.title }}</h5>
              <p>{{ section.body }}</p>
              <div v-if="section.images && section.images.length" class="help-image-group">
                <LazyImage
                  v-for="img in section.images"
                  :key="img.src"
                  :src="img.src"
                  :alt="img.alt"
                  class="help-image"
                  aspect-ratio="16 / 9"
                />
              </div>
            </div>
          </div>
        </section><section id="faq" class="guide-section">
          <div class="section-heading">
            <q-icon name="quiz" size="26px" />
            <div>
              <div class="eyebrow">FAQ</div>
              <h2>Common questions</h2>
            </div>
          </div>
          <q-list bordered separator class="faq-list">
            <q-expansion-item v-for="item in faqs" :key="item.question" :label="item.question">
              <div class="faq-answer">{{ item.answer }}</div>
            </q-expansion-item>
          </q-list>
        </section>

        <section id="news" class="guide-section news-section">
          <div class="section-heading">
            <q-icon name="newspaper" size="26px" />
            <div>
              <div class="eyebrow">Update & News</div>
              <h2>Database development milestones</h2>
            </div>
          </div>
          <ul class="news-list">
            <li v-for="item in newsItems" :key="item.date">
              <span class="news-date">{{ item.date }}</span>
              <span class="news-text">{{ item.text }}</span>
            </li>
          </ul>
        </section>
      </div>
    </main>
  </q-page>
</template>

<script setup>
import LazyImage from 'src/components/LazyImage.vue'
const tocItems = [
  { id: 'introduction', label: 'Introduction' },
  { id: 'browse-tutorial', label: 'Browse Page User Tutorial' },
  { id: 'function-tutorial', label: 'Function Module User Tutorial' },
  { id: 'search-download', label: 'Search & Download' },
  { id: 'faq', label: 'FAQ' },
  { id: 'news', label: 'Update & News' },
]
const introductionSections = [
  {
    title: '1.1 About RNA Pesticide Database',
    body:
      'This database focuses on the application of RNA interference (RNAi) in agricultural pest control and is the first comprehensive RNA pesticide database. It systematically catalogs RNA pesticide data across five delivery-based sections: SIGS, HIGS, MIGS, VIGS, and OTHERS, covering pests, target genes, and RNAi efficacy information.',
  },
  {
    title: '1.2 Data processing',
    body:
      'Publications were collected from PubMed and Web of Science using RNA pesticide retrieval terms, duplicate and irrelevant studies were removed, and the extracted research data were categorized by mode of action into SIGS, HIGS, MIGS, VIGS, and OTHERS.',
    images: [
      { src: '/picture/help/optimized/help-intro-data-processing.webp', alt: 'Data processing workflow for RNA pesticide database' },
    ],
  },
  {
    title: '1.3 How to cite RNA Pesticide Database',
    body: 'The manuscript is currently under submission.',
  },
  {
    title: '1.4 How to contact us',
    body:
      'For any inquiries or concerns regarding RNA Pesticide Database, please contact fengf53@mail2.sysu.edu.cn.',
  },
]

const browsePageIntro =
  'All browse pages follow the same layout and interaction logic. The SIGS page is used as the example below because it illustrates the shared table workflow used by the other modules.'

const browseTutorials = [
  {
    title: '2.1 SIGS (spray-induced gene silencing)',
    body:
      'Users can open the SIGS page from the BROWSE menu. The page displays RNA pesticide records based on the SIGS mechanism, mainly including Target pest, RNA pesticide, Target gene, Experimental condition, RNAi effect, and Reference. Users can show or hide table columns, click detail to view complete entry information, use search and filtering tools, and review statistical visualizations related to the SIGS dataset.',
    images: [
      { src: '/picture/help/optimized/help-browse-sigs-filters.webp', alt: 'SIGS page column filters' },
      { src: '/picture/help/optimized/help-browse-sigs-detail.webp', alt: 'SIGS entry detail view' },
    ],
  },
]

const functionTutorials = [
  {
    title: '3.1 Blast',
    body:
      'Open the Blast page from the top navigation bar, enter the nucleotide sequence of interest, select the target dataset and parameters, run the alignment, and review the returned results. Result entries can be opened to inspect the corresponding detail page.',
    images: [
      { src: '/picture/help/optimized/help-func-blast-input.webp', alt: 'BLAST sequence input interface' },
      { src: '/picture/help/optimized/help-func-blast-result.webp', alt: 'BLAST alignment results' },
    ],
  },
  {
    title: '3.2 AI Reader',
    body:
      'AI Reader is an AI-assisted reading tool that extracts RNA pesticide-related information from uploaded papers. Users can open the page from the top navigation bar, upload a paper or drag a document into the upload window, and then review the structured extraction results after processing.',
    images: [
      { src: '/picture/help/optimized/help-func-ai-reader-upload.webp', alt: 'AI Reader paper upload interface' },
      { src: '/picture/help/optimized/help-func-ai-reader-result.webp', alt: 'AI Reader extraction results' },
    ],
  },
  {
    title: '3.3 AI Assistant',
    body:
      'AI Assistant is an AI-powered helper for the RNA pesticide database. It can answer conceptual questions about RNA pesticides, handle database retrieval requests, and assist with comparative or summary-style analysis queries so users can explore the database more efficiently.',
    images: [
      { src: '/picture/help/optimized/help-func-ai-assistant-entry.webp', alt: 'AI Assistant entry point' },
      { src: '/picture/help/optimized/help-func-ai-assistant-chat.webp', alt: 'AI Assistant chat interface' },
    ],
  },
]

const searchDownloadSections = [
  {
    title: '4.1 Search via the homepage search bar',
    body:
      'Users can enter keywords in the homepage search bar and select a search scope from the drop-down menu on the left side. The search results can be further refined using column header filters.',
    images: [
      { src: '/picture/help/optimized/help-search-home-input.webp', alt: 'Homepage search bar' },
      { src: '/picture/help/optimized/help-search-home-results.webp', alt: 'Homepage search results' },
    ],
  },
  {
    title: '4.2 Search and filter via subpage search bars',
    body:
      'Each dataset page provides its own search bar and column filtering functions, allowing precise retrieval and targeted screening within the corresponding module.',
    images: [
      { src: '/picture/help/optimized/help-search-subpage-filter.webp', alt: 'Subpage search and filter' },
      { src: '/picture/help/optimized/help-search-subpage-filter-2.webp', alt: 'Subpage column filtering' },
    ],
  },
  {
    title: '4.3 Data download',
    body:
      'Partial data can be exported by clicking the Download button below the dataset on the current page. Full dataset downloads are available on the Download page, where CSV, XLSX, and ZIP formats are supported.',
    images: [
      { src: '/picture/help/optimized/help-download-partial.webp', alt: 'Partial data download button' },
      { src: '/picture/help/optimized/help-download-full.webp', alt: 'Full dataset download page' },
      { src: '/picture/help/optimized/help-download-full-2.webp', alt: 'Download format options' },
    ],
  },
]

const faqs = [
  {
    question: 'What does the Timeline page show?',
    answer: 'The Timeline page showcases historical milestone events in RNA pesticides, including the discovery and elucidation of the RNAi mechanism, the first commercial RNA pesticides based on HIGS and SIGS, and the attitudes and policies of various countries toward RNA pesticides.',
  },
  {
    question: 'How can I submit new RNA pesticide data to the database?',
    answer: 'We welcome researchers to submit their latest research data. You can submit data to us via email.',
  },
  {
    question: 'How often is the database updated?',
    answer: 'The database is expected to be updated every 2闂? years. Each update includes newly published paper data and progressively expands the coverage and adds new utility tools.',
  },
  {
    question: 'Can I export specific data from the database?',
    answer: 'Yes. Users can search for information of interest and export the search results in CSV format by clicking the Download button.',
  },
  {
    question: 'Can AI Reader extract information from any research paper?',
    answer: 'Currently, AI Reader only supports extracting information about RNA pesticides from papers in the RNA pesticide field. It does not yet support extracting information from papers in other research domains.',
  },
  {
    question: 'What types of questions can AI Assistant answer?',
    answer: 'AI Assistant is an AI-powered intelligent assistant designed for the RNA pesticide database, capable of answering various types of questions. Examples: conceptual questions like "What is SIGS?", retrieval requests like "Show records targeting Helicoverpa armigera", and comprehensive analysis queries such as "Which target genes are most frequently studied?".',
  },
]

const newsItems = [
  { date: '2025-02-22', text: 'Started to collect RNAi articles related to agricultural pests.' },
  { date: '2025-06-30', text: 'Completed initial construction of the database webpage framework.' },
  { date: '2025-08-18', text: 'Added search, filtering, BLAST, and download functions.' },
  { date: '2025-09-30', text: 'Completed optimization of website interface.' },
  { date: '2025-12-31', text: 'Completed all data collation from RNAi articles.' },
  { date: '2026-04-15', text: 'Added AI Reader and AI Assistant functions.' },
]

const scrollTo = (id) => {
  document.getElementById(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}
</script>

<style scoped>
.help-page {
  min-height: 100vh;
  background: linear-gradient(180deg, #f8faf7 0%, #f3f6f2 100%);
  color: #111827;
}

.help-hero {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 340px;
  gap: 28px;
  max-width: 1240px;
  margin: 0 auto;
  padding: 52px 32px 28px;
}

.eyebrow {
  color: #2e7d32;
  font-size: 0.78rem;
  font-weight: 700;
  letter-spacing: 0.12em;
  text-transform: uppercase;
}

h1,
h2,
h3,
p {
  margin: 0;
}

h1 {
  max-width: 820px;
  margin-top: 10px;
  color: #111827;
  font-size: clamp(2.1rem, 3.7vw, 3.8rem);
  line-height: 1.08;
}

.help-hero p {
  max-width: 760px;
  margin-top: 18px;
  color: #4b5563;
  font-size: 1.06rem;
  line-height: 1.75;
}

.support-card,
.toc-panel,
.guide-section,
.workflow-card,
.module-guide-card,
.tool-item,
.content-card {
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.96);
  box-shadow: 0 14px 34px rgba(17, 24, 39, 0.06);
}

.support-card {
  align-self: stretch;
  padding: 24px;
}

.support-card .q-icon {
  color: #1b5e20;
}

.support-card h2 {
  margin-top: 14px;
  font-size: 1.2rem;
}

.support-card a {
  display: inline-block;
  margin-top: 14px;
  color: #1b5e20;
  font-weight: 700;
  text-decoration: none;
}

.help-shell {
  display: grid;
  grid-template-columns: 260px minmax(0, 1fr);
  gap: 24px;
  max-width: 1240px;
  margin: 0 auto;
  padding: 18px 32px 56px;
}

.toc-panel {
  position: sticky;
  top: 20px;
  align-self: start;
  padding: 16px;
}

.toc-title {
  margin-bottom: 10px;
  color: #111827;
  font-weight: 800;
}

.toc-link {
  display: block;
  width: 100%;
  min-height: 40px;
  padding: 9px 10px;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: #4b5563;
  cursor: pointer;
  font: inherit;
  font-size: 0.94rem;
  text-align: left;
}

.toc-link:hover {
  background: #e8f5e9;
  color: #1b5e20;
}

.help-content {
  display: grid;
  gap: 22px;
}

.guide-section {
  scroll-margin-top: 24px;
  padding: 24px;
}

.section-heading {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 18px;
  color: #1b5e20;
}

.section-heading h2 {
  margin-top: 4px;
  color: #111827;
  font-size: clamp(1.35rem, 2vw, 1.85rem);
}

.workflow-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px;
}

.module-guide-grid {
  display: grid;
  grid-template-columns: 1fr;
  gap: 14px;
}

.workflow-card,
.module-guide-card,
.content-card {
  padding: 20px;
}

.workflow-card .q-icon {
  color: #1b5e20;
  margin-bottom: 12px;
}

.workflow-card h3,
.module-guide-card h3,
.tool-item h3,
.step-list h3 {
  color: #111827;
  font-size: 1.03rem;
}

.workflow-card p,
.module-guide-card p,
.tool-item p,
.content-card p,
.step-list p,
.faq-answer {
  margin-top: 8px;
  color: #4b5563;
  font-size: 0.97rem;
  line-height: 1.7;
}

.step-list {
  display: grid;
  gap: 14px;
  margin: 0;
  padding-left: 22px;
}

.step-list li {
  padding-left: 6px;
}

.example-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
  margin-top: 18px;
}

.example-item {
  border: 1px solid #dceadd;
  border-radius: 8px;
  background: #f8fbf8;
  padding: 12px;
}

.example-label {
  color: #6b7280;
  font-size: 0.82rem;
}

.example-query {
  margin-top: 4px;
  color: #1b5e20;
  font-weight: 800;
}

.module-subtitle {
  color: #2e7d32 !important;
  font-weight: 700;
}

.tool-list {
  display: grid;
  gap: 12px;
}

.tool-item {
  display: flex;
  gap: 14px;
  padding: 18px;
}

.tool-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 42px;
  height: 42px;
  flex: 0 0 42px;
  border-radius: 8px;
  background: #e8f5e9;
  color: #1b5e20;
}

.plain-list {
  margin: 0;
  padding-left: 20px;
  color: #4b5563;
  line-height: 1.85;
}

.faq-list {
  border-radius: 8px;
  overflow: hidden;
  background: #ffffff;
}

.faq-answer {
  padding: 0 16px 18px;
}

.news-section {
  background: #fbfdfb;
}

.news-list {
  list-style: none;
  margin: 0;
  padding: 0;
  border-left: 3px solid #2e7d32;
}

.news-list li {
  display: flex;
  align-items: baseline;
  gap: 16px;
  padding: 12px 0 12px 18px;
  border-bottom: 1px solid #f0f0f0;
}

.news-list li:last-child {
  border-bottom: none;
}

.news-date {
  flex: 0 0 110px;
  color: #2e7d32;
  font-weight: 700;
  font-size: 0.9rem;
  white-space: nowrap;
}

.news-text {
  color: #4b5563;
  font-size: 0.97rem;
  line-height: 1.6;
}
@media (max-width: 1024px) {
  .help-hero,
  .help-shell {
    grid-template-columns: 1fr;
  }

  .toc-panel {
    position: static;
  }
}

@media (max-width: 720px) {
  .help-hero,
  .help-shell {
    padding-left: 18px;
    padding-right: 18px;
  }

  .workflow-grid,
  .module-guide-grid,
  .example-grid {
    grid-template-columns: 1fr;
  }

  .tool-item {
    flex-direction: column;
  }
}

.help-image-group {
  display: flex;
  flex-direction: column;
  gap: 12px;
  margin-top: 14px;
}

.help-image {
  width: 100%;
  height: auto;
  aspect-ratio: 16 / 9;
  object-fit: contain;
  border: 1px solid #e5e7eb;
  border-radius: 6px;
  background: #fafafa;
}

</style>
