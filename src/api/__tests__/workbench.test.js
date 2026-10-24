import { describe, expect, it } from 'vitest'
import { workbenchError } from '../workbench.js'

const failure = (status, data) => ({ response: { status, data }, message: `Request failed with status code ${status}` })

describe('workbenchError messages', () => {
  it('explains an unreachable backend instead of echoing the proxy status', () => {
    // The dev proxy answers with HTML, so axios sees no server payload.
    const message = workbenchError({ response: { status: 500, data: '<html>proxy error</html>' }, message: 'Request failed with status code 500' })
    expect(message).toBe('The workbench service is unreachable. Check that the backend is running, then try again.')
  })

  it('keeps the server message for a workbench storage failure', () => {
    expect(workbenchError(failure(503, { error: 'Workbench storage unavailable', code: 'WORKBENCH_UNAVAILABLE' })))
      .toBe('Workbench storage unavailable')
    expect(workbenchError(failure(503, {})))
      .toBe('The workbench storage is unavailable. Initialize the workbench schema and try again.')
  })

  it('keeps conflict, not-found and material states explicit', () => {
    expect(workbenchError(failure(409, { code: 'WORKBENCH_CONFLICT' }))).toContain('updated in another page')
    expect(workbenchError(failure(404, {}))).toContain('was not found')
    expect(workbenchError(failure(409, { code: 'MATERIALS_NOT_READY' }))).toContain('no usable extraction')
  })
})
