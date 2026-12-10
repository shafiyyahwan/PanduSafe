import os
import sqlite3
import time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import requests
import firebase_admin
from firebase_admin import credentials, db
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / '.env')
TOKEN = os.getenv('TELEGRAM_BOT_TOKEN')
DATABASE = BASE_DIR / 'contacts.db'
STATUS_URL = 'http://127.0.0.1:5001/api/status'
STALE_SECONDS = 30
LOCAL_TZ = ZoneInfo('Asia/Kuala_Lumpur')
PAGE_SIZE = 5
FIREBASE_DATABASE_URL = os.getenv('FIREBASE_DATABASE_URL', '').strip()
FIREBASE_CREDENTIALS_PATH = os.getenv('FIREBASE_CREDENTIALS_PATH', '').strip()


def initialise_firebase():
    if firebase_admin._apps:
        return
    if not FIREBASE_DATABASE_URL or not FIREBASE_CREDENTIALS_PATH:
        raise RuntimeError('Set FIREBASE_DATABASE_URL and FIREBASE_CREDENTIALS_PATH in backend/.env')
    key_path = Path(FIREBASE_CREDENTIALS_PATH)
    if not key_path.is_absolute():
        key_path = BASE_DIR / key_path
    if not key_path.is_file():
        raise RuntimeError(f'Firebase credentials file not found: {key_path}')
    firebase_admin.initialize_app(
        credentials.Certificate(str(key_path)),
        {'databaseURL': FIREBASE_DATABASE_URL}
    )

if not TOKEN:
    raise ValueError('TELEGRAM_BOT_TOKEN missing in .env')

API = f'https://api.telegram.org/bot{TOKEN}'
LOCATION_BUTTON = '📍 Current Location'
STATUS_BUTTON = '🚗 Driver Status'
REPORT_BUTTON = '📊 Alert Report'
KEYBOARD = {
    'keyboard': [
        [{'text': LOCATION_BUTTON}, {'text': STATUS_BUTTON}],
        [{'text': REPORT_BUTTON}],
    ],
    'resize_keyboard': True,
    'is_persistent': True,
}
PERIODS = {
    'today': 'Today',
    'yesterday': 'Yesterday',
    '7': 'Last 7 Days',
    '30': 'Last 30 Days',
    'all': 'All Time',
}


def telegram_request(method, payload):
    response = requests.post(f'{API}/{method}', json=payload, timeout=15)
    response.raise_for_status()
    data = response.json()
    if not data.get('ok'):
        raise ValueError(data.get('description', 'Telegram API error'))
    return data


def send_message(chat_id, message, show_keyboard=False, remove_keyboard=False, reply_markup=None):
    payload = {'chat_id': chat_id, 'text': message}
    if reply_markup is not None:
        payload['reply_markup'] = reply_markup
    elif show_keyboard:
        payload['reply_markup'] = KEYBOARD
    elif remove_keyboard:
        payload['reply_markup'] = {'remove_keyboard': True}
    return telegram_request('sendMessage', payload)


def get_registered_contact(chat_id):
    with sqlite3.connect(DATABASE, timeout=10) as conn:
        conn.row_factory = sqlite3.Row

        rows = conn.execute('''
            SELECT id, user_uid, status, sharing_enabled
            FROM contacts
            WHERE telegram_chat_id = ?
              AND user_uid IS NOT NULL
              AND user_uid != ''
              AND status = 'Active'
        ''', (str(chat_id),)).fetchall()

    if len(rows) != 1:
        return None

    return dict(rows[0])


def contact_access(chat_id):
    contact = get_registered_contact(chat_id)

    if not contact:
        return 'unregistered'

    return (
        'enabled'
        if contact['sharing_enabled'] == 1
        else 'paused'
    )


def get_driver_uid(chat_id):
    contact = get_registered_contact(chat_id)

    if not contact or contact['sharing_enabled'] != 1:
        return None

    return contact['user_uid']
    with sqlite3.connect(DATABASE, timeout=10) as conn:
        row = conn.execute(
            'SELECT status, sharing_enabled FROM contacts WHERE telegram_chat_id = ? LIMIT 1',
            (str(chat_id),)
        ).fetchone()
    if not row or row[0] != 'Active':
        return 'unregistered'
    return 'enabled' if row[1] == 1 else 'paused'


def is_active_contact(chat_id):
    return contact_access(chat_id) == 'enabled'


