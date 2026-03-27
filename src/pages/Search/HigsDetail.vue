<template>
  <BaseDetailPage
    title="HIGS Record Details"
    table-name="higs"
    :sections="sections"
    back-route="/higs"
    image-type-prefix="HIGS"
  />
</template>

<script lang="ts">
import { defineComponent } from 'vue'
import BaseDetailPage from '../../components/Search/BaseDetailPage.vue'

export default defineComponent({
  name: 'HigsDetail',
  components: {
    BaseDetailPage,
  },
  setup() {
    const sections = [
      {
        title: 'Transgenic Plant',
        fields: [
          { key: 'ID', label: 'ID' },
          { key: 'Transgenic Plant', label: 'Plant Name' },
          { key: 'Plant Taxonomy ID', label: 'Plant Taxonomy ID' },
          { key: 'Transgenic  Site', label: 'Transgenic Site' },
          { key: 'Transformation Method', label: 'Transformation Method' },
          { key: 'Expression System', label: 'Expression System' },
        ],
      },
      {
        title: 'Target Pest',
        fields: [
          { key: 'Vector', label: 'Vector' },
          { key: 'Target Pest', label: 'Pest Name' },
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
          { key: 'Target Gene', label: 'Gene Name' },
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
        title: 'RNAi Effect',
        fields: [
          { key: 'Experimental Environment', label: 'Experimental Environment' },
          { key: 'Time Post-Application', label: 'Time Post-Application' },
          { key: 'Duration', label: 'Duration' },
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
