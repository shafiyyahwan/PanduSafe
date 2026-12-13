<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { signInWithEmailAndPassword, signOut } from 'firebase/auth'
import { auth } from '../firebase'

const router = useRouter()

const email = ref('')
const password = ref('')
const error = ref('')
const loading = ref(false)

async function login() {
  if (loading.value) return

  error.value = ''
  loading.value = true

  try {
    await signInWithEmailAndPassword(
      auth,
      email.value.trim(),
      password.value
    )

    await router.replace('/')

  } catch (err) {
    console.error('Login error:', err.code)
    error.value = 'Unable to sign in. Please check your credentials.'
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="login-page">
    <div class="login-card">

      <h1>Pandu<span>Safe</span></h1>
      <h2>Welcome back</h2>
      <p>Sign in to access your driver monitoring dashboard.</p>

      <form @submit.prevent="login">

        <label>Email address</label>
        <input
          v-model="email"
          type="email"
          placeholder="Enter your email"
          autocomplete="email"
          required
        />

        <label>Password</label>
        <input
          v-model="password"
          type="password"
          placeholder="Enter your password"
          autocomplete="current-password"
          required
        />

        <p v-if="error" class="error">
          {{ error }}
        </p>

        <button type="submit" :disabled="loading">
          {{ loading ? 'Signing in...' : 'Sign in' }}
        </button>

      </form>

      <div class="auth-switch">
  Don't have an account?
  <RouterLink to="/register">Sign up</RouterLink>
</div>

      <div class="login-footer">
        PanduSafe · Intelligent Driver Monitoring
      </div>

    </div>
  </div>
</template>

<style scoped>
.login-page {
  min-height: 100dvh;
  display: flex;
  align-items: center;
  justify-content: center;
  background: #f1f5f9;
  padding: 24px;
  box-sizing: border-box;
}

.login-card {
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

.login-footer {
  margin-top: 28px;
  font-size: 11px;
  color: #94a3b8;
  text-align: center;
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
</style>