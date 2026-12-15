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
  alerts,
  formatTime,
  setMode,
  ledOnline,
  yellowLedOn,
  redLedOn,
} from '../state/monitoring'

const router = useRouter()

// Camera
const cameraOn = ref(false)
const cameraLoading = ref(false)
const cameraError = ref('')
const cameraUrl = ref('')
const CAMERA_URL = 'http://localhost:8000'

// Clock
const now = ref(new Date())

const clock = setInterval(() => {
  now.value = new Date()
}, 1000)

// Recent alerts
const recent = computed(() => alerts.value.slice(0, 3))

// Physical LED status
const ledLabel = computed(() => {
  if (!ledOnline.value) return '—'
  if (redLedOn.value && yellowLedOn.value) return 'Both ON'
  if (redLedOn.value) return 'Critical'
  if (yellowLedOn.value) return 'Warning'
  return 'OFF'
})

const ledClass = computed(() => {
  if (!ledOnline.value) return 'led-off'
  if (redLedOn.value) return 'led-critical'
  if (yellowLedOn.value) return 'led-warning'
  return 'led-off'
})

function formatDate(date) {
  if (!date) return '—'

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
      <section class="camera-card" :class="{ 'camera-live': cameraOn }" aria-label="Camera feed">
        <div class="camera-top">
          <span class="camera-badge">
            <span
              class="dot"
              :class="cameraOn ? 'green-dot' : 'grey-dot'"
            ></span>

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

          <button
            class="blue-button"
            @click="startCamera"
            :disabled="cameraLoading"
          >
            <SvgIcon name="play" :size="17" />

            {{ cameraLoading ? 'Connecting...' : 'Start Camera' }}
          </button>

          <small v-if="cameraError" class="camera-error">
            {{ cameraError }}
          </small>
        </div>

        <button
          v-if="cameraOn"
          class="stop-camera"
          @click="stopCamera"
        >
          Stop Camera
        </button>

      </section>

      <!-- RECENT ALERTS -->
      <section class="card alerts-card">
        <div class="section-heading">
          <h2 class="icon-heading">
            <SvgIcon name="bell" />
            Recent Alerts
          </h2>

          <button
            class="link-button"
            @click="router.push('/alerts')"
          >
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
                <td colspan="4" class="empty-row">
                  No alerts recorded yet.
                </td>
              </tr>

              <tr v-for="a in recent" :key="a.id">
                <td>{{ formatDate(a.date) }} {{ a.time }}</td>

                <td>
                  <span class="pill" :class="a.status.toLowerCase()">
                    ● {{ a.status }}
                  </span>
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
      <section
        class="card driver-card"
        :class="mode.toLowerCase()"
      >
        <h2>Driver Status</h2>

        <div class="driver-label">
          {{ mode }}
        </div>

        <p>{{ driverDescription }}</p>

        <div
          class="simulation-controls"
          aria-label="Simulation controls"
        >
          <button
            v-for="m in ['Normal', 'Warning', 'Critical']"
            :key="m"
            :class="['simulate', m.toLowerCase(), { selected: mode === m }]"
            @click="setMode(m)"
          >
            {{ m }}
          </button>
        </div>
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

          <span
            class="pill"
            :class="indicators.eyes === 'Open' ? 'ok' : 'critical'"
          >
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

          <span
            class="pill"
            :class="indicators.mouth === 'Normal' ? 'ok' : 'critical'"
          >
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

          <span
            class="pill"
            :class="indicators.head === 'Forward' ? 'ok' : 'critical'"
          >
            ● {{ indicators.head }}
          </span>
        </div>
      </section>

      <!-- DEVICE STATUS -->
      <div class="device-grid">

        <!-- BUZZER -->
        <section class="card device-card buzzer-card">
          <div class="device-title">
            <h2 class="icon-heading">
              <SvgIcon name="volume" />
              Buzzer
            </h2>

            <span class="pill neutral">
              ● Pending
            </span>
          </div>

          <div class="device-main">
            <span
              class="buzzer-value"
              :class="{ 'buzzer-active': buzzerOn }"
            >
              {{ buzzerOn ? 'ON' : 'OFF' }}
            </span>
          </div>
        </section>

        <!-- LED -->
        <section class="card device-card led-card">
          <div class="device-title">
            <h2 class="icon-heading">
              <svg
                xmlns="http://www.w3.org/2000/svg"
                width="18"
                height="18"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                stroke-width="1.8"
                stroke-linecap="round"
                stroke-linejoin="round"
                aria-hidden="true"
              >
                <path d="M9 18h6" />
                <path d="M10 22h4" />
                <path d="M15 14c.2-1.2 1-2 2-3a6 6 0 1 0-10 0c1 1 1.8 1.8 2 3" />
              </svg>

              LED
            </h2>

            <span
              class="pill"
              :class="ledOnline ? 'ok' : 'neutral'"
            >
              ● {{ ledOnline ? 'Online' : 'Offline' }}
            </span>
          </div>

          <div class="device-main">
            <span
              class="led-value"
              :class="ledClass"
            >
              {{ ledLabel }}
            </span>
          </div>
        </section>

        <!-- GPS -->
        <section class="card device-card gps-card">
          <div class="device-title">
            <h2 class="icon-heading">
              <SvgIcon name="pin" />
              GPS
            </h2>

            <span
              class="pill"
              :class="location && !location.simulated ? 'ok' : 'neutral'"
            >
              ● {{
                !location
                  ? 'Unavailable'
                  : location.simulated
                    ? 'Simulated'
                    : 'Available'
              }}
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

            <strong v-else>
              —<br />—
            </strong>
          </div>
        </section>

      </div>
    </div>
  </div>
</template>

<style scoped>
/* FULL-BLEED LIVE CAMERA */
.camera-card.camera-live {
  position: relative;
  overflow: hidden;
  isolation: isolate;
}

.camera-card.camera-live .video-feed {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  max-width: none;
  max-height: none;
  margin: 0;
  border-radius: 0;
  object-fit: cover;
  object-position: center;
  display: block;
  z-index: 0;
}

.camera-card.camera-live .camera-top {
  position: absolute;
  left: 0;
  right: 0;
  width: 100%;
  box-sizing: border-box;
  padding: 12px 16px;
  z-index: 1;
  color: #fff;
}

.camera-card.camera-live .camera-top {
  top: 0;
  background: linear-gradient(to bottom, rgba(0, 0, 0, 0.65), transparent);
}


.camera-card.camera-live .stop-camera {
  position: absolute;
  bottom: 48px;
  left: 50%;
  right: auto;
  top: auto;
  transform: translateX(-50%);
  z-index: 2;
}


/* DEVICE GRID */
.device-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  grid-template-rows: repeat(2, minmax(0, 1fr));
  gap: 14px;
  min-height: 0;
}

