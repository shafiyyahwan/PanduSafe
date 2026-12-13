import json
import math
import os
import secrets
import sqlite3

from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from functools import wraps

import firebase_admin

from firebase_admin import credentials, auth, db
from dotenv import load_dotenv
from flask import Flask, jsonify, request, g
from flask_cors import CORS

from ai_report_service import generate_ai_response


# =====================================
# CONFIGURATION
# =====================================

BASE_DIR = Path(__file__).resolve().parent

load_dotenv(BASE_DIR / '.env')

from mqtt_service import (
    start_mqtt,
    publish_led_status,
    get_led_status,
)

DATABASE = BASE_DIR / 'contacts.db'

BOT_USERNAME = os.getenv(
    'TELEGRAM_BOT_USERNAME', ''
).lstrip('@')

# One physical Raspberry Pi during development.
# Only its assigned Firebase user may read/control the LEDs.
DEVICE_OWNER_UID = os.getenv('DEVICE_OWNER_UID', '').strip()
ENABLE_DASHBOARD_LED_CONTROL = (
    os.getenv('ENABLE_DASHBOARD_LED_CONTROL', 'false').lower() == 'true'
)

MAX_CONTACTS = 3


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
    )

    if not allowed:
        return jsonify({
            'error': (
                'Temporarily unavailable during '
                'multi-user migration'
            )
        }), 503

# =====================================
# DATABASE
# =====================================

def get_db():

    conn = sqlite3.connect(
        DATABASE,
        timeout=10
    )

    conn.row_factory = sqlite3.Row

    return conn


def local_timestamp():

    return datetime.now(
        ZoneInfo('Asia/Kuala_Lumpur')
    ).isoformat(timespec='seconds')


def init_db():

    with get_db() as conn:

        conn.execute('''
            CREATE TABLE IF NOT EXISTS contacts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_uid TEXT NOT NULL,
                name TEXT NOT NULL,
                relationship TEXT,
                phone TEXT NOT NULL,
                invite_code TEXT UNIQUE NOT NULL,
                telegram_chat_id TEXT,
                status TEXT NOT NULL DEFAULT 'Pending',
                sharing_enabled INTEGER NOT NULL DEFAULT 0
            )
        ''')

        conn.execute('''
            CREATE TABLE IF NOT EXISTS alert_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                status TEXT NOT NULL,
                indicators TEXT,
                latitude REAL,
                longitude REAL,
                notification_status TEXT
                    DEFAULT 'not_applicable'
            )
        ''')

        # Update existing contacts database

        contact_columns = {
            row['name']
            for row in conn.execute(
                'PRAGMA table_info(contacts)'
            )
        }

        if 'user_uid' not in contact_columns:

            conn.execute('''
                ALTER TABLE contacts
                ADD COLUMN user_uid TEXT
            ''')

        if 'sharing_enabled' not in contact_columns:

            conn.execute('''
                ALTER TABLE contacts
                ADD COLUMN sharing_enabled
                INTEGER NOT NULL DEFAULT 0
            ''')

        conn.execute('''
            CREATE INDEX IF NOT EXISTS
            idx_contacts_user_uid
            ON contacts(user_uid)
        ''')

        # Disable sharing for legacy contacts
        # without an assigned owner.

        conn.execute('''
            UPDATE contacts
            SET sharing_enabled = 0
            WHERE user_uid IS NULL
               OR user_uid = ''
        ''')

        # Update existing alert history database

        existing = {
            row['name']
            for row in conn.execute(
                'PRAGMA table_info(alert_history)'
            )
        }

        for column, data_type in {
            'end_time': 'TEXT',
            'duration': 'REAL',
            'warning_duration': 'REAL',
            'critical_duration': 'REAL'
        }.items():

            if column not in existing:

                conn.execute(
                    f'ALTER TABLE alert_history '
                    f'ADD COLUMN {column} {data_type}'
                )

    print('Database initialised successfully.')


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
# LIST EMERGENCY CONTACTS
# =====================================

@app.get('/api/contacts')
@require_auth
def list_contacts():

    uid = g.user_uid

    with get_db() as conn:

        rows = conn.execute('''
            SELECT
                id,
                name,
                relationship,
                status,
                sharing_enabled
            FROM contacts
            WHERE user_uid = ?
            ORDER BY id DESC
        ''', (uid,)).fetchall()

    return jsonify([
        dict(row) for row in rows
    ])


