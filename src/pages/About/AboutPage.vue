<template>
  <q-page class="about-page">
    <section class="about-hero">
      <div class="hero-copy">
        <div class="eyebrow">RNAi-based Pesticide Database</div>
        <h1>Structured RNA pesticide evidence for agricultural pest research</h1>
        <p>
          The database brings together curated RNA interference records, target genes,
          pest species, delivery methods, sequence evidence, experimental outcomes, and
          literature references for researchers working on RNA-based pest control.
        </p>
      </div>
      <div class="hero-metrics" aria-label="Current database status">
        <div v-for="metric in metrics" :key="metric.label" class="metric-tile">
          <div class="metric-value">{{ metric.value }}</div>
          <div class="metric-label">{{ metric.label }}</div>
          <div class="metric-note">{{ metric.note }}</div>
        </div>
      </div>
    </section>

    <main class="page-shell">
      <section class="section-block">
        <div class="section-heading">
          <q-icon name="hub" size="28px" />
          <div>
            <div class="eyebrow">Overview</div>
            <h2>What the platform contains</h2>
          </div>
        </div>
        <div class="content-grid two-columns">
          <article class="text-panel">
            <h3>Curated experimental records</h3>
            <p>
              Each record is organized around the core biological and experimental
              variables needed to evaluate an RNAi pesticide candidate: target pest,
              pest order, target gene, gene type, RNA type, sequence, RNA length, GC
              content, knockdown efficiency, phenotype, application method, duration,
              and source reference.
            </p>
          </article>
          <article class="text-panel">
            <h3>Operational research tools</h3>
            <p>
              The running site includes searchable data browsers, detail pages, CSV/XLSX
              export, BLAST sequence search, AI-assisted database querying, and
              AI_article_search that extracts structured article evidence from papers.
            </p>
          </article>
        </div>
      </section>

      <section class="section-block">
        <div class="section-heading">
          <q-icon name="view_module" size="28px" />
          <div>
            <div class="eyebrow">Data Modules</div>
            <h2>Database structure</h2>
          </div>
        </div>
        <div class="module-grid">
          <article v-for="module in modules" :key="module.title" class="module-card">
            <div class="module-icon">
              <q-icon :name="module.icon" size="22px" />
            </div>
            <div>
              <h3>{{ module.title }}</h3>
              <p class="module-subtitle">{{ module.subtitle }}</p>
              <p>{{ module.description }}</p>
            </div>
          </article>
        </div>
      </section>

      <section class="section-block">
        <div class="section-heading">
          <q-icon name="schema" size="28px" />
          <div>
            <div class="eyebrow">Data Model</div>
            <h2>How records are normalized</h2>
          </div>
        </div>
        <div class="field-groups">
          <article v-for="group in fieldGroups" :key="group.title" class="field-group">
            <h3>{{ group.title }}</h3>
            <div class="chip-row">
              <span v-for="field in group.fields" :key="field" class="field-chip">
                {{ field }}
              </span>
            </div>
          </article>
        </div>
      </section>

      <section class="section-block">
        <div class="section-heading">
          <q-icon name="flag" size="28px" />
          <div>
            <div class="eyebrow">Mission</div>
            <h2>Why this database exists</h2>
          </div>
        </div>
        <div class="mission-list">
          <article v-for="item in missionItems" :key="item.title" class="mission-item">
            <q-icon :name="item.icon" size="24px" />
            <div>
              <h3>{{ item.title }}</h3>
              <p>{{ item.description }}</p>
            </div>
          </article>
        </div>
      </section>

      <section class="section-block">
        <div class="section-heading">
          <q-icon name="groups" size="28px" />
          <div>
            <div class="eyebrow">Team</div>
            <h2>Research team and contact</h2>
          </div>
        </div>
        <div class="team-grid">
          <article v-for="member in teamMembers" :key="member.name" class="text-panel researcher-card">
            <div class="researcher-icon">
              <q-icon name="person" size="24px" />
            </div>
            <h3>{{ member.name }}</h3>
            <p class="researcher-role">{{ member.role }}</p>
            <p>{{ member.affiliation }}</p>
            <div class="researcher-meta">
              <a :href="`mailto:${member.email}`">
                <q-icon name="mail" size="18px" />
                {{ member.email }}
              </a>
              <a v-if="member.phone" :href="member.phoneHref">
                <q-icon name="phone" size="18px" />
                {{ member.phone }}
              </a>
            </div>
            <div class="researcher-focus-list">
              <span v-for="focus in member.focus" :key="focus" class="field-chip">
                {{ focus }}
              </span>
            </div>
          </article>
          <article class="text-panel contact-panel">
            <h3>Contact</h3>
            <p>For data submissions, corrections, collaborations, or technical feedback:</p>
            <a href="mailto:fengf53@mail2.sysu.edu.cn">fengf53@mail2.sysu.edu.cn</a>
            <a href="mailto:caoxh7@mail2.sysu.edu.cn">caoxh7@mail2.sysu.edu.cn</a>
            <a href="mailto:398903923@qq.com">398903923@qq.com</a>
          </article>
        </div>
      </section>

    </main>
  </q-page>
