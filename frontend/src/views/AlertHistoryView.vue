<script setup>
import { ref, computed, watch, onMounted, onBeforeUnmount, nextTick } from 'vue'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'

import { alerts, simulationMode, clearSimulationHistory } from '../state/monitoring'

const dateFilter = ref('all')
const mapElement = ref(null)
let map = null
let markerLayer = null
const markersByAlert = new Map()
const selectedAlert = ref(null)
const totalCount = computed(() => filteredAlerts.value.length)
const totalCritical = computed(
  () => filteredAlerts.value.filter((a) => a.status?.toLowerCase() === 'critical').length,
)
const totalWarning = computed(
  () => filteredAlerts.value.filter((a) => a.status?.toLowerCase() === 'warning').length,
)

const filteredAlerts = computed(() => {
  const now = new Date()
  return alerts.value.filter((alert) => {
    if (dateFilter.value === 'all') return true
    const alertDate = new Date(alert.timestamp)
    if (Number.isNaN(alertDate.getTime())) return false
    if (dateFilter.value === 'today') {
      return (
        alertDate.getFullYear() === now.getFullYear() &&
        alertDate.getMonth() === now.getMonth() &&
        alertDate.getDate() === now.getDate()
      )
    }
    if (dateFilter.value === 'yesterday') {
      const yesterday = new Date(now)
      yesterday.setDate(now.getDate() - 1)
      return (
        alertDate.getFullYear() === yesterday.getFullYear() &&
        alertDate.getMonth() === yesterday.getMonth() &&
        alertDate.getDate() === yesterday.getDate()
      )
    }
    const days = Number(dateFilter.value)
    if (days === 7 || days === 30) {
      const start = new Date(now)
      start.setHours(0, 0, 0, 0)
      start.setDate(start.getDate() - (days - 1))
      return alertDate >= start && alertDate <= now
    }
    return true
  })
})

function getPosition(alert) {
  const latitude = Number(alert.location?.latitude)
  const longitude = Number(alert.location?.longitude)
  if (
    alert.location?.latitude == null ||
    alert.location?.longitude == null ||
    !Number.isFinite(latitude) ||
    !Number.isFinite(longitude) ||
    latitude < -90 ||
    latitude > 90 ||
    longitude < -180 ||
    longitude > 180
  )
    return null
  return [latitude, longitude]
}

const mappedAlerts = computed(() => filteredAlerts.value.filter((a) => getPosition(a)))
const criticalCount = computed(
  () => mappedAlerts.value.filter((a) => a.status?.toLowerCase() === 'critical').length,
)
const warningCount = computed(
  () => mappedAlerts.value.filter((a) => a.status?.toLowerCase() === 'warning').length,
)

function formatDate(date) {
  if (!date) return '—'
  const value = String(date).trim()
  const slash = value.match(/^(\d{1,2})\/(\d{1,2})\/(\d{2,4})$/)
  if (slash)
    return `${slash[1].padStart(2, '0')}/${slash[2].padStart(2, '0')}/${slash[3].slice(-2)}`
  const parsed = new Date(value)
  if (Number.isNaN(parsed.getTime())) return value
  return parsed.toLocaleDateString('en-GB', { day: '2-digit', month: '2-digit', year: '2-digit' })
}

function clearHistory() {
  if (!simulationMode.value) return
  if (window.confirm('Clear all completed simulation alerts?')) clearSimulationHistory()
}

function formatCoordinates(alert) {
  const position = getPosition(alert)
  return position ? `${position[0].toFixed(5)}, ${position[1].toFixed(5)}` : 'Unavailable'
}

