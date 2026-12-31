import { listPredictions } from './predictionHistory.js'

export async function loadLatestPrediction(signal) {
  const timeout = AbortSignal.timeout(12000)
  const response = await listPredictions(signal ? AbortSignal.any([signal, timeout]) : timeout)
  if (response.status === 401) return { status: 'signedOut' }
  if (!response.ok) throw new Error('Prediction history unavailable')
  const records = await response.json()
  if (!Array.isArray(records)) throw new Error('Invalid prediction history')
  if (!records.length) return { status: 'empty' }

  // The history API sorts newest first, including a tie-breaker for equal timestamps.
  const [prediction] = records
  if (!prediction || typeof prediction.disease_class !== 'string' ||
      typeof prediction.display_name !== 'string' || typeof prediction.created_at !== 'string' ||
      !Number.isFinite(Date.parse(prediction.created_at)) ||
      !Number.isFinite(prediction.prediction_score) || prediction.prediction_score < 0 || prediction.prediction_score > 1) {
    throw new Error('Invalid latest prediction')
  }
  return { status: 'ready', prediction }
}

export function advisoryClass(manualClass, latest) {
  return manualClass || latest.prediction?.disease_class
}
