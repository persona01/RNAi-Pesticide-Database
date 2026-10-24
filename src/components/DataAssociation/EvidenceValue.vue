<template>
  <span v-if="value == null" class="text-grey-6">Not available</span>
  <span v-else-if="typeof value !== 'object'">{{ valueLabels[value] || value }}</span>
  <span v-else-if="value.object_type && value.object_id">
    <q-btn
      v-if="value.object_type === 'evidence_unit'"
      flat
      dense
      no-caps
      color="primary"
      :label="`Paper evidence: ${value.object_id}`"
      @click="$emit('select-evidence', [value.object_id])"
    />
    <span v-else
      >{{ valueLabels[value.object_type] || value.object_type }}: {{ value.object_id }}</span
    >
  </span>
  <div v-else-if="Array.isArray(value)" class="evidence-values">
    <span v-if="!value.length" class="text-grey-6">None reported</span>
    <div v-for="(item, index) in value" :key="index" class="q-mb-xs">
      <EvidenceValue :value="item" @select-evidence="$emit('select-evidence', $event)" />
    </div>
  </div>
  <dl v-else class="evidence-fields">
    <template v-for="(item, key) in value" :key="key">
      <dt>{{ labels[key] || key.replaceAll('_', ' ') }}</dt>
      <dd v-if="key === 'evidence_unit_ids'" class="row q-gutter-xs">
        <q-btn
          v-for="id in item"
          :key="id"
          flat
          dense
          no-caps
          color="primary"
          :label="id"
          @click="$emit('select-evidence', [id])"
        />
      </dd>
      <dd v-else>
        <EvidenceValue :value="item" @select-evidence="$emit('select-evidence', $event)" />
      </dd>
    </template>
  </dl>
</template>

<script setup>
defineProps({ value: { default: null } })
defineEmits(['select-evidence'])
const labels = {
  evidence_unit_ids: 'Supporting paper evidence',
  statement: 'Statement',
  confidence: 'Confidence',
  source_locators: 'Source locations',
  origin_refs: 'Research starting point references',
  origins: 'Research starting points & sources',
  source_ref: 'Source',
  source_excerpt: 'Original passage or analysis excerpt',
  locator: 'Location in source',
  observation: 'Original observation',
  epistemic_status: 'Nature of the claim',
  conditions: 'Applicable conditions',
  unresolved_issue: 'Specific deficiency or unresolved attribution',
  direction_category: 'Research category',
  evidence_for: 'Supporting evidence',
  evidence_against: 'Counterevidence',
  required_evidence_refs: 'Evidence supporting admission',
  counterexamples: 'Counterexamples',
  condition_constraints: 'Conditions limiting the conclusion',
  alternative_explanations: 'Competing explanations',
  indistinguishable_parts: 'Explanations not yet distinguishable',
  predictions: 'Discriminating predictions',
  disconfirming_observations: 'Observations that would change the judgment',
  target_claim: 'Judgment being examined',
  basis: 'Basis for this assessment',
  affected_layer: 'Affected level',
  narrow_when: 'Result that would narrow the judgment',
  revise_when: 'Result that would change the judgment',
  retain_when: 'Result that would retain the judgment',
  competing_explanation: 'Competing explanation',
  hypothesis_result: 'Result predicted by the hypothesis',
  alternative_result: 'Result predicted by the competing explanation',
  judgment_update: 'How the result changes the judgment',
  candidate_change: 'Candidate change',
  unresolved_conditions: 'Conditions still unresolved',
  rule_checks: 'Required condition checks',
  rule_version: 'Fixed rule version',
}
const valueLabels = {
  experimental_observation: 'Experimental observation',
  author_interpretation: 'Author interpretation',
  agent_inference: 'Agent inference',
  design_hypothesis: 'Design hypothesis',
  observation: 'Observation',
  attribution: 'Attribution',
  design: 'Design recommendation',
  external_source: 'External literature (source claim)',
  tool_result: 'Computational result (conditional on method and inputs)',
}
</script>

<style scoped>
.evidence-fields {
  margin: 0;
}
dt {
  color: #536778;
  font-size: 12px;
  font-weight: 600;
  text-transform: capitalize;
  margin-top: 8px;
}
dd {
  margin-left: 0;
  overflow-wrap: anywhere;
}
.evidence-values > div + div {
  border-top: 1px solid #eef1f4;
  padding-top: 6px;
}
</style>