function createAlertIcon(status, count) {
  const color = String(status).toLowerCase() === 'critical' ? '#ef4444' : '#f59e0b'
  const countLabel = count > 99 ? '99+' : String(count)
  // The white circle is centred at (24, 24) in the SVG viewBox.
  const fontSize = countLabel.length > 2 ? 10 : 13
  return L.divIcon({
    className: 'custom-alert-pin',
    html: `<svg xmlns="http://www.w3.org/2000/svg" width="36" height="48" viewBox="0 0 48 64" aria-hidden="true"><path d="M24 3C12 3 4 12 4 24C4 41 24 60 24 60S44 41 44 24C44 12 36 3 24 3Z" fill="${color}" stroke="white" stroke-width="2.5"/><circle cx="24" cy="24" r="12" fill="white"/><text x="24" y="25.5" font-size="${fontSize}" font-weight="700" text-anchor="middle" dominant-baseline="middle" fill="${color}">${countLabel}</text></svg>`,
    iconSize: [36, 48],
    iconAnchor: [18, 45],
    popupAnchor: [0, -42],
  })
}

// Group identical GPS coordinates into a single pin; preserve each underlying event.
const locationGroups = computed(() => {
  const groups = new Map()
  for (const alert of mappedAlerts.value) {
    const position = getPosition(alert)
    const key = `${position[0]},${position[1]}`
    if (!groups.has(key)) groups.set(key, { key, position, events: [] })
    groups.get(key).events.push(alert)
  }
  return [...groups.values()].map((group) => ({
    ...group,
    events: group.events.sort((a, b) => new Date(b.timestamp || 0) - new Date(a.timestamp || 0)),
    status: group.events.some((a) => String(a.status).toLowerCase() === 'critical')
      ? 'Critical'
      : 'Warning',
  }))
})

// Build a real Leaflet popup. DOM textContent prevents alert data from being
// interpreted as HTML; button handlers update the event without closing it.
function makeEventPopup(group, marker, initialIndex = 0) {
  let index = Math.min(Math.max(0, initialIndex), group.events.length - 1)
  const multiple = group.events.length > 1
  const root = document.createElement('div')
  root.className = 'alert-popup'

  const counter = document.createElement('div')
  counter.className = 'popup-counter'
  if (multiple) root.append(counter)

  const contentRow = document.createElement('div')
  contentRow.className = 'popup-content-row'
  const details = document.createElement('div')
  details.className = 'popup-details'
  const severity = document.createElement('div')
  severity.className = 'popup-severity'
  const when = document.createElement('div')
  const duration = document.createElement('div')
  const location = document.createElement('div')
  details.append(severity, when, duration, location)

  const previous = document.createElement('button')
  previous.type = 'button'
  previous.className = 'popup-arrow'
  previous.innerHTML =
    '<svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m15 18-6-6 6-6"/></svg>'
  previous.setAttribute('aria-label', 'Previous alert')
  const next = document.createElement('button')
  next.type = 'button'
  next.className = 'popup-arrow'
  next.innerHTML =
    '<svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m9 18 6-6-6-6"/></svg>'
  next.setAttribute('aria-label', 'Next alert')
  if (multiple) contentRow.append(previous)
  contentRow.append(details)
  if (multiple) contentRow.append(next)
  root.append(contentRow)

  function showEvent(newIndex) {
    index = Math.min(Math.max(0, newIndex), group.events.length - 1)
    const event = group.events[index]
    selectedAlert.value = event
    severity.textContent =
      String(event.status).toLowerCase() === 'critical' ? '🔴 Critical' : '🟠 Warning'
    when.textContent =
      `Date & Time: ${formatDate(event.date || event.timestamp)} ${event.time || ''}`.trim()
    duration.textContent = `Duration: ${event.duration == null ? '—' : `${Math.round(event.duration)}s`}`
    location.textContent = `Location: ${group.position[0].toFixed(5)}, ${group.position[1].toFixed(5)}`
    if (multiple) {
      counter.textContent = `${index + 1} of ${group.events.length}`
      previous.disabled = index === 0
      next.disabled = index === group.events.length - 1
    }
  }
  previous.addEventListener('click', (event) => {
    event.stopPropagation()
    if (index > 0) showEvent(index - 1)
  })
  next.addEventListener('click', (event) => {
    event.stopPropagation()
    if (index < group.events.length - 1) showEvent(index + 1)
  })
  L.DomEvent.disableClickPropagation(root)
  showEvent(index)
  // Open a fresh map popup on every click; do not bind it to the marker.
  // Binding inside a marker click handler can cause Leaflet to toggle it closed.
  L.popup({ className: 'alert-map-popup', maxWidth: 350, minWidth: 270, autoPan: true })
    .setLatLng(marker.getLatLng())
    .setContent(root)
    .openOn(map)
}

