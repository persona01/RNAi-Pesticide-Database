<template>
  <div class="about-page">
    <header class="page-header">
      <h1>About the RNA Pesticide Database</h1>
      <p>A comprehensive database focused on RNA interference (RNAi) pesticides for targeted agricultural pests</p>
    </header>

    <main class="container">
      <section class="card">
        <h5><i class="fas fa-book"></i> RNA Pesticide Database Overview</h5>
        <p>The <span class="highlight">RNA Pesticide Database</span> is a specialized resource platform dedicated to collecting and organizing information on <span class="highlight">RNA interference (RNAi) pesticides</span> targeting agricultural pests.</p>
        <p>With the rapid advancement of RNAi technology in agricultural pest management, researchers and agricultural practitioners urgently require systematic data resources to support their work and decision-making processes.</p>
        <p>Developed by <span class="highlight">Sun Yat-sen University</span>, this database integrates <span class="highlight">globally published research data</span> on RNAi-based agricultural pest control, encompassing five primary RNA pesticide delivery methods.</p>
        <p>The database catalogs comprehensive information including <span class="highlight">target gene</span>, <span class="highlight">pest species</span>, <span class="highlight">RNAi efficiency</span>, <span class="highlight">experimental methods</span>, and <span class="highlight">research references</span>, established as a comprehensive and reliable resource center for RNA pesticides tailored to researchers and agricultural experts.</p>

        <div class="features">
          <div class="feature-item">
            <div class="feature-icon"><i class="fas fa-database"></i></div>
            <h3>Comprehensive Data</h3>
            <p>Over 360 RNA pesticide entries</p>
          </div>
          <div class="feature-item">
            <div class="feature-icon"><i class="fas fa-bug"></i></div>
            <h3>Pest Coverage</h3>
            <p>76+ agricultural pest species</p>
          </div>
          <div class="feature-item">
            <div class="feature-icon"><i class="fas fa-flask"></i></div>
            <h3>Research Methods</h3>
            <p>Detailed experimental records</p>
          </div>
          <div class="feature-item">
            <div class="feature-icon"><i class="fas fa-chart-line"></i></div>
            <h3>Regular Updates</h3>
            <p>20+ new entries monthly</p>
          </div>
        </div>
      </section>

      <section class="card mission-card">
        <h5><i class="fas fa-bullseye"></i> Goals and Mission</h5>
        <p>Our mission is to become a core resource platform in the global field of RNA pesticide research, promoting the application and development of RNA interference technology in agricultural pest control.</p>
        <h5 style="margin-top: 20px; color: var(--primary);">Key Objectives:</h5>
        <ul style="padding-left: 30px; margin-top: 15px; color: var(--light-text);">
          <li><p>Systematically organize RNA pesticide research data</p></li>
          <li><p>Provide high-quality reference resources for researchers</p></li>
          <li><p>Promote the application of RNA interference technology in agriculture</p></li>
          <li><p>Support the development of sustainable agricultural pest management strategies</p></li>
          <li><p>Establish an academic exchange and collaboration platform</p></li>
        </ul>
      </section>

      <section class="card">
        <h5><i class="fas fa-sitemap"></i> Database Structure</h5>
        <p>The database is organized into the following subpages:</p>

        <div class="db-structure">
          <div class="db-item" style="grid-row: 1; grid-column: 1;"><h3><i class="fas fa-spray-can"></i> SIGS</h3><p>Spray-Induced Gene Silencing</p><ul><li>Spray-based RNAi application</li><li>Non-transgenic method</li><li>Direct action on pests</li></ul></div>
          <div class="db-item" style="grid-row: 1; grid-column: 2;"><h3><i class="fas fa-seedling"></i> HIGS</h3><p>Host-Induced Gene Silencing</p><ul><li>Transgenic crop application</li><li>Plants produce dsRNA</li><li>Long-term protection</li></ul></div>
          <div class="db-item" style="grid-row: 1; grid-column: 3;"><h3><i class="fas fa-bacteria"></i> MIGS</h3><p>Microbe-Induced Gene Silencing</p><ul><li>Utilizes various microorganisms</li><li>Microbes as RNA delivery systems</li></ul></div>
          <div class="db-item" style="grid-row: 2; grid-column: 1;"><h3><i class="fas fa-virus"></i> VIGS</h3><p>Virus-Induced Gene Silencing</p><ul><li>Uses viral vectors to deliver RNA</li><li>Highly efficient delivery system</li><li>Targets specific pest species</li></ul></div>
          <div class="db-item" style="grid-row: 2; grid-column: 2;"><h3><i class="fas fa-vial"></i> Other Methods</h3><p>Other RNAi application methods</p><ul><li>Injection method</li><li>Soaking method</li><li>Feeding method</li></ul></div>
          <div class="db-item" style="grid-row: 2; grid-column: 3;"><h3><i class="fas fa-magnifying-glass"></i> BLAST</h3><p>Sequence similarity search</p><ul><li>Search candidate genes by sequence alignment</li><li>Support target validation and homology screening</li><li>Accelerate RNAi candidate discovery</li></ul></div>
          <div class="db-item" style="grid-row: 1; grid-column: 4;"><h3><i class="fas fa-question-circle"></i> AI assistant</h3><p>User assistance</p><ul><li>Database usage guide</li><li>Data analysis</li><li>High-level filtering</li></ul></div>
          <div class="db-item" style="grid-row: 2; grid-column: 4;"><h3><i class="fas fa-book-open-reader"></i> Reference Extraction</h3><p>Intelligent literature parsing</p><ul><li>Extract structured evidence from RNAi-related papers</li><li>Normalize reference records</li><li>Help users quickly review extracted context</li></ul></div>
        </div>
      </section>

      <section class="card" ref="workflowSectionRef">
        <h5><i class="fas fa-project-diagram"></i> Database Workflow</h5>
        <p>The workflow diagram is loaded only when this section comes into view.</p>
        <div v-if="workflowReady" class="workflow-container">
          <div class="workflow-image">
            <img src="/picture/workflow.svg" alt="Database Workflow Diagram" loading="lazy" decoding="async" />
          </div>
        </div>
        <div v-else class="image-loading-placeholder flex flex-center">
          <q-spinner-gears size="32px" color="primary" />
        </div>
      </section>

      <section class="card">
        <h5><i class="fas fa-users"></i> Research Team</h5>
        <p>This database is developed and maintained by the following researchers:</p>
        <div class="team-grid">
          <div class="team-member">
            <div class="member-img"><i class="fas fa-user-tie"></i></div>
            <h4>Lingling Zheng</h4>
            <p>Lead Supervisor</p>
            <p>Professor and Vice Dean of the College of Agriculture and Biotechnology, Sun Yat-sen University</p>
            <p style="margin-top: 10px; font-size: 1.1rem;"><i class="fas fa-envelope"></i> zhengll33@mail.sysu.edu.cn<br><i class="fas fa-graduation-cap"></i> Functional genomics and bioinformatics,Non-coding RNA regulatory networks and major diseases,High-throughput sequencing data analysis and application</p>
          </div>
          <div class="team-member">
            <div class="member-img"><i class="fas fa-user-tie"></i></div>
            <h4>Yi-Han Xia</h4>
            <p>PhD</p>
            <p>Associate Professor, School of Agriculture and Biotechnology, Sun Yat-sen University, Shenzhen 518107, P. R. China
