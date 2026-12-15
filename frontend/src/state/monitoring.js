
import { ref, computed } from 'vue'
import { auth } from '../firebase'

import {
  updateDriverStatus,
  saveAlertToFirebase,
  listenToAlertHistory,
  clearFirebaseAlertHistory
} from '../firebaseDatabase'

// =====================================
// CONFIGURATION
// =====================================

const DRIVER_HEARTBEAT_INTERVAL = 5000
let driverHeartbeatTimer = null

let activeUid = null
let sessionVersion = 0

const WARNING_TIMEOUT = 6000

const LED_API = (
  import.meta.env.VITE_LED_API_BASE ||
  'http://127.0.0.1:5001/api'
).replace(/\/$/, '')

const LED_POLL_INTERVAL = 2000

let ledPollTimer = null
let ledPollInFlight = null
let ledCommandQueue = Promise.resolve()

function hasActiveSession() {
  return Boolean(
    activeUid && auth.currentUser?.uid === activeUid
  )
}

function isCurrentSession(uid, version) {
  return (
    hasActiveSession() &&
    activeUid === uid &&
    sessionVersion === version
  )
}

// =====================================
// DUMMY GPS
// =====================================

const DUMMY_GPS = {
  latitude: 3.02125,
  longitude: 101.76112
}

// =====================================
// SHARED STATE
// =====================================

export const mode = ref('Normal')
export const warningLevel = ref(0)
export const prediction = ref('Unknown')
export const reminderOpen = ref(false)

export const location = ref({
  ...DUMMY_GPS,
  updated: new Date(),
  simulated: true
})

export const gpsBusy = ref(false)
export const gpsError = ref('')

export const contacts = ref([])
export const backendOnline = ref(false)
export const lastDetectionAt = ref(null)

export const simulationMode = ref(true)

export const simulationNotification = ref({
  status: 'idle',
  message: ''
})

const simulationAlerts = ref([])
const backendAlerts = ref([])

export const alerts = computed(() =>
  simulationMode.value
    ? simulationAlerts.value
    : backendAlerts.value
)

// =====================================
// LED STATUS
// =====================================

function emptyLedStatus() {
  return {
    online: false,
    broker_connected: false,
    status: 'Unknown',
    yellow: null,
    red: null,
    updated_at: null
  }
}

export const ledStatus = ref(emptyLedStatus())
export const ledStatusError = ref('')
export const ledControlError = ref('')

export const ledOnline = computed(
  () => ledStatus.value.online === true
)

export const yellowLedOn = computed(() =>
  ledOnline.value ? ledStatus.value.yellow : null
)

export const redLedOn = computed(() =>
  ledOnline.value ? ledStatus.value.red : null
)

// =====================================
// FORMATTING
// =====================================

export const formatTime = date =>
  date.toLocaleTimeString('en-GB', {
    hour12: false
  })

export const formatDate = date =>
  date.toLocaleDateString('en-GB', {
    day: '2-digit',
    month: 'short',
    year: 'numeric'
  })

export const coords = data =>
  data?.latitude != null &&
  data?.longitude != null
    ? `${Number(data.latitude).toFixed(5)}, ${Number(data.longitude).toFixed(5)}`
    : 'Unavailable'

// =====================================
// FACIAL INDICATORS
// =====================================

export const indicators = computed(() => ({
  eyes: mode.value === 'Normal'
    ? 'Open'
    : 'Closed',

  mouth: mode.value === 'Critical'
    ? 'Yawning'
    : 'Normal',

  head: mode.value === 'Critical'
    ? 'Nodding'
    : 'Forward'
}))

export const driverLabel = computed(
  () => mode.value
)

export const driverDescription = computed(() => ({
  Normal: 'Simulated indicators normal. Not a driving safety assessment.',
  Warning: 'Possible drowsiness detected. Rest is recommended.',
  Critical: 'Persistent drowsiness detected. Stop safely and rest.'
})[mode.value])

export const buzzerOn = computed(
  () => mode.value !== 'Normal'
)

// =====================================
// FIREBASE STATUS
// =====================================

async function syncSimulationToFirebase() {
  if (
    !hasActiveSession() ||
    !simulationMode.value
  ) return

  try {
    await updateDriverStatus({
      status: mode.value,
      eye: indicators.value.eyes,
      mouth: indicators.value.mouth,
      head: indicators.value.head,
      buzzer: buzzerOn.value,
      latitude: location.value?.latitude ?? null,
      longitude: location.value?.longitude ?? null,
      gps_simulated: location.value?.simulated ?? false
    })

  } catch (error) {
    console.error(
      'Firebase status sync failed:',
      error
    )
  }
}

