<script setup>
import { ref, provide, watch, onBeforeUnmount } from 'vue'
import { RouterLink, RouterView, useRoute } from 'vue-router'
import SvgIcon from './components/SvgIcon'
import logoLight from './assets/pandusafe_logo_light.png'
import logoDark from './assets/pandusafe_logo_dark.png'
import { mode } from './state/monitoring'
import AIChatbot from './components/AIChatbot.vue'

const route = useRoute()

// THEME
const dark = ref(localStorage.getItem('pandusafe-theme') === 'dark')

function toggleTheme() {
  dark.value = !dark.value
}

watch(dark, (value) => {
  localStorage.setItem('pandusafe-theme', value ? 'dark' : 'light')
})

provide('theme', { dark, toggleTheme })

// SIDEBAR
const collapsed = ref(localStorage.getItem('pandusafe-sidebar-collapsed') === 'true')

const mobileOpen = ref(false)

function toggleSidebar() {
  if (window.innerWidth <= 760) {
    mobileOpen.value = !mobileOpen.value
    return
  }

  collapsed.value = !collapsed.value
  localStorage.setItem('pandusafe-sidebar-collapsed', String(collapsed.value))
}

function closeMobileSidebar() {
  mobileOpen.value = false
}

watch(
  () => route.fullPath,
  () => {
    closeMobileSidebar()

    if (route.name === 'Login') {
      closePopup()
    }
  }
)

const pages = [
  { label: 'Overview', to: '/', icon: 'home' },
  { label: 'Alert History', to: '/alerts', icon: 'history' },
  { label: 'Emergency Contacts', to: '/contacts', icon: 'users' },
  { label: 'Settings', to: '/settings', icon: 'settings' },
]

// ALERT POPUP
const popup = ref(null)
const popupVisible = ref(false)
let popupTimer = null

function closePopup() {
  popupVisible.value = false

  if (popupTimer) {
    clearTimeout(popupTimer)
    popupTimer = null
  }
}

watch(mode, (value) => {
  if (value !== 'Warning' && value !== 'Critical') {
    closePopup()
    return
  }

  if (popupTimer) clearTimeout(popupTimer)

  popup.value = {
    severity: value,
    title: value === 'Critical' ? 'Critical Drowsiness Detected' : 'Drowsiness Warning',
    description:
      value === 'Critical'
        ? 'Severe signs of drowsiness detected. Stop driving safely and take a rest.'
        : 'Possible signs of drowsiness detected. Stay alert and consider taking a break.',
  }

  popupVisible.value = true

  popupTimer = setTimeout(() => {
    popupVisible.value = false
    popupTimer = null
  }, 3000)
})

onBeforeUnmount(() => {
  if (popupTimer) clearTimeout(popupTimer)
})
</script>

