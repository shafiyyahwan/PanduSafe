import math
import os
import subprocess
import sys
import time
from threading import Lock

from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from functools import wraps

import firebase_admin

from firebase_admin import credentials, auth, db
from dotenv import load_dotenv
from flask import Flask, jsonify, request, g
from flask_cors import CORS



# =====================================
# CONFIGURATION
# =====================================

BASE_DIR = Path(__file__).resolve().parent

load_dotenv(BASE_DIR / '.env')

from backend.services.ai_report_service import generate_ai_response
from backend.services.camera_service import start_camera_tunnel, stop_camera_tunnel
from backend.services import contact_service as contacts
from backend.services import telegram_service

from backend.services.mqtt_service import (
    start_mqtt,
    publish_led_status,
    get_led_status,
)

BOT_USERNAME = os.getenv(
    'TELEGRAM_BOT_USERNAME', ''
).lstrip('@')

# One physical Raspberry Pi during development.
# Only its assigned Firebase user may read/control the LEDs.
DEVICE_OWNER_UID = os.getenv('DEVICE_OWNER_UID', '').strip()
ENABLE_DASHBOARD_LED_CONTROL = (
    os.getenv('ENABLE_DASHBOARD_LED_CONTROL', 'false').lower() == 'true'
)


# =====================================
# FIREBASE ADMIN
# =====================================

try:
    firebase_admin.get_app()

except ValueError:
    credential_path = BASE_DIR / os.getenv(
        'FIREBASE_CREDENTIALS_PATH',
        'serviceAccountKey.json'
    )

    cred = credentials.Certificate(
        str(credential_path)
    )

    firebase_admin.initialize_app(
        cred,
        {'databaseURL': os.getenv('FIREBASE_DATABASE_URL')}
    )


# =====================================
# FLASK
# =====================================

app = Flask(__name__)

CORS(
    app,
    origins=[
        'http://localhost:5173',
        'http://127.0.0.1:5173'
    ]
)


# =====================================
# MQTT STATE
# =====================================

mqtt_client = None
_notification_lock = Lock()
_last_notification = {}


# =====================================
# AUTHENTICATION
# =====================================

def require_auth(function):

    @wraps(function)
    def wrapper(*args, **kwargs):

        authorization = request.headers.get(
            'Authorization', ''
        )

        if not authorization.startswith('Bearer '):
            return jsonify({
                'error': 'Authentication required'
            }), 401

        token = authorization.split(' ', 1)[1].strip()

        if not token:
            return jsonify({
                'error': 'Authentication token required'
            }), 401

        try:
            decoded_token = auth.verify_id_token(
                token,
                check_revoked=True
            )

            g.user_uid = decoded_token['uid']

        except Exception as error:

            app.logger.warning(
                'Authentication failed: %s',
                type(error).__name__
            )

            return jsonify({
                'error': 'Invalid or expired authentication token'
            }), 401

        return function(*args, **kwargs)

    return wrapper


# =====================================
# MULTI-USER MIGRATION GUARD
# =====================================

@app.before_request
def restrict_shared_endpoints():

    if request.method == 'OPTIONS':
        return None

    allowed = (
        request.path == '/api/health'
        or request.path == '/api/contacts'
        or request.path.startswith('/api/contacts/')
        or request.path == '/api/ai/chat'
        or request.path == '/api/led/control'
        or request.path == '/api/led/status'
        or request.path == '/api/simulation/state'
        or request.path == '/api/simulation/critical'
    )

    if not allowed:
        return jsonify({
            'error': (
                'Temporarily unavailable during '
                'multi-user migration'
            )
        }), 503

# =====================================
# HEALTH CHECK
# =====================================

@app.get('/api/health')
def health():

    return jsonify({
        'status': 'ok'
    })


# =====================================
# CONTACT VALIDATION
# =====================================

def validate_contact(data):

    if not isinstance(data, dict):
        return None, None, 'Invalid request'

    name = data.get('name', '')
    relationship = data.get('relationship', '')

    if not isinstance(name, str):
        return None, None, 'Invalid contact name'

    if not isinstance(relationship, str):
        return None, None, 'Invalid relationship'

    name = name.strip()
    relationship = relationship.strip()

    if not name:
        return None, None, 'Contact name is required'

    if len(name) > 80:
        return None, None, 'Contact name is too long'

    if len(relationship) > 80:
        return None, None, 'Invalid relationship'

    return name, relationship, None


# =====================================
# EMERGENCY CONTACTS (FIREBASE)
# =====================================

