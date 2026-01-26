<template>
  <BaseDetailPage
    title="MIGS Record Details"
    data-source-path="/data/MIGS.csv"
    :sections="sections"
    back-route="/migs"
    image-type-prefix="MIGS"
    :csv-process-keys="[
      'Codon for readthrough',
      'Noncanonical charged amino acids',
      'Readthrough mechanism',
    ]"
  />
</template>

<script lang="ts">
import { defineComponent } from 'vue'
import BaseDetailPage from '../../components/Search/BaseDetailPage.vue'

export default defineComponent({
  name: 'MigsDetail',
  components: {
    BaseDetailPage,
  },
  setup() {
    const sections = [
      {
        title: 'Microbe',
        fields: [
          { key: 'ID', label: 'ID' },
          { key: 'Microbe', label: 'Microbe Name' },
          { key: 'Microbe Category', label: 'Microbe Category' },
          { key: 'Expression Vector', label: 'Vector' },
          { key: 'Yield', label: 'Yield' },
        ],
      },
      {
        title: 'Target Pest',
        fields: [
          { key: 'Target Pest', label: 'Pest Name' },
          { key: 'Target Pest Order', label: 'Pest Order' },
          { key: 'Pest Developmental Stage', label: 'Developmental Stage' },
        ],
      },
      {
        title: 'RNA Pesticide',
        fields: [
          { key: 'RNA Length (nt)', label: 'RNA Length (nt)' },
          { key: 'RNA Sequence', label: 'RNA Sequence' },
          { key: 'RNA Type', label: 'RNA Type' },
          { key: 'RNA Production Method', label: 'Production Method' },
        ],
      },
      {
        title: 'Target Gene',
        fields: [
          { key: 'Target Gene', label: 'Gene Name' },
          { key: 'Gene Type', label: 'Gene Type' },
          { key: 'Gene ID', label: 'Gene ID' },
        ],
      },
      {
        title: 'RNA prediction',
        fields: [
          { key: 'MFE Secondary Structure', label: 'MFE Secondary Structure' },
          {
            key: 'MFE Secondary Structure Image',
            label: 'MFE Secondary Structure Image',
          },
          {
            key: 'Centroid Secondary Structure',
            label: 'Centroid Secondary Structure',
          },
          {
            key: 'Centroid Secondary Structure Image',
            label: 'Centroid Secondary Structure Image',
          },
        ],
      },
      {
        title: 'Experimental Conditions',
        fields: [
          { key: 'Application Methods', label: 'Application Methods' },
          { key: 'Experimental Material', label: 'Experimental Material' },
          { key: 'Experimental Environment', label: 'Experimental Environment' },
          { key: 'Optimal Concentration', label: 'Optimal Concentration' },
          { key: 'Time to Onset', label: 'Time to Onset' },
          { key: 'Duration of Efficacy', label: 'Duration of Efficacy' },
        ],
      },
      {
        title: 'RNAi Effect',
        fields: [
          { key: 'Effect', label: 'Observed Effect' },
          {
            key: 'Efficiency（Low：＜40%；Medium：40%-80%；High：＞80%）',
            label: 'Efficiency',
          },
          {
            key: 'Experimental Result',
            label: 'Experimental Result',
          },
        ],
      },
      {
        title: 'Other',
        fields: [
          {
            key: 'Reference PMID',
            label: 'PubMed ID',
            type: 'link',
            prefix: 'https://pubmed.ncbi.nlm.nih.gov/',
          },
        ],
      },
    ]

    return {
      sections,
    }
  },
})
</script>
