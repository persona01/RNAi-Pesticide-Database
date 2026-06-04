import json
import sys
sys.path.insert(0, '/app')

from services.llm_plan_generator import LlmPlanGenerator
from services.pipeline_context import PipelineContext
from services.semantic_frame_policy import SemanticFrameExtractor

query = 'Can you pull up the SIGS data for Spodoptera exigua?'
ctx = PipelineContext(query=query)

extractor = SemanticFrameExtractor()
frame = extractor.extract(query)
ctx.signals.frame_operations = [fi.value for fi in frame.operations]
ctx.signals.frame_relations = frame.relations

# Add retrieval hints
ctx.retrieval.table_hints = ['sigs']
ctx.retrieval.entity_hints = {'species': ['Spodoptera exigua']}

gen = LlmPlanGenerator()
gen.generate(ctx)

print('=== LLM PLAN ===')
print(json.dumps(ctx.llm_plan, indent=2, default=str))
print()
print('=== ERRORS ===')
print(ctx.llm_plan_errors)