function renderMarkers() {
  if (!map || !markerLayer) return
  markerLayer.clearLayers()
  markersByAlert.clear()
  selectedAlert.value = null
  const bounds = []
  for (const group of locationGroups.value) {
    const marker = L.marker(group.position, {
      icon: createAlertIcon(group.status, group.events.length),
    })
    marker.addTo(markerLayer)
    for (const alert of group.events) markersByAlert.set(alert, { marker, group })
    marker.on('click', () => makeEventPopup(group, marker))
    bounds.push(group.position)
  }
  if (bounds.length === 1) map.setView(bounds[0], 14)
  else if (bounds.length > 1) map.fitBounds(bounds, { padding: [35, 35], maxZoom: 15 })
  else map.setView([3.139, 101.687], 10)
}

function focusAlert(alert) {
  const position = getPosition(alert)
  if (!map || !position) return
  const match = markersByAlert.get(alert)
  if (match) {
    const index = match.group.events.indexOf(alert)
    makeEventPopup(match.group, match.marker, index >= 0 ? index : 0)
  }
  mapElement.value?.scrollIntoView({ behavior: 'smooth', block: 'center' })
  map.flyTo(position, Math.max(map.getZoom(), 15), { animate: true, duration: 0.8 })
}

onMounted(async () => {
  await nextTick()
  if (!mapElement.value) return
  map = L.map(mapElement.value, { scrollWheelZoom: false }).setView([3.139, 101.687], 10)
  L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
    attribution:
      '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    maxZoom: 19,
  }).addTo(map)
  markerLayer = L.layerGroup().addTo(map)
  renderMarkers()
  requestAnimationFrame(() => map?.invalidateSize())
})

watch(mappedAlerts, () => renderMarkers(), { deep: true })

onBeforeUnmount(() => {
  map?.remove()
  map = null
  markerLayer = null
})
</script>

