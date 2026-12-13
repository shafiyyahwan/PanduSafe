import os
import sqlite3
import time
import math
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
import requests
import firebase_admin
from firebase_admin import credentials, db, auth
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / '.env')
TOKEN = os.getenv('TELEGRAM_BOT_TOKEN')
DATABASE = BASE_DIR / 'contacts.db'
TZ = ZoneInfo('Asia/Kuala_Lumpur')
API = f'https://api.telegram.org/bot{TOKEN}'
SELECTED = {}
LOCATION = '📍 Current Location'
STATUS = '🚗 Driver Status'
REPORT = '📊 Alert Report'
AI = '✨ Ask Pandu AI'
SWITCH = '🔄 Switch Driver'
MENU = {'keyboard': [[{'text': LOCATION}, {'text': STATUS}], [{'text': REPORT}, {'text': AI}], [{'text': SWITCH}]], 'resize_keyboard': True}
PERIODS = {'today': 'Today', 'yesterday': 'Yesterday', '7': 'Last 7 Days', '30': 'Last 30 Days', 'all': 'All Time'}
QUESTIONS = {'today': 'How many alerts were recorded today?', '7': 'Summarise the weekly alert report.', 'pattern': 'When do alerts occur most frequently?'}

def call(method, payload):
    response = requests.post(f'{API}/{method}', json=payload, timeout=40)
    response.raise_for_status()
    result = response.json()
    if not result.get('ok'):
        raise RuntimeError('Telegram request failed')
    return result

def send(chat, text, markup=None):
    payload = {'chat_id': chat, 'text': text[:4000]}
    if markup is not None:
        payload['reply_markup'] = markup
    call('sendMessage', payload)

def contacts(chat):
    with sqlite3.connect(DATABASE, timeout=10) as conn:
        conn.row_factory = sqlite3.Row
        return [dict(r) for r in conn.execute("SELECT id,user_uid,sharing_enabled FROM contacts WHERE telegram_chat_id=? AND status='Active' AND user_uid IS NOT NULL AND user_uid != '' ORDER BY id", (str(chat),))]

def allowed(chat, cid):
    return next((r for r in contacts(chat) if r['id'] == cid and r['sharing_enabled'] == 1), None)

def name(row):
    try:
        return (auth.get_user(row['user_uid']).display_name or 'Unnamed driver')[:80]
    except Exception:
        return 'Unnamed driver'

def choose(chat):
    rows = contacts(chat)
    enabled = [r for r in rows if r['sharing_enabled'] == 1]
    if not enabled:
        SELECTED.pop(chat, None)
        send(chat, 'Sharing is paused.' if rows else 'Use a valid driver invitation to register.', {'remove_keyboard': True})
        return
    buttons = [[{'text': f'{name(r)} (contact {r["id"]})', 'callback_data': f's:{r["id"]}'}] for r in enabled]
    send(chat, 'Select a driver:', {'inline_keyboard': buttons})

def selected(chat):
    rows = [r for r in contacts(chat) if r['sharing_enabled'] == 1]
    row = next((r for r in rows if r['id'] == SELECTED.get(chat)), None)
    if row is None and len(rows) == 1:
        row = rows[0]
        SELECTED[chat] = row['id']
    return row

def activate(chat, code):
    with sqlite3.connect(DATABASE, timeout=10) as conn:
        conn.execute('BEGIN IMMEDIATE')
        row = conn.execute("SELECT id,user_uid,status FROM contacts WHERE invite_code=?", (code,)).fetchone()
        if not row or not row[1] or row[2] != 'Pending':
            return 'Invalid or already used invitation.'
        if conn.execute("SELECT 1 FROM contacts WHERE user_uid=? AND telegram_chat_id=? AND status='Active'", (row[1], str(chat))).fetchone():
            return 'Already registered for this driver.'
        conn.execute("UPDATE contacts SET telegram_chat_id=?,status='Active',sharing_enabled=0 WHERE id=? AND status='Pending'", (str(chat), row[0]))
    return 'Registration successful. Ask the driver to enable sharing. Demo monitoring only.'

def records(row):
    raw = db.reference(f'users/{row["user_uid"]}/alertHistory').get() or {}
    result = []
    if not isinstance(raw, dict):
        return result
    for key, r in raw.items():
        if not isinstance(r, dict) or not key.startswith('demo_alert_') or r.get('simulated') is not True or r.get('status') not in ('Warning','Critical'):
            continue
        try:
            dt = datetime.fromisoformat(r['timestamp'].replace('Z','+00:00'))
            if dt.tzinfo is None:
                continue
            dt = dt.astimezone(TZ)
            duration = float(r['duration'])
            if not math.isfinite(duration) or duration < 0 or dt > datetime.now(TZ):
                continue
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
        result.append({'date': dt.strftime('%Y-%m-%d'), 'time': dt.strftime('%H:%M:%S'), 'status': r['status'], 'duration': duration, 'simulated': True})
    return result

def subset(rows, period):
    today = datetime.now(TZ).date()
    if period == 'all': return rows
    start = today - timedelta(days=1 if period == 'yesterday' else int(period)-1 if period in ('7','30') else 0)
    end = start if period == 'yesterday' else today
    return [r for r in rows if start.isoformat() <= r['date'] <= end.isoformat()]

def summary(rows):
    return f'Total alerts: {len(rows)}\nWarning: {sum(r["status"] == "Warning" for r in rows)}\nCritical: {sum(r["status"] == "Critical" for r in rows)}'

