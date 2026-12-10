
<script setup>
import { ref, computed, onMounted, onUnmounted } from 'vue'
import SvgIcon from '../components/SvgIcon'
import { contacts } from '../state/monitoring'
import { auth } from '../firebase'

const API = 'http://127.0.0.1:5001/api'
const maxContacts = 3

const dialogOpen = ref(false)
const editingId = ref(null)
const form = ref({
  name: '',
  relationship: ''
})

const error = ref('')
const pageError = ref('')
const removeId = ref(null)

const loading = ref(false)
const saving = ref(false)
const removing = ref(false)
const togglingId = ref(null)
const copyingId = ref(null)
const copiedId = ref(null)

const relationships = [
  'Mother',
  'Father',
  'Spouse',
  'Sibling',
  'Guardian',
  'Friend',
  'Other'
]

const full = computed(() => contacts.value.length >= maxContacts)

let refreshTimer = null
let copyTimer = null
let refreshing = false

// =====================================
// API REQUEST
// =====================================

async function api(path, options = {}) {
  const user = auth.currentUser

  if (!user) {
    throw new Error('User is not authenticated.')
  }

  const token = await user.getIdToken()

  let response

  try {
    response = await fetch(`${API}${path}`, {
      ...options,
      headers: {
        ...(options.headers || {}),
        'Content-Type': 'application/json',
        Authorization: `Bearer ${token}`
      }
    })
  } catch {
    throw new Error(
      'Cannot connect to PanduSafe backend.'
    )
  }

  const data = await response.json().catch(() => ({}))

  if (auth.currentUser !== user) {
    throw new Error('User session has changed.')
  }

  if (!response.ok) {
    throw new Error(
      data.error || `Request failed (${response.status})`
    )
  }

  return data
}

// =====================================
// LOAD CONTACTS
// =====================================

async function refreshContacts(silent = false) {
  if (refreshing) return

  refreshing = true

  if (!silent) {
    loading.value = true
  }

  try {
    const result = await api('/contacts')

    if (!Array.isArray(result)) {
      throw new Error('Invalid contacts response.')
    }

    contacts.value = result
    pageError.value = ''

  } catch (e) {
    pageError.value = `Cannot load contacts: ${e.message}`
  } finally {
    refreshing = false
    loading.value = false
  }
}

// =====================================
// ADD CONTACT
// =====================================

function openAdd() {
  if (full.value) return

  editingId.value = null

  form.value = {
    name: '',
    relationship: ''
  }

  error.value = ''
  dialogOpen.value = true
}

// =====================================
// EDIT CONTACT
// =====================================

function openEdit(contact) {
  editingId.value = contact.id

  form.value = {
    name: contact.name,
    relationship: contact.relationship || ''
  }

  error.value = ''
  dialogOpen.value = true
}

// =====================================
// SAVE CONTACT
// =====================================

async function save() {
  if (saving.value) return

  const name = form.value.name.trim()
  const relationship = form.value.relationship

  if (!name) {
    error.value = 'Please enter a contact name.'
    return
  }

  if (editingId.value === null && full.value) {
    error.value = 'Maximum 3 emergency contacts allowed.'
    return
  }

  saving.value = true
  error.value = ''

  try {
    const payload = JSON.stringify({
      name,
      relationship
    })

    if (editingId.value !== null) {
      await api(`/contacts/${editingId.value}`, {
        method: 'PUT',
        body: payload
      })
    } else {
      await api('/contacts', {
        method: 'POST',
        body: payload
      })
    }

    dialogOpen.value = false
    await refreshContacts()
  } catch (e) {
    error.value = e.message
  } finally {
    saving.value = false
  }
}

// =====================================
// REMOVE CONTACT
// =====================================

async function removeContact() {
  if (removeId.value === null || removing.value) return

  removing.value = true
  pageError.value = ''

  try {
    await api(`/contacts/${removeId.value}`, {
      method: 'DELETE'
    })

    removeId.value = null
    await refreshContacts()
  } catch (e) {
    pageError.value = `Unable to remove contact: ${e.message}`
  } finally {
    removing.value = false
  }
}

// Alert sharing
async function toggleSharing(contact) {
  if (contact.status !== 'Active' || togglingId.value !== null) return
  togglingId.value = contact.id
  pageError.value = ''
  try {
    await api(`/contacts/${contact.id}/sharing`, {
      method: 'PATCH',
      body: JSON.stringify({ enabled: !Boolean(contact.sharing_enabled) })
    })
    await refreshContacts(true)
  } catch (e) {
    pageError.value = `Unable to update alert sharing: ${e.message}`
  } finally {
    togglingId.value = null
  }
}