<template>
  <section class="card subpage">
    <div class="section-heading">
      <div>
        <h1>Alert History</h1>
      </div>
      <button
        v-if="simulationMode"
        class="outline-button"
        :disabled="alerts.length === 0"
        @click="clearHistory"
      >
        Clear History
      </button>
    </div>

    <div class="history-filter">
      <label for="date-filter">Filter by Date</label>
      <select id="date-filter" v-model="dateFilter" class="date-select">
        <option value="all">All Time</option>
        <option value="today">Today</option>
        <option value="yesterday">Yesterday</option>
        <option value="7">Last 7 Days</option>
        <option value="30">Last 30 Days</option>
      </select>
    </div>

    <!-- SUMMARY CARDS: COUNTS FOLLOW THE DATE FILTER -->
    <div class="alert-summary" aria-label="Alert summary">
      <div class="summary-card total-summary">
        <span class="summary-label">Total Alerts</span>
        <strong>{{ totalCount }}</strong>
      </div>
      <div class="summary-card warning-summary">
        <span class="summary-label">Warnings</span>
        <strong>{{ totalWarning }}</strong>
      </div>
      <div class="summary-card critical-summary">
        <span class="summary-label">Critical</span>
        <strong>{{ totalCritical }}</strong>
      </div>
    </div>

    <div class="map-section">
      <div class="map-heading">
        <h2>Alert Locations</h2>
        <div class="map-legend">
          <span><i class="legend-dot critical-dot"></i> Critical ({{ criticalCount }})</span>
          <span><i class="legend-dot warning-dot"></i> Warning ({{ warningCount }})</span>
        </div>
      </div>
      <div class="map-container">
        <div ref="mapElement" class="alert-map" aria-label="Map showing alert locations"></div>
        <div v-if="mappedAlerts.length === 0" class="map-empty">
          No alert locations available for this date range.
        </div>
      </div>
      <p class="map-note">
        {{ mappedAlerts.length }} mapped alert{{ mappedAlerts.length === 1 ? '' : 's' }} across
        {{ locationGroups.length }} location{{ locationGroups.length === 1 ? '' : 's' }} · Select a
        pin or table row to explore events.
      </p>
    </div>

    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Date &amp; Time</th>
            <th>Severity</th>
            <th>Duration</th>
            <th>Location (Lat, Long)</th>
          </tr>
        </thead>
        <tbody>
          <tr v-if="filteredAlerts.length === 0">
            <td colspan="4" class="empty-row">
              {{
                alerts.length === 0
                  ? 'No alerts recorded yet.'
                  : 'No alerts found for the selected date range.'
              }}
            </td>
          </tr>
          <tr
            v-for="a in filteredAlerts"
            :key="a.id"
            :id="`alert-row-${a.id}`"
            :class="{ 'clickable-alert': !!getPosition(a), 'selected-alert': selectedAlert === a }"
            :tabindex="getPosition(a) ? 0 : undefined"
            :aria-label="getPosition(a) ? `Show ${a.status} alert on map` : undefined"
            @click="focusAlert(a)"
            @keydown.enter.prevent="focusAlert(a)"
            @keydown.space.prevent="focusAlert(a)"
          >
            <td>{{ formatDate(a.date) }} {{ a.time }}</td>
            <td>
              <span class="pill" :class="a.status.toLowerCase()">● {{ a.status }}</span>
            </td>
            <td>{{ a.duration == null ? '—' : `${Math.round(a.duration)}s` }}</td>
            <td>
              <span class="gps-coordinates">{{ formatCoordinates(a) }}</span>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
    <div class="history-footer">
      Showing {{ filteredAlerts.length }} of {{ alerts.length }} alerts
    </div>
  </section>
</template>

