<template>
  <q-page class="about-page">
    <section class="about-hero">
      <div class="hero-copy">
        <div class="ui-eyebrow">RNAi-based Pesticide Database</div>
        <h1 class="ui-display">Structured RNA pesticide evidence for agricultural pest research</h1>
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
            <div class="ui-eyebrow">Overview</div>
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
              AI Reader that extracts structured article evidence from papers.
            </p>
          </article>
        </div>
      </section>

      <section class="section-block">
        <div class="section-heading">
          <q-icon name="view_module" size="28px" />
          <div>
            <div class="ui-eyebrow">Data Modules</div>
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
            <div class="ui-eyebrow">Data Model</div>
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
            <div class="ui-eyebrow">Mission</div>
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
            <div class="ui-eyebrow">Team</div>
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
    subtitle: 'BLAST, AI Assistant, AI Reader',
    icon: 'auto_awesome',
    description: 'Sequence similarity search, natural-language database querying, structured result navigation, and paper-to-table AI Reader.',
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
  color: var(--ui-text);
}

.about-hero {
  display: grid;
  grid-template-columns: minmax(0, 1.15fr) minmax(320px, 0.85fr);
  gap: 32px;
  padding: 52px var(--ui-gutter) 28px;
  max-width: var(--ui-max);
  margin: 0 auto;
}

.hero-copy {
  align-self: center;
}

h1,
h2,
h3,
p {
  margin: 0;
}

.hero-copy p {
  max-width: 760px;
  margin-top: 20px;
  color: var(--ui-text-muted);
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
  border: 1px solid var(--ui-border);
  border-radius: var(--ui-radius);
  background: var(--ui-surface);
  box-shadow: var(--ui-shadow-sm);
}

.metric-tile {
  padding: 20px;
}

.metric-value {
  color: var(--ui-primary-dark);
  font-size: 2rem;
  font-weight: 700;
  line-height: 1;
}

.metric-label {
  margin-top: 10px;
  color: var(--ui-text);
  font-weight: 700;
}

.metric-note {
  margin-top: 6px;
  color: var(--ui-text-soft);
  font-size: 0.9rem;
  line-height: 1.45;
}

.page-shell {
  max-width: var(--ui-max);
  margin: 0 auto;
  padding: 18px var(--ui-gutter) 56px;
}

.section-block {
  margin-top: 28px;
}

.section-heading {
  display: flex;
  align-items: center;
  gap: 14px;
  margin-bottom: 18px;
  color: var(--ui-primary-dark);
}

.section-heading h2 {
  margin-top: 4px;
  color: var(--ui-text);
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
  color: var(--ui-text);
  font-size: 1.06rem;
  line-height: 1.35;
}

.text-panel p,
.module-card p,
.mission-item p {
  margin-top: 10px;
  color: var(--ui-text-muted);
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
  border-radius: var(--ui-radius);
  background: var(--ui-primary-tint);
  color: var(--ui-primary-dark);
}

.module-subtitle {
  color: var(--ui-primary) !important;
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
  border: 1px solid var(--ui-primary-line);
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
  color: var(--ui-primary-dark);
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
  border-radius: var(--ui-radius);
  background: var(--ui-primary-tint);
  color: var(--ui-primary-dark);
}

.researcher-role {
  color: var(--ui-primary) !important;
  font-weight: 700;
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
  color: var(--ui-primary-dark);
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
  color: var(--ui-primary-dark);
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
  color: var(--ui-text-muted);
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
