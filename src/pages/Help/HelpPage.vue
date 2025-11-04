<template>
  <div class="q-pa-md">
   <!-- 左侧导航栏 -->
  <q-drawer show-if-above side="left" bordered class="bg-grey-1" width="280">
  <q-card flat bordered class="q-pa-sm">
    <q-card-section>
      <h4>Contents</h4>
      <q-list bordered separator>

        <!-- Section 1 -->
        <q-expansion-item
          expand-icon="keyboard_arrow_down"
          label="1. Introduction"
          dense
          header-class="text-h6"
        >
          <q-item clickable v-ripple @click="scrollTo('introduction')">
            <q-item-section>1. Introduction</q-item-section>
          </q-item>
          <q-item clickable v-ripple @click="scrollTo('about')">
            <q-item-section>1.1 About RNA Pesticide Database</q-item-section>
          </q-item>
          <q-item clickable v-ripple @click="scrollTo('processing')">
            <q-item-section>1.2 Data processing</q-item-section>
          </q-item>
          <q-item clickable v-ripple @click="scrollTo('cite')">
            <q-item-section>1.3 How to cite</q-item-section>
          </q-item>
          <q-item clickable v-ripple @click="scrollTo('contact')">
            <q-item-section>1.4 Contact us</q-item-section>
          </q-item>
        </q-expansion-item>

        <!-- Section 2 -->
        <q-expansion-item
          expand-icon="keyboard_arrow_down"
          label="2. User Tutorial"
          dense
          header-class="text-h6"
        >
          <q-item clickable v-ripple @click="scrollTo('tutorial')">
            <q-item-section>2. User Tutorial</q-item-section>
          </q-item>
          <q-item clickable v-ripple @click="scrollTo('sigs')">
            <q-item-section>2.1 SIGS</q-item-section>
          </q-item>
          <q-item clickable v-ripple @click="scrollTo('higs')">
            <q-item-section>2.2 HIGS</q-item-section>
          </q-item>
          <q-item clickable v-ripple @click="scrollTo('migs')">
            <q-item-section>2.3 MIGS</q-item-section>
          </q-item>
          <q-item clickable v-ripple @click="scrollTo('vigs')">
            <q-item-section>2.4 VIGS</q-item-section>
          </q-item>
          <q-item clickable v-ripple @click="scrollTo('others')">
            <q-item-section>2.5 Others</q-item-section>
          </q-item>
          <q-item clickable v-ripple @click="scrollTo('resources')">
            <q-item-section>2.6 Related Resources</q-item-section>
          </q-item>
          <q-item clickable v-ripple @click="scrollTo('search')">
            <q-item-section>2.7 Search</q-item-section>
          </q-item>
          <q-item clickable v-ripple @click="scrollTo('faq')">
            <q-item-section>2.8 FAQ</q-item-section>
          </q-item>
        </q-expansion-item>

        <!-- Section 3 -->
        <q-expansion-item
          expand-icon="keyboard_arrow_down"
          label="3. Updates and News"
          dense
          header-class="text-h6"
        >
          <q-item clickable v-ripple @click="scrollTo('news')">
            <q-item-section>3. Updates and News</q-item-section>
          </q-item>
        </q-expansion-item>

      </q-list>
    </q-card-section>
  </q-card>