<style scoped>
.alert-summary {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 14px;
  margin: 4px 0 22px;
}
.summary-card {
  display: flex;
  flex-direction: column;
  gap: 9px;
  padding: 17px 19px;
  border: 1px solid var(--border, #d9e0e8);
  border-radius: 12px;
  background: var(--card, #fff);
}
.summary-label {
  color: var(--muted, #64748b);
  font-size: 13px;
  font-weight: 600;
}
.summary-card strong {
  font-size: 29px;
  line-height: 1.1;
  font-weight: 800;
  font-variant-numeric: tabular-nums;
}
.warning-summary strong {
  color: #d97706;
}
.critical-summary strong {
  color: #dc3545;
}
.clickable-alert {
  cursor: pointer;
}

.gps-coordinates {
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}
.clickable-alert:hover {
  background: var(--soft, rgba(59, 130, 246, 0.07));
}
.selected-alert {
  background: rgba(59, 130, 246, 0.11);
}
.clickable-alert:focus-visible {
  outline: 2px solid #3b82f6;
  outline-offset: -2px;
}
@media (max-width: 600px) {
  .alert-summary {
    gap: 8px;
  }
  .summary-card {
    padding: 12px 10px;
  }
  .summary-label {
    font-size: 11px;
  }
  .summary-card strong {
    font-size: 23px;
  }
}

.history-filter {
  display: flex;
  align-items: center;
  gap: 12px;
  margin: 22px 0 18px;
}
.history-filter label {
  font-size: 13px;
  font-weight: 600;
  white-space: nowrap;
}
.date-select {
  min-width: 165px;
  padding: 10px 14px;
  border: 1px solid var(--border, #d9e0e8);
  border-radius: 9px;
  background: var(--card, #fff);
  color: inherit;
  font-family: inherit;
  font-size: 13px;
  cursor: pointer;
}
.date-select:focus {
  outline: 2px solid #3b82f6;
  outline-offset: 2px;
}
.map-section {
  margin: 8px 0 24px;
}
.map-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px;
  margin-bottom: 12px;
}
.map-heading h2 {
  font-size: 16px;
  font-weight: 750;
  margin: 0;
}
.map-legend {
  display: flex;
  align-items: center;
  gap: 16px;
  flex-wrap: wrap;
  font-size: 12px;
  color: var(--muted, #64748b);
}
.map-legend span {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
.legend-dot {
  width: 10px;
  height: 10px;
  border-radius: 50%;
  display: inline-block;
}
.critical-dot {
  background: #dc3545;
}
.warning-dot {
  background: #f59e0b;
}
.map-container {
  position: relative;
  border: 1px solid var(--border, #d9e0e8);
  border-radius: 12px;
  overflow: hidden;
}
.alert-map {
  height: 310px;
  width: 100%;
  z-index: 0;
}
.map-empty {
  position: absolute;
  left: 50%;
  top: 50%;
  transform: translate(-50%, -50%);
  z-index: 500;
  background: var(--card, #fff);
  color: var(--text, #1e293b);
  border: 1px solid var(--border, #d9e0e8);
  border-radius: 9px;
  padding: 12px 18px;
  font-size: 13px;
  text-align: center;
  box-shadow: 0 4px 15px rgba(0, 0, 0, 0.08);
  pointer-events: none;
}
.map-note {
  margin: 9px 0 0;
  font-size: 12px;
  color: var(--muted, #64748b);
}
.history-footer {
  margin-top: 16px;
  font-size: 12px;
  color: var(--muted, #64748b);
  text-align: right;
}
/* Leaflet supplies the only popup box; its contents have no nested cards. */
:global(.alert-map-popup .leaflet-popup-content-wrapper) {
  background: transparent;
  box-shadow: none;
  border: 0;
  border-radius: 0;
  padding: 0;
}
:global(.alert-map-popup .leaflet-popup-content) {
  margin: 0;
  width: auto !important;
}
:global(.alert-map-popup .leaflet-popup-tip-container) {
  display: none;
}
:global(.alert-map-popup .leaflet-popup-close-button) {
  z-index: 2;
  top: 5px !important;
  right: 5px !important;
  color: #64748b !important;
}
:global(.alert-popup) {
  display: flex;
  flex-direction: column;
  gap: 7px;
  min-width: 240px;
  padding: 24px 24px 20px;
  background: #fff;
  border-radius: 16px;
  box-shadow: 0 8px 28px rgba(15, 23, 42, 0.18);
  color: #1e293b;
  font-size: 12px;
}
:global(.alert-popup .popup-counter) {
  align-self: flex-end;
  color: #64748b;
  font-size: 11px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}
:global(.alert-popup .popup-content-row) {
  display: flex;
  align-items: center;
  gap: 8px;
}
:global(.alert-popup .popup-details) {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 8px;
  min-width: 0;
}
:global(.alert-popup .popup-severity) {
  font-weight: 700;
  font-size: 13px;
}
:global(.alert-popup .popup-arrow) {
  display: flex;
  align-items: center;
  justify-content: center;
  flex: 0 0 24px;
  width: 24px;
  height: 36px;
  padding: 0;
  border: 0;
  background: transparent;
  color: #334155;
  line-height: 1;
  cursor: pointer;
}
:global(.alert-popup .popup-arrow svg) {
  display: block;
}
:global(.alert-popup .popup-arrow:hover:not(:disabled)) {
  color: #0f172a;
}
:global(.alert-popup .popup-arrow:disabled) {
  opacity: 0.25;
  cursor: default;
}
:global(.alert-popup .popup-arrow:focus-visible) {
  outline: 2px solid #3b82f6;
  border-radius: 4px;
}
@media (max-width: 600px) {
  .history-filter {
    align-items: flex-start;
    flex-direction: column;
    gap: 8px;
  }
  .date-select {
    width: 100%;
  }
  .history-footer {
    text-align: left;
  }
  .alert-map {
    height: 270px;
  }
}
:global(.custom-alert-pin) {
  background: transparent;
  border: 0;
}
</style>