def activate_contact(code, chat_id):
    with sqlite3.connect(DATABASE, timeout=10) as conn:
        contact = conn.execute(
            'SELECT id, name, status FROM contacts WHERE invite_code = ?', (code,)
        ).fetchone()
        if not contact:
            return ('❌ INVALID INVITATION\n\nThis invitation link is invalid or has expired. '
                    'Please request a new invitation from the driver.'), False
        contact_id, name, status = contact
        if status == 'Active':
            return 'ℹ️ INVITATION ALREADY USED\n\nThis invitation link has already been used.', False
        existing = conn.execute(
            'SELECT id FROM contacts WHERE telegram_chat_id = ? AND id != ?',
            (str(chat_id), contact_id)
        ).fetchone()
        if existing:
            return ('ℹ️ ALREADY REGISTERED\n\nThis Telegram account is already registered '
                    'as an emergency contact.'), True
        conn.execute(
            "UPDATE contacts SET telegram_chat_id = ?, status = 'Active' WHERE id = ?",
            (str(chat_id), contact_id)
        )
    return (
        f'✅ REGISTRATION SUCCESSFUL!\n\nWelcome to PanduSafe, {name}!\n\n'
        'You have been successfully registered as an emergency contact.\n\n'
        'You will receive notifications when critical signs of driver drowsiness are detected.\n\n'
        "Use the menu below to check the driver's latest monitoring information."
    ), True


def parse_timestamp(value):
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
        if dt.tzinfo is None:
            return None
        return dt.astimezone(LOCAL_TZ)
    except (ValueError, TypeError):
        return None


def fresh(timestamp):
    dt = parse_timestamp(timestamp)
    if dt is None:
        return False
    age = (datetime.now(LOCAL_TZ) - dt).total_seconds()
    return 0 <= age <= STALE_SECONDS


def formatted_time(timestamp):
    dt = parse_timestamp(timestamp)
    return dt.strftime('%d %B %Y, %I:%M:%S %p') if dt else 'Unavailable'


def get_monitoring_data(chat_id):
    uid = get_driver_uid(chat_id)

    if not uid:
        return None

    initialise_firebase()

    data = db.reference(
        f'users/{uid}/driverStatus'
    ).get()

    return data if isinstance(data, dict) else None
    try:
        response = requests.get(STATUS_URL, timeout=5)
        response.raise_for_status()
        return response.json()
    except (requests.RequestException, ValueError):
        return None


def offline_message(data):
    last_update = formatted_time(data.get('last_detection_at')) if data else 'Unavailable'
    return (
        '⚪ MONITORING OFFLINE\n\n'
        'PanduSafe is currently not receiving updated monitoring data.\n\n'
        f'🕒 Last Updated: {last_update}\n\n'
        "The driver's current condition cannot be determined. Please try again later."
    )


def driver_status_message():
    data = get_monitoring_data()
    if not data or not fresh(data.get('last_detection_at')):
        return offline_message(data)
    status = str(data.get('status') or 'Unknown')
    label = {
        'Normal': '🟢 Normal', 'Warning': '🟡 Warning', 'Critical': '🔴 Critical'
    }.get(status, f'⚪ {status}')
    return (
        '🚗 DRIVER MONITORING STATUS\n\n'
        f'Current Status: {label}\n'
        f"🕒 Last Updated: {formatted_time(data.get('last_detection_at'))}"
    )


def current_location_message():
    data = get_monitoring_data()
    if not data:
        return offline_message(None)
    lat, lon = data.get('latitude'), data.get('longitude')
    gps_time = data.get('last_gps_at')
    if lat is None or lon is None or not gps_time:
        return "📍 LOCATION UNAVAILABLE\n\nThe driver's current GPS location is unavailable. Please try again later."
    try:
        lat, lon = float(lat), float(lon)
    except (ValueError, TypeError):
        return "📍 LOCATION UNAVAILABLE\n\nThe driver's GPS coordinates are invalid."
    freshness_note = '' if fresh(gps_time) else '\n⚠️ This is the last recorded location, not a live location.\n'
    return (
        '📍 DRIVER LOCATION\n\n'
        f'Latitude: {lat:.5f}\n'
        f'Longitude: {lon:.5f}\n'
        f'🕒 Last Updated: {formatted_time(gps_time)}\n'
        f'{freshness_note}\n'
        f'🗺️ View on Google Maps: https://www.google.com/maps?q={lat},{lon}'
    )


def period_keyboard():
    return {'inline_keyboard': [
        [{'text': 'Today', 'callback_data': 'r:today:0'},
         {'text': 'Yesterday', 'callback_data': 'r:yesterday:0'}],
        [{'text': 'Last 7 Days', 'callback_data': 'r:7:0'},
         {'text': 'Last 30 Days', 'callback_data': 'r:30:0'}],
        [{'text': 'All Time', 'callback_data': 'r:all:0'}],
    ]}


