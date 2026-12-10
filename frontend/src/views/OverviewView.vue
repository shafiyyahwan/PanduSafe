<script setup>
import { ref, computed, onBeforeUnmount } from 'vue'

import { useRouter } from 'vue-router'
import SvgIcon from '../components/SvgIcon'

import {
  mode,
  indicators,
  driverDescription,
  buzzerOn,
  location,
  gpsBusy,
  gpsError,
  alerts,
  formatTime,
  coords,
  setMode,
  updateLocation,
} from '../state/monitoring'

const router = useRouter()

const cameraOn = ref(false)
const cameraLoading = ref(false)
const cameraError = ref('')
const cameraUrl = ref('')
const CAMERA_URL = 'http://localhost:8000'

const now = ref(new Date())

const clock = setInterval(() => {
  now.value = new Date()
}, 1000)

const recent = computed(() => alerts.value.slice(0, 3))

function formatDate(date) {
  if (!date) return '—'

  // Existing DD/MM/YYYY format
  const parts = date.split('/')
  if (parts.length === 3) {
    return `${parts[0]}/${parts[1]}/${parts[2].slice(-2)}`
  }

  return new Date(date).toLocaleDateString('en-GB', {
    day: '2-digit',
    month: '2-digit',
    year: '2-digit',
  })
}

function startCamera() {
  cameraError.value = ''
  cameraLoading.value = true
  cameraUrl.value = `${CAMERA_URL}/?t=${Date.now()}`
}

function handleCameraLoad() {
  cameraOn.value = true
  cameraLoading.value = false
}

function handleCameraError() {
  stopCamera()
  cameraError.value = 'Unable to connect to Raspberry Pi camera.'
}

function stopCamera() {
  cameraOn.value = false
  cameraLoading.value = false
  cameraUrl.value = ''
}

onBeforeUnmount(() => {
  stopCamera()
  clearInterval(clock)
})
</script>