// =====================================
// COPY TELEGRAM INVITATION
// =====================================

async function copyInvitation(contact) {
  if (copyingId.value !== null) return

  copyingId.value = contact.id
  pageError.value = ''

  try {
    const data = await api(`/contacts/${contact.id}/invite`)

    if (!data.invite_link) {
      throw new Error('Invitation link unavailable.')
    }

    await navigator.clipboard.writeText(data.invite_link)

    copiedId.value = contact.id

    if (copyTimer) clearTimeout(copyTimer)

    copyTimer = setTimeout(() => {
      copiedId.value = null
    }, 2500)
  } catch (e) {
    pageError.value = `Unable to copy invitation: ${e.message}`
  } finally {
    copyingId.value = null
  }
}

// =====================================
// AUTO REFRESH
// =====================================

onMounted(() => {
  refreshContacts()

  // Check Telegram activation status every 5 seconds
  refreshTimer = setInterval(() => {
    if (document.visibilityState === 'visible') refreshContacts(true)
  }, 3000)
})

onUnmounted(() => {
  if (refreshTimer) clearInterval(refreshTimer)
  if (copyTimer) clearTimeout(copyTimer)
})
</script>

<template>
  <section class="card subpage">

    <!-- PAGE HEADER -->
    <div class="page-head">
      <div>
        <h1>Emergency Contacts</h1>
        <p>Manage emergency notification recipients</p>
      </div>

      <button
        class="blue-button"
        :disabled="full || loading"
        @click="openAdd"
      >
        <span aria-hidden="true" class="add-plus">+</span>
        Add Contact
      </button>
    </div>

    <!-- ERROR -->
    <p
      v-if="pageError"
      class="critical-text"
      style="color:#cf3345"
      role="alert"
    >
      {{ pageError }}
    </p>

    <!-- LOADING -->
    <p v-if="loading" class="muted">
      Loading contacts...
    </p>

    <!-- EMPTY -->
    <div v-else-if="!contacts.length" class="contact-empty">
      No emergency contacts added yet.
      Select Add Contact to get started.
    </div>

    <!-- CONTACT CARDS -->
    <div v-else class="contact-cards">
      <article
        v-for="c in contacts"
        :key="c.id"
        class="contact-tile"
      >
        <div class="contact-tile-top">

          <div class="contact-person">
            <span class="contact-avatar">
              <SvgIcon name="head" :size="22" />
            </span>

            <div>
              <strong class="contact-name">{{ c.name }}</strong>

              <small>
                {{ c.relationship || 'Emergency contact' }}
              </small>
            </div>
          </div>

          <!-- TELEGRAM STATUS -->
          <span
            class="contact-status-pill"
            :class="c.status === 'Active' ? 'is-active' : 'is-pending'"
          >
            ● {{ c.status }}
          </span>
        </div>

        <!-- STATUS DESCRIPTION -->
        <div class="contact-info">
          {{
            c.status === 'Active'
              ? (c.sharing_enabled ? 'Telegram connected. Alert sharing is on.' : 'Telegram connected. Alert sharing is paused.')
              : 'Awaiting activation. Share the Telegram invitation link.'
          }}
        </div>

        <!-- ALERT SHARING -->
        <div class="sharing-row" v-if="c.status === 'Active'">
          <div>
            <strong>Alert Sharing</strong>
            <small>{{ c.sharing_enabled ? 'Enabled' : 'Paused' }}</small>
          </div>
          <button
            type="button"
            role="switch"
            class="sharing-switch"
            :class="{ 'is-on': Boolean(c.sharing_enabled) }"
            :aria-checked="Boolean(c.sharing_enabled)"
            :aria-label="`Alert sharing for ${c.name}`"
            :disabled="togglingId !== null"
            @click="toggleSharing(c)"
          ><span class="switch-thumb"></span></button>
        </div>

        <!-- ACTIONS -->
        <div class="contact-actions">

          <button
            class="outline-button"
            :disabled="c.status === 'Active' || copyingId !== null"
            @click="copyInvitation(c)"
          >
            {{
              copyingId === c.id
                ? 'Copying...'
                : copiedId === c.id
                  ? 'Copied!'
                  : 'Copy Invite Link'
            }}
          </button>

          <button
            class="outline-button"
            @click="openEdit(c)"
          >
            Edit
          </button>

          <button
            class="outline-button action-danger"
            @click="removeId = c.id"
          >
            Remove
          </button>

        </div>
      </article>
    </div>

  </section>

  <!-- =====================================
       ADD / EDIT DIALOG
  ====================================== -->
  <div
    v-if="dialogOpen"
    class="form-overlay"
    @click.self="!saving && (dialogOpen = false)"
  >
    <form
      class="form-dialog"
      role="dialog"
      aria-modal="true"
      aria-label="Emergency contact form"
      @submit.prevent="save"
    >
      <h2>
        {{ editingId !== null ? 'Edit Contact' : 'Add Emergency Contact' }}
      </h2>

      <label>
        Contact Name
        <input
          v-model="form.name"
          required
          maxlength="80"
          placeholder="e.g. Mother"
        />
      </label>

      <label>
        Relationship
        <select
          v-model="form.relationship"
          class="contact-select"
        >
          <option value="">Select relationship</option>

          <option
            v-for="r in relationships"
            :key="r"
            :value="r"
          >
            {{ r }}
          </option>
        </select>
      </label>

      <p class="helper-note">
        The contact must open their PanduSafe invitation
        link and press Start to receive Telegram alerts.
      </p>

      <p
        v-if="error"
        class="critical-text"
        style="color:#cf3345"
        role="alert"
      >
        {{ error }}
      </p>

      <div class="form-actions">
        <button
          type="button"
          class="outline-button"
          :disabled="saving"
          @click="dialogOpen = false"
        >
          Cancel
        </button>

        <button
          type="submit"
          class="blue-button"
          :disabled="saving"
        >
          {{
            saving
              ? 'Saving...'
              : editingId !== null
                ? 'Save Changes'
                : 'Add Contact'
          }}
        </button>
      </div>
    </form>
  </div>

  <!-- =====================================
       REMOVE CONFIRMATION
  ====================================== -->
  <div
    v-if="removeId !== null"
    class="form-overlay"
    @click.self="!removing && (removeId = null)"
  >
    <div
      class="form-dialog"
      role="alertdialog"
      aria-modal="true"
      aria-label="Confirm removal"
    >
      <h2>Remove Contact?</h2>

      <p class="helper-note">
        Remove this contact from your emergency list?
        Removed contacts will no longer receive alerts
        from this system.
      </p>

      <div class="form-actions">
        <button
          class="outline-button"
          :disabled="removing"
          @click="removeId = null"
        >
          Cancel
        </button>

        <button
          class="blue-button"
          :disabled="removing"
          @click="removeContact"
        >
          {{ removing ? 'Removing...' : 'Confirm Remove' }}
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.contact-name-link {
  padding: 0;
  border: 0;
  background: transparent;
  color: inherit;
  font: inherit;
  font-weight: 700;
  text-align: left;
  cursor: pointer;
  text-decoration: underline;
  text-decoration-color: transparent;
  text-underline-offset: 3px;
}

