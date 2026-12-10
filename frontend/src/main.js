import { createApp } from 'vue'
import App from './App.vue'
import router from './router'
import './assets/main.css'

import { auth } from './firebase'
import { onAuthStateChanged } from 'firebase/auth'

import {
  startMonitoring,
  stopMonitoring
} from './state/monitoring'

createApp(App).use(router).mount('#app')

// Monitor Firebase authentication state
onAuthStateChanged(auth, (user) => {
  if (user) {
    startMonitoring()
  } else {
    stopMonitoring()
    router.replace('/login')
  }
})