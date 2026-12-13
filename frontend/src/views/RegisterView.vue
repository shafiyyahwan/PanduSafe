<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  createUserWithEmailAndPassword,
  updateProfile
} from 'firebase/auth'
import { auth } from '../firebase'

const router = useRouter()

const name = ref('')
const email = ref('')
const password = ref('')
const confirmPassword = ref('')
const error = ref('')
const loading = ref(false)

async function register() {
  if (loading.value) return

  error.value = ''

  if (!name.value.trim()) {
    error.value = 'Please enter your name.'
    return
  }

  if (password.value.length < 8) {
    error.value = 'Password must contain at least 8 characters.'
    return
  }

  if (password.value !== confirmPassword.value) {
    error.value = 'Passwords do not match.'
    return
  }

  loading.value = true
  let accountCreated = false

  try {
    const credential = await createUserWithEmailAndPassword(
      auth,
      email.value.trim(),
      password.value
    )

    accountCreated = true

    await updateProfile(credential.user, {
      displayName: name.value.trim()
    })

    await router.replace('/')

  } catch (err) {
    console.error('Registration error:', err.code)

    if (accountCreated) {
      error.value = 'Account created, but profile setup failed.'
    } else if (err.code === 'auth/email-already-in-use') {
      error.value = 'This email address is already registered.'
    } else if (err.code === 'auth/invalid-email') {
      error.value = 'Please enter a valid email address.'
    } else if (err.code === 'auth/weak-password') {
      error.value = 'Please choose a stronger password.'
    } else {
      error.value = 'Unable to create account. Please try again.'
    }

  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="register-page">
    <div class="register-card">

      <h1>Pandu<span>Safe</span></h1>
      <h2>Create an account</h2>
      <p>Sign up to start monitoring your driving safety.</p>

      <form @submit.prevent="register">

        <label for="name">Name</label>
        <input
          id="name"
          v-model="name"
          type="text"
          placeholder="Enter your name"
          autocomplete="name"
          maxlength="80"
          required
        />

        <label for="email">Email address</label>
        <input
          id="email"
          v-model="email"
          type="email"
          placeholder="Enter your email"
          autocomplete="email"
          required
        />

        <label for="password">Password</label>
        <input
          id="password"
          v-model="password"
          type="password"
          placeholder="At least 8 characters"
          autocomplete="new-password"
          required
        />

        <label for="confirm-password">Confirm password</label>
        <input
          id="confirm-password"
          v-model="confirmPassword"
          type="password"
          placeholder="Confirm your password"
          autocomplete="new-password"
          required
        />

        <p v-if="error" class="error" role="alert">
          {{ error }}
        </p>

        <button type="submit" :disabled="loading">
          {{ loading ? 'Creating account...' : 'Sign up' }}
        </button>

      </form>

      <div class="auth-switch">
        Already have an account?
        <RouterLink to="/login">Sign in</RouterLink>
      </div>

      <div class="register-footer">
        PanduSafe · Intelligent Driver Monitoring
      </div>

    </div>
  </div>
</template>

<style scoped>
.register-page {
  min-height: 100dvh;
  display: flex;
  align-items: center;
  justify-content: center;
  background: #f1f5f9;
  padding: 24px;
  box-sizing: border-box;
  overflow-y: auto;
}

.register-card {
  width: 100%;
  max-width: 400px;
  padding: 36px;
  box-sizing: border-box;
  background: white;
  border: 1px solid #e2e8f0;
  border-radius: 20px;
  box-shadow: 0 10px 40px rgba(0, 0, 0, 0.06);
  color: #0f172a;
}

h1 {
  font-size: 30px;
  margin: 0 0 28px;
}

h1 span {
  color: #2563eb;
}

h2 {
  font-size: 24px;
  margin: 0 0 8px;
}

p {
  font-size: 13px;
  color: #64748b;
  line-height: 1.6;
}

form {
  display: flex;
  flex-direction: column;
  margin-top: 24px;
}

label {
  font-size: 13px;
  font-weight: 600;
  margin-bottom: 8px;
}

input {
  height: 44px;
  padding: 0 12px;
  margin-bottom: 18px;
  border: 1px solid #cbd5e1;
  border-radius: 8px;
  background: white;
  color: #0f172a;
  outline: none;
  font: inherit;
  box-sizing: border-box;
}

input:focus {
  border-color: #2563eb;
}

button {
  height: 44px;
  border: none;
  border-radius: 8px;
  background: #2563eb;
  color: white;
  font-weight: 600;
  cursor: pointer;
}

button:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.error {
  color: #dc2626;
  margin: 0 0 14px;
}

.auth-switch {
  margin-top: 20px;
  text-align: center;
  font-size: 13px;
  color: #64748b;
}

.auth-switch a {
  color: #2563eb;
  font-weight: 600;
  text-decoration: none;
}

.auth-switch a:hover {
  text-decoration: underline;
}

.register-footer {
  margin-top: 28px;
  font-size: 11px;
  color: #94a3b8;
  text-align: center;
}
</style>