.contact-name-link:hover,
.contact-name-link:focus-visible {
  text-decoration-color: currentColor;
}

.contact-select {
  display: block;
  width: 100%;
  box-sizing: border-box;
  padding: 11px 12px;
  border: 1px solid #cbd5e1;
  border-radius: 9px;
  background: var(--card-bg, #fff);
  color: var(--text-color, #222);
  font: inherit;
  margin-top: 6px;
}
</style>

<style scoped>
.add-plus { font-size: 22px; line-height: 1; font-weight: 500; }
.contact-name { font-weight: 700; }
.contact-status-pill { display: inline-flex; align-items: center; border-radius: 999px; padding: 5px 11px; font-size: 12px; font-weight: 700; white-space: nowrap; }
.contact-status-pill.is-active { background: #dcfce7; color: #166534; }
.contact-status-pill.is-pending { background: #fef3c7; color: #92400e; }
.sharing-row { display: flex; justify-content: space-between; align-items: center; gap: 12px; padding: 12px 2px; }
.sharing-row > div { display: flex; flex-direction: column; gap: 3px; }
.sharing-row strong { font-size: 13px; }
.sharing-row small { color: var(--muted, #94a3b8); font-size: 12px; }
.sharing-switch { position: relative; width: 44px; height: 26px; flex-shrink: 0; border: 0; border-radius: 99px; background: #94a3b8; cursor: pointer; transition: background .2s; }
.sharing-switch.is-on { background: #16a34a; }
.sharing-switch:disabled { opacity: .6; cursor: wait; }
.switch-thumb { position: absolute; top: 3px; left: 3px; width: 20px; height: 20px; border-radius: 50%; background: white; transition: transform .2s; box-shadow: 0 1px 3px #0002; }
.sharing-switch.is-on .switch-thumb { transform: translateX(18px); }
</style>
