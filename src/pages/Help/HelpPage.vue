<template>
  <q-page class="help-page">
    <section class="help-hero">
      <div>
        <div class="eyebrow">Help Center</div>
        <h1>Use the RNAi pesticide database with confidence</h1>
        <p>
          This guide explains the live database modules, search workflow, export tools,
          BLAST search, AI Assistant, and AI_article_search. It is written for researchers who
          need to move quickly from a biological question to traceable database evidence.
        </p>
      </div>
      <div class="support-card">
        <q-icon name="support_agent" size="34px" />
        <h2>Need data support?</h2>
        <p>
          Send data corrections, new RNA pesticide records, or collaboration requests to
          the database team.
        </p>
        <a href="mailto:fengf53@mail2.sysu.edu.cn">fengf53@mail2.sysu.edu.cn</a>
      </div>
    </section>

    <main class="help-shell">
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
        <section id="start" class="guide-section">
          <div class="section-heading">
            <q-icon name="rocket_launch" size="26px" />
            <div>
              <div class="eyebrow">Start Here</div>
              <h2>Choose the right entry point</h2>
            </div>
          </div>
          <div class="workflow-grid">
            <article v-for="entry in entryPoints" :key="entry.title" class="workflow-card">
              <q-icon :name="entry.icon" size="24px" />
              <h3>{{ entry.title }}</h3>
              <p>{{ entry.description }}</p>
            </article>
          </div>
        </section>

        <section id="browse" class="guide-section">
          <div class="section-heading">
            <q-icon name="table_view" size="26px" />
            <div>
              <div class="eyebrow">Browse</div>
              <h2>Work with the data tables</h2>
            </div>
          </div>
          <ol class="step-list">
            <li v-for="step in browseSteps" :key="step.title">
              <h3>{{ step.title }}</h3>
              <p>{{ step.description }}</p>
            </li>
          </ol>
        </section>

        <section id="search" class="guide-section">
          <div class="section-heading">
            <q-icon name="manage_search" size="26px" />
            <div>
              <div class="eyebrow">Search</div>
              <h2>Find records by biological or experimental fields</h2>
            </div>
          </div>
          <div class="content-card">
            <p>
              Use the search input for broad keyword retrieval, then narrow results with
              locked columns and table filters. Common searches include pest order,
              target pest, target gene, gene type, RNA type, application method, dosage,
              phenotype, knockdown efficiency, PMID, DOI, or reference title.
            </p>
            <div class="example-grid">
              <div v-for="example in searchExamples" :key="example.query" class="example-item">
                <div class="example-label">{{ example.label }}</div>
                <div class="example-query">{{ example.query }}</div>
              </div>
            </div>
          </div>
        </section>

        <section id="modules" class="guide-section">
          <div class="section-heading">
            <q-icon name="account_tree" size="26px" />
            <div>
              <div class="eyebrow">Modules</div>
              <h2>Understand each database section</h2>
            </div>
          </div>
          <div class="module-guide-grid">
            <article v-for="module in modules" :key="module.title" class="module-guide-card">
              <h3>{{ module.title }}</h3>
              <p class="module-subtitle">{{ module.subtitle }}</p>
              <p>{{ module.help }}</p>
            </article>
          </div>
        </section>

        <section id="tools" class="guide-section">
          <div class="section-heading">
            <q-icon name="construction" size="26px" />
            <div>
              <div class="eyebrow">Tools</div>
              <h2>Use BLAST, AI Assistant, AI_article_search, and export</h2>
            </div>
          </div>
          <div class="tool-list">
            <article v-for="tool in tools" :key="tool.title" class="tool-item">
              <div class="tool-icon">
                <q-icon :name="tool.icon" size="22px" />
              </div>
              <div>
                <h3>{{ tool.title }}</h3>
                <p>{{ tool.description }}</p>
              </div>
            </article>
          </div>
        </section>

        <section id="quality" class="guide-section">
          <div class="section-heading">
            <q-icon name="fact_check" size="26px" />
            <div>
              <div class="eyebrow">Interpretation</div>
              <h2>Read results carefully</h2>
            </div>
          </div>
          <div class="content-card">
            <ul class="plain-list">
              <li>Check the source reference before treating a record as experimental evidence.</li>
              <li>Compare knockdown efficiency together with phenotype, duration, RNA length, GC content, and application method.</li>
              <li>Use the detail page when a row contains long sequence, DOI, reference, or note fields that are truncated in the table.</li>
              <li>When the AI Assistant opens filtered browser results, treat them as navigation support and verify the table rows directly.</li>
            </ul>
          </div>
        </section>

        <section id="faq" class="guide-section">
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
const tocItems = [
  { id: 'start', label: 'Start here' },
  { id: 'browse', label: 'Browse tables' },
  { id: 'search', label: 'Search workflow' },
  { id: 'modules', label: 'Database modules' },
  { id: 'tools', label: 'Tools and export' },
  { id: 'quality', label: 'Interpret results' },
  { id: 'faq', label: 'FAQ' },
  { id: 'news', label: 'Update & News' },
]

