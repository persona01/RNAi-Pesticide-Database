import os
import json
import tiktoken
from pydantic import BaseModel, Field
from typing import Literal, Optional, List, Dict, Any
from scripts.document_parser import DocumentParser

# We lazily import DeepSeekExtractor to prevent circular/missing dependencies if not present globally
try:
    from services.llm_engine import DeepSeekExtractor
except ImportError:
    pass

# Load Schema Registry for Enum constraints
def load_registry():
    path = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'config', 'schema_registry.json')
    if os.path.exists(path):
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {"base_fields": {}, "specific_fields": {}}

REGISTRY = load_registry()

# Define Enums dynamically from Registry for prompt inject
def get_enums_description(category):
    lines = []
    base_fields = REGISTRY.get("base_fields", {})
    spec_fields = REGISTRY.get("specific_fields", {}).get(category, {})
    all_fields = {**base_fields, **spec_fields}
    for k, v in all_fields.items():
        if "enums" in v:
            lines.append(f"{k} MUST be one of: {v['enums']}")
    return "\n".join(lines)

# --- Pydantic Models for Validation (Layer 4) ---
class PaperClassification(BaseModel):
    category: Literal["sigs", "higs", "migs", "vigs", "others"] = Field(description="The recognized RNAi delivery method category.")
    reasoning: str = Field(description="Brief explanation of why this category was chosen.")

class FieldEvidence(BaseModel):
    value: Any = Field(None, description="The extracted value formatted as requested.")
    evidence_page: Optional[str] = Field(None, description="Page number where the evidence was found, e.g., 'Page 3'.")
    evidence_text: Optional[str] = Field(None, description="Exact text excerpt supporting this value.")
    confidence: float = Field(description="Confidence score: 0.0 to 1.0.")

class CommonFields(BaseModel):
    target_pest: Optional[FieldEvidence] = None
    pest_order: Optional[FieldEvidence] = None
    pest_developmental_stage: Optional[FieldEvidence] = None
    target_gene: Optional[FieldEvidence] = None
    gene_type: Optional[FieldEvidence] = None
    rna_type: Optional[FieldEvidence] = None
    rna_sequence: Optional[FieldEvidence] = None
    rna_length: Optional[FieldEvidence] = None
    knockdown_efficiency: Optional[FieldEvidence] = None
    phenotype: Optional[FieldEvidence] = None
    phenotypic_result: Optional[FieldEvidence] = None

class SigsRecord(CommonFields):
    delivery_material: Optional[FieldEvidence] = None
    feeding_material: Optional[FieldEvidence] = None
    dosage: Optional[FieldEvidence] = None
    lc50: Optional[FieldEvidence] = None

class HigsRecord(CommonFields):
    transgenic_plant: Optional[FieldEvidence] = None
    transformation_method: Optional[FieldEvidence] = None
    expression_system: Optional[FieldEvidence] = None
    vector: Optional[FieldEvidence] = None

class MigsRecord(CommonFields):
    microbe: Optional[FieldEvidence] = None
    microbe_category: Optional[FieldEvidence] = None
    yield_: Optional[FieldEvidence] = Field(None, alias="yield")
    vector: Optional[FieldEvidence] = None

class VigsRecord(CommonFields):
    virus: Optional[FieldEvidence] = None
    vector: Optional[FieldEvidence] = None

class OthersRecord(CommonFields):
    pass

class SigsExtractionForm(BaseModel):
    records: List[SigsRecord]
class HigsExtractionForm(BaseModel):
    records: List[HigsRecord]
class MigsExtractionForm(BaseModel):
    records: List[MigsRecord]
class VigsExtractionForm(BaseModel):
    records: List[VigsRecord]
class OthersExtractionForm(BaseModel):
    records: List[OthersRecord]

CATEGORY_MODELS = {
    "sigs": SigsExtractionForm,
    "higs": HigsExtractionForm,
    "migs": MigsExtractionForm,
    "vigs": VigsExtractionForm,
    "others": OthersExtractionForm,
}

