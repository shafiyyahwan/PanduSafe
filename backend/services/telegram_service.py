"""Shared Telegram transport and notification formatting."""
import os
import math
import time
from datetime import datetime
from zoneinfo import ZoneInfo
import requests
from firebase_admin import auth, db
from backend.services import contact_service as contacts


class TelegramError(RuntimeError):
    pass


def call(method, payload, timeout=(3, 8)):
    token = os.getenv('TELEGRAM_BOT_TOKEN', '').strip()
    if not token:
        raise TelegramError('Telegram token missing')
    try:
        response = requests.post(
            f'https://api.telegram.org/bot{token}/{method}',
            json=payload, timeout=timeout
        )
        if response.status_code == 409:
            raise TelegramError('Telegram 409: another listener or webhook is active')
        if not response.ok:
            raise TelegramError(f'Telegram HTTP {response.status_code}')
        data = response.json()
        if not isinstance(data, dict) or data.get('ok') is not True:
            raise TelegramError('Telegram API rejected request')
        return data
    except (requests.RequestException, ValueError):
        # Never log a requests exception containing the token in its URL.
        raise TelegramError('Telegram network or response error') from None


def send_message(chat_id, text, markup=None):
    payload = {'chat_id': chat_id, 'text': str(text)[:4000]}
    if markup is not None:
        payload['reply_markup'] = markup
    return call('sendMessage', payload)


def manual_enabled():
    return os.getenv('ENABLE_SIMULATION_ALERTS', 'false').strip().lower() == 'true'


def valid_coordinates(data):
    lat, lon = data.get('latitude'), data.get('longitude')
    if (type(lat) in (int, float) and type(lon) in (int, float)
            and math.isfinite(lat) and math.isfinite(lon)
            and -90 <= lat <= 90 and -180 <= lon <= 180):
        return lat, lon
    return None


def fresh(data, key, max_age=30):
    updated = data.get(key)
    return (type(updated) in (int, float) and math.isfinite(updated)
            and -2 <= time.time() - updated / 1000 <= max_age)


def trusted_status(uid):
    # This path MUST be server-write-only in Firebase security rules.
    data = db.reference(f'privateMonitoring/{uid}/driverStatus').get()
    return data if isinstance(data, dict) else {}


def live_status(uid):
    data = trusted_status(uid)
    if (data.get('simulated') is False and fresh(data, 'lastUpdated')
            and data.get('status') in ('Normal', 'Warning', 'Critical')):
        return data['status']
    return None


def live_location(uid):
    data = trusted_status(uid)
    if (data.get('gps_simulated') is False and data.get('gps_valid') is True
            and fresh(data, 'gpsUpdatedAt')):
        return valid_coordinates(data)
    return None


def driver_name(uid):
    try:
        return auth.get_user(uid).display_name or 'Driver'
    except Exception:
        return 'Driver'


def contact_update(row, event):
    chat = row.get('telegram_chat_id')
    if row.get('status') != 'Active' or not chat or not str(chat).isdigit() or int(chat) <= 0:
        return 'not_applicable'
    who = row.get('name') or 'there'
    driver = driver_name(row['user_uid'])
    messages = {
        'sharing_enabled': f'✅ You’re all set, {who}!\n\n{driver} has enabled information sharing with you. You can now access monitoring information and receive emergency notifications.',
        'sharing_restored': f'💙 Welcome back, {who}!\n\n{driver} has restored information sharing with you. You can receive emergency alerts and access monitoring information again.',
        'sharing_paused': f'🔒 Sharing Paused\n\nHi, {who}! {driver} has paused sharing with you. You will no longer receive their alerts or access monitoring information until sharing is enabled again.',
        'removed': f'🔔 Emergency Contact Update\n\nHi, {who}. {driver} has removed you from their emergency contact list. You will no longer receive their alerts or access their monitoring information. Thank you for being part of their safety journey.'
    }
    try:
        remaining = any(r['sharing_enabled'] == 1 for r in contacts.contacts_for_chat(chat))
        markup = {'inline_keyboard': [[{'text': 'Open Main Menu', 'callback_data': 'menu'}]]} if remaining else {'remove_keyboard': True}
        send_message(chat, messages[event], markup)
        return 'sent'
    except Exception as error:
        print('[TELEGRAM] Contact update failed:', type(error).__name__)
        return 'failed'


def build_critical_message(driver_name, *, manual=False, coords=None, contact_name='there'):
    now = datetime.now(ZoneInfo('Asia/Kuala_Lumpur'))
    description = ('A Critical status was reported through the dashboard. This is not a verified detection.' if manual else 'Severe signs of driver drowsiness have been detected.')
    location = '📍 GPS location unavailable.'
    if not manual and coords is not None:
        lat, lon = coords
        location = f'📍 Location: {lat:.5f}, {lon:.5f}\nhttps://www.google.com/maps?q={lat:.6f},{lon:.6f}'
    return (f'🚨 PANDUSAFE EMERGENCY ALERT\n\nHi, {contact_name}.\n\n{description}\n\n'
            f'👤 Driver: {driver_name}\n🔴 Status: Critical\n📅 Date: {now:%d %B %Y}\n🕒 Time: {now:%I:%M:%S %p}\n\n{location}'
            + ('\n\nPlease check on the driver safely. Avoid distracting them while driving.' if not manual else ''))


def send_critical_alert(uid, *, manual=False):
    flag = 'ENABLE_SIMULATION_ALERTS' if manual else 'ENABLE_REAL_ALERTS'
    if os.getenv(flag, 'false').strip().lower() != 'true':
        raise TelegramError('Alert delivery disabled')
    if not manual and live_status(uid) != 'Critical':
        raise TelegramError('Verified critical detection unavailable')
    rows = contacts.active_recipient_rows(uid)
    coords = None
    if not manual:
        try:
            coords = live_location(uid)
        except Exception as error:
            print('[TELEGRAM] GPS unavailable:', type(error).__name__)
    driver = driver_name(uid)
    sent = failed = 0
    seen = set()
    for row in rows:
        chat = str(row['telegram_chat_id'])
        if chat in seen or chat not in contacts.get_active_recipients(uid):
            continue
        seen.add(chat)
        try:
            send_message(chat, build_critical_message(driver, manual=manual, coords=coords, contact_name=row.get('name') or 'there'))
            sent += 1
        except TelegramError as error:
            print('[TELEGRAM] Alert delivery failed:', error)
            failed += 1
    return {'status': 'completed' if sent or failed else 'no_contacts', 'sent': sent, 'failed': failed}
