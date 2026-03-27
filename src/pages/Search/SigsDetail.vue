<template>
  <BaseDetailPage
    title="SIGS Record Details"
    table-name="sigs"
    :sections="sections"
    back-route="/sigs"
    image-type-prefix="SIGS"
  />
</template>

<script lang="ts">
import { defineComponent } from 'vue'
import BaseDetailPage from '../../components/Search/BaseDetailPage.vue'

export default defineComponent({
  name: 'SigsDetail',
  components: {
    BaseDetailPage,
  },
  setup() {
    const sections = [
      {
        title: 'Target Pest',
        fields: [
          { key: 'ID', label: 'ID' },
          { key: 'Target Pest', label: 'Target Pest Name' },
          { key: 'Pest Taxonomy ID', label: 'Pest Taxonomy ID' },
          { key: 'Pest Order', label: 'Pest Order' },
          { key: 'Pest Developmental Stage', label: 'Developmental Stage' },
        ],
      },
      {
        title: 'RNA Pesticide',
        fields: [
          { key: 'RNA Length', label: 'RNA Length (nt)' },
          { key: 'RNA Sequence', label: 'RNA Sequence' },
          { key: 'mRNA Sequence', label: 'mRNA Sequence' },
          { key: 'GC Content', label: 'GC Content' },
          { key: 'RNA Type', label: 'RNA Type' },
          { key: 'RNA Production Method', label: 'Production Method' },
        ],
      },
      {
        title: 'Target Gene',
        fields: [
          { key: 'Target Gene', label: 'Target Gene Name' },
          { key: 'Gene Type', label: 'Gene Type' },
          { key: 'Gene Function', label: 'Gene Function' },
          { key: 'Accession', label: 'Accession / Gene ID' },
        ],
      },
      {
        title: 'RNA prediction',
        fields: [
          {
            key: 'Secondary Structure',
            label: 'Secondary Structure',
          },
          {
            key: 'Structure Image',
            label: 'Gene Name',
          },
        ],
      },
      {
        title: 'Experimental Conditions',
        fields: [
          { key: 'Delivery Material', label: 'Delivery Material' },
          { key: 'Feeding Material', label: 'Feeding Material' },
          { key: 'Experimental Environment', label: 'Experimental Environment' },
          { key: 'Dosage', label: 'Dosage / Optimal Concentration' },
          { key: 'LC50', label: 'LC50' },
          { key: 'Duration', label: 'Duration of Efficacy' },
        ],
      },
      {
        title: 'RNAi Effect',
        fields: [
          { key: 'Phenotype', label: 'Observed Effect (Phenotype)' },
          {
            key: 'RNAi Efficiency on Phenotype',
            label: 'Efficiency',
          },
          { key: 'Phenotypic Result', label: 'Phenotypic Result' },
          { key: 'Knockdown Efficiency', label: 'Knockdown Efficiency' },
          { key: 'Relative mRNA Level', label: 'Relative mRNA Level' },
        ],
      },
      {
        title: 'Other',
        fields: [
          { key: 'Notes', label: 'Notes' },
          { key: 'Reference', label: 'Reference' },
        ],
      },
    ]

    return {
      sections,
    }
  },
})
</script>