# =====================================
# ADD EMERGENCY CONTACT
# =====================================

@app.post('/api/contacts')
@require_auth
def add_contact():

    uid = g.user_uid

    data = request.get_json(silent=True)

    name, relationship, error = validate_contact(data)

    if error:
        return jsonify({
            'error': error
        }), 400

    if not BOT_USERNAME:
        return jsonify({
            'error': 'Bot username is not configured'
        }), 500

    with get_db() as conn:

        conn.execute('BEGIN IMMEDIATE')

        count = conn.execute('''
            SELECT COUNT(*)
            FROM contacts
            WHERE user_uid = ?
        ''', (uid,)).fetchone()[0]

        if count >= MAX_CONTACTS:

            return jsonify({
                'error': 'Maximum 3 contacts allowed'
            }), 400

        invite_code = secrets.token_urlsafe(24)

        cursor = conn.execute('''
            INSERT INTO contacts (
                user_uid,
                name,
                relationship,
                phone,
                invite_code,
                status,
                sharing_enabled
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (
            uid,
            name,
            relationship,
            '',
            invite_code,
            'Pending',
            0
        ))

        contact_id = cursor.lastrowid

    return jsonify({
        'id': contact_id,
        'name': name,
        'relationship': relationship,
        'status': 'Pending',
        'sharing_enabled': 0,
        'invite_link': (
            f'https://t.me/{BOT_USERNAME}'
            f'?start={invite_code}'
        )
    }), 201


# =====================================
# UPDATE EMERGENCY CONTACT
# =====================================

@app.put('/api/contacts/<int:contact_id>')
@require_auth
def update_contact(contact_id):

    uid = g.user_uid

    data = request.get_json(silent=True)

    name, relationship, error = validate_contact(data)

    if error:

        return jsonify({
            'error': error
        }), 400

    with get_db() as conn:

        cursor = conn.execute('''
            UPDATE contacts
            SET name = ?,
                relationship = ?
            WHERE id = ?
              AND user_uid = ?
        ''', (
            name,
            relationship,
            contact_id,
            uid
        ))

        if cursor.rowcount == 0:

            return jsonify({
                'error': 'Contact not found'
            }), 404

    return jsonify({
        'message': 'Contact updated'
    })


# =====================================
# ALERT SHARING
# =====================================

@app.patch('/api/contacts/<int:contact_id>/sharing')
@require_auth
def update_contact_sharing(contact_id):

    uid = g.user_uid

    data = request.get_json(silent=True)

    if not isinstance(data, dict):

        return jsonify({
            'error': 'Invalid request'
        }), 400

    if type(data.get('enabled')) is not bool:

        return jsonify({
            'error': 'enabled must be true or false'
        }), 400

    with get_db() as conn:

        conn.execute('BEGIN IMMEDIATE')

        contact = conn.execute('''
            SELECT status
            FROM contacts
            WHERE id = ?
              AND user_uid = ?
        ''', (
            contact_id,
            uid
        )).fetchone()

        if contact is None:

            return jsonify({
                'error': 'Contact not found'
            }), 404

        if contact['status'] != 'Active':

            return jsonify({
                'error': (
                    'Only Active contacts '
                    'can change sharing'
                )
            }), 400

        conn.execute('''
            UPDATE contacts
            SET sharing_enabled = ?
            WHERE id = ?
              AND user_uid = ?
        ''', (
            int(data['enabled']),
            contact_id,
            uid
        ))

    return jsonify({
        'message': 'Alert sharing updated',
        'sharing_enabled': data['enabled']
    })


# =====================================
# REMOVE EMERGENCY CONTACT
# =====================================

@app.delete('/api/contacts/<int:contact_id>')
@require_auth
def remove_contact(contact_id):

    uid = g.user_uid

    with get_db() as conn:

        cursor = conn.execute('''
            DELETE FROM contacts
            WHERE id = ?
              AND user_uid = ?
        ''', (
            contact_id,
            uid
        ))

        if cursor.rowcount == 0:

            return jsonify({
                'error': 'Contact not found'
            }), 404

    return jsonify({
        'message': 'Contact removed',
        'notification_status': 'delivery_disabled'
    })


# =====================================
# TELEGRAM INVITATION
# =====================================

@app.get('/api/contacts/<int:contact_id>/invite')
@require_auth
def get_contact_invite(contact_id):

    uid = g.user_uid

    with get_db() as conn:

        row = conn.execute('''
            SELECT
                invite_code,
                status
            FROM contacts
            WHERE id = ?
              AND user_uid = ?
        ''', (
            contact_id,
            uid
        )).fetchone()

    if row is None:

        return jsonify({
            'error': 'Contact not found'
        }), 404

    if row['status'] == 'Active':

        return jsonify({
            'error': 'Contact already activated'
        }), 400

    if not BOT_USERNAME:

        return jsonify({
            'error': 'Bot username not configured'
        }), 500

    return jsonify({
        'invite_link': (
            f'https://t.me/{BOT_USERNAME}'
            f'?start={row["invite_code"]}'
        )
    })


# =====================================
# ALERT EPISODE
# =====================================

def start_alert_episode(
    indicators,
    latitude,
    longitude
):

    with get_db() as conn:

        cursor = conn.execute('''
            INSERT INTO alert_history (
                timestamp,
                status,
                indicators,
                latitude,
                longitude,
                notification_status
            )
            VALUES (
                ?,
                'Warning',
                ?,
                ?,
                ?,
                'not_applicable'
            )
        ''', (
            local_timestamp(),
            json.dumps(indicators),
            latitude,
            longitude
        ))

        return cursor.lastrowid


def escalate_alert_episode(
    alert_id,
    indicators,
    latitude,
    longitude,
    notification_status
):

    with get_db() as conn:

        conn.execute('''
            UPDATE alert_history
            SET status = 'Critical',
                notification_status = ?,
                indicators = ?,
                latitude = COALESCE(?, latitude),
                longitude = COALESCE(?, longitude)
            WHERE id = ?
        ''', (
            notification_status,
            json.dumps(indicators),
            latitude,
            longitude,
            alert_id
        ))


def close_alert_episode(alert_id, result):

    with get_db() as conn:

        conn.execute('''
            UPDATE alert_history
            SET end_time = ?,
                duration = ?,
                warning_duration = ?,
                critical_duration = ?
            WHERE id = ?
        ''', (
            local_timestamp(),
            result['duration'],
            result['warning_duration'],
            result['critical_duration'],
            alert_id
        ))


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

    return jsonify({
        'error': 'Telegram simulation temporarily disabled'
    }), 503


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
# TELEGRAM MESSAGE
# =====================================

def build_critical_message(
    indicators=None,
    latitude=None,
    longitude=None
):

    now = datetime.now(
        ZoneInfo('Asia/Kuala_Lumpur')
    )

    message = (
        '🚨 PANDUSAFE EMERGENCY ALERT\n\n'
        'Severe signs of driver drowsiness '
        'have been detected.\n\n'
        f'📅 Date: {now:%d %B %Y}\n'
        f'🕒 Time: {now:%I:%M %p}\n\n'
        '📍 DRIVER LOCATION\n'
    )

    if latitude is not None and longitude is not None:

        message += (
            f'Latitude: {latitude:.5f}\n'
            f'Longitude: {longitude:.5f}\n'
            f'https://www.google.com/maps'
            f'?q={latitude},{longitude}\n'
        )

    else:

        message += 'GPS location unavailable.\n'

    message += (
        '\nPlease check on the driver safely. '
        'The driver should pull over safely '
        'before responding.\n\n'
        'Automated notification from PanduSafe.'
    )

    return message


# =====================================
# TELEGRAM DELIVERY
# =====================================

def send_to_active_contacts(message):

    # Disabled until Telegram recipients
    # are securely associated with each driver.

    return {
        'status': 'delivery_disabled',
        'sent': 0
    }


def send_critical_alert(
    indicators,
    latitude=None,
    longitude=None
):

    return {
        'status': 'delivery_disabled',
        'sent': 0
    }


# =====================================
# TELEGRAM LISTENER
# =====================================

def start_telegram_listener():

    # Disabled during multi-user migration.

    print('Telegram listener temporarily disabled.')

    return None


# =====================================
# START APPLICATION
# =====================================

if __name__ == '__main__':

    init_db()

    mqtt_client = start_mqtt()

    print('PanduSafe backend started.')
    print('Multi-user Emergency Contacts enabled.')
    print('MQTT enabled; Telegram delivery remains disabled.')

    try:
        app.run(
            host='127.0.0.1',
            port=5001,
            debug=False,
            use_reloader=False
        )
    finally:
        mqtt_client.disconnect()
        mqtt_client.loop_stop()