Cell Phone: 0086-18668467006</p>
            <p style="margin-top: 10px; font-size: 1.1rem;"><i class="fas fa-envelope"></i> xiayh23@mail.sysu.edu.cn<br><i class="fas fa-graduation-cap"></i> Insect chemical ecology, engineering and synthetic biology</p>
          </div>
        </div>
      </section>

      <section class="card">
        <h5><i class="fas fa-envelope"></i> Contact Us</h5>
        <p>We welcome feedback, suggestions, and collaboration proposals from researchers, agricultural experts, and professionals in related fields.</p>
        <div class="contact-info">
          <div class="contact-method">
            <div class="contact-icon"><i class="fas fa-envelope"></i></div>
            <div>
              <h6>Email</h6>
              <p>fengf53@mail2.sysu.edu.cn</p>
              <p>caoxh7@mail2.sysu.edu.cn</p>
              <p>398903923@qq.com</p>
              <p style="color: var(--light-text); margin-top: 5px; font-size: 1.1rem;">Please send collaboration requests or data submissions</p>
            </div>
          </div>
          <div class="contact-method">
            <div class="contact-icon"><i class="fas fa-university"></i></div>
            <div>
              <h6>Institutional Address</h6>
              <p>School of Life Sciences, Sun Yat-sen University<br> Address: No. 135, Xingang Xi Road, Guangzhou</p>
              <p style="color: var(--light-text); margin-top: 5px; font-size: 1.1rem;">Postal Code: 510275</p>
            </div>
          </div>
        </div>
      </section>
    </main>

    <footer class="footer">
      <div class="copyright">
        <p>&copy; 2025 RNA Pesticide Database for Agricultural Pests | School of Life Sciences, Sun Yat-sen University</p>
      </div>
    </footer>
  </div>
