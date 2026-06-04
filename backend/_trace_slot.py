import json
import sys
import logging
sys.path.insert(0, '/app')

logging.basicConfig(level=logging.DEBUG)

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
ctx.retrieval.entity_hints = hints.get('entity_hints', {})

# Step 2: Semantic frame
extractor = SemanticFrameExtractor()
frame = extractor.extract(query)
ctx.signals.frame_operations = [fi.value for fi in frame.operations]

# Step 3: LLM plan
gen = LlmPlanGenerator()
gen.generate(ctx)
print('LLM PLAN filters:', json.dumps(ctx.llm_plan.get('filters', []), indent=2))

# Step 4: Slot validation
validator = SlotValidator()
validator.validate_and_fix(ctx)

print()
print('VALIDATED PLAN:', ctx.validated_plan)
print()
print('SLOT FIXES:', ctx.slot_fixes)
