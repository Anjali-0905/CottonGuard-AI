const geocodingUrl = 'https://geocoding-api.open-meteo.com/v1/search'
const forecastUrl = 'https://api.open-meteo.com/v1/forecast'
const locationPath = '/auth/weather-location'
const fields = ['temperature_2m', 'relative_humidity_2m', 'apparent_temperature', 'wind_speed_10m', 'weather_code', 'precipitation']

const inRange = (value, low, high) => Number.isFinite(value) && value >= low && value <= high
const validTime = value => Number.isSafeInteger(value) && Math.abs(value) <= 8640000000000

export function isWeatherLocation(place) {
  return Boolean(place &&
    Number.isSafeInteger(place.id) && place.id > 0 &&
    typeof place.name === 'string' && place.name.trim() &&
    (place.region === null || typeof place.region === 'string') &&
    (place.country === null || typeof place.country === 'string') &&
    inRange(place.latitude, -90, 90) && inRange(place.longitude, -180, 180))
}

export function parsePlaces(data) {
  if (!data || data.error || !Number.isFinite(data.generationtime_ms) ||
      (data.results !== undefined && !Array.isArray(data.results))) throw new Error('invalid')
  return (data.results ?? []).map(result => ({
    id: result?.id, name: result?.name,
    region: result?.admin1 || result?.admin2 || null,
    country: result?.country || result?.country_code || null,
    latitude: result?.latitude, longitude: result?.longitude,
  })).map(place => {
    if (!isWeatherLocation(place)) throw new Error('invalid')
    return place
  })
}

export function parseWeather(data) {
  const { current, hourly, timezone } = data ?? {}
  if (data?.error || typeof timezone !== 'string' || !timezone ||
      !validTime(current?.time) || !Number.isSafeInteger(current.interval) || current.interval <= 0 ||
      !fields.every(key => Number.isFinite(current[key])) ||
      !inRange(current.relative_humidity_2m, 0, 100) || current.wind_speed_10m < 0 ||
      current.precipitation < 0 || !Number.isInteger(current.weather_code) ||
      !Array.isArray(hourly?.time) || !Array.isArray(hourly.precipitation_probability) ||
      hourly.time.length !== hourly.precipitation_probability.length ||
      !hourly.time.every((time, index) => validTime(time) && (index === 0 || time > hourly.time[index - 1])) ||
      !hourly.precipitation_probability.every(value => value === null || inRange(value, 0, 100))) {
    throw new Error('invalid')
  }
  try {
    new Intl.DateTimeFormat('en', { timeZone: timezone })
  } catch {
    throw new Error('invalid')
  }
  // The hourly probability describes the hour ending at its timestamp.
  const index = hourly.time.findIndex(time => time > current.time && time <= current.time + 3600)
  return {
    current, timezone,
    rainForecast: index >= 0 && hourly.precipitation_probability[index] !== null
      ? { probability: hourly.precipitation_probability[index], endsAt: hourly.time[index] }
      : null,
  }
}

function providerOptions(signal) {
  return { signal, credentials: 'omit', referrerPolicy: 'no-referrer' }
}

async function getJson(url, options) {
  const timeout = AbortSignal.timeout(12000)
  const signal = options?.signal ? AbortSignal.any([options.signal, timeout]) : timeout
  const response = await fetch(url, { ...options, signal })
  if (!response.ok) throw new Error(response.status === 401 && url === locationPath ? 'signedOut' : 'network')
  return response.json().catch(() => { throw new Error('invalid') })
}

export async function searchPlaces(name, language, signal) {
  const parameters = new URLSearchParams({ name, language, count: '8', format: 'json' })
  return parsePlaces(await getJson(`${geocodingUrl}?${parameters}`, providerOptions(signal)))
}

export async function currentWeather(place, signal) {
  const parameters = new URLSearchParams({
    latitude: place.latitude, longitude: place.longitude, current: fields.join(','),
    hourly: 'precipitation_probability', timezone: 'auto', timeformat: 'unixtime', forecast_hours: '3',
    temperature_unit: 'celsius', wind_speed_unit: 'kmh', precipitation_unit: 'mm',
  })
  return parseWeather(await getJson(`${forecastUrl}?${parameters}`, providerOptions(signal)))
}

export async function weatherLocation(options) {
  const result = await getJson(locationPath, { cache: 'no-store', ...options })
  if (result !== null && !isWeatherLocation(result)) throw new Error('invalid')
  return result
}

export function saveWeatherLocation(location) {
  return weatherLocation({
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(location),
  })
}

export function conditionKey(code) {
  if (code === 0) return 'clear'
  if (code === 1 || code === 2) return 'partlyCloudy'
  if (code === 3) return 'overcast'
  if (code === 45 || code === 48) return 'fog'
  if ([51, 53, 55, 56, 57].includes(code)) return 'drizzle'
  if ([61, 63, 65, 66, 67, 80, 81, 82].includes(code)) return 'rain'
  if ([71, 73, 75, 77, 85, 86].includes(code)) return 'snow'
  if ([95, 96, 99].includes(code)) return 'thunderstorm'
  return 'unknown'
}