def report_menu():
    return '📊 PANDUSAFE ALERT REPORT\n\nSelect a reporting period:'


def period_bounds(period):
    now = datetime.now(LOCAL_TZ)
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    if period == 'today':
        return today, now
    if period == 'yesterday':
        return today - timedelta(days=1), today
    if period in ('7', '30'):
        return today - timedelta(days=int(period) - 1), now
    return None, None


def load_report(period):
    # Same RTDB path as Vue firebaseDatabase.js: alertHistory/{alert.id}
    initialise_firebase()
    records = db.reference('alertHistory').get() or {}
    if not isinstance(records, dict):
        return []
    start, end = period_bounds(period)
    result = []
    for record_id, record in records.items():
        if not isinstance(record, dict):
            continue
        alert = dict(record)
        alert['id'] = alert.get('id') or str(record_id)
        dt = parse_timestamp(alert.get('timestamp'))
        if dt is None:
            continue
        local_dt = dt.astimezone(LOCAL_TZ)
        if start is not None and not (start <= local_dt < end if period == 'yesterday' else start <= local_dt <= end):
            continue
        location = alert.get('location') or {}
        if not isinstance(location, dict):
            location = {}
        alert['latitude'] = alert.get('latitude', location.get('latitude'))
        alert['longitude'] = alert.get('longitude', location.get('longitude'))
        alert['_datetime'] = local_dt
        result.append(alert)
    result.sort(key=lambda a: (a['_datetime'], str(a['id'])), reverse=True)
    return result


def build_report(period, page):
    alerts = load_report(period)
    total = len(alerts)
    warning = sum(str(a['status']).lower() == 'warning' for a in alerts)
    critical = sum(str(a['status']).lower() == 'critical' for a in alerts)
    pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
    page = min(max(0, page), pages - 1)
    shown = alerts[page * PAGE_SIZE:(page + 1) * PAGE_SIZE]
    lines = [
        '📊 PANDUSAFE — ALERT REPORT',
        f'Period: {PERIODS[period]}',
        '',
        f'Total Alerts: {total}',
        f'🟡 Warnings: {warning}',
        f'🔴 Critical: {critical}',
        '',
        'RECORDED EVENTS',
    ]
    if not shown:
        lines.append('No recorded alerts for this period.')
    for alert in shown:
        severity = str(alert['status'])
        marker = '🔴' if severity.lower() == 'critical' else '🟡'
        duration = '—' if alert['duration'] is None else f"{round(float(alert['duration']))}s"
        lat, lon = alert['latitude'], alert['longitude']
        gps = f'{float(lat):.5f}, {float(lon):.5f}' if lat is not None and lon is not None else 'Unavailable'
        lines.extend([
            '',
            f'{marker} {severity}',
            alert['_datetime'].strftime('%d/%m/%y, %I:%M %p'),
            f'Duration: {duration}',
            f'GPS: {gps}',
        ])
        if lat is not None and lon is not None:
            lines.append(f'https://www.google.com/maps?q={float(lat)},{float(lon)}')
    lines.extend(['', f'Page {page + 1} of {pages}'])
    nav = []
    if page > 0:
        nav.append({'text': '‹ Previous', 'callback_data': f'r:{period}:{page - 1}'})
    if page + 1 < pages:
        nav.append({'text': 'Next ›', 'callback_data': f'r:{period}:{page + 1}'})
    keyboard = {'inline_keyboard': []}
    if nav:
        keyboard['inline_keyboard'].append(nav)
    keyboard['inline_keyboard'].append([{'text': 'Change Period', 'callback_data': 'r:menu'}])
    keyboard['inline_keyboard'].append([{'text': 'Main Menu', 'callback_data': 'r:home'}])
    return '\n'.join(lines), keyboard


def access_denied_message(access):
    if access == 'paused':
        return '⏸️ ALERT SHARING PAUSED\n\nThe driver has temporarily paused your monitoring access.'
    return ('🔒 ACCESS DENIED\n\nYou are not registered as an active PanduSafe emergency contact.\n\n'
            'Please use a valid invitation link to activate your access.')


