import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'backend'))
from services.ai_reader_pipeline.record_labels import label_public_records
from services.ai_reader_pipeline.presentation import build_public_result, require_public_result


def test_labels_use_title_and_deduplicated_record_order_without_changing_identity():
    source = {'document': {'title': '实验论文', 'source_file': 'file.pdf'}, 'display_records': [
        {'evidence_variant_id': 'variant-z'}, {'evidence_variant_id': 'variant-a'}, {'evidence_variant_id': 'variant-z'}]}
    value = label_public_records(source)
    assert [r['display_label'] for r in value['display_records']] == ['实验论文 · 001', '实验论文 · 002', '实验论文 · 001']
    assert [r['evidence_variant_id'] for r in value['display_records']] == ['variant-z', 'variant-a', 'variant-z']
    assert 'display_label' not in source['display_records'][0]
    assert label_public_records(value) == value


def test_filename_fallback_and_saved_labels_survive_later_reordering():
    value = label_public_records({'document': {'source_file': '原始论文.pdf'}, 'display_records': [
        {'evidence_variant_id': 'z'}, {'evidence_variant_id': 'a'}]})
    value['display_records'].reverse()
    assert label_public_records(value)['display_records'][0]['display_label'] == '原始论文 · 002'
    value['document']['source_file'] = '正确文件名.pdf'
    assert label_public_records(value, refresh=True)['display_records'][0]['display_label'] == '正确文件名 · 002'


def test_public_response_labels_are_generated_after_deduplication_and_legacy_readable():
    internal = {'publication': {'title': '论文标题'}, 'db_projections': [
        {'projection_id': 'p', 'entry_id': 'e', 'evidence_variant_id': 'v', 'record': {'Target Gene': 'A'}}]}
    value = build_public_result(internal, classification={}, document={'source_file': 'hash.pdf'})
    assert value['display_records'][0]['display_label'] == '论文标题 · 001'
    assert require_public_result(value) == value
