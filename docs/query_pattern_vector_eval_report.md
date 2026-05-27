# Query Pattern Vector Evaluation Report

## Environment
- Model backend: local `sentence-transformers`
- Model path: `D:\Profession\RNAi_Database\project\quasar-main\model\bge-small-zh-v1.5`
- Embeddings enabled: `True`
- Cached embeddings: `195`
- Cached query vectors: `50`

## Summary
- Total questions: `50`
- Top-1 exact hit rate: `92.0%` (46/50)
- Top-3 exact hit rate: `94.0%` (47/50)
- Top-5 exact hit rate: `98.0%` (49/50)
- Mean top-1 score: `0.9457`
- Mean latency: `146.46 ms`
- Median latency: `27.77 ms`
- P95 latency: `36.41 ms`

## Failures
- `case_06` | expected `pattern:species_records_by_method` | top1 `pattern:count_by_species` | top3 ['pattern:count_by_species', 'pattern:top_genes_by_species', 'pattern:species_efficiency_breakdown'] | score `0.8999` | query: Show HIGS records for Helicoverpa armigera.
- `case_10` | expected `pattern:multi_species_genes` | top1 `pattern:species_ranking_by_records` | top3 ['pattern:species_ranking_by_records', 'pattern:unique_gene_species_combinations', 'pattern:gene_by_pest_order_efficiency'] | score `0.8243` | query: Which target genes were tested in multiple pest species?
- `case_37` | expected `pattern:phenotype_distribution` | top1 `pattern:phenotype_by_method` | top3 ['pattern:phenotype_by_method', 'pattern:phenotype_distribution', 'pattern:phenotype_by_efficiency'] | score `0.9621` | query: What phenotypes are most common after RNAi?
- `case_44` | expected `pattern:feeding_method_comparison` | top1 `pattern:efficiency_by_method` | top3 ['pattern:efficiency_by_method', 'pattern:dosage_vs_efficiency', 'pattern:species_efficiency_breakdown'] | score `0.7279` | query: Is feeding more effective than spraying?