def handle_callback(callback):
    callback_id = callback.get('id')
    message = callback.get('message') or {}
    chat = message.get('chat') or {}
    chat_id = chat.get('id')
    data = callback.get('data') or ''
    sender = callback.get('from') or {}
    if chat.get('type') != 'private' or str(sender.get('id')) != str(chat_id):
        telegram_request('answerCallbackQuery', {'callback_query_id': callback_id})
        return
    access = contact_access(chat_id)
    if access != 'enabled':
        telegram_request('answerCallbackQuery', {
            'callback_query_id': callback_id,
            'text': 'Report access is unavailable.',
            'show_alert': True,
        })
        send_message(chat_id, access_denied_message(access), remove_keyboard=(access == 'paused'))
        return
    if data == 'r:menu':
        text, keyboard = report_menu(), period_keyboard()
    elif data == 'r:home':
        text, keyboard = '🚗 PANDUSAFE\n\nUse the menu below to check monitoring information.', None
    elif data.startswith('r:'):
        parts = data.split(':')
        if len(parts) != 3 or parts[1] not in PERIODS or not parts[2].isdigit():
            telegram_request('answerCallbackQuery', {'callback_query_id': callback_id})
            return
        text, keyboard = build_report(parts[1], int(parts[2]))
    else:
        telegram_request('answerCallbackQuery', {'callback_query_id': callback_id})
        return
    telegram_request('answerCallbackQuery', {'callback_query_id': callback_id})
    payload = {
        'chat_id': chat_id,
        'message_id': message['message_id'],
        'text': text,
        'reply_markup': keyboard or {'inline_keyboard': []},
        'disable_web_page_preview': True,
    }
    try:
        telegram_request('editMessageText', payload)
    except ValueError as error:
        if 'message is not modified' not in str(error).lower():
            raise
    if data == 'r:home':
        send_message(chat_id, 'Main menu:', show_keyboard=True)


def main():
    initialise_firebase()
    print('PanduSafe Telegram listener running...')
    offset = None
    while True:
        try:
            response = requests.get(
                f'{API}/getUpdates',
                params={'timeout': 25, 'offset': offset,
                        'allowed_updates': ['message', 'callback_query']},
                timeout=35
            )
            response.raise_for_status()
            data = response.json()
            if not data.get('ok'):
                print('Telegram API error:', data.get('description'))
                time.sleep(3)
                continue
            for update in data.get('result', []):
                offset = update['update_id'] + 1
                try:
                    if 'callback_query' in update:
                        handle_callback(update['callback_query'])
                        continue
                    message = update.get('message') or {}
                    chat = message.get('chat') or {}
                    if chat.get('type') != 'private':
                        continue
                    chat_id = chat.get('id')
                    text = (message.get('text') or '').strip()
                    access = contact_access(chat_id)
                    active = access == 'enabled'
                    remove_keyboard = access == 'paused'
                    show_keyboard = False
                    if text.startswith('/start '):
                        code = text.split(maxsplit=1)[1].strip()
                        reply, show_keyboard = activate_contact(code, chat_id)
                        remove_keyboard = not show_keyboard
                    elif text == '/start':
                        if active:
                            reply = ('🚗 WELCOME BACK TO PANDUSAFE!\n\n'
                                     "Use the menu below to check the driver's latest monitoring information.")
                            show_keyboard = True
                        elif access == 'paused':
                            reply = ('⏸️ ALERT SHARING PAUSED\n\n'
                                     'The driver has paused your PanduSafe access. '
                                     'You remain registered, but cannot view monitoring status or location '
                                     'until sharing is enabled again.')
                        else:
                            reply = ('🚗 WELCOME TO PANDUSAFE!\n\n'
                                     'PanduSafe is an AIoT driver monitoring system designed to detect signs of driver drowsiness.\n\n'
                                     'To receive emergency notifications and access driver monitoring information, '
                                     'please register using the invitation link provided by the driver.')
                    elif text in (LOCATION_BUTTON, '/location'):
                        reply = current_location_message() if active else access_denied_message(access)
                        show_keyboard = active
                    elif text in (STATUS_BUTTON, '/status'):
                        reply = driver_status_message() if active else access_denied_message(access)
                        show_keyboard = active
                    elif text in (REPORT_BUTTON, '/report'):
                        if active:
                            send_message(chat_id, report_menu(), reply_markup=period_keyboard())
                        else:
                            send_message(chat_id, access_denied_message(access), remove_keyboard=remove_keyboard)
                        print('Processed Telegram report request.')
                        continue
                    else:
                        continue
                    send_message(chat_id, reply, show_keyboard, remove_keyboard=remove_keyboard)
                    print('Processed Telegram message.')
                except (requests.RequestException, sqlite3.Error, ValueError, KeyError) as error:
                    print('Telegram update error:', error)
        except (requests.RequestException, ValueError) as error:
            print('Telegram listener error:', error)
            time.sleep(3)


if __name__ == '__main__':
    main()