def ai_reply(rows, question):
    # Only synthetic aggregates and fixed questions leave this process.
    from ai_report_service import generate_ai_response
    if question == 'pattern':
        hours = [sum(int(r['time'][:2]) == h for r in rows) for h in range(24)]
        return 'No demo alerts recorded.' if not rows else f'Peak alert hour(s): {", ".join(f"{h:02d}:00" for h,n in enumerate(hours) if n == max(hours))}. Review recurring patterns; alert counts alone do not establish risk.'
    chosen = subset(rows, question)
    # Use aggregate-only input, not individual records or user text.
    aggregate = {'period': PERIODS[question], 'total': len(chosen), 'warning': sum(r['status']=='Warning' for r in chosen), 'critical': sum(r['status']=='Critical' for r in chosen), 'average_duration_seconds': round(sum(r['duration'] for r in chosen)/len(chosen), 1) if chosen else None}
    if not chosen:
        return 'No demo alerts recorded for this period.'
    return generate_ai_response(QUESTIONS[question] + ' Use the supplied aggregate counts, not the number of objects. Keep under 60 words.', [aggregate]) or summary(chosen)

def deliver(chat, row, text):
    if allowed(chat, row['id']) and SELECTED.get(chat) == row['id']:
        send(chat, f'{name(row)} — Demo mode\n\n{text}', MENU)
    else:
        send(chat, 'Access is no longer available.')

def handle_message(message):
    chat = message.get('chat', {})
    cid = chat.get('id')
    if chat.get('type') != 'private' or message.get('from', {}).get('id') != cid:
        return
    text = (message.get('text') or '').strip()
    if text.startswith('/start '):
        send(cid, activate(cid, text.split(maxsplit=1)[1]))
        return
    if text in (SWITCH, '/switch'):
        choose(cid); return
    row = selected(cid)
    if not row:
        choose(cid); return
    if text in (STATUS, '/status'):
        data = db.reference(f'users/{row["user_uid"]}/driverStatus').get() or {}
        updated = data.get('lastUpdated') if isinstance(data, dict) else None
        fresh = isinstance(updated, (int,float)) and 0 <= time.time() - updated/1000 <= 30
        status = data.get('status') if fresh and data.get('simulated') is True else None
        deliver(cid, row, f'Simulated status: {status}' if status in ('Normal','Warning','Critical') else 'Monitoring offline or unavailable.')
    elif text in (LOCATION, '/location'):
        deliver(cid, row, 'Live location is disabled during demo testing.')
    elif text in (REPORT, '/report', AI, '/ai'):
        is_ai = text in (AI, '/ai')
        options = QUESTIONS if is_ai else PERIODS
        prefix = 'a' if is_ai else 'r'
        send(cid, f'{name(row)} — Demo mode\nSelect a question:' if is_ai else f'{name(row)} — Demo mode\nSelect reporting period:', {'inline_keyboard': [[{'text': label, 'callback_data': f'{prefix}:{row["id"]}:{key}'}] for key,label in options.items()]})
    else:
        deliver(cid, row, 'Choose an option from the menu. AI supports the listed demo questions.')

def handle_callback(callback):
    chat = callback.get('message', {}).get('chat', {})
    cid = chat.get('id')
    call('answerCallbackQuery', {'callback_query_id': callback['id']})
    if chat.get('type') != 'private' or callback.get('from', {}).get('id') != cid:
        return
    parts = callback.get('data','').split(':')
    if len(parts) not in (2,3) or not parts[1].isdigit(): return
    row = allowed(cid, int(parts[1]))
    if not row:
        send(cid, 'Access is unavailable.'); return
    if parts[0] == 's' and len(parts) == 2:
        SELECTED[cid] = row['id']
        deliver(cid, row, 'Driver selected.'); return
    if SELECTED.get(cid) != row['id'] or len(parts) != 3:
        send(cid, 'This menu is no longer active. Open a new menu.'); return
    if parts[0] == 'r' and parts[2] in PERIODS:
        deliver(cid, row, PERIODS[parts[2]] + '\n' + summary(subset(records(row), parts[2])))
    elif parts[0] == 'a' and parts[2] in QUESTIONS:
        deliver(cid, row, ai_reply(records(row), parts[2]))

def main():
    if not TOKEN: raise RuntimeError('TELEGRAM_BOT_TOKEN missing')
    url = os.getenv('FIREBASE_DATABASE_URL')
    if not url: raise RuntimeError('FIREBASE_DATABASE_URL missing')
    path = BASE_DIR / os.getenv('FIREBASE_CREDENTIALS_PATH', 'serviceAccountKey.json')
    firebase_admin.initialize_app(credentials.Certificate(str(path)), {'databaseURL': url})
    print('PanduSafe Telegram listener running (demo mode).')
    offset = None
    while True:
        try:
            updates = call('getUpdates', {'timeout': 25, 'offset': offset, 'allowed_updates': ['message','callback_query']})
            for update in updates.get('result', []):
                offset = update['update_id'] + 1
                try:
                    if 'callback_query' in update: handle_callback(update['callback_query'])
                    elif 'message' in update: handle_message(update['message'])
                except Exception as error:
                    print('Update error:', type(error).__name__)
        except Exception as error:
            print('Listener error:', type(error).__name__)
            time.sleep(3)

if __name__ == '__main__':
    main()