</template>

<script setup>
const metrics = [
  { value: '7,329+', label: 'running records', note: 'SIGS, HIGS, MIGS, and Others tables in current status' },
  { value: '5', label: 'RNAi method views', note: 'SIGS, HIGS, MIGS, VIGS, and OTHERS' },
  { value: '76+', label: 'pest species', note: 'coverage across major agricultural pest groups' },
  { value: 'CSV/XLSX', label: 'export formats', note: 'download filtered search results for reuse' },
]

const modules = [
  {
    title: 'SIGS',
    subtitle: 'Spray-Induced Gene Silencing',
    icon: 'water_drop',
    description: 'Records for externally delivered RNA pesticides, including delivery material, feeding material, dosage, LC50, target gene, and efficacy evidence.',
  },
  {
    title: 'HIGS',
    subtitle: 'Host-Induced Gene Silencing',
    icon: 'grass',
    description: 'Records for host plants engineered to express pest-targeting RNA, including transgenic plant, transformation method, expression system, vector, and transgenic site.',
  },
  {
    title: 'MIGS',
    subtitle: 'Microbe-Induced Gene Silencing',
    icon: 'biotech',
    description: 'Records for microbial RNA delivery systems, including microbe, microbe category, vector, yield, and the linked RNAi outcome.',
  },
  {
    title: 'VIGS',
    subtitle: 'Virus-Induced Gene Silencing',
    icon: 'coronavirus',
    description: 'Records for viral-vector RNA delivery, including virus, vector, target pest, target gene, and silencing outcome fields.',
  },
  {
    title: 'OTHERS',
    subtitle: 'Other RNAi application methods',
    icon: 'travel_explore',
    description: 'Records covering injection, feeding, soaking, and other experimental routes that support target discovery and candidate prioritization.',
  },
  {
    title: 'Tools',
    subtitle: 'BLAST, AI Assistant, AI_article_search',
    icon: 'auto_awesome',
    description: 'Sequence similarity search, natural-language database querying, structured result navigation, and paper-to-table AI_article_search.',
  },
]

const fieldGroups = [
  {
    title: 'Biological context',
    fields: ['Target Pest', 'Pest Order', 'Developmental Stage', 'Taxonomy ID', 'Target Gene', 'Gene Type', 'Gene Function'],
  },
  {
    title: 'RNA design',
    fields: ['RNA Type', 'RNA Sequence', 'RNA Length', 'GC Content', 'Accession'],
  },
  {
    title: 'Experimental outcome',
    fields: ['Knockdown Efficiency', 'Phenotype', 'Phenotypic Result', 'Relative mRNA Level', 'Duration', 'Environment'],
  },
  {
    title: 'Evidence source',
    fields: ['Reference', 'DOI', 'PMID links', 'Notes'],
  },
]

const missionItems = [
  {
    icon: 'dataset',
    title: 'Make RNAi pesticide evidence searchable',
    description: 'Standardize heterogeneous literature data into comparable fields for fast retrieval and review.',
  },
  {
    icon: 'insights',
    title: 'Support candidate prioritization',
    description: 'Help users compare pests, target genes, RNA features, application methods, and reported efficacy.',
  },
  {
    icon: 'verified',
    title: 'Improve research reuse',
    description: 'Keep source references attached to structured records so users can trace evidence back to the literature.',
  },
  {
    icon: 'eco',
    title: 'Advance sustainable pest management',
    description: 'Provide an evidence base for targeted, sequence-guided pest control strategies.',
  },
]

const teamMembers = [
  {
    name: 'Lingling Zheng',
    role: 'Lead Supervisor',
    affiliation: 'Professor and Vice Dean of the College of Agriculture and Biotechnology, Sun Yat-sen University',
    email: 'zhengll33@mail.sysu.edu.cn',
    focus: [
      'Functional genomics and bioinformatics',
      'Non-coding RNA regulatory networks and major diseases',
      'High-throughput sequencing data analysis and application',
    ],
  },
  {
    name: 'Yi-Han Xia',
    role: 'PhD',
    affiliation: 'Associate Professor, School of Agriculture and Biotechnology, Sun Yat-sen University, Shenzhen 518107, P. R. China',
    phone: '0086-18668467006',
    phoneHref: 'tel:+8618668467006',
    email: 'xiayh23@mail.sysu.edu.cn',
    focus: [
      'Insect chemical ecology',
      'Engineering and synthetic biology',
    ],
  },
]

</script>

