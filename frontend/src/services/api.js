
/*
  PanduSafe Flask API

  Backend:
  http://127.0.0.1:5001

  Never expose Telegram bot tokens
  or detection API keys in Vue.
*/

export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL ||
  'http://127.0.0.1:5001'

export async function getDriverStatus() {
  const response = await fetch(
    `${API_BASE_URL}/api/status`
  )

  if (!response.ok) {
    throw new Error(
      'Unable to fetch driver status.'
    )
  }

  return response.json()
}

export async function getAlertHistory() {
  const response = await fetch(
    `${API_BASE_URL}/api/alerts`
  )

  if (!response.ok) {
    throw new Error(
      'Unable to fetch alert history.'
    )
  }

  return response.json()
}
