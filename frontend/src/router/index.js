import { createRouter, createWebHistory } from 'vue-router'
import { auth } from '../firebase'

import LoginView from '../views/LoginView.vue'
import OverviewView from '../views/OverviewView.vue'
import AlertHistoryView from '../views/AlertHistoryView.vue'
import EmergencyContactsView from '../views/EmergencyContactsView.vue'
import SettingsView from '../views/SettingsView.vue'

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),

  routes: [
    {
      path: '/login',
      name: 'Login',
      component: LoginView,
      meta: { guestOnly: true },
    },
    {
      path: '/',
      name: 'Overview',
      component: OverviewView,
      meta: { requiresAuth: true },
    },
    {
      path: '/alerts',
      name: 'Alert History',
      component: AlertHistoryView,
      meta: { requiresAuth: true },
    },
    {
      path: '/contacts',
      name: 'Emergency Contacts',
      component: EmergencyContactsView,
      meta: { requiresAuth: true },
    },
    {
      path: '/settings',
      name: 'Settings',
      component: SettingsView,
      meta: { requiresAuth: true },
    },
  ],
})

router.beforeEach(async (to) => {
  await auth.authStateReady()

  const isAuthenticated = !!auth.currentUser

  if (to.meta.requiresAuth && !isAuthenticated) {
    return '/login'
  }

  if (to.meta.guestOnly && isAuthenticated) {
    return '/'
  }

  return true
})

export default router