.device-grid > .device-card {
  display: flex;
  flex-direction: column;
  min-width: 0;
  min-height: 0;
  height: auto;
}

.buzzer-card {
  grid-column: 1;
  grid-row: 1;
}

.led-card {
  grid-column: 1;
  grid-row: 2;
}

.gps-card {
  grid-column: 2;
  grid-row: 1 / 3;
}

/* DEVICE HEADER */
.device-title {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.device-title h2 {
  margin: 0;
}

.device-title .pill {
  flex-shrink: 0;
  white-space: nowrap;
}

/* DEVICE CONTENT */
.device-grid .device-main {
  display: flex;
  align-items: center;
  justify-content: center;
  flex: 1;
  min-height: 0;
  padding: 10px 0;
}

.buzzer-card .buzzer-value {
  font-size: 24px;
  padding: 8px 22px;
}

/* LED STATUS */
.led-value {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 999px;
  padding: 8px 22px;
  font-size: 24px;
  font-weight: 800;
  line-height: 1.2;
}

.led-off {
  color: #94a3b8;
  background: rgba(148, 163, 184, 0.14);
}

.led-warning {
  color: #eab308;
  background: rgba(234, 179, 8, 0.15);
}

.led-critical {
  color: #ef4444;
  background: rgba(239, 68, 68, 0.15);
}

.gps-main {
  text-align: center;
}

/* RESPONSIVE */
@media (max-width: 600px) {
  .device-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    grid-template-rows: auto auto;
    gap: 10px;
  }

  .buzzer-card {
    grid-column: 1;
    grid-row: 1;
  }

  .led-card {
    grid-column: 2;
    grid-row: 1;
  }

  .gps-card {
    grid-column: 1 / 3;
    grid-row: 2;
  }

  .device-grid .device-card {
    min-height: 130px;
  }

  .led-value,
  .buzzer-card .buzzer-value {
    font-size: 20px;
    padding: 8px 16px;
  }
}
</style>