// =====================================
// FIREBASE ALERTS
// =====================================

let unsubscribeAlertHistory = null

function normaliseFirebaseAlert(record) {
  const date = new Date(record.timestamp)
  const validDate = !Number.isNaN(date.getTime())

  return {
    ...record,

    date: record.date ||
      (validDate ? formatDate(date) : '—'),

    time: record.time ||
      (validDate ? formatTime(date) : '—'),

    warningDuration:
      record.warningDuration ??
      record.warning_duration ??
      0,

    criticalDuration:
      record.criticalDuration ??
      record.critical_duration ??
      0,

    location: record.location ?? (
      record.latitude != null &&
      record.longitude != null
        ? {
            latitude: Number(record.latitude),
            longitude: Number(record.longitude)
          }
        : null
    )
  }
}

function startFirebaseAlertListener() {
  if (
    unsubscribeAlertHistory ||
    !hasActiveSession()
  ) return

  const uid = activeUid
  const version = sessionVersion

  unsubscribeAlertHistory = listenToAlertHistory(
    records => {
      if (!isCurrentSession(uid, version)) return

      simulationAlerts.value =
        records.map(normaliseFirebaseAlert)
    },

    error => {
      if (sessionVersion !== version) return

      console.error(
        'Firebase alert listener error:',
        error
      )

      unsubscribeAlertHistory = null
    }
  )
}

async function syncAlertToFirebase(alert) {
  if (!hasActiveSession()) return

  try {
    await saveAlertToFirebase(alert)

  } catch (error) {
    console.error(
      'Firebase alert save failed:',
      error
    )
  }
}

// =====================================
// ALERT EPISODE
// =====================================

let currentEpisode = null
let warningTimer = null

function cancelWarningTimer() {
  if (warningTimer !== null) {
    clearTimeout(warningTimer)
    warningTimer = null
  }
}

function startWarningTimer() {
  cancelWarningTimer()

  warningTimer = setTimeout(() => {
    warningTimer = null

    if (
      simulationMode.value &&
      mode.value === 'Warning'
    ) {
      setMode('Critical')
    }

  }, WARNING_TIMEOUT)
}

function startEpisode() {
  const now = new Date()
  const timestamp = Date.now()

  currentEpisode = {
    id: crypto.randomUUID(),
    timestamp: now.toISOString(),
    startedAt: timestamp,
    status: 'Warning',
    warningStartedAt: timestamp,
    criticalStartedAt: null,

    location: location.value
      ? {
          latitude: Number(location.value.latitude),
          longitude: Number(location.value.longitude)
        }
      : null,

    gps_simulated:
      location.value?.simulated ?? false
  }
}

function escalateEpisode() {
  if (
    !currentEpisode ||
    currentEpisode.status === 'Critical'
  ) return

  currentEpisode.status = 'Critical'
  currentEpisode.criticalStartedAt = Date.now()
}

function finishEpisode() {
  if (!currentEpisode) return

  const finishedAt = Date.now()

  const totalDuration = Math.max(
    0,
    (finishedAt - currentEpisode.startedAt) / 1000
  )

  const warningEnd =
    currentEpisode.criticalStartedAt ?? finishedAt

  const warningDuration = Math.max(
    0,
    (warningEnd - currentEpisode.warningStartedAt) / 1000
  )

  const criticalDuration =
    currentEpisode.criticalStartedAt === null
      ? 0
      : Math.max(
          0,
          (finishedAt - currentEpisode.criticalStartedAt) / 1000
        )

  const startDate =
    new Date(currentEpisode.timestamp)

  const completedAlert = {
    id: currentEpisode.id,
    date: formatDate(startDate),
    time: formatTime(startDate),
    timestamp: currentEpisode.timestamp,
    end_time: new Date(finishedAt).toISOString(),

    status: currentEpisode.status,
    duration: totalDuration,

    warningDuration,
    criticalDuration,

    warning_duration: warningDuration,
    critical_duration: criticalDuration,

    location: location.value
      ? {
          latitude: Number(location.value.latitude),
          longitude: Number(location.value.longitude)
        }
      : currentEpisode.location,

    gps_simulated:
      location.value?.simulated ??
      currentEpisode.gps_simulated,

    simulated: true
  }

  simulationAlerts.value = [
    completedAlert,
    ...simulationAlerts.value
  ]

  void syncAlertToFirebase(completedAlert)

  currentEpisode = null
}

