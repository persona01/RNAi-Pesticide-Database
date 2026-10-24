"""Generate and persist an ordinary workbench report with local recovery files."""
import hashlib
import json
from pathlib import Path
import time
from backend_operator.ai_article_search_db import get_ai_article_search_db
from services.ai_service import _new_assistant_workflow, get_workbench_service
from services.ai_assistant.contracts import SessionState, WorkflowResult

workspace_id = '1e0e44de-9719-44a9-8de8-03c201972922'
folder = Path('/app/output/workbench_report_20261016_latency')
folder.mkdir(parents=True, exist_ok=True)
conn = get_ai_article_search_db()
try:
    owner = conn.execute('SELECT owner_session_id FROM ai_workspaces WHERE id=%s', (workspace_id,)).fetchone()['owner_session_id']
finally:
    conn.close()
service = get_workbench_service()
if (folder / 'created.json').exists():
    created = json.loads((folder / 'created.json').read_text())
    row = service.repository.get_report(owner, workspace_id, created['report_id'])
    from services.workbench.service import AnalysisRuntime
    from services.workbench.contracts import InputSnapshot
    from datetime import datetime
    snapshot = InputSnapshot.model_validate(row['input_snapshot'])
    context = AnalysisRuntime(snapshot=snapshot, owner_session_id=owner,
        authorized_submission_ids=tuple(m.source['submission_id'] for m in snapshot.materials if m.kind=='paper'),
        material_reader=service.read_material, deadline_at=datetime.fromisoformat(row['deadline_at']))
else:
    current = service.get_workspace(owner, workspace_id)
    question = ('根据所选论文已经提取的实验记录，生成中文分析报告：概述研究对象、靶基因、递送方式和实测结果；'
                '检索公共数据库中的相关实验案例，比较共同点和差异，并形成有证据支持的关联分析。'
                '只使用本次取得的证据，不推断未报告的实验值，不将相似性解释为已验证药效。')
    created = service.create_report(owner, workspace_id, expected_revision=current['revision'],
        material_ids=current['state']['selection']['material_ids'], request_ids=current['state']['selection']['request_ids'], question=question)
    (folder / 'created.json').write_text(json.dumps(created, ensure_ascii=False, indent=2))
    context = service.prepare_run(owner, workspace_id, created['report_id'])
print('REPORT_ID=' + context.report_id, flush=True)
started = time.perf_counter()
checkpoint = folder / 'workflow_result.json'
if checkpoint.exists():
    result = WorkflowResult.model_validate_json(checkpoint.read_text())
else:
    workflow = _new_assistant_workflow()
    gateway = workflow.planner.llm_call
    def logged_call(purpose, messages):
        digest = hashlib.sha256(json.dumps([purpose,messages], ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        target = folder / (purpose + '_' + digest + '.json')
        if target.exists():
            return json.loads(target.read_text())
        value = gateway(purpose, messages)
        target.write_text(json.dumps(value, ensure_ascii=False, indent=2))
        return value
    for stage in (workflow.planner, workflow.judge_stage, workflow.composer):
        stage.llm_call = logged_call
    def status(stage, detail=''):
        print(json.dumps({'elapsed_s':round(time.perf_counter()-started,1),'stage':stage,'detail':detail}, ensure_ascii=False), flush=True)
    result = workflow.run(context.question, request_id=context.report_id,
                          session_state=SessionState(), emit_status=status, analysis_context=context)
    checkpoint.write_text(result.model_dump_json(indent=2), encoding='utf-8')
service.finish_workflow(context, result)
artifact = service.get_report(owner, workspace_id, context.report_id)
(folder / 'artifact.json').write_text(json.dumps(artifact, ensure_ascii=False, indent=2), encoding='utf-8')
(folder / 'report.md').write_text(artifact.get('markdown',''), encoding='utf-8')
print('REPORT_COMPLETED', flush=True)
print(json.dumps({'timings':result.timings.model_dump(mode='json')},ensure_ascii=False), flush=True)
report = artifact['report']
papers = [uid for uid,entry in report['evidence_index'].items() if entry['source_kind']=='reader']
if not papers:
    raise RuntimeError('Report contains no Reader evidence')
network = service.get_match_network(owner, workspace_id, context.report_id, papers[0])
(folder / 'association.json').write_text(json.dumps(network, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps({'report_id':context.report_id,'status':artifact['status'],
    'findings':len(report.get('findings',[])),'paper_evidence':len(papers),
    'association_keys':list(network),'elapsed_s':round(time.perf_counter()-started,2)},ensure_ascii=False), flush=True)
