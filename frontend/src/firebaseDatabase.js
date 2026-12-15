import {
  ref as dbRef,
  set,
  remove,
  onValue,
  serverTimestamp
} from 'firebase/database'

import { database, auth } from './firebase'


// Get current user's database path
function getUserPath(path) {
  const user = auth.currentUser

  if (!user) {
    throw new Error('User is not authenticated')
  }

  return `users/${user.uid}/${path}`
}

// Driver status
export function updateDriverStatus(data) {
  return set(dbRef(database, getUserPath('driverStatus')), {
    status: data.status,
    eye: data.eye,
    mouth: data.mouth,
    head: data.head,
    buzzer: Boolean(data.buzzer),
    latitude: data.latitude ?? null,
    longitude: data.longitude ?? null,
    gps_simulated: Boolean(data.gps_simulated),
    simulated: true,
    lastUpdated: serverTimestamp()
  })
}

export function listenToDriverStatus(callback) {
  return onValue(
    dbRef(database, getUserPath('driverStatus')),
    snapshot => {
      callback(snapshot.val())
    }
  )
}

// Alert history
export function saveAlertToFirebase(alert) {
  if (!alert?.id) {
    return Promise.reject(new Error('Alert ID is required'))
  }

  return set(
    dbRef(database, getUserPath(`alertHistory/${alert.id}`)),
    {
      id: alert.id,
      date: alert.date,
      time: alert.time,
      timestamp: alert.timestamp,
      end_time: alert.end_time,
      status: alert.status,
      duration: alert.duration,
      warningDuration: alert.warningDuration,
      criticalDuration: alert.criticalDuration,
      warning_duration: alert.warningDuration,
      critical_duration: alert.criticalDuration,
      latitude: alert.location?.latitude ?? null,
      longitude: alert.location?.longitude ?? null,
      location: alert.location ?? null,
      gps_simulated: Boolean(alert.gps_simulated),
      simulated: true,
      savedAt: Date.now()
    }
  )
}

export function listenToAlertHistory(callback, onError) {
  return onValue(
    dbRef(database, getUserPath('alertHistory')),
    snapshot => {
      const data = snapshot.val() || {}

      const history = Object.values(data).sort(
        (a, b) =>
          new Date(b.timestamp).getTime() -
          new Date(a.timestamp).getTime()
      )

      callback(history)
    },
    error => {
      console.error('Firebase alert listener failed:', error)
      if (onError) onError(error)
    }
  )
}

// Clear current user's alerts
export function clearFirebaseAlertHistory() {
  return remove(
    dbRef(database, getUserPath('alertHistory'))
  )
}