@app.errorhandler(contacts.ContactError)
def contact_error(error):
    return jsonify({'error': str(error)}), error.status


@app.get('/api/contacts')
@require_auth
def list_contacts():
    return jsonify(contacts.list_for_user(g.user_uid))


@app.post('/api/contacts')
@require_auth
def add_contact():
    name, relationship, error = validate_contact(request.get_json(silent=True))
    if error:
        return jsonify({'error': error}), 400
    if not BOT_USERNAME:
        return jsonify({'error': 'Bot username is not configured'}), 500
    row, code = contacts.create_contact(g.user_uid, name, relationship)
    return jsonify({**row, 'invite_link': f'https://t.me/{BOT_USERNAME}?start={code}'}), 201


@app.put('/api/contacts/<int:contact_id>')
@require_auth
def update_contact(contact_id):
    name, relationship, error = validate_contact(request.get_json(silent=True))
    if error:
        return jsonify({'error': error}), 400
    contacts.update_contact(g.user_uid, contact_id, name, relationship)
    return jsonify({'message': 'Contact updated'})


@app.patch('/api/contacts/<int:contact_id>/sharing')
@require_auth
def update_contact_sharing(contact_id):
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Invalid request'}), 400
    if type(data.get('enabled')) is not bool:
        return jsonify({'error': 'enabled must be true or false'}), 400
    event = contacts.set_sharing(g.user_uid, contact_id, data['enabled'])
    notice = telegram_service.contact_update(*event) if event else 'unchanged'
    return jsonify({'message': 'Alert sharing updated', 'sharing_enabled': data['enabled'], 'notification_status': notice})


@app.delete('/api/contacts/<int:contact_id>')
@require_auth
def remove_contact(contact_id):
    removed = contacts.remove_contact(g.user_uid, contact_id)
    notice = telegram_service.contact_update(removed, 'removed')
    return jsonify({'message': 'Contact removed', 'notification_status': notice})


@app.get('/api/contacts/<int:contact_id>/invite')
@require_auth
def get_contact_invite(contact_id):
    if not BOT_USERNAME:
        return jsonify({'error': 'Bot username not configured'}), 500
    code = contacts.get_invite(g.user_uid, contact_id)
    return jsonify({'invite_link': f'https://t.me/{BOT_USERNAME}?start={code}'})


# =====================================
# PANDU AI
# =====================================

@app.post('/api/ai/chat')
@require_auth
def ai_chat():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Invalid request'}), 400
    question = data.get('message', '')
    if not isinstance(question, str) or not question.strip() or len(question) > 1000:
        return jsonify({'error': 'Invalid message'}), 400

    # Demo only: accept predefined questions, not personal information.
    questions = {
        'How many alerts were recorded today?',
        'Summarise my weekly driving report.',
        'When do drowsiness alerts occur most often?',
        'How many alerts were recorded in total?',
        'How many critical alerts were recorded in the last 30 days?',
        'What was my longest recorded alert?'
    }
    question = question.strip()

    try:
        records = db.reference(f'users/{g.user_uid}/alertHistory').get() or {}
        alerts = []
        if isinstance(records, dict):
            for key, record in records.items():
                if not key.startswith('demo_alert_') or not isinstance(record, dict):
                    continue
                if record.get('simulated') is not True or record.get('status') not in ('Warning', 'Critical'):
                    continue
                try:
                    timestamp = datetime.fromisoformat(record['timestamp'].replace('Z', '+00:00'))
                    if timestamp.tzinfo is None:
                        continue
                    timestamp = timestamp.astimezone(ZoneInfo('Asia/Kuala_Lumpur'))
                    duration = float(record['duration'])
                    if not math.isfinite(duration) or duration < 0:
                        continue
                except (ValueError, TypeError, KeyError, AttributeError):
                    continue
                alerts.append({'date': timestamp.strftime('%Y-%m-%d'),
                               'time': timestamp.strftime('%H:%M:%S'),
                               'status': record['status'], 'duration': duration,
                               'simulated': True})
        if not alerts:
            return jsonify({'reply': 'No seeded simulated alert records are available for analysis yet.'})
        alerts.sort(key=lambda item: (item['date'], item['time']), reverse=True)
        reply = generate_ai_response(question, alerts)
        if not reply:
            return jsonify({'error': 'AI returned an empty response'}), 502
        return jsonify({'reply': reply})
    except Exception as error:
        app.logger.error('Pandu AI error: %s', type(error).__name__)
        return jsonify({'error': 'Unable to generate AI response'}), 500