</template>

<script>
import { defineComponent, ref, onMounted, onBeforeUnmount } from 'vue'

export default defineComponent({
  name: 'AboutPage',
  setup() {
    const workflowSectionRef = ref(null)
    const workflowReady = ref(false)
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

    onMounted(() => {
      const link = document.createElement('link')
      link.rel = 'stylesheet'
      link.href = 'https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css'
      document.head.appendChild(link)

      observeOnce(workflowSectionRef, workflowReady)
    })

    onBeforeUnmount(() => {
      observers.forEach((observer) => observer.disconnect())
      observers.length = 0
    })

    return {
      workflowSectionRef,
      workflowReady,
    }
  },
})
</script>

<style scoped>
* {
  margin: 0;
  padding: 0;
  box-sizing: border-box;
  font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
}

.about-page {
  --primary: #2e7d32;
  --primary-dark: #1b5e20;
  --secondary: #f5f7fa;
  --accent: #81c784;
  --text: #333;
  --light-text: #555;
  --border: #e0e0e0;
  --card-bg: #ffffff;
  background-color: #f9fbfd;
  color: var(--text);
  line-height: 1.6;
  min-height: 100vh;
  display: flex;
  flex-direction: column;
}

.page-header {
  background: linear-gradient(135deg, var(--primary) 0%, var(--primary-dark) 100%);
  color: white;
  padding: 40px 20px;
  text-align: center;
}

.page-header h1 {
  font-size: 2.5rem;
  margin-bottom: 20px;
  font-weight: bold;
}

.page-header p {
  max-width: 800px;
  margin: 0 auto;
  font-size: 1.1rem;
  opacity: 0.9;
}

.container {
  max-width: 1200px;
  margin: 50px auto;
  padding: 0 20px;
  flex: 1;
}

.card {
  background-color: var(--card-bg);
  border-radius: 10px;
  box-shadow: 0 5px 15px rgba(0, 0, 0, 0.05);
  padding: 30px;
  margin-bottom: 30px;
}

.card h5 {
  color: var(--primary);
  margin-bottom: 20px;
  padding-bottom: 15px;
  border-bottom: 2px solid var(--primary);
  display: inline-block;
  font-weight: bold;
}

.card h5 i {
  margin-right: 10px;
}

.card p {
  margin-bottom: 15px;
  color: var(--light-text);
  font-size: 1.1rem;
}

.card li {
  font-size: 1.1rem;
}