<template>
  <!-- LOGIN PAGE -->
  <RouterView v-if="route.name === 'Login'" />

  <!-- DASHBOARD LAYOUT -->
  <div
    v-else-if="route.meta.requiresAuth"
    class="shell"
    :class="{ dark, 'sidebar-collapsed': collapsed }"
  >
    <!-- MOBILE HEADER -->
    <header class="mobile-header">
      <button
        class="mobile-menu-button"
        type="button"
        aria-label="Open navigation"
        @click="mobileOpen = true"
      >
        <svg
          width="21"
          height="21"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          stroke-width="1.8"
          stroke-linecap="round"
        >
          <path d="M4 7h16M4 12h16M4 17h16" />
        </svg>
      </button>

      <img :src="dark ? logoDark : logoLight" alt="PanduSafe Logo" class="brand-logo mobile-logo" />

      <strong>PanduSafe</strong>
    </header>

    <!-- MOBILE BACKDROP -->
    <div v-if="mobileOpen" class="sidebar-backdrop" @click="closeMobileSidebar"></div>

    <!-- SIDEBAR -->
    <aside class="sidebar" :class="{ 'mobile-open': mobileOpen }">
      <!-- BRAND -->
      <div class="sidebar-header">
        <RouterLink
          to="/"
          class="sidebar-brand"
          :title="collapsed ? 'PanduSafe' : undefined"
          @click="closeMobileSidebar"
        >
          <img :src="dark ? logoDark : logoLight" alt="PanduSafe" class="brand-logo" />

          <span class="brand-name">PanduSafe</span>
        </RouterLink>
      </div>

      <!-- FLOATING CIRCULAR COLLAPSE BUTTON -->
      <button
        class="sidebar-toggle"
        type="button"
        :aria-label="collapsed ? 'Expand sidebar' : 'Collapse sidebar'"
        :title="collapsed ? 'Expand sidebar' : 'Collapse sidebar'"
        @click="toggleSidebar"
      >
        <svg
          class="desktop-toggle"
          width="18"
          height="18"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          stroke-width="2.5"
          stroke-linecap="round"
          stroke-linejoin="round"
          aria-hidden="true"
        >
          <path :d="collapsed ? 'm9 18 6-6-6-6' : 'm15 18-6-6 6-6'" />
        </svg>

        <span class="mobile-close" aria-hidden="true">×</span>
      </button>

      <!-- NAVIGATION -->
      <nav class="sidebar-nav" aria-label="Main navigation">
        <RouterLink
          v-for="page in pages"
          :key="page.to"
          :to="page.to"
          class="sidebar-link"
          :title="collapsed ? page.label : undefined"
          @click="closeMobileSidebar"
        >
          <SvgIcon :name="page.icon" :size="20" />

          <span class="sidebar-label">
            {{ page.label }}
          </span>
        </RouterLink>
      </nav>

      <!-- FOOTER -->
      <div class="sidebar-footer">
        <button
          type="button"
          class="theme-toggle"
          :title="collapsed ? (dark ? 'Light Mode' : 'Dark Mode') : undefined"
          :aria-label="dark ? 'Switch to light mode' : 'Switch to dark mode'"
          @click="toggleTheme"
        >
          <SvgIcon :name="dark ? 'sun' : 'moon'" :size="20" />

          <span class="sidebar-label">
            {{ dark ? 'Light Mode' : 'Dark Mode' }}
          </span>
        </button>
      </div>
    </aside>

    <!-- PAGE CONTENT -->
    <main class="content">
      <RouterView />
    </main>

    <AIChatbot />

    <!-- DROWSINESS POPUP -->
    <Transition name="alert-fade">
      <div v-if="popupVisible && popup" class="alert-popup-overlay" @click.self="closePopup">
        <div
          class="alert-popup"
          :class="popup.severity.toLowerCase()"
          role="alertdialog"
          aria-modal="true"
          :aria-label="popup.title"
        >
          <button
            class="alert-popup-close"
            type="button"
            aria-label="Close alert"
            @click="closePopup"
          >
            ×
          </button>

          <div class="alert-popup-icon">
            <SvgIcon name="alert" :size="29" />
          </div>

          <span class="alert-popup-severity"> {{ popup.severity }} Alert </span>

          <h2>{{ popup.title }}</h2>

          <p>{{ popup.description }}</p>

          <button class="alert-popup-action" type="button" @click="closePopup">Dismiss</button>

          <div :key="`${popup.severity}-${popupVisible}`" class="alert-popup-progress"></div>
        </div>
      </div>
    </Transition>
  </div>
</template>

<style>
/* APP LAYOUT */

.shell {
  display: flex;
  width: 100%;
  min-height: 100dvh;
  height: 100dvh;
  overflow: hidden;
}

.shell > .content {
  flex: 1 1 auto;
  width: auto;
  min-width: 0;
  min-height: 0;
  height: 100dvh;
  overflow: auto;
}

/* SIDEBAR */

.sidebar {
  position: relative;
  z-index: 10;
  display: flex;
  flex-direction: column;
  flex: 0 0 250px;
  width: 250px;
  height: 100dvh;
  padding: 0 13px 16px;
  background: var(--nav);
  border-right: 1px solid var(--line);
  overflow: visible;
  transition:
    width 0.25s ease,
    flex-basis 0.25s ease;
}

/* HEADER */

.sidebar-header {
  display: flex;
  align-items: center;
  height: 80px;
  min-height: 80px;
  padding: 0 10px;
}

.sidebar-brand {
  display: flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
  text-decoration: none;
  color: var(--text);
}

.brand-logo {
  width: 39px;
  height: 39px;
  flex-shrink: 0;
  object-fit: contain;
}

