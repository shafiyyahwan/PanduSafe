
import { ref, computed } from 'vue'
import { auth } from '../firebase'

import {
  updateDriverStatus,
  saveAlertToFirebase,
  listenToAlertHistory,
  clearFirebaseAlertHistory
} from '../firebaseDatabase'

// Config
let activeUid = null
let sessionVersion = 0

function hasActiveSession() {
  return Boolean(
    activeUid && auth.currentUser?.uid === activeUid
  )
}

const WARNING_TIMEOUT = 6000

// Dummy GPS
const DUMMY_GPS = {
  latitude: 3.02125,
  longitude: 101.76112
}

// State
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

// Formatting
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
  data?.latitude != null && data?.longitude != null
    ? `${Number(data.latitude).toFixed(5)}, ${Number(data.longitude).toFixed(5)}`
    : 'Unavailable'

// Facial indicators
export const indicators = computed(() => ({
  eyes: mode.value === 'Normal' ? 'Open' : 'Closed',
  mouth: mode.value === 'Critical' ? 'Yawning' : 'Normal',
  head: mode.value === 'Critical' ? 'Nodding' : 'Forward'
}))

export const driverLabel = computed(() => mode.value)

export const driverDescription = computed(() => ({
  Normal: 'Simulated indicators normal. Not a driving safety assessment.',
  Warning: 'Possible drowsiness detected. Rest is recommended.',
  Critical: 'Persistent drowsiness detected. Stop safely and rest.'
})[mode.value])

export const buzzerOn = computed(
  () => mode.value !== 'Normal'
)

// Firebase status
async function syncSimulationToFirebase() {
  if (!hasActiveSession() || !simulationMode.value) return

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
    console.error('Firebase status sync failed:', error)
  }
}

// Firebase alerts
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
  if (unsubscribeAlertHistory || !hasActiveSession()) return

  const uid = activeUid
  const version = sessionVersion

  unsubscribeAlertHistory = listenToAlertHistory(
    records => {
      if (
        !hasActiveSession() ||
        activeUid !== uid ||
        sessionVersion !== version
      ) return

      simulationAlerts.value =
        records.map(normaliseFirebaseAlert)
    },
    error => {
      if (sessionVersion !== version) return

      console.error('Firebase alert listener error:', error)
      unsubscribeAlertHistory = null
    }
  )
}

async function syncAlertToFirebase(alert) {
  if (!hasActiveSession()) return

  try {
    await saveAlertToFirebase(alert)
  } catch (error) {
    console.error('Firebase alert save failed:', error)
  }
}

// Alert episode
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
  ) {
    return
  }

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

  const startDate = new Date(currentEpisode.timestamp)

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

// Telegram notification
// Temporarily disabled until backend supports multi-user
async function notifySimulatedCritical() {
  if (!hasActiveSession()) return

  simulationNotification.value = {
    status: 'warning',
    message: 'Telegram integration temporarily unavailable.'
  }
}

// Flask sync
// Temporarily disabled until backend supports multi-user
async function syncSimulationState() {
  // Intentionally disabled during frontend migration.
}

// Simulation controls
export function setMode(next) {
  if (!hasActiveSession()) return

  if (
    !['Normal', 'Warning', 'Critical'].includes(next)
  ) {
    return
  }

  if (!simulationMode.value) {
    simulationMode.value = true
    mode.value = 'Normal'
    warningLevel.value = 0
  }

  const previous = mode.value

  if (previous === next) return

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

    void syncSimulationState()
    void syncSimulationToFirebase()
    return
  }

  if (
    previous === 'Warning' &&
    next === 'Critical'
  ) {
    cancelWarningTimer()
    escalateEpisode()

    mode.value = 'Critical'
    warningLevel.value = 3

    void syncSimulationState()
    void syncSimulationToFirebase()
    void notifySimulatedCritical()
    return
  }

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

    void syncSimulationState()
    void syncSimulationToFirebase()
    return
  }

  console.warn(
    `Invalid simulation transition: ${previous} -> ${next}`
  )
}

// Clear alerts
export async function clearSimulationHistory() {
  if (!hasActiveSession() || !simulationMode.value) return

  try {
    await clearFirebaseAlertHistory()

    // Firebase listener updates the current user's history.
  } catch (error) {
    console.error('Firebase clear history failed:', error)
  }
}

// Backend status
export async function refreshDriverStatus() {
  // Disabled until backend supports multi-user.
}

export async function refreshAlertHistory() {
  // Disabled until backend supports multi-user.
}

// Live mode
export async function enableLiveMode() {
  console.warn('Live mode is temporarily unavailable.')
}

// Monitoring
export function startMonitoring() {
  const user = auth.currentUser

  if (!user) return
  if (activeUid === user.uid) return

  stopMonitoring()

  activeUid = user.uid

  // Load alerts directly from Firebase
  simulationAlerts.value = []

  startFirebaseAlertListener()

  void syncSimulationToFirebase()
}

export function stopMonitoring() {
  sessionVersion += 1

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

// GPS
export function updateLocation() {
  if (!hasActiveSession()) return

  gpsBusy.value = false
  gpsError.value = ''

  location.value = {
    ...DUMMY_GPS,
    updated: new Date(),
    simulated: true
  }

  void syncSimulationState()
  void syncSimulationToFirebase()
}