class LlamaIndexRagExtractor:
    """Layer 2: Extraction using targeted chunks & Fallback Logic"""

    def __init__(self):
        self.parser = DocumentParser()
        self.extractor = DeepSeekExtractor()

    def _get_classification(self, document_text: str) -> PaperClassification:
        schema = PaperClassification.model_json_schema()
        prompt = (
            "You are an RNAi research classifier. Based on the following document excerpts, "
            "classify the paper into exactly ONE delivery method category.\n\n"
            "CATEGORIES:\n"
            "- sigs: Spray-Induced Gene Silencing\n"
            "- higs: Host-Induced Gene Silencing\n"
            "- migs: Microbe-Induced Gene Silencing\n"
            "- vigs: Virus-Induced Gene Silencing\n"
            "- others: Non-specific delivery methods (injection, etc.)"
        )
        result_json = self.extractor.extract_structured_data(
            system_prompt=prompt,
            user_content=document_text,
            response_format_schema=schema
        )
        return PaperClassification.model_validate(result_json)

    def _extract_data(self, cat: str, full_text: str, model_cls, is_retry: bool = False, missing_fields: List[str] = None):
        target_schema = model_cls.model_json_schema()
        enum_constraints = get_enums_description(cat)
        
        prompt = (
            f"You are a professional RNAi data extraction expert.\n"
            f"Classified category: **{cat.upper()}**.\n"
            f"{'You are performing a RETRY for the following MISSING fields: ' + ', '.join(missing_fields) if is_retry else 'Extract all experimental records.'}\n"
            f"Focus on the required schema. Ensure every field has a value, evidence_page, evidence_text, and confidence.\n\n"
            f"ENUM CONSTRAINTS:\n{enum_constraints}\n\n"
            f"RULES:\n"
            f"1. If a field value cannot be found, set value to null. NEVER fabricate data.\n"
            f"2. Strict matching for Enums.\n"
            f"3. Return the exact nucleotide sequence for RNA if available.\n"
        )
        
        # Token check
        encoder = tiktoken.get_encoding("cl100k_base")
        if len(encoder.encode(full_text)) > 60000:
            full_text = full_text[:200000] # Cap as safety

        result_json = self.extractor.extract_structured_data(
            system_prompt=prompt,
            user_content=full_text,
            response_format_schema=target_schema
        )
        return model_cls.model_validate(result_json)

    def process_pdf(self, file_path: str) -> Dict[str, Any]:
        print(f"-> Parsing PDF: {file_path}")
        pages = self.parser.parse_pdf(file_path)
        
        # Classification uses high-value pages (First 5 pages usually cover abstract/methods)
        high_value_text = "\n\n".join([f"--- Page {p['page_num']} ---\n{p['content']}" for p in pages[:5]])
        
        print("-> Classifying Paper via LLM on high-value segments...")
        classification = self._get_classification(high_value_text)
        print(f"Classification: {classification.category} - {classification.reasoning}")
        
        cat = classification.category
        if cat not in CATEGORY_MODELS:
            cat = "others"
            
        full_text = "\n\n".join([f"--- Page {p['page_num']} ---\n{p['content']}" for p in pages])
        extraction_model = CATEGORY_MODELS[cat]
        
        print(f"-> Extracting structured data for {cat} schema...")
        validated_records_obj = self._extract_data(cat, full_text, extraction_model)
        
        # Fallback & Retry Logic
        # Check if critical fields (target_gene, rna_type) are missing
        for i, record in enumerate(validated_records_obj.records):
            missing = []
            if not record.target_gene or not record.target_gene.value:
                missing.append("target_gene")
            if not record.rna_type or not record.rna_type.value:
                missing.append("rna_type")
                
            if missing:
                print(f"-> Missing critical fields {missing} in record {i}. Initiating Fallback Retry...")
                retry_output = self._extract_data(cat, full_text, extraction_model, is_retry=True, missing_fields=missing)
                
                # Merge retry output back into record if it found something
                if retry_output.records:
                    retry_rec = retry_output.records[0]
                    if retry_rec.target_gene and retry_rec.target_gene.value:
                        record.target_gene = retry_rec.target_gene
                        print("-> Recovered target_gene!")
                    if retry_rec.rna_type and retry_rec.rna_type.value:
                        record.rna_type = retry_rec.rna_type
                        print("-> Recovered rna_type!")

        # Serialize & Flatten for DB sync requirements, isolating `.value` from `FieldEvidence`
        records_out = []
        for r_obj in validated_records_obj.records:
            flat_r = {}
            for k, v in r_obj.model_dump().items():
                if v and isinstance(v, dict) and 'value' in v:
                    if v['value'] is not None:
                        flat_r[k] = v['value']
                else:
                    flat_r[k] = v
            records_out.append(flat_r)
            
        return {
            "category": classification.category,
            "classification_reasoning": classification.reasoning,
            "records": records_out
        }
