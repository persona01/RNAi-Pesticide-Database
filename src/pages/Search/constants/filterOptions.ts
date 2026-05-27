export const PEST_ORDERS = [
  { text: 'Lepidoptera', value: 'Lepidoptera' },
  { text: 'Coleoptera', value: 'Coleoptera' },
  { text: 'Hemiptera', value: 'Hemiptera' },
  { text: 'Acarina', value: 'Acarina' },
  { text: 'Thysanoptera', value: 'Thysanoptera' },
  { text: 'Orthoptera', value: 'Orthoptera' },
  { text: 'Diptera', value: 'Diptera' },
]

export const DEVELOPMENTAL_STAGES = [
  { text: 'Egg', value: 'Egg' },
  { text: 'Larva/Nymph', value: 'Larva/Nymph' },
  { text: 'Larva/Nymph (1st instar)', value: 'Larva/Nymph（1st instar）' },
  { text: 'Larva/Nymph (2nd instar)', value: 'Larva/Nymph（2nd instar）' },
  { text: 'Larva/Nymph (3rd instar)', value: 'Larva/Nymph（3rd instar）' },
  { text: 'Larva/Nymph (4th instar)', value: 'Larva/Nymph（4th instar）' },
  { text: 'Pupa', value: 'Pupa' },
  { text: 'Adult', value: 'Adult' },
  { text: 'Nymph and adult', value: 'Nymph and adult' },
  { text: 'N/A', value: 'N/A' },
]

export const RNA_TYPES = [
  { text: 'dsRNA', value: 'dsRNA' },
  { text: 'siRNA', value: 'siRNA' },
  { text: 'shRNA', value: 'shRNA' },
  { text: 'miRNA', value: 'miRNA' },
  { text: 'hpRNA', value: 'hpRNA' },
  { text: 'hp RNA', value: 'hp RNA' }, // Backward compatibility with legacy data
]

export const RNA_PRODUCTION_METHODS = [
  { text: 'In Vitro Transcription', value: 'In Vitro Transcription' },
  { text: 'Chemical Synthesis', value: 'Chemical Synthesis' },
  { text: 'Microbial Synthesis', value: 'Microbial Synthesis' },
  { text: 'Cell-Free Synthesis Platform', value: 'Cell-Free Synthesis Platform' },
  { text: 'Plant Biosynthesis/Expression', value: 'Plant Biosynthesis/Expression' },
  { text: 'N/A', value: 'N/A' },
]

export const GENE_TYPES = [
  { text: 'Immunity', value: 'Immunity' },
  { text: 'Stress response', value: 'Stress response' },
  { text: 'Digestion', value: 'Digestion' },
  { text: 'Sex determination', value: 'Sex determination' },
  { text: 'Reproduction', value: 'Reproduction' },
  { text: 'Morphology development', value: 'Morphology development' },
  { text: 'Cuticle', value: 'Cuticle' },
  { text: 'Circadian', value: 'Circadian' },
  { text: 'Nervous system', value: 'Nervous system' },
  { text: 'Sensory system', value: 'Sensory system' },
  { text: 'Metabolism', value: 'Metabolism' },
  { text: 'Metamorphosis', value: 'Metamorphosis' },
  { text: 'Transporter', value: 'Transporter' },
  { text: 'Cellular function', value: 'Cellular function' },
  { text: 'Cellular structure', value: 'Cellular structure' },
  { text: 'RNAi', value: 'RNAi' },
  { text: 'Signaling pathway', value: 'Signaling pathway' },
  { text: 'Central dogma', value: 'Central dogma' },
  { text: 'Structure', value: 'Structure' },
  { text: 'Proteasome', value: 'Proteasome' },
  { text: 'RNAi degradation', value: 'RNAi degradation' },
  { text: 'Other', value: 'Other' },
]

export const EXPERIMENTAL_ENVIRONMENTS = [
  { text: 'Laboratory', value: 'Laboratory' },
  { text: 'Field', value: 'Field' },
  { text: 'Greenhouse', value: 'Greenhouse' },
  { text: 'Climate room', value: 'Climate room' },
  { text: 'Other', value: 'Other' },
]

export const DELIVERY_MATERIALS = [
  { text: 'Nanoparticle', value: 'Nanoparticle' },
  { text: 'Liposome', value: 'Liposome' },
  { text: 'None', value: 'none' }, // Display as title case while matching lowercase values
  { text: 'Other', value: 'Other' },
]

export const APPLICATION_METHODS = [
  { text: 'Microinjection', value: 'Microinjection' },
  { text: 'Feeding', value: 'Feeding' },
  { text: 'Spraying', value: 'Spraying' },
  { text: 'Immersion', value: 'Immersion' },
]

export const EFFICIENCY_LEVELS = [
  { text: 'High', value: 'High' },
  { text: 'Medium', value: 'Medium' },
  { text: 'Low', value: 'Low' },
  { text: 'N/A', value: 'N/A' },
]

export const PHENOTYPES = [
  { text: 'Lethality', value: 'Lethality' },
  { text: 'Teratogenicity', value: 'Teratogenicity' },
  { text: 'Reproductive Toxicity', value: 'Reproductive Toxicity' },
  { text: 'Reproductive Toxicity/Sterility', value: 'Reproductive Toxicity/Sterility' },
  { text: 'Resistance Reduction', value: 'Resistance Reduction' },
  { text: 'Growth Inhibition', value: 'Growth Inhibition' },
  { text: 'Neurotoxicity', value: 'Neurotoxicity' },
  { text: 'Behavioral Aberration', value: 'Behavioral Aberration' },
  { text: 'Metabolic Disruption', value: 'Metabolic Disruption' },
  { text: 'Physiological Effect(s)', value: 'Physiological Effect' },
  { text: 'Physiological Effects', value: 'Physiological Effects' },
  { text: 'Reduced expression', value: 'Reduced expression' },
  { text: 'Ineffective', value: 'Ineffective' },
  { text: 'Other', value: 'Other' },
  { text: 'N/A', value: 'N/A' },
]

export const TRANSGENIC_PLANTS = [
  { text: 'Solanum tuberosum', value: 'Solanum tuberosum' },
  { text: 'Solanum lycopersicum', value: 'Solanum lycopersicum' },
  { text: 'Oryza sativa', value: 'Oryza sativa' },
  { text: 'Zea mays', value: 'Zea mays' },
  { text: 'Gossypium hirsutum', value: 'Gossypium hirsutum' },
  { text: 'Arabidopsis thaliana', value: 'Arabidopsis thaliana' },
  { text: 'Nicotiana benthamiana', value: 'Nicotiana benthamiana' },
  { text: 'Triticum aestivum', value: 'Triticum aestivum' },
]

export const TRANSFORMATION_METHODS = [
  { text: 'Agrobacterium-mediated', value: 'Agrobacterium-mediated' },
  { text: 'Floral dip', value: 'Floral dip' },
  { text: 'Biolistics', value: 'Biolistics' },
  { text: 'N/A', value: 'N/A' },
]

export const EXPRESSION_SYSTEMS = [
  { text: 'Stable integration', value: 'Stable integration' },
  { text: 'Transient expression', value: 'Transient expression' },
]

export const MICROBE_CATEGORIES = [
  { text: 'Escherichia coli', value: 'Escherichia coli' },
  { text: 'Yeast', value: 'Yeast' },
  { text: 'Symbiont', value: 'Symbiont' },
  { text: 'Pathogen', value: 'Pathogen' },
  { text: 'Other', value: 'Other' },
]
