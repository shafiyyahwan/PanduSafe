<script setup>
import { inject } from 'vue'
const theme = inject('theme')
const dark = theme.dark
const toggleTheme = theme.toggleTheme
</script>
<template>
      <section class="card subpage">
        <h1>Settings</h1>
        <p>Appearance and connection information</p>
        <div class="setting">
          <div><strong>Appearance</strong><small>Switch between light and dark theme</small></div>
          <button class="outline-button" @click="toggleTheme">
            {{ dark ? 'Use Light Mode' : 'Use Dark Mode' }}
          </button>
        </div>
        <div class="setting">
          <div><strong>Raspberry Pi</strong><small>Backend connection</small></div>
          <span class="pill neutral">Offline</span>
        </div>
        <div class="setting">
          <div><strong>AI Detection Model</strong><small>Facial indicator integration</small></div>
          <span class="pill neutral">Not Connected</span>
        </div>
        <div class="setting">
          <div><strong>Telegram Alerts</strong><small>Emergency notifications</small></div>
          <span class="pill neutral">Not Configured</span>
        </div>
      </section>
</template>
