<script setup>
import { ref, nextTick, onUnmounted } from 'vue'
import { onAuthStateChanged } from 'firebase/auth'
import { auth } from '../firebase'
import avatar from '../assets/pandusafe_logo_light.png'

const isOpen = ref(false)
const input = ref('')
const messages = ref([])
const chatBody = ref(null)
const isLoading = ref(false)

let sessionVersion = 0
let controller = null

const API_URL = 'http://127.0.0.1:5001/api/ai/chat'

const suggestions = [
  'How many alerts were recorded today?',
  'Summarise my weekly driving report.',
  'When do drowsiness alerts occur most often?',
]

function resetChat() {
  sessionVersion++

  controller?.abort()
  controller = null

  messages.value = []
  input.value = ''
  isLoading.value = false
  isOpen.value = false
}

const unsubscribe = onAuthStateChanged(
  auth,
  () => resetChat()
)

onUnmounted(() => {
  unsubscribe()
  resetChat()
})

function toggleChat() {
  isOpen.value = !isOpen.value

  if (isOpen.value) scrollToBottom()
}

function newChat() {
  if (isLoading.value) return

  messages.value = []
  input.value = ''
}

async function scrollToBottom() {
  await nextTick()

  if (chatBody.value) {
    chatBody.value.scrollTop =
      chatBody.value.scrollHeight
  }
}