</q-drawer>
    <!-- 主卡片容器 -->
    <q-card flat bordered class="my-card text-left">
      <q-card-section>
        <!-- 介绍 -->
         <div id="introduction"></div>
        <h4>1. Introduction</h4>
        <p>This section will provide a brief introduction to RNA Pesticide Database. By reading this section, you will learn about the information contained in our database, how to cite our database, and how to contact us.</p>
      </q-card-section>

      <!-- 关于RNA农药数据库 -->
      <q-card-section>
        <div id="about"></div>
        <h5>1.1 About RNA Pesticide Database</h5>
        <p>This database focuses on the application of RNA interference (RNAi) in agricultural pest control and is the first comprehensive RNA pesticide database. We have systematically cataloged and incorporated data about RNA pesticides targeting agricultural pests. According to the application methods, the database is organized into five dedicated sections: SIGS (Spray-Induced Gene Silencing), HIGS (Host-Induced Gene Silencing), MIGS (Microbial-Induced Gene Silencing), VIGS (Virus-Induced Gene Silencing), and OTHERS（other application methods）.</p>
        <p>The database aims to provide researchers with high-quality RNA pesticide data, encompassing critical information about pests, target genes, and RNAi efficacy, to accelerate research in agricultural pest management.</p>
      </q-card-section>

      <!-- 数据库构建方法 -->
      <q-card-section>
        <div id="processing"></div>
        <h5>1.2 Data processing</h5>

          <q-img src="/picture/workflow.svg" alt="数据工作流" class="image-placeholder" />
      </q-card-section>

      <!-- 如何引用 -->
      <q-card-section>
        <div id="cite"></div>
        <h5>1.3 How to cite the RNA pesticide database</h5>
        <p>The article is being submitted.</p>
      </q-card-section>

      <!-- 联系方式 -->
      <q-card-section>
        <div id="contact"></div>
        <h5>1.4 How to contact us</h5>
        <p>For any inquiries or concerns regarding RNA Pesticide Database, please reach us at:<em>fengf53@mail2.sysu.edu.cn.</em>  </p>
      </q-card-section>
    </q-card>

    <!-- 用户教程部分 -->
    <q-card flat bordered class="my-card text-left">
      <q-card-section>
        <div id="tutorial"></div>
        <h4>2. User Tutorial</h4>
        <p>By reading this section, users will learn how to navigate and search for the information in RNA Pesticide Database. Below, we provided screenshots of different pages in RNA Pesticide Database, with key information highlighted in boxes.</p>
      </q-card-section>

      <q-card-section>
        <q-img src="../../../public/picture/Help Tutorial (1).png" alt="Tutotial" class="image-placeholder"/>
        <q-img src="../../../public/picture/Help Tutorial (2).png" alt="Tutotial" class="image-placeholder"/>
        <q-img src="../../../public/picture/Help Tutorial (3).png" alt="Tutotial" class="image-placeholder"/>
      </q-card-section>
      <!-- HIGS部分 -->
      <q-card-section>
        <div id="sigs"></div>
        <h5>2.1 SIGS (Spray-induced gene silencing)</h5>
        <p>SIGS is an application method that directly delivers RNA-based pesticides onto plant surfaces. The SIGS page compiles comprehensive management data on RNA pesticides by SIGS against agricultural pests. This includes the following information: target pest、target gene、dsRNA sequence and RNAi effect.</p>
      </q-card-section>

      <!-- SIGS部分 -->
      <q-card-section>
        <div id="higs"></div>
        <h5>2.2 HIGS (Host-induced gene silencing)</h5>
        <p>HIGS is an RNA pesticide application method which transfers dsRNA into the plant nucleus or plastids (e.g., chloroplasts), thereby developing genetically transgenic plants to express dsRNA. The HIGS page compiles comprehensive pest management data on RNA pesticides by HIGS. This includes the following information: transgenic plant、target pest、target gene、dsRNA sequence and RNAi effect.</p>
      </q-card-section>

      <!-- MIGS部分 -->
      <q-card-section>
        <div id="migs"></div>
        <h5>2.3 MIGS (Microbial-induced gene silencing)</h5>
        <p>Microbe-Induced Gene Silencing (MIGS) is an RNA pesticide application method that uses engineered microorganisms—such as bacteria, yeast, pathogenic fungi, or symbionts—to express dsRNA. The MIGS page compiles comprehensive pest management data on RNA pesticides by MIGS. This includes the following information: microbe、target pest、target gene、dsRNA sequence and RNAi effect. RNAi efficiency is categorized into three types: Low(&lt;40%)，Medium(40–80%) and High(>80%).</p>
      </q-card-section>

      <!-- VIGS部分 -->
      <q-card-section>
        <div id="vigs"></div>
        <h5>2.4 VIGS (Virus-induced gene silencing)</h5>
        <p>Virus-Induced Gene Silencing (VIGS) is an RNA pesticide application method based on engineered viruses. The VIGS page compiles comprehensive pest management data on RNA pesticides by VIGS. This includes the following information: virus、target pest、target gene、dsRNA sequence and RNAi effect.</p>

      </q-card-section>

      <!-- 潜在农药部分 -->
      <q-card-section>
        <div id="others"></div>
        <h5>2.5 OTHERS（other application methods）</h5>
        <p>Besides SIGS, HIGS, MIGS, and VIGS, RNA pesticide application methods also include other methods such as injection, feeding, and soaking. The Others page compiles comprehensive pest management data on RNA pesticides by various laboratory methods. This includes the following information: target pest、target gene、dsRNA sequence、application methods and RNAi effect.</p>

      </q-card-section>

      <!-- BLAST功能 -->
      <!-- <q-card-section>
        <h4>2.6 BLAST sequence alignment</h4>
        <p>Use the BLAST function to align your sequence with target sequences in the database to find homologous targets and possible cross-reactivity.</p>
        <q-img src="images/blast_interface.png" alt="BLAST界面" class="image-placeholder"/>
        <p>Operation steps：<br>
        1. Paste your sequence or upload the sequence file on the BLAST page<br>
        2. Select the alignment parameters and database subset<br>
        3. Submit the alignment and view the results</p>
      </q-card-section> -->

      <q-card-section>
        <div id="resources"></div>
        <h5>2.6 Related Resources</h5>
        <p>RNA pesticide database continuously collects the latest research results about RNAi in pests to keep users updated on recent advances in this field. Users can find the latest research in “Related Resources” section of each page. This section involves “Latest Research” and “Classic Papers” to help users quickly understand information in this field.</p>
      </q-card-section>

      <!-- 搜索功能 -->
      <q-card-section>
        <div id="search"></div>
        <h5>2.7 Search</h5>
        <div class="text-subtitle2">Users can search for required data in the database through various information.</div>
        <q-card-section>
        <p>1.How do I search for information based on pest orders?</p>
        <p>Method 1--Users can select “Pest Order” as a filter condition in the dropdown menu next to the search bar, and enter the interested pest information in the search box to search.</p>
        <q-img src="../../../public/picture/HelpSearch (1).png" alt="Tutotial" class="image-placeholder"/>
        <p>Method 2--In addition, users can directly select the specific pest in the dropdown menu located in the "Pest Order" column header within the data table on any subpage to retrieve the relevant information.</p>
        </q-card-section>
        <q-img src="../../../public/picture/HelpSearch (2).png" alt="Tutotial" class="image-placeholder"/>
        <q-img src="../../../public/picture/HelpSearch (3).png" alt="Tutotial" class="image-Verticalplaceholder"
        sizes="max-width=500px"/>
        <q-card-section>
        <p>2. How do I search for information about specific target genes?</p>
        <p>Users can select “Target Gene” in the dropdown menu next to the page search bar as a filter condition, and enter the target gene in the search box to search.</p>
        </q-card-section>
        <q-card-section>
        <p>3. How to select efficient RNAi data?</p>
        <p>Method 1--Users can select “Efficiency” as a filter condition in the dropdown menu next to the page search bar, and enter "High" in the search box to search</p>
        <p>Method 2--In addition, users can also directly select "High" from the dropdown menu located in the "Efficiency" column header within the data table on any subpage to retrieve the relevant data.</p>
        </q-card-section>
      </q-card-section>

      <!-- 下载功能 -->
      <q-card-section>
        <div id="faq"></div>
        <h5>2.8 FAQ</h5>
        <p>1.Q: How can I submit new RNA pesticide data?</p>
        <p>A: We welcome researchers to submit their latest research data. You can submit data to us via email.</p>
        <p>2.Q: How often is the database updated?</p>
        <p>A: The database undergoes routine monthly updates. Major research findings will be updated as soon as possible after publication.</p>
        <p>3.Q: Can I export specific data from the database?</p>
        <p>A: Yes, users can search for information of interest and export the search results in CSV format by clicking the " Download " button.</p>

      </q-card-section>
    </q-card>

    <!-- 更新与新闻 -->
    <q-card flat bordered class="my-card text-left">
      <q-card-section>
        <div id="news"></div>
        <h4>3. Updates and News</h4>
        <p>2025-4-9，Started to build RNA pesticide database and collect RNAi articles related agricultural pests.</p>
        <p>2025-4-23，Completed SIGS data collation and initial construction of the webpage framework.</p>
        <p>2025-5-7，Completed HIGS data collation and construction of the “HOME”page.</p>
        <p>2025-5-21，Integrate MIGS and VIGS datasets and establish a standardized data format.</p>
        <p>2025-6-4，Completed OTHERS data collation and construction of the “ABOUT”page.</p>
        <p>2025-6-18，Added “search” and “download” functions, and designed illustrations such as statistical data and schematic diagrams.
</p>
        <p>2025-6-30，The website interface optimization has been completed and the RNA pesticide database is launched.</p>
      </q-card-section>
    </q-card>
  </div>
</template>

<script>
import { defineComponent } from 'vue'

export default defineComponent({
  name: 'RNAPesticideHelpPage',
  methods: {
    scrollTo(id) {
      const el = document.getElementById(id);
      if (el) {
        el.scrollIntoView({ behavior: 'smooth' });
      }
    }
  }
})
//   data() {
//     return {
//       // 可以在这里添加动态数据
//     }
//   }
// })
</script>

<style scoped>
.my-card {
  margin-top: 20px;
  margin-bottom: 20px;
  width: 80%;
  margin-left: auto;
  margin-right: auto;
  box-shadow: 0 2px 5px rgba(0,0,0,0.1);
}

h2, h3, h4,h5 {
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

.text-left {
  text-align: left;
}

@media (max-width: 768px) {
  .my-card {
    width: 95%;
  }

  h2, h3, h4, p {
    margin-left: 15px;
    margin-right: 15px;
  }
}
</style>