.brand-name {
  font-size: 19px;
  font-weight: 800;
  letter-spacing: -0.6px;
  white-space: nowrap;
}

/* FLOATING CIRCULAR COLLAPSE */

.sidebar-toggle {
  position: absolute;
  top: 50%;
  right: -17px;
  transform: translateY(-50%);
  z-index: 15;

  display: grid;
  place-items: center;

  width: 34px;
  height: 34px;
  min-width: 34px;
  min-height: 34px;
  aspect-ratio: 1 / 1;
  flex-shrink: 0;
  padding: 0;

  border: 1px solid var(--line);
  border-radius: 50%;

  background: var(--card);
  color: var(--muted);

  box-shadow: 0 2px 9px rgba(0, 0, 0, 0.1);
  cursor: pointer;
}

.sidebar-toggle:hover {
  background: var(--soft);
  color: #2563eb;
  box-shadow: 0 3px 12px rgba(0, 0, 0, 0.13);
}

.sidebar-toggle svg {
  width: 18px;
  height: 18px;
  display: block;
}

.mobile-close {
  display: none;
}

/* NAVIGATION */

.sidebar-nav {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding-top: 13px;
  flex: 1;
}

.sidebar-link,
.theme-toggle {
  display: flex;
  align-items: center;
  justify-content: flex-start;
  gap: 13px;

  width: 100%;
  min-height: 46px;
  padding: 11px 13px;

  border: none;
  border-radius: 10px;
  background: transparent;

  color: var(--muted);
  text-decoration: none;
  text-align: left;

  font-family: inherit;
  font-size: 13px;
  font-weight: 550;
  line-height: 1.4;

  transition:
    background 0.2s ease,
    color 0.2s ease;
}

.sidebar-link svg,
.theme-toggle svg {
  flex: 0 0 20px;
  width: 20px;
  height: 20px;
}

.sidebar-label {
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
}

.sidebar-link:hover,
.theme-toggle:hover {
  background: var(--soft);
  color: var(--text);
}

/* ACTIVE PAGE */

.sidebar-link.router-link-exact-active {
  background: #e8f0ff;
  color: #2563eb;
  font-weight: 700;
}

.shell.dark .sidebar-link.router-link-exact-active {
  background: rgba(59, 130, 246, 0.17);
  color: #93c5fd;
}

/* THEME BUTTON */

.sidebar-footer {
  padding-top: 14px;
  border-top: 1px solid var(--line);
}

.theme-toggle {
  cursor: pointer;
}

/* COLLAPSED SIDEBAR */

.shell.sidebar-collapsed .sidebar {
  flex-basis: 76px;
  width: 76px;
  padding-left: 10px;
  padding-right: 10px;
}

.shell.sidebar-collapsed .sidebar-header {
  justify-content: center;
  padding: 0;
}

.shell.sidebar-collapsed .sidebar-brand {
  justify-content: center;
  width: 100%;
}

.shell.sidebar-collapsed .brand-name,
.shell.sidebar-collapsed .sidebar-label {
  display: none;
}

.shell.sidebar-collapsed .sidebar-link,
.shell.sidebar-collapsed .theme-toggle {
  justify-content: center;
  padding: 11px;
}

/* MOBILE HEADER */

.mobile-header {
  display: none;
}

.sidebar-backdrop {
  display: none;
}

/* RESPONSIVE MOBILE */