async function sendMessage(question = input.value) {
  const text = question.trim()

  if (!text || isLoading.value) return

  const user = auth.currentUser

  if (!user) return

  const version = sessionVersion

  const requestController = new AbortController()
  controller = requestController

  messages.value.push({
    role: 'user',
    text,
  })

  input.value = ''
  isLoading.value = true

  scrollToBottom()

  try {
    const token = await user.getIdToken()

    if (
      version !== sessionVersion ||
      auth.currentUser !== user
    ) return

    const response = await fetch(API_URL, {
      method: 'POST',

      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${token}`,
      },

      body: JSON.stringify({
        message: text,
      }),

      signal: requestController.signal,
    })

    const data = await response.json()

    if (
      version !== sessionVersion ||
      auth.currentUser !== user
    ) return

    if (!response.ok || !data.reply) {
      throw new Error(
        data.error || 'Failed to get response'
      )
    }

    messages.value.push({
      role: 'assistant',
      text: data.reply,
    })

  } catch (error) {

    if (
      error.name === 'AbortError' ||
      version !== sessionVersion ||
      auth.currentUser !== user
    ) return

    console.error('Pandu AI error:', error)

    messages.value.push({
      role: 'assistant',
      text: 'Sorry, Pandu AI is temporarily unavailable. Please try again later.',
    })

  } finally {

    if (version === sessionVersion) {
      isLoading.value = false
      controller = null
      scrollToBottom()
    }
  }
}
</script>

<template>
  <div class="pandu-chatbot">

    <!-- CHAT WINDOW -->
    <Transition name="chat-pop">
      <section
        v-if="isOpen"
        class="chat-window"
        aria-label="Pandu AI assistant"
      >

        <!-- HEADER -->
        <header class="chat-header">

          <div class="chat-header-avatar">
            <img :src="avatar" alt="Pandu AI" />
          </div>

          <div class="chat-header-info">
            <h3>Pandu AI</h3>
            <span>Your driving insights assistant</span>
          </div>

          <!-- NEW CHAT -->
          <button
            type="button"
            class="chat-icon-button"
            title="New chat"
            aria-label="New chat"
            @click="newChat"
            :disabled="isLoading"
          >
            <svg
              width="19"
              height="19"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="1.8"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <path
                d="M12 5H5a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-7"
              />
              <path
                d="m16 3 5 5M10 14l1-5 8-8 5 5-8 8-6 1"
              />
            </svg>
          </button>

          <!-- CLOSE CHAT -->
          <button
            type="button"
            class="chat-icon-button"
            title="Close chat"
            aria-label="Close chat"
            @click="isOpen = false"
          >
            <svg
              width="20"
              height="20"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="1.8"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <path d="m6 6 12 12M18 6 6 18" />
            </svg>
          </button>

        </header>

        <!-- CHAT BODY -->
        <div
          ref="chatBody"
          class="chat-body"
          aria-live="polite"
        >

          <!-- WELCOME SCREEN -->
          <div
            v-if="!messages.length"
            class="chat-welcome"
          >
            <div class="welcome-avatar">
              <img :src="avatar" alt="Pandu AI" />
            </div>

            <h2>Hello! I'm Pandu AI.</h2>

            <p>
              Explore your alert history and gain
              insights into your drowsiness patterns.
            </p>

            <!-- SUGGESTED QUESTIONS -->
            <div class="chat-suggestions">

              <span class="suggestion-label">
                Suggested questions
              </span>

              <button
                v-for="question in suggestions"
                :key="question"
                type="button"
                class="suggestion-button"
                @click="sendMessage(question)"
              >
                <svg
                  width="17"
                  height="17"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.7"
                  stroke-linejoin="round"
                >
                  <path
                    d="m12 3 2.5 6.5L21 12l-6.5 2.5L12 21l-2.5-6.5L3 12l6.5-2.5L12 3Z"
                  />
                </svg>

                <span>{{ question }}</span>

                <svg
                  width="15"
                  height="15"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.8"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                >
                  <path d="m9 18 6-6-6-6" />
                </svg>

              </button>

            </div>
          </div>

          <!-- MESSAGES -->
          <div
            v-for="(message, index) in messages"
            :key="index"
            class="chat-message"
            :class="message.role"
          >
            <img
              v-if="message.role === 'assistant'"
              :src="avatar"
              class="message-avatar"
              alt="Pandu AI"
            />

            <div class="message-bubble">
              {{ message.text }}
            </div>

          </div>

          <!-- AI LOADING -->
          <div
            v-if="isLoading"
            class="chat-message assistant"
          >
            <img
              :src="avatar"
              class="message-avatar"
              alt="Pandu AI"
            />

            <div class="message-bubble">
              <div class="typing-indicator">
                <span></span>
                <span></span>
                <span></span>
              </div>
            </div>

          </div>

        </div>

        <!-- MESSAGE INPUT -->
        <footer class="chat-footer">

          <form
            class="chat-input-form"
            @submit.prevent="sendMessage()"
          >
            <input
              v-model="input"
              type="text"
              placeholder="Ask Pandu AI..."
              aria-label="Message Pandu AI"
              autocomplete="off"
              maxlength="1000"
            />

            <button
              type="submit"
              class="chat-send-button"
              :disabled="!input.trim() || isLoading"
              aria-label="Send message"
            >
              <svg
                width="19"
                height="19"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                stroke-width="1.8"
                stroke-linecap="round"
                stroke-linejoin="round"
              >
                <path
                  d="m22 2-7 20-4-9-9-4 20-7ZM22 2 11 13"
                />
              </svg>
            </button>

          </form>


        </footer>

      </section>
    </Transition>

    <!-- FLOATING BUTTON -->
    <button
      type="button"
      class="chat-launcher"
      :class="{ active: isOpen }"
      :aria-expanded="isOpen"
      :aria-label="isOpen ? 'Close Pandu AI' : 'Open Pandu AI'"
      :title="isOpen ? 'Close Pandu AI' : 'Ask Pandu AI'"
      @click="toggleChat"
    >
      <svg
        v-if="isOpen"
        width="26"
        height="26"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        stroke-width="2"
        stroke-linecap="round"
      >
        <path d="m6 6 12 12M18 6 6 18" />
      </svg>

      <img
        v-else
        :src="avatar"
        alt="Pandu AI"
      />

    </button>

  </div>
</template>

<style scoped>
.pandu-chatbot {
  position: fixed;
  right: 24px;
  bottom: 24px;
  z-index: 90;
  font-family: inherit;
}

/* FLOATING BUTTON */

.chat-launcher {
  display: grid;
  place-items: center;
  width: 64px;
  height: 64px;
  padding: 5px;
  margin-left: auto;
  border: 2px solid #2563eb;
  border-radius: 50%;
  background: #ffffff;
  color: #ffffff;
  box-shadow: 0 5px 22px rgba(37, 99, 235, 0.25);
  cursor: pointer;
  transition: transform 0.2s ease;
}

.chat-launcher:hover {
  transform: translateY(-3px);
}

.chat-launcher.active {
  background: #2563eb;
}

.chat-launcher img {
  width: 100%;
  height: 100%;
  object-fit: contain;
}

/* CHAT WINDOW */

.chat-window {
  position: absolute;
  right: 0;
  bottom: 80px;
  display: flex;
  flex-direction: column;
  width: 380px;
  height: 510px;
  max-height: calc(100dvh - 125px);
  overflow: hidden;
  border: 1px solid var(--line);
  border-radius: 18px;
  background: var(--card);
  color: var(--text);
  box-shadow: 0 12px 45px rgba(0, 0, 0, 0.18);
}

/* HEADER */

.chat-header {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 14px;
  background: #2563eb;
  color: #ffffff;
}

.chat-header-avatar {
  display: grid;
  place-items: center;
  width: 42px;
  height: 42px;
  flex-shrink: 0;
  border-radius: 50%;
  background: #ffffff;
}

.chat-header-avatar img {
  width: 36px;
  height: 36px;
  object-fit: contain;
}

.chat-header-info {
  flex: 1;
  min-width: 0;
}

.chat-header-info h3 {
  margin: 0 0 3px;
  font-size: 15px;
  font-weight: 700;
  color: #ffffff;
}

.chat-header-info span {
  font-size: 10px;
  color: #dbeafe;
}

.chat-icon-button {
  display: grid;
  place-items: center;
  width: 30px;
  height: 30px;
  padding: 0;
  border: none;
  border-radius: 7px;
  background: transparent;
  color: #ffffff;
  cursor: pointer;
}

.chat-icon-button:hover {
  background: rgba(255, 255, 255, 0.18);
}

.chat-icon-button:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

/* CHAT BODY */

.chat-body {
  flex: 1;
  min-height: 0;
  padding: 18px 15px;
  overflow-y: auto;
  overscroll-behavior: contain;
}

.chat-welcome {
  text-align: center;
}

.welcome-avatar {
  width: 82px;
  height: 82px;
  margin: 4px auto 12px;
}

.welcome-avatar img {
  width: 100%;
  height: 100%;
  object-fit: contain;
}

.chat-welcome h2 {
  margin: 0 0 8px;
  font-size: 19px;
  font-weight: 750;
}

.chat-welcome p {
  margin: 0 auto;
  max-width: 285px;
  font-size: 12px;
  line-height: 1.6;
  color: var(--muted);
}

/* SUGGESTED QUESTIONS */

.chat-suggestions {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-top: 22px;
  text-align: left;
}

.suggestion-label {
  margin-bottom: 3px;
  font-size: 11px;
  font-weight: 650;
  color: var(--muted);
}

.suggestion-button {
  display: flex;
  align-items: center;
  gap: 9px;
  width: 100%;
  padding: 11px;
  border: 1px solid var(--line);
  border-radius: 9px;
  background: var(--soft);
  color: var(--text);
  font-family: inherit;
  font-size: 11.5px;
  line-height: 1.5;
  text-align: left;
  cursor: pointer;
}

.suggestion-button span {
  flex: 1;
}

.suggestion-button svg {
  flex-shrink: 0;
  color: #3b82f6;
}

.suggestion-button:hover {
  border-color: #3b82f6;
}

/* MESSAGES */

.chat-message {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  margin-bottom: 15px;
}

.chat-message.user {
  justify-content: flex-end;
}

.message-avatar {
  width: 30px;
  height: 30px;
  flex-shrink: 0;
  object-fit: contain;
}

.message-bubble {
  max-width: 85%;
  padding: 11px 13px;
  border-radius: 12px;
  font-size: 12.5px;
  line-height: 1.65;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.chat-message.user .message-bubble {
  border-bottom-right-radius: 3px;
  background: #2563eb;
  color: #ffffff;
}

.chat-message.assistant .message-bubble {
  border-bottom-left-radius: 3px;
  background: var(--soft);
  color: var(--text);
}

/* FOOTER */

.chat-footer {
  padding: 12px;
  border-top: 1px solid var(--line);
  background: var(--card);
}

.chat-input-form {
  display: flex;
  align-items: center;
  gap: 8px;
}

.chat-input-form input {
  flex: 1;
  min-width: 0;
  height: 42px;
  padding: 0 12px;
  border: 1px solid var(--line);
  border-radius: 9px;
  outline: none;
  background: var(--soft);
  color: var(--text);
  font-family: inherit;
  font-size: 12px;
}

.chat-input-form input:focus {
  border-color: #2563eb;
}

.chat-input-form input::placeholder {
  color: var(--muted);
}

.chat-send-button {
  display: grid;
  place-items: center;
  width: 42px;
  height: 42px;
  flex-shrink: 0;
  padding: 0;
  border: none;
  border-radius: 9px;
  background: #2563eb;
  color: #ffffff;
  cursor: pointer;
}

.chat-send-button:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.chat-disclaimer {
  margin: 9px 0 0;
  font-size: 9px;
  color: var(--muted);
  text-align: center;
  line-height: 1.5;
}

/* AI LOADING INDICATOR */

.typing-indicator {
  display: flex;
  align-items: center;
  gap: 5px;
  padding: 5px 2px;
}

.typing-indicator span {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--muted);
  animation: typing 1.2s infinite ease-in-out;
}

.typing-indicator span:nth-child(2) {
  animation-delay: 0.2s;
}

.typing-indicator span:nth-child(3) {
  animation-delay: 0.4s;
}

@keyframes typing {
  0%, 60%, 100% {
    transform: translateY(0);
    opacity: 0.4;
  }

  30% {
    transform: translateY(-4px);
    opacity: 1;
  }
}

/* ANIMATION */

.chat-pop-enter-active,
.chat-pop-leave-active {
  transition:
    opacity 0.2s ease,
    transform 0.2s ease;
}

.chat-pop-enter-from,
.chat-pop-leave-to {
  opacity: 0;
  transform: translateY(12px) scale(0.98);
}

/* MOBILE */

@media (max-width: 480px) {
  .pandu-chatbot {
    right: 14px;
    bottom: 14px;
  }

  .chat-window {
    width: calc(100vw - 28px);
    bottom: 72px;
    max-height: calc(100dvh - 105px);
  }

  .chat-launcher {
    width: 56px;
    height: 56px;
  }
}
</style>