.db-structure {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 20px;
  margin-top: 30px;
}

.db-item {
  background: white;
  border-left: 4px solid var(--primary);
  padding: 20px;
  border-radius: 0 8px 8px 0;
}

.db-item h3 {
  color: var(--primary);
  margin-bottom: 10px;
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 1.2rem;
}

.db-item ul {
  padding-left: 20px;
  color: var(--light-text);
}

.db-item ul li {
  margin-bottom: 8px;
}

.team-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(500px, 1fr));
  gap: 10px;
  margin-top: 30px;
}

.team-member {
  text-align: center;
  padding: 25px;
  border-radius: 10px;
  background: white;
  box-shadow: 0 3px 10px rgba(0, 0, 0, 0.08);
  max-width: 500px;
  margin: 0 auto;
}

.member-img {
  width: 120px;
  height: 120px;
  border-radius: 50%;
  margin: 0 auto 20px;
  background: linear-gradient(135deg, var(--primary) 0%, var(--accent) 100%);
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 2.5rem;
  color: white;
}

.team-member h3,
.team-member h4 {
  margin-bottom: 5px;
  color: var(--text);
}

.team-member p {
  color: var(--light-text);
  margin-bottom: 15px;
}

.contact-info {
  display: flex;
  flex-direction: column;
  gap: 30px;
  margin-top: 20px;
}

.contact-method {
  display: flex;
  align-items: flex-start;
  gap: 15px;
}

.contact-icon {
  background-color: #e8f5e9;
  width: 50px;
  height: 50px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--primary);
  font-size: 1.2rem;
}

.footer {
  background-color: var(--primary-dark);
  color: white;
  padding: 40px 20px;
  margin-top: 50px;
  text-align: center;
}

.copyright {
  padding-top: 20px;
  color: rgba(255, 255, 255, 0.7);
}

.features {
  display: flex;
  flex-wrap: wrap;
  gap: 20px;
  margin-top: 30px;
}

.feature-item {
  flex: 1;
  min-width: 240px;
  background: white;
  border-radius: 8px;
  padding: 25px 20px;
  text-align: center;
  box-shadow: 0 3px 10px rgba(0, 0, 0, 0.05);
}

.feature-icon {
  width: 60px;
  height: 60px;
  background-color: #e8f5e9;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  margin: 0 auto 20px;
  color: var(--primary);
  font-size: 1.5rem;
}

.feature-item h3 {
  font-size: 1.1rem;
  margin-bottom: 10px;
  height: 2.5rem;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 0 10px;
}

.feature-item p {
  margin-bottom: 0;
  font-size: 0.95rem;
}

.mission-card {
  background-color: white;
  border-radius: 10px;
  padding: 25px;
}

.highlight {
  background: linear-gradient(120deg, rgba(79, 195, 247, 0.2), rgba(79, 195, 247, 0));
  padding: 2px 6px;
  border-radius: 4px;
}

.workflow-container {
  display: flex;
  flex-wrap: wrap;
  gap: 30px;
  margin-top: 20px;
}

.workflow-image {
  flex: 1;
  min-width: 300px;
  display: flex;
  align-items: center;
  justify-content: center;
}

.workflow-image img {
  max-width: 100%;
  height: auto;
  border-radius: 8px;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.1);
}

.image-loading-placeholder {
  min-height: 240px;
  border: 1px dashed #d8e3f0;
  border-radius: 8px;
  background: #f8fbff;
}

@media (max-width: 768px) {
  .page-header h1 {
    font-size: 2rem;
  }

  .db-structure {
    grid-template-columns: 1fr;
  }

  .db-structure .db-item {
    grid-row: auto !important;
    grid-column: auto !important;
  }

  .team-grid {
    grid-template-columns: 1fr;
  }

  .team-member {
    max-width: 100%;
  }

  .workflow-container {
    flex-direction: column;
  }
}
</style>