const entryPoints = [
  {
    title: 'Browse by RNAi method',
    icon: 'view_list',
    description: 'Open SIGS, HIGS, MIGS, VIGS, or other methods when you already know the experimental delivery route.',
  },
  {
    title: 'Search by biological entity',
    icon: 'search',
    description: 'Search a pest, pest order, target gene, gene type, or reference term, then refine with column filters.',
  },
  {
    title: 'Ask the AI Assistant',
    icon: 'smart_toy',
    description: 'Use natural language for cross-table questions, then open the suggested filtered result pages for verification.',
  },
  {
    title: 'Analyze a paper',
    icon: 'article',
    description: 'Upload a PDF to AI_article_search when you want structured article evidence extraction from literature.',
  },
]

const browseSteps = [
  {
    title: 'Open a data module',
    description: 'Use the navigation menu to open SIGS, HIGS, MIGS, VIGS, or other methods. Each module uses the same table interaction pattern.',
  },
  {
    title: 'Select visible columns',
    description: 'Use the column selector to show only the fields needed for your review. Lock a column when you want search terms to apply to that field.',
  },
  {
    title: 'Filter and sort rows',
    description: 'Use table header filters for controlled fields such as pest order, RNA type, knockdown efficiency, and other available facets.',
  },
  {
    title: 'Open details',
    description: 'Click Detail to inspect full row context, including sequence content, references, DOI links, and long notes.',
  },
]

const searchExamples = [
  { label: 'Pest order', query: 'Lepidoptera' },
  { label: 'Target pest', query: 'Spodoptera frugiperda' },
  { label: 'Target gene', query: 'V-ATPase' },
  { label: 'Efficiency', query: 'High' },
  { label: 'Reference', query: 'PMID or DOI' },
  { label: 'Method', query: 'feeding, injection, spray, soaking' },
]

const modules = [
  {
    title: 'SIGS',
    subtitle: 'Spray-Induced Gene Silencing',
    help: 'Use this section for externally applied RNA pesticides. Pay attention to delivery material, dosage, feeding material, LC50, and reported efficacy.',
  },
  {
    title: 'HIGS',
    subtitle: 'Host-Induced Gene Silencing',
    help: 'Use this section for transgenic plant-mediated RNAi. Compare transgenic plant, transformation method, expression system, vector, and target gene.',
  },
  {
    title: 'MIGS',
    subtitle: 'Microbe-Induced Gene Silencing',
    help: 'Use this section for microorganism-based RNA delivery. Review microbe category, vector, yield, target pest, and phenotype outcome together.',
  },
  {
    title: 'VIGS',
    subtitle: 'Virus-Induced Gene Silencing',
    help: 'Use this section for viral-vector RNA delivery records. Focus on virus, vector, pest host, target gene, and silencing phenotype.',
  },
  {
    title: 'OTHERS',
    subtitle: 'Other RNAi application methods',
    help: 'Use this section for injection, soaking, feeding, and additional experimental routes that help identify or validate candidate genes.',
  },
]

const tools = [
  {
    title: 'BLAST Search',
    icon: 'saved_search',
    description: 'Paste a sequence to search for similar candidate genes and support homology screening before target validation.',
  },
  {
    title: 'AI Assistant',
    icon: 'smart_toy',
    description: 'Ask questions about the database in natural language. The assistant can return structured answers and open relevant filtered table views.',
  },
  {
    title: 'AI_article_search',
    icon: 'plagiarism',
    description: 'Upload an RNAi-related paper to extract structured article evidence and review the extracted rows.',
  },
  {
    title: 'Download',
    icon: 'download',
    description: 'Export filtered table results as CSV or XLSX so records can be reused in local analysis and reporting workflows.',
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
    answer: 'The database is expected to be updated every 2¨C3 years. Each update includes newly published paper data and progressively expands the coverage and adds new utility tools.',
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

.workflow-grid,
.module-guide-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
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
</style>