# =====================================
# DRIVER STATUS
# =====================================

@app.get('/api/status')
@require_auth
def get_current_status():

    return jsonify({
        'error': (
            'Live monitoring is temporarily unavailable.'
        )
    }), 503


# =====================================
# ALERT HISTORY
# =====================================

@app.get('/api/alerts')
@require_auth
def get_alert_history():

    return jsonify({
        'error': (
            'Live alert history is temporarily unavailable.'
        )
    }), 503


# =====================================
# LED CONTROL AND HARDWARE STATUS
# =====================================


def check_device_owner():
    if not DEVICE_OWNER_UID:
        return jsonify({'error': 'Device owner not configured'}), 503

    if g.user_uid != DEVICE_OWNER_UID:
        return jsonify({'error': 'Device access denied'}), 403

    return None


@app.post('/api/led/control')
@app.post('/api/simulation/state')  # Temporary compatibility with existing dashboard.
@require_auth
def control_led():
    denied = check_device_owner()
    if denied is not None:
        return denied

    if not ENABLE_DASHBOARD_LED_CONTROL:
        return jsonify({'error': 'Dashboard LED control disabled'}), 403

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Invalid request'}), 400

    status = data.get('status')
    if status not in ('Normal', 'Warning', 'Critical'):
        return jsonify({'error': 'Invalid driver status'}), 400

    if mqtt_client is None:
        return jsonify({'error': 'MQTT client not started'}), 503

    try:
        publish_led_status(mqtt_client, status)
    except (ConnectionError, RuntimeError) as error:
        app.logger.warning('LED command failed: %s', error)
        return jsonify({'error': 'MQTT command unavailable'}), 503

    # Accepted for delivery, not proof that the physical LED is on.
    return jsonify({'status': status, 'command_status': 'queued'}), 202


@app.get('/api/led/status')
@require_auth
def read_led_status():
    denied = check_device_owner()
    if denied is not None:
        return denied

    # Returns reported hardware state, never the requested command.
    return jsonify(get_led_status(mqtt_client))


# =====================================
# SIMULATED CRITICAL ALERT
# =====================================

@app.post('/api/simulation/critical')
@require_auth
def simulated_critical():
    if os.getenv('ENABLE_SIMULATION_ALERTS', 'false').strip().lower() != 'true':
        return jsonify({'error': 'Manual alerts are disabled'}), 403
    if not os.getenv('TELEGRAM_BOT_TOKEN', '').strip():
        return jsonify({'error': 'Telegram token missing'}), 503

    data = request.get_json(silent=True)
    if not isinstance(data, dict) or data.get('status') != 'Critical':
        return jsonify({'error': 'Invalid alert status'}), 400

    uid = g.user_uid
    with _notification_lock:
        now = time.monotonic()
        if uid in _last_notification and now - _last_notification[uid] < 30:
            return jsonify({'error': 'Please wait 30 seconds between alerts'}), 429
        _last_notification[uid] = now

    try:
        return jsonify(telegram_service.send_critical_alert(uid, manual=True))
    except Exception as error:
        app.logger.warning('Telegram delivery failed: %s', type(error).__name__)
        return jsonify({'error': 'Telegram delivery unavailable'}), 503


# =====================================
# REAL DETECTION
# =====================================

@app.post('/api/detection')
def receive_detection():

    return jsonify({
        'error': (
            'Device monitoring temporarily unavailable '
            'during multi-user migration.'
        )
    }), 503


# =====================================
# TELEGRAM LISTENER
# =====================================

def start_telegram_listener():
    if not os.getenv('TELEGRAM_BOT_TOKEN', '').strip():
        print('[TELEGRAM] Token missing; listener not started.')
        return None
    process = subprocess.Popen(
        [sys.executable, '-u', '-m', 'backend.services.telegram_bot'],
        cwd=str(BASE_DIR.parent)
    )
    print('[TELEGRAM] Listener process started.')
    return process


def stop_telegram_listener(process):
    if process is not None and process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


# =====================================
# START APPLICATION
# =====================================

if __name__ == '__main__':
    mqtt_client = None
    telegram_process = None
    try:
        mqtt_client = start_mqtt()
        start_camera_tunnel()
        telegram_process = start_telegram_listener()
        print('PanduSafe backend started.')
        app.run(host='127.0.0.1', port=5001, debug=False, use_reloader=False)
    finally:
        stop_telegram_listener(telegram_process)
        stop_camera_tunnel()
        if mqtt_client is not None:
            mqtt_client.disconnect()
            mqtt_client.loop_stop()