<template>
  <div class="overview">
    <div class="left-stack">
      <!-- CAMERA FEED -->
      <section class="camera-card" aria-label="Camera feed">
        <div class="camera-top">
          <span class="camera-badge">
            <span class="dot" :class="cameraOn ? 'green-dot' : 'grey-dot'"></span>

            Camera:
            {{ cameraLoading ? 'Connecting...' : cameraOn ? 'Online' : 'Offline' }}
          </span>

          <time>{{ formatTime(now) }}</time>
        </div>
        <img
          v-if="cameraUrl"
          v-show="cameraOn"
          :src="cameraUrl"
          class="video-feed"
          alt="Raspberry Pi Live Camera"
          @load="handleCameraLoad"
          @error="handleCameraError"
        />

        <div v-if="!cameraOn" class="camera-placeholder">
          <span class="video-icon">
            <SvgIcon name="video" :size="56" />
          </span>

          <h2>Camera Feed</h2>

          <p>No camera feed available</p>

          <button class="blue-button" @click="startCamera" :disabled="cameraLoading">
            <SvgIcon name="play" :size="17" />
            {{ cameraLoading ? 'Connecting...' : 'Start Camera' }}
          </button>
          <small v-if="cameraError" class="camera-error">
            {{ cameraError }}
          </small>
        </div>

        <button v-if="cameraOn" class="stop-camera" @click="stopCamera">Stop Camera</button>

        <div class="camera-bottom">
          <span>IR night-vision · Raspberry Pi 5</span>

          <span>
            {{ cameraOn ? 'Live camera feed' : 'No active feed' }}
          </span>
        </div>
      </section>

      <!-- RECENT ALERTS -->
      <section class="card alerts-card">
        <div class="section-heading">
          <h2 class="icon-heading">
            <SvgIcon name="bell" />
            Recent Alerts
          </h2>

          <button class="link-button" @click="router.push('/alerts')">
            View All History
            <SvgIcon name="arrow" :size="15" />
          </button>
        </div>

        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Date & Time</th>
                <th>Severity</th>
                <th>Duration</th>
                <th>Location</th>
              </tr>
            </thead>

            <tbody>
              <tr v-if="recent.length === 0">
                <td colspan="4" class="empty-row">No alerts recorded yet.</td>
              </tr>

              <tr v-for="a in recent" :key="a.id">
                <td>{{ formatDate(a.date) }} {{ a.time }}</td>

                <td>
                  <span class="pill" :class="a.status.toLowerCase()"> ● {{ a.status }} </span>
                </td>

                <td>
                  {{ a.duration == null ? '—' : `${Math.round(a.duration)}s` }}
                </td>

                <td>
                  <a
                    v-if="a.location?.latitude != null && a.location?.longitude != null"
                    :href="`https://www.google.com/maps?q=${a.location.latitude},${a.location.longitude}`"
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    View Map
                  </a>
                  <span v-else>Unavailable</span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </div>

    <div class="right-stack">
      <!-- DRIVER STATUS -->
      <section class="card driver-card" :class="mode.toLowerCase()">
        <h2>Driver Status</h2>

        <div class="driver-label">
          {{ mode }}
        </div>

        <p>{{ driverDescription }}</p>

        <div class="simulation-controls" aria-label="Simulation controls">
          <button
            v-for="m in ['Normal', 'Warning', 'Critical']"
            :key="m"
            :class="['simulate', m.toLowerCase(), { selected: mode === m }]"
            @click="setMode(m)"
          >
            {{ m }}
          </button>
        </div>

        <small class="sim-note"> Simulation controls · AI model not connected </small>
      </section>

      <!-- FACIAL INDICATORS -->
      <section class="card indicators-card">
        <h2>Facial Indicators</h2>

        <div class="indicator">
          <div>
            <strong class="icon-heading">
              <SvgIcon name="eye" />
              Eyes
            </strong>

            <small>Eye state</small>
          </div>

          <span class="pill" :class="indicators.eyes === 'Open' ? 'ok' : 'critical'">
            ● {{ indicators.eyes }}
          </span>
        </div>

        <div class="indicator">
          <div>
            <strong class="icon-heading">
              <SvgIcon name="mouth" />
              Mouth
            </strong>

            <small>Yawn detection</small>
          </div>

          <span class="pill" :class="indicators.mouth === 'Normal' ? 'ok' : 'critical'">
            ● {{ indicators.mouth }}
          </span>
        </div>

        <div class="indicator">
          <div>
            <strong class="icon-heading">
              <SvgIcon name="head" />
              Head
            </strong>

            <small>Head position</small>
          </div>

          <span class="pill" :class="indicators.head === 'Forward' ? 'ok' : 'critical'">
            ● {{ indicators.head }}
          </span>
        </div>
      </section>

      <!-- DEVICE STATUS -->
      <div class="device-grid">
        <!-- BUZZER -->
        <section class="card device-card">
          <h2 class="icon-heading">
            <SvgIcon name="volume" />
            Buzzer
          </h2>

          <div class="device-main">
            <span
              class="buzzer-value"
              :class="{
                'buzzer-active': buzzerOn,
              }"
            >
              {{ buzzerOn ? 'ON' : 'OFF' }}
            </span>
          </div>

          <p>
            {{ buzzerOn ? 'Simulated alarm active.' : 'Silent. Activates on drowsiness.' }}
          </p>
        </section>

        <!-- GPS -->
        <section class="card device-card">
          <div class="device-title">
            <h2 class="icon-heading">
              <SvgIcon name="pin" />
              GPS
            </h2>

            <span class="pill" :class="location ? 'ok' : 'neutral'">
              ●
              {{ location ? 'Available' : 'Unavailable' }}
            </span>
          </div>

          <div class="device-main gps-main">
            <template v-if="location">
              <strong>
                {{ location.latitude.toFixed(5) }}
                <br />
                {{ location.longitude.toFixed(5) }}
              </strong>
            </template>

            <strong v-else> —<br />— </strong>
          </div>

          <div class="gps-foot">
            <small>
              {{
                gpsError ||
                (location ? 'Browser location · Pi GPS pending' : 'No location data available.')
              }}
            </small>

            <button @click="updateLocation" :disabled="gpsBusy">
              {{ gpsBusy ? 'Locating…' : 'Update' }}
            </button>
          </div>
        </section>
      </div>
    </div>
  </div>
</template>