<style scoped>
.about-page {
  min-height: 100vh;
  background: linear-gradient(180deg, #f8faf7 0%, #f3f6f2 100%);
  color: #111827;
}

.about-hero {
  display: grid;
  grid-template-columns: minmax(0, 1.15fr) minmax(320px, 0.85fr);
  gap: 32px;
  padding: 56px 32px 34px;
  max-width: 1240px;
  margin: 0 auto;
}

.hero-copy {
  align-self: center;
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
  font-size: clamp(2.2rem, 4vw, 4.1rem);
  line-height: 1.06;
}

.hero-copy p {
  max-width: 760px;
  margin-top: 20px;
  color: #4b5563;
  font-size: 1.08rem;
  line-height: 1.75;
}

.hero-metrics,
.module-grid,
.content-grid,
.field-groups,
.mission-list {
  display: grid;
  gap: 16px;
}

.hero-metrics {
  grid-template-columns: repeat(2, minmax(0, 1fr));
  align-content: center;
}

.metric-tile,
.text-panel,
.module-card,
.field-group,
.mission-item,
.image-request-block {
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.96);
  box-shadow: 0 14px 34px rgba(17, 24, 39, 0.06);
}

.metric-tile {
  padding: 20px;
}

.metric-value {
  color: #1b5e20;
  font-size: 2rem;
  font-weight: 800;
  line-height: 1;
}

.metric-label {
  margin-top: 10px;
  color: #111827;
  font-weight: 700;
}

.metric-note {
  margin-top: 6px;
  color: #6b7280;
  font-size: 0.9rem;
  line-height: 1.45;
}

.page-shell {
  max-width: 1240px;
  margin: 0 auto;
  padding: 18px 32px 56px;
}

.section-block {
  margin-top: 28px;
}

.section-heading {
  display: flex;
  align-items: center;
  gap: 14px;
  margin-bottom: 18px;
  color: #1b5e20;
}

.section-heading h2 {
  margin-top: 4px;
  color: #111827;
  font-size: clamp(1.45rem, 2vw, 2rem);
}

.two-columns {
  grid-template-columns: repeat(2, minmax(0, 1fr));
}

.team-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 16px;
}

.text-panel {
  padding: 24px;
}

.text-panel h3,
.module-card h3,
.field-group h3,
.mission-item h3 {
  color: #111827;
  font-size: 1.06rem;
  line-height: 1.35;
}

.text-panel p,
.module-card p,
.mission-item p {
  margin-top: 10px;
  color: #4b5563;
  font-size: 0.98rem;
  line-height: 1.7;
}

.module-grid {
  grid-template-columns: repeat(3, minmax(0, 1fr));
}

.module-card {
  display: flex;
  gap: 16px;
  padding: 22px;
}

.module-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 44px;
  height: 44px;
  flex: 0 0 44px;
  border-radius: 8px;
  background: #e8f5e9;
  color: #1b5e20;
}

.module-subtitle {
  color: #2e7d32 !important;
  font-weight: 700;
}

.field-groups {
  grid-template-columns: repeat(2, minmax(0, 1fr));
}

.field-group {
  padding: 22px;
}

.chip-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 14px;
}

.field-chip {
  display: inline-flex;
  align-items: center;
  min-height: 32px;
  padding: 6px 10px;
  border: 1px solid #d9e7da;
  border-radius: 999px;
  background: #f8fbf8;
  color: #38523b;
  font-size: 0.9rem;
  font-weight: 600;
}

.mission-list {
  grid-template-columns: repeat(4, minmax(0, 1fr));
}

.mission-item {
  padding: 22px;
}

.mission-item .q-icon {
  color: #1b5e20;
  margin-bottom: 12px;
}

.researcher-card {
  display: flex;
  flex-direction: column;
}

.researcher-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 44px;
  height: 44px;
  margin-bottom: 16px;
  border-radius: 8px;
  background: #e8f5e9;
  color: #1b5e20;
}

.researcher-role {
  color: #2e7d32 !important;
  font-weight: 800;
}

.researcher-meta {
  display: grid;
  gap: 8px;
  margin-top: 16px;
}

.researcher-meta a {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  width: fit-content;
  color: #1b5e20;
  font-weight: 700;
  line-height: 1.4;
  text-decoration: none;
}

.researcher-meta a:hover {
  text-decoration: underline;
  text-underline-offset: 4px;
}

.researcher-focus-list {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 16px;
}

.contact-panel a {
  display: block;
  width: fit-content;
  margin-top: 8px;
  color: #1b5e20;
  font-weight: 700;
  text-decoration: none;
}

.contact-panel a:hover {
  text-decoration: underline;
  text-underline-offset: 4px;
}

.image-request-block {
  padding: 24px;
}

.request-list {
  margin: 0;
  padding-left: 20px;
  color: #4b5563;
  line-height: 1.8;
}

@media (max-width: 1024px) {
  .about-hero,
  .two-columns,
  .team-grid,
  .module-grid,
  .field-groups,
  .mission-list {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 640px) {
  .about-hero,
  .page-shell {
    padding-left: 18px;
    padding-right: 18px;
  }

  .hero-metrics {
    grid-template-columns: 1fr;
  }

  .module-card {
    flex-direction: column;
  }
}
</style>
