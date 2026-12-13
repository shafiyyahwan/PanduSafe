<script setup>
import { inject, ref } from 'vue'
import { useRouter } from 'vue-router'
import { signOut } from 'firebase/auth'
import { auth } from '../firebase'

const router = useRouter()

const theme = inject('theme')
const dark = theme.dark
const toggleTheme = theme.toggleTheme

const loading = ref(false)
const error = ref('')

async function logout() {
  if (loading.value) return

  loading.value = true
  error.value = ''

  try {
    await signOut(auth)
    await router.replace('/login')
  } catch (err) {
    console.error('Logout error:', err.code)
    error.value = 'Unable to log out. Please try again.'
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <section class="card subpage">
    <h1>Settings</h1>
    <p>Appearance and connection information</p>

    <div class="setting">
      <div>
        <strong>Appearance</strong>
        <small>Switch between light and dark theme</small>
      </div>

      <button class="outline-button" @click="toggleTheme">
        {{ dark ? 'Use Light Mode' : 'Use Dark Mode' }}
      </button>
    </div>

    <div class="setting">
      <div>
        <strong>Raspberry Pi</strong>
        <small>Backend connection</small>
      </div>
      <span class="pill neutral">Offline</span>
    </div>

    <div class="setting">
      <div>
        <strong>AI Detection Model</strong>
        <small>Facial indicator integration</small>
      </div>
      <span class="pill neutral">Not Connected</span>
    </div>

    <div class="setting">
      <div>
        <strong>Telegram Alerts</strong>
        <small>Emergency notifications</small>
      </div>
      <span class="pill neutral">Not Configured</span>
    </div>

    <div class="setting">
      <div>
        <strong>Account</strong>
        <small>Sign out of your PanduSafe account</small>
      </div>

      <button
        class="logout-button"
        :disabled="loading"
        @click="logout"
      >
        {{ loading ? 'Logging out...' : 'Logout' }}
      </button>
    </div>

    <p v-if="error" class="logout-error" role="alert">
      {{ error }}
    </p>
  </section>
</template>

<style scoped>
.logout-button {
  padding: 10px 18px;
  border: 1px solid #dc2626;
  border-radius: 8px;
  background: transparent;
  color: #dc2626;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  transition: 0.2s;
}

.logout-button:hover {
  background: #dc2626;
  color: white;
}

.logout-button:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.logout-error {
  color: #dc2626;
  font-size: 13px;
}
</style>