## Per-case Results
| ID | Question | Expected | Top-1 | Top-3 | Score | Latency (ms) |
|---|---|---|---|---|---:|---:|
| case_01 | Show all species recorded under Lepidoptera. | pattern:species_by_pest_order | pattern:species_by_pest_order | pattern:species_by_pest_order, pattern:papers_covering_multiple_species, pattern:gene_by_pest_order_efficiency | 0.9077 | 5950.33 |
| case_02 | Which pest species has the most RNAi records? | pattern:species_ranking_by_records | pattern:species_ranking_by_records | pattern:species_ranking_by_records, pattern:species_by_pest_order, pattern:species_without_high_efficiency | 0.9156 | 25.44 |
| case_03 | Give the High/Medium/Low efficiency breakdown for Bemisia tabaci. | pattern:species_efficiency_breakdown | pattern:species_efficiency_breakdown | pattern:species_efficiency_breakdown, pattern:species_records_by_method, pattern:environment_by_method | 0.8711 | 23.42 |
| case_04 | Which pest species never achieved High efficiency? | pattern:species_without_high_efficiency | pattern:species_without_high_efficiency | pattern:species_without_high_efficiency, pattern:efficiency_by_pest_order, pattern:species_high_efficiency_target_genes | 0.8359 | 24.87 |
| case_05 | Find high-efficiency target genes for whitefly. | pattern:species_high_efficiency_target_genes | pattern:species_high_efficiency_target_genes | pattern:species_high_efficiency_target_genes, pattern:plant_effectiveness_for_pest, pattern:gene_by_high_efficiency_rate | 0.8895 | 27.41 |
| case_06 | Show HIGS records for Helicoverpa armigera. | pattern:species_records_by_method | pattern:count_by_species | pattern:count_by_species, pattern:top_genes_by_species, pattern:species_efficiency_breakdown | 0.8999 | 26.83 |
| case_07 | How many records exist for Helicoverpa armigera? | pattern:count_by_species | pattern:count_by_species | pattern:count_by_species, pattern:top_genes_by_species, pattern:species_records_by_method | 0.9785 | 27.14 |
| case_08 | Which genes are related to detoxification? | pattern:genes_by_function | pattern:genes_by_function | pattern:genes_by_function, pattern:gene_by_high_efficiency_rate, pattern:gene_by_pest_order_efficiency | 1.0 | 27.78 |
| case_09 | Show all Essential gene type records. | pattern:genes_by_type | pattern:genes_by_type | pattern:genes_by_type, pattern:virus_ranking, pattern:count_all_tables | 0.9384 | 23.91 |
| case_10 | Which target genes were tested in multiple pest species? | pattern:multi_species_genes | pattern:species_ranking_by_records | pattern:species_ranking_by_records, pattern:unique_gene_species_combinations, pattern:gene_by_pest_order_efficiency | 0.8243 | 25.24 |
| case_11 | Which genes have the highest proportion of High efficiency records? | pattern:gene_by_high_efficiency_rate | pattern:gene_by_high_efficiency_rate | pattern:gene_by_high_efficiency_rate, pattern:efficiency_by_pest_order, pattern:species_without_high_efficiency | 0.9622 | 27.22 |
| case_12 | What are the most frequently studied target genes in whitefly? | pattern:top_genes_by_species | pattern:top_genes_by_species | pattern:top_genes_by_species, pattern:species_high_efficiency_target_genes, pattern:count_by_species | 0.9413 | 30.91 |
| case_13 | Which target genes work best against Lepidoptera pests? | pattern:gene_by_pest_order_efficiency | pattern:gene_by_pest_order_efficiency | pattern:gene_by_pest_order_efficiency, pattern:multi_species_genes, pattern:species_high_efficiency_target_genes | 1.0 | 27.62 |
| case_14 | How are knockdown efficiency levels distributed overall? | pattern:distribution_by_efficiency | pattern:distribution_by_efficiency | pattern:distribution_by_efficiency, pattern:species_high_efficiency_target_genes, pattern:efficiency_by_method | 0.8744 | 24.26 |
| case_15 | Compare knockdown efficiency across SIGS, HIGS, MIGS, and VIGS. | pattern:efficiency_by_method | pattern:efficiency_by_method | pattern:efficiency_by_method, pattern:distribution_by_efficiency, pattern:dual_high_efficiency | 0.9146 | 23.71 |
| case_16 | Does dsRNA or siRNA give better knockdown? | pattern:efficiency_by_rna_type | pattern:efficiency_by_rna_type | pattern:efficiency_by_rna_type, pattern:rna_length_vs_efficiency, pattern:dosage_vs_efficiency | 1.0 | 28.34 |
| case_17 | Which gene types are easiest to knock down? | pattern:efficiency_by_gene_type | pattern:efficiency_by_gene_type | pattern:efficiency_by_gene_type, pattern:genes_by_type, pattern:species_high_efficiency_target_genes | 1.0 | 25.27 |
| case_18 | Show records where both knockdown and phenotype efficiency are High. | pattern:dual_high_efficiency | pattern:dual_high_efficiency | pattern:dual_high_efficiency, pattern:efficiency_by_method, pattern:distribution_by_efficiency | 0.9353 | 24.95 |
| case_19 | Which pest orders have the highest RNAi efficiency? | pattern:efficiency_by_pest_order | pattern:efficiency_by_pest_order | pattern:efficiency_by_pest_order, pattern:efficiency_by_method, pattern:gene_by_high_efficiency_rate | 1.0 | 25.82 |
| case_20 | Which delivery material gives the highest efficiency in SIGS? | pattern:efficiency_by_delivery | pattern:efficiency_by_delivery | pattern:efficiency_by_delivery, pattern:method_vs_method_same_gene, pattern:efficiency_by_pest_order | 1.0 | 31.67 |
| case_21 | What's the distribution of RNA types across the database? | pattern:rna_type_distribution | pattern:rna_type_distribution | pattern:rna_type_distribution, pattern:genes_by_type, pattern:references_with_most_records | 1.0 | 29.72 |
| case_22 | Which methods use siRNA most often? | pattern:rna_type_by_method | pattern:rna_type_by_method | pattern:rna_type_by_method, pattern:method_adoption_overview, pattern:transformation_method_distribution | 1.0 | 27.76 |
| case_23 | What's the typical dsRNA length range? | pattern:rna_length_range | pattern:rna_length_range | pattern:rna_length_range, pattern:duration_analysis, pattern:rna_length_vs_efficiency | 1.0 | 28.59 |
| case_24 | Does longer dsRNA lead to better knockdown? | pattern:rna_length_vs_efficiency | pattern:rna_length_vs_efficiency | pattern:rna_length_vs_efficiency, pattern:efficiency_by_rna_type, pattern:dosage_vs_efficiency | 0.9505 | 37.34 |
| case_25 | Which transgenic plants are used most in HIGS? | pattern:transgenic_plants_ranking | pattern:transgenic_plants_ranking | pattern:transgenic_plants_ranking, pattern:rna_type_by_method, pattern:plant_effectiveness_for_pest | 0.9976 | 22.99 |
| case_26 | Which transgenic plant works best against Bemisia tabaci? | pattern:plant_effectiveness_for_pest | pattern:plant_effectiveness_for_pest | pattern:plant_effectiveness_for_pest, pattern:transgenic_plants_ranking, pattern:species_records_by_method | 0.9091 | 25.32 |
| case_27 | Which microbes are most commonly used in MIGS? | pattern:microbes_ranking | pattern:microbes_ranking | pattern:microbes_ranking, pattern:microbe_category_distribution, pattern:genes_by_type | 1.0 | 28.00 |
| case_28 | What is the distribution of microbe categories? | pattern:microbe_category_distribution | pattern:microbe_category_distribution | pattern:microbe_category_distribution, pattern:microbes_ranking, pattern:rna_type_distribution | 0.8953 | 24.44 |
| case_29 | Which viruses are used for VIGS? | pattern:virus_ranking | pattern:virus_ranking | pattern:virus_ranking, pattern:transgenic_plants_ranking, pattern:sigs_dosage_exploration | 1.0 | 26.21 |
| case_30 | Which transformation method is most common? | pattern:transformation_method_distribution | pattern:transformation_method_distribution | pattern:transformation_method_distribution, pattern:rna_type_by_method, pattern:method_adoption_overview | 1.0 | 30.69 |
| case_31 | What dosages are used in SIGS experiments? | pattern:sigs_dosage_exploration | pattern:sigs_dosage_exploration | pattern:sigs_dosage_exploration, pattern:rna_length_range, pattern:rna_type_distribution | 1.0 | 29.84 |
| case_32 | Find the paper about transgenic tobacco and whiteflies. | pattern:search_by_paper_title | pattern:search_by_paper_title | pattern:search_by_paper_title, pattern:gene_by_pest_order_efficiency, pattern:transgenic_plants_ranking | 0.9614 | 31.49 |
| case_33 | Which papers contributed the most data to the database? | pattern:references_with_most_records | pattern:references_with_most_records | pattern:references_with_most_records, pattern:rna_type_distribution, pattern:method_adoption_overview | 1.0 | 31.94 |
| case_34 | Which records are missing a DOI? | pattern:records_without_doi | pattern:records_without_doi | pattern:records_without_doi, pattern:species_ranking_by_records, pattern:missing_efficiency | 1.0 | 30.20 |
| case_35 | Which references studied more than three pest species? | pattern:papers_covering_multiple_species | pattern:papers_covering_multiple_species | pattern:papers_covering_multiple_species, pattern:multi_species_genes, pattern:species_ranking_by_records | 0.9669 | 35.64 |
| case_36 | Which RNAi experiments caused pest death? | pattern:mortality_phenotypes | pattern:mortality_phenotypes | pattern:mortality_phenotypes, pattern:rna_length_range, pattern:duration_analysis | 0.8852 | 31.07 |
| case_37 | What phenotypes are most common after RNAi? | pattern:phenotype_distribution | pattern:phenotype_by_method | pattern:phenotype_by_method, pattern:phenotype_distribution, pattern:phenotype_by_efficiency | 0.9621 | 27.08 |
| case_38 | What phenotypes are associated with High efficiency? | pattern:phenotype_by_efficiency | pattern:phenotype_by_efficiency | pattern:phenotype_by_efficiency, pattern:phenotype_by_method, pattern:mortality_phenotypes | 1.0 | 32.37 |
| case_39 | Compare phenotypic outcomes across RNAi methods. | pattern:phenotype_by_method | pattern:phenotype_by_method | pattern:phenotype_by_method, pattern:count_all_tables, pattern:phenotype_distribution | 0.9342 | 32.92 |
| case_40 | How many records are in the entire database? | pattern:count_all_tables | pattern:count_all_tables | pattern:count_all_tables, pattern:missing_efficiency, pattern:references_with_most_records | 1.0 | 30.36 |
| case_41 | How many records does each RNAi method have? | pattern:method_adoption_overview | pattern:method_adoption_overview | pattern:method_adoption_overview, pattern:count_all_tables, pattern:species_with_notes | 1.0 | 30.71 |
| case_42 | Compare SIGS and HIGS for Helicoverpa armigera. | pattern:method_vs_method_same_species | pattern:method_vs_method_same_species | pattern:method_vs_method_same_species, pattern:top_genes_by_species, pattern:species_records_by_method | 0.8576 | 23.07 |
| case_43 | Compare how the same target gene behaves across methods. | pattern:method_vs_method_same_gene | pattern:method_vs_method_same_gene | pattern:method_vs_method_same_gene, pattern:count_all_tables, pattern:top_genes_by_species | 0.874 | 29.14 |
| case_44 | Is feeding more effective than spraying? | pattern:feeding_method_comparison | pattern:efficiency_by_method | pattern:efficiency_by_method, pattern:dosage_vs_efficiency, pattern:species_efficiency_breakdown | 0.7279 | 28.85 |
| case_45 | What is the typical experiment duration? | pattern:duration_analysis | pattern:duration_analysis | pattern:duration_analysis, pattern:rna_length_range, pattern:dual_high_efficiency | 0.9479 | 31.19 |
| case_46 | Are most experiments lab or field based? | pattern:environment_by_method | pattern:environment_by_method | pattern:environment_by_method, pattern:rna_length_range, pattern:lc50_exploration | 1.0 | 31.94 |
| case_47 | What LC50 values are reported for dsRNA against Lepidoptera? | pattern:lc50_exploration | pattern:lc50_exploration | pattern:lc50_exploration, pattern:gene_by_pest_order_efficiency, pattern:species_ranking_by_records | 0.9212 | 28.69 |
| case_48 | Does higher dosage improve knockdown? | pattern:dosage_vs_efficiency | pattern:dosage_vs_efficiency | pattern:dosage_vs_efficiency, pattern:rna_length_vs_efficiency, pattern:efficiency_by_rna_type | 0.936 | 24.49 |
| case_49 | Which records are missing knockdown efficiency data? | pattern:missing_efficiency | pattern:missing_efficiency | pattern:missing_efficiency, pattern:records_without_doi, pattern:distribution_by_efficiency | 0.8679 | 23.49 |
| case_50 | Which target genes lack functional annotation? | pattern:missing_gene_function | pattern:missing_gene_function | pattern:missing_gene_function, pattern:top_genes_by_species, pattern:method_vs_method_same_gene | 1.0 | 25.20 |

## Notes
- This evaluation targets `QueryPatternIndex.search()` directly, i.e. the vector comparison layer.
- Exact hit means the expected pattern id appears at rank 1 / 3 / 5.
- A low score or empty result indicates the pattern layer fell back or the query missed the similarity threshold.