@media (max-width: 760px) {
  .shell {
    display: flex;
    flex-direction: column;
  }

  .mobile-header {
    display: flex;
    align-items: center;
    gap: 11px;
    height: 62px;
    min-height: 62px;
    padding: 0 16px;
    background: var(--nav);
    border-bottom: 1px solid var(--line);
  }

  .mobile-header strong {
    font-size: 17px;
    color: var(--text);
  }

  .mobile-logo {
    width: 32px;
    height: 32px;
    object-fit: contain;
  }

  .mobile-menu-button {
    display: grid;
    place-items: center;
    width: 34px;
    height: 34px;
    padding: 0;
    border: 0;
    background: transparent;
    color: var(--text);
  }

  .sidebar {
    position: fixed;
    top: 0;
    left: 0;
    bottom: 0;
    z-index: 101;

    width: 250px !important;
    flex-basis: 250px !important;
    height: 100dvh;
    padding: 0 13px 16px !important;

    transform: translateX(-105%);
    transition: transform 0.25s ease;
  }

  .sidebar.mobile-open {
    transform: translateX(0);
  }

  .sidebar-backdrop {
    display: block;
    position: fixed;
    inset: 0;
    z-index: 100;
    background: rgba(0, 0, 0, 0.4);
  }

  .sidebar-header,
  .shell.sidebar-collapsed .sidebar-header {
    justify-content: flex-start;
    padding: 0 10px;
  }

  .shell.sidebar-collapsed .sidebar-brand {
    justify-content: flex-start;
    width: auto;
  }

  .shell.sidebar-collapsed .brand-name,
  .shell.sidebar-collapsed .sidebar-label {
    display: inline;
  }

  .shell.sidebar-collapsed .sidebar-link,
  .shell.sidebar-collapsed .theme-toggle {
    justify-content: flex-start;
    padding: 11px 13px;
  }

  .sidebar-toggle {
    top: 24px;
    right: 14px;
    transform: none;
    width: 32px;
    height: 32px;
    border: none;
    border-radius: 8px;
    box-shadow: none;
  }

  .sidebar-toggle .desktop-toggle {
    display: none;
  }

  .mobile-close {
    display: block;
    font-size: 25px;
    line-height: 1;
  }

  .shell > .content {
    flex: 1;
    width: 100%;
    height: auto;
    min-height: 0;
    overflow-y: auto;
  }
}

/* DROWSINESS POPUP */

.alert-popup-overlay {
  position: fixed;
  inset: 0;
  z-index: 200;
  display: grid;
  place-items: center;
  padding: 20px;
  background: rgba(9, 17, 31, 0.5);
}

.alert-popup {
  position: relative;
  width: min(100%, 420px);
  padding: 30px 28px 25px;
  overflow: hidden;
  border: 1px solid var(--line);
  border-radius: 18px;
  background: var(--card);
  color: var(--text);
  text-align: center;
  box-shadow: 0 25px 75px rgba(0, 0, 0, 0.23);
}

.alert-popup-close {
  position: absolute;
  top: 12px;
  right: 15px;
  border: 0;
  background: transparent;
  color: var(--muted);
  font-size: 25px;
  line-height: 1;
}

.alert-popup-icon {
  display: grid;
  place-items: center;
  width: 64px;
  height: 64px;
  margin: 0 auto 15px;
  border-radius: 50%;
}

.alert-popup.warning .alert-popup-icon {
  background: #fff0c8;
  color: #b97400;
}

.alert-popup.critical .alert-popup-icon {
  background: #ffe3e7;
  color: #db2e3e;
}

.alert-popup-severity {
  display: inline-block;
  margin-bottom: 8px;
  font-size: 12px;
  font-weight: 800;
  text-transform: uppercase;
  letter-spacing: 0.7px;
}

.alert-popup.warning .alert-popup-severity {
  color: #b97400;
}

.alert-popup.critical .alert-popup-severity {
  color: #db2e3e;
}

.alert-popup h2 {
  margin: 0 0 10px;
  font-size: 21px;
  font-weight: 800;
}

.alert-popup p {
  margin: 0;
  color: var(--muted);
  font-size: 13px;
  line-height: 1.65;
}

.alert-popup-action {
  width: 100%;
  margin-top: 22px;
  padding: 11px;
  border: none;
  border-radius: 9px;
  background: #2563eb;
  color: white;
  font-size: 13px;
  font-weight: 700;
}

.alert-popup-progress {
  position: absolute;
  left: 0;
  bottom: 0;
  height: 4px;
  width: 100%;
  background: #2563eb;
  transform-origin: left;
  animation: alert-progress 3s linear forwards;
}

.alert-popup.warning .alert-popup-progress {
  background: #e6a11b;
}

.alert-popup.critical .alert-popup-progress {
  background: #e34354;
}

@keyframes alert-progress {
  from {
    transform: scaleX(1);
  }
  to {
    transform: scaleX(0);
  }
}

.alert-fade-enter-active,
.alert-fade-leave-active {
  transition: opacity 0.2s ease;
}

.alert-fade-enter-from,
.alert-fade-leave-to {
  opacity: 0;
}
</style>
