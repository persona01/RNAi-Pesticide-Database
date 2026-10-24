import input from '../../../tests/fixtures/workbench_report/input.json'
import artifact from '../../../tests/fixtures/workbench_report/artifact.json'

// C's frozen report fixture, adapted only to A's GET workspace/report envelopes.
export function createContractWorkbenchFixture() {
  const snapshot = JSON.parse(JSON.stringify(input.snapshot))
  return {
    workspace: {
      id: snapshot.workspace_id, title: 'Papers and sequences · synthetic contract example', revision: snapshot.revision,
      state: { schema_version: 'ai-workspace/1', materials: snapshot.materials, requests: snapshot.requests,
        selection: { material_ids: snapshot.materials.map((m) => m.id), request_ids: snapshot.requests.map((r) => r.id) } },
      reports: [{ id: snapshot.report_id, status: 'completed' }],
    },
    artifact: { ...JSON.parse(JSON.stringify(artifact)), id: snapshot.report_id, status: 'completed', input_snapshot: snapshot },
  }
}
