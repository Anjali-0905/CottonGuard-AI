const riskPath = '/auth/crop-risk'
export const assessmentSavedEvent = 'cottonguard-assessment-saved'
export const observationOptions = {
  yellowing: ['unsure', 'yes', 'no'],
  curling: ['unsure', 'yes', 'no'],
  wilting: ['unsure', 'yes', 'no'],
  spots: ['unsure', 'yes', 'no'],
  pests: ['unsure', 'yes', 'no'],
  extent: ['unknown', 'none', 'few', 'some', 'many'],
  soil: ['unknown', 'normal', 'waterlogged', 'dry'],
}
export const defaultObservations = {
  ...Object.fromEntries(Object.entries(observationOptions).map(([field, options]) => [field, options[0]])), notes: '',
}

export async function riskRequest(path = '', options = {}) {
  const { signal, ...request } = options
  const timeout = AbortSignal.timeout(20000)
  const response = await fetch(riskPath + path, {
    cache: 'no-store', ...request, signal: signal ? AbortSignal.any([signal, timeout]) : timeout,
  })
  if (!response.ok) {
    throw new Error(({ 401: 'signIn', 422: 'invalid', 409: 'retryConflict', 404: 'notFound' })[response.status] ?? 'unavailable')
  }
  return response.json()
}

export function createAssessment(observations, key) {
  return riskRequest('', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'Idempotency-Key': key },
    body: JSON.stringify(observations),
  })
}

export function latestApplicable(records, now = Date.now()) {
  const latest = Array.isArray(records) ? records[0] : null
  return latest?.applicable && ['low', 'elevated', 'high'].includes(latest.result?.indicator) && Date.parse(latest.result.valid_until) > now ? latest : null
}