// =====================================
// TELEGRAM NOTIFICATION
// =====================================

async function notifySimulatedCritical() {
  if (!hasActiveSession() || !simulationMode.value) return

  const uid = activeUid
  const version = sessionVersion

  simulationNotification.value = {
    status: 'loading',
    message: 'Sending emergency notification...'
  }

  try {
    const data = await ledRequest(
      '/simulation/critical',
      uid,
      version,
      {
        method: 'POST',
        body: JSON.stringify({
          status: 'Critical'
        })
      },
      35000
    )

    if (!isCurrentSession(uid, version)) return

    simulationNotification.value = {
      status: data.sent > 0 && !data.failed
        ? 'success'
        : 'warning',

      message: data.status === 'no_contacts'
        ? 'No active test contact with sharing enabled.'
        : `Notifications sent: ${data.sent ?? 0}, failed: ${data.failed ?? 0}.`
    }

  } catch (error) {
    if (!isCurrentSession(uid, version)) return

    simulationNotification.value = {
      status: 'error',
      message: error.message
    }

    console.error(
      'Telegram notification failed:',
      error
    )
  }
}

// =====================================
// AUTHENTICATED API
// =====================================

async function ledRequest(
  path,
  uid,
  version,
  options = {},
  timeoutMs = 5000
) {
  if (!isCurrentSession(uid, version)) {
    throw new Error('Session changed')
  }

  const token =
    await auth.currentUser.getIdToken()

  if (!isCurrentSession(uid, version)) {
    throw new Error('Session changed')
  }

  const response = await fetch(
    `${LED_API}${path}`,
    {
      ...options,

      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${token}`
      },

      signal: AbortSignal.timeout(timeoutMs)
    }
  )

  const data =
    await response.json().catch(() => ({}))

  if (!response.ok) {
    throw new Error(
      data.error ||
      `API request failed: HTTP ${response.status}`
    )
  }

  return data
}

// =====================================
// REFRESH PHYSICAL LED STATUS
// =====================================

export async function refreshLedStatus() {
  if (!hasActiveSession()) return

  const uid = activeUid
  const version = sessionVersion

  if (ledPollInFlight === version) return

  ledPollInFlight = version

  try {
    const data = await ledRequest(
      '/led/status',
      uid,
      version
    )

    if (!isCurrentSession(uid, version)) return

    ledStatus.value =
      data.online === true &&
      typeof data.yellow === 'boolean' &&
      typeof data.red === 'boolean'
        ? data
        : {
            ...emptyLedStatus(),

            broker_connected:
              data.broker_connected === true,

            updated_at:
              data.updated_at ?? null
          }

    ledStatusError.value = ''

  } catch (error) {
    if (!isCurrentSession(uid, version)) return

    ledStatus.value = emptyLedStatus()
    ledStatusError.value = error.message

  } finally {
    if (ledPollInFlight === version) {
      ledPollInFlight = null
    }
  }
}

// =====================================
// LED CONTROL THROUGH FLASK AND MQTT
// =====================================

function syncLedControl() {
  if (
    !hasActiveSession() ||
    !simulationMode.value
  ) return

  const uid = activeUid
  const version = sessionVersion
  const status = mode.value

  ledControlError.value = ''

  ledCommandQueue = ledCommandQueue.then(async () => {
    if (
      !isCurrentSession(uid, version) ||
      !simulationMode.value ||
      mode.value !== status
    ) return

    try {
      await ledRequest(
        '/led/control',
        uid,
        version,
        {
          method: 'POST',

          body: JSON.stringify({
            status
          })
        }
      )

      if (!isCurrentSession(uid, version)) return

      ledControlError.value = ''

      void refreshLedStatus()

    } catch (error) {
      if (!isCurrentSession(uid, version)) return

      ledControlError.value = error.message

      console.error(
        'PanduSafe LED control:',
        error
      )
    }
  })
}

// =====================================
// DRIVER STATUS CONTROL
// =====================================

export function setMode(next) {
  if (!hasActiveSession()) return

  if (
    !['Normal', 'Warning', 'Critical'].includes(next)
  ) return

  if (!simulationMode.value) {
    simulationMode.value = true
    mode.value = 'Normal'
    warningLevel.value = 0
  }

  const previous = mode.value

  if (previous === next) return

  // NORMAL -> WARNING

  if (
    previous === 'Normal' &&
    next === 'Warning'
  ) {
    startEpisode()

    simulationNotification.value = {
      status: 'idle',
      message: ''
    }

    mode.value = 'Warning'
    warningLevel.value = 1

    startWarningTimer()

    syncLedControl()
    void syncSimulationToFirebase()

    return
  }

  // WARNING -> CRITICAL

  if (
    previous === 'Warning' &&
    next === 'Critical'
  ) {
    cancelWarningTimer()
    escalateEpisode()

    mode.value = 'Critical'
    warningLevel.value = 3

    syncLedControl()
    void syncSimulationToFirebase()
    void notifySimulatedCritical()

    return
  }

  // WARNING / CRITICAL -> NORMAL

  if (
    next === 'Normal' &&
    (
      previous === 'Warning' ||
      previous === 'Critical'
    )
  ) {
    cancelWarningTimer()
    finishEpisode()

    mode.value = 'Normal'
    warningLevel.value = 0
    reminderOpen.value = false

    syncLedControl()
    void syncSimulationToFirebase()

    return
  }

  console.warn(
    `Invalid simulation transition: ${previous} -> ${next}`
  )
}

// =====================================
// CLEAR ALERT HISTORY
// =====================================

export async function clearSimulationHistory() {
  if (
    !hasActiveSession() ||
    !simulationMode.value
  ) return

  try {
    await clearFirebaseAlertHistory()

  } catch (error) {
    console.error(
      'Firebase clear history failed:',
      error
    )
  }
}

// =====================================
// BACKEND STATUS
// =====================================

export async function refreshDriverStatus() {
  // Disabled until backend supports multi-user.
}

export async function refreshAlertHistory() {
  // Disabled until backend supports multi-user.
}

// =====================================
// LIVE MODE
// =====================================

export async function enableLiveMode() {
  console.warn(
    'Live mode is temporarily unavailable.'
  )
}

// =====================================
// START MONITORING
// =====================================

export function startMonitoring() {
  const user = auth.currentUser

  if (!user) return

  if (activeUid === user.uid) return

  stopMonitoring()

  activeUid = user.uid

  simulationAlerts.value = []

  startFirebaseAlertListener()

  void refreshLedStatus()

  ledPollTimer = setInterval(() => {
    void refreshLedStatus()
  }, LED_POLL_INTERVAL)

  void syncSimulationToFirebase()

  driverHeartbeatTimer = setInterval(() => {
    void syncSimulationToFirebase()
  }, DRIVER_HEARTBEAT_INTERVAL)
}

// =====================================
// STOP MONITORING
// =====================================

export function stopMonitoring() {
  sessionVersion += 1

  if (ledPollTimer !== null) {
    clearInterval(ledPollTimer)
    ledPollTimer = null
  }

  if (driverHeartbeatTimer !== null) {
    clearInterval(driverHeartbeatTimer)
    driverHeartbeatTimer = null
  }

  ledStatus.value = emptyLedStatus()
  ledStatusError.value = ''
  ledControlError.value = ''

  if (unsubscribeAlertHistory) {
    unsubscribeAlertHistory()
    unsubscribeAlertHistory = null
  }

  cancelWarningTimer()

  currentEpisode = null
  activeUid = null

  simulationAlerts.value = []
  backendAlerts.value = []
  contacts.value = []

  mode.value = 'Normal'
  warningLevel.value = 0
  prediction.value = 'Unknown'
  reminderOpen.value = false

  simulationMode.value = true
  backendOnline.value = false
  lastDetectionAt.value = null

  gpsBusy.value = false
  gpsError.value = ''

  location.value = {
    ...DUMMY_GPS,
    updated: new Date(),
    simulated: true
  }

  simulationNotification.value = {
    status: 'idle',
    message: ''
  }
}

// =====================================
// GPS LOCATION
// =====================================

export function updateLocation() {
  if (!hasActiveSession()) return

  gpsBusy.value = false
  gpsError.value = ''

  location.value = {
    ...DUMMY_GPS,
    updated: new Date(),
    simulated: true
  }

  void syncSimulationToFirebase()
}
