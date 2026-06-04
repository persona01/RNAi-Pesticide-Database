import json
import sys
sys.path.insert(0, '/app')

from services.llm_plan_generator import LlmPlanGenerator
from services.slot_validator import SlotValidator
from services.pipeline_context import PipelineContext
from services.semantic_frame_policy import SemanticFrameExtractor
from services.hybrid_retriever import HybridRetriever

query = 'Can you pull up the SIGS data for Spodoptera exigua?'
ctx = PipelineContext(query=query)

# Step 1: Retrieval
retriever = HybridRetriever()
hints = retriever.extract_hints(query)
ctx.retrieval.table_hints = hints.get('table_hints', [])
ctx.retrieval.schema_matches = hints.get('schema_matches', [])
ctx.retrieval.entity_hints = hints.get('entity_hints', {})
ctx.retrieval.gene_candidates = hints.get('gene_candidates', [])
ctx.retrieval.value_mappings = hints.get('value_mappings', [])

# Step 2: Semantic frame
extractor = SemanticFrameExtractor()
frame = extractor.extract(query)
ctx.signals.frame_operations = [fi.value for fi in frame.operations]
ctx.signals.frame_relations = frame.relations

# Step 3: LLM plan
gen = LlmPlanGenerator()
gen.generate(ctx)
print('=== LLM PLAN ===')
print('filters:', json.dumps(ctx.llm_plan.get('filters', []), indent=2))
print()

# Step 4: Slot validation
validator = SlotValidator()
validated = validator.validate_and_fix(ctx)
print('=== VALIDATED PLAN ===')
if validated:
    print('filters:', json.dumps(validated.get('filters', []), indent=2))
else:
    print('validated is None')
print()

# Check slot_fixes
print('=== SLOT FIXES ===')
print(ctx.slot_fixes)
