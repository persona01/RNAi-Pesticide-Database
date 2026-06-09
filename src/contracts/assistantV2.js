import Ajv2020 from 'ajv/dist/2020.js'
import assistantResponseSchema from './generated/assistant-response.schema.json'
import sseEnvelopeSchema from './generated/sse-envelope.schema.json'

const ajv = new Ajv2020({
  allErrors: true,
  strict: false,
})

const validateAssistantResponseSchema = ajv.compile(assistantResponseSchema)
const validateSseEnvelopeSchema = ajv.compile(sseEnvelopeSchema)

const assertValid = (validator, value, label) => {
  if (validator(value)) return value
  const details = ajv.errorsText(validator.errors, { separator: '; ' })
  throw new Error(`${label} contract validation failed: ${details}`)
}

export const validateAssistantResponse = (value) =>
  assertValid(validateAssistantResponseSchema, value, 'AssistantResponse')

export const validateSseEnvelope = (value) =>
  assertValid(validateSseEnvelopeSchema, value, 'SSE envelope')
