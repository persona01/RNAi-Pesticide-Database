import json
import sys
sys.path.insert(0, '/app')

from services.pipeline_context import PipelineContext
from services.gene_extractor import GeneExtractor

query = 'Can you pull up the SIGS data for Spodoptera exigua?'
ctx = PipelineContext(query=query)

extractor = GeneExtractor()
extractor.extract(ctx)

print('Query genes:', json.dumps(ctx.query_genes, indent=2, default=str))
