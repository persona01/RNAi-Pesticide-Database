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
print('=== RETRIEVAL HINTS ===')
print('table_hints:', ctx.retrieval.table_hints)
print('entity_hints:', ctx.retrieval.entity_hints)
print()

# Step 2: Semantic frame
extractor = SemanticFrameExtractor()
frame = extractor.extract(query)
ctx.signals.frame_operations = [fi.value for fi in frame.operations]
ctx.signals.frame_relations = frame.relations
print('=== FRAME ===')
print('operations:', ctx.signals.frame_operations)
print('relations:', ctx.signals.frame_relations)
print()

# Step 3: LLM plan
gen = LlmPlanGenerator()
gen.generate(ctx)
print('=== LLM PLAN ===')
print(json.dumps(ctx.llm_plan, indent=2, default=str))
print()

# Step 4: Slot validation
validator = SlotValidator()
validated = validator.validate(ctx)
print('=== VALIDATED PLAN ===')
print(json.dumps(validated, indent=2, default=str))
print()

# Check if filters changed
llm_filters = ctx.llm_plan.get('filters', [])
validated_filters = validated.get('filters', []) if validated else []
print('=== FILTER COMPARISON ===')
print('LLM filters:', llm_filters)
print('Validated filters:', validated_filters)
