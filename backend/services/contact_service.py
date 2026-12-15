"""Server-only emergency contacts registry for PanduSafe."""
import secrets
from firebase_admin import db

ROOT = 'privateEmergencyContacts'
MAX_CONTACTS = 3
MAX_ID = 2**53 - 1


class ContactError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def _ref():
    return db.reference(ROOT)


def _state(raw):
    if raw is None:
        return {'nextId': 1, 'contacts': {}}
    if not isinstance(raw, dict):
        raise RuntimeError('Invalid contact registry')
    state = dict(raw)
    state['contacts'] = dict(raw.get('contacts') or {})
    state.setdefault('nextId', 1)
    return state


def _owned(state, uid, cid):
    row = state['contacts'].get(f'c_{cid}')
    if not isinstance(row, dict) or row.get('user_uid') != uid:
        raise ContactError('Contact not found', 404)
    return dict(row)


def _public(row):
    return {key: row[key] for key in (
        'id', 'name', 'relationship', 'status', 'sharing_enabled'
    )}


def list_for_user(uid):
    rows = _state(_ref().get())['contacts'].values()
    return sorted((_public(r) for r in rows if r.get('user_uid') == uid),
                  key=lambda r: r['id'], reverse=True)


def create_contact(uid, name, relationship):
    code = secrets.token_urlsafe(24)
    def change(raw):
        state = _state(raw)
        rows = state['contacts']
        if sum(r.get('user_uid') == uid for r in rows.values()) >= MAX_CONTACTS:
            raise ContactError('Maximum 3 contacts allowed')
        cid = int(state['nextId'])
        if not 1 <= cid <= MAX_ID or f'c_{cid}' in rows:
            raise RuntimeError('Invalid contact ID counter')
        if any(r.get('invite_code') == code for r in rows.values()):
            raise RuntimeError('Invitation collision; please retry')
        rows[f'c_{cid}'] = {'id': cid, 'user_uid': uid, 'name': name,
                            'relationship': relationship, 'invite_code': code,
                            'status': 'Pending', 'sharing_enabled': 0}
        state['nextId'] = cid + 1
        return state
    state = _state(_ref().transaction(change))
    row = next(r for r in state['contacts'].values() if r.get('invite_code') == code)
    return _public(row), code


def update_contact(uid, cid, name, relationship):
    def change(raw):
        state = _state(raw)
        row = _owned(state, uid, cid)
        row.update(name=name, relationship=relationship)
        state['contacts'][f'c_{cid}'] = row
        return state
    _ref().transaction(change)


def set_sharing(uid, cid, enabled):
    event = None
    def change(raw):
        nonlocal event
        state = _state(raw)
        row = _owned(state, uid, cid)
        if row.get('status') != 'Active':
            raise ContactError('Only Active contacts can change sharing')
        old = row.get('sharing_enabled', 0) == 1
        event = (dict(row), 'sharing_restored' if enabled and row.get('sharing_ever_enabled') else 'sharing_enabled' if enabled else 'sharing_paused') if old != enabled else None
        row['sharing_enabled'] = int(enabled)
        if enabled:
            row['sharing_ever_enabled'] = True
        state['contacts'][f'c_{cid}'] = row
        return state
    _ref().transaction(change)
    return event


def remove_contact(uid, cid):
    removed = None
    def change(raw):
        nonlocal removed
        state = _state(raw)
        removed = _owned(state, uid, cid)
        del state['contacts'][f'c_{cid}']
        return state
    _ref().transaction(change)
    return removed


def get_invite(uid, cid):
    row = _owned(_state(_ref().get()), uid, cid)
    if row.get('status') != 'Pending':
        raise ContactError('Contact already activated')
    return row['invite_code']


def contacts_for_chat(chat):
    rows = _state(_ref().get())['contacts'].values()
    return sorted(({'id': r['id'], 'user_uid': r['user_uid'],
                    'sharing_enabled': r.get('sharing_enabled', 0),
                    'name': r.get('name') or 'there'}
                   for r in rows if r.get('telegram_chat_id') == str(chat)
                   and r.get('status') == 'Active' and r.get('user_uid')),
                  key=lambda r: r['id'])


def activate_invite(chat, code):
    registered = None
    if not isinstance(code, str) or not code or len(code) > 64:
        return {'status': 'invalid'}
    chat = str(chat)
    def change(raw):
        nonlocal registered
        state = _state(raw)
        rows = state['contacts']
        matches = [(k, r) for k, r in rows.items()
                   if r.get('invite_code') == code and r.get('status') == 'Pending'
                   and r.get('user_uid')]
        if len(matches) != 1:
            raise ContactError('Invalid or already used invitation.')
        key, row = matches[0]
        if any(r.get('user_uid') == row['user_uid'] and r.get('status') == 'Active'
               and r.get('telegram_chat_id') == chat for r in rows.values()):
            raise ContactError('Already registered for this driver.')
        updated = dict(row, telegram_chat_id=chat, status='Active', sharing_enabled=0)
        updated.pop('invite_code', None)
        rows[key] = updated
        registered = dict(updated)
        return state
    try:
        _ref().transaction(change)
    except ContactError as error:
        return {'status': 'already' if str(error).startswith('Already') else 'invalid'}
    return {'status': 'registered', 'row': registered}


def get_active_recipients(uid):
    """Return unique private chat IDs for this driver only."""
    rows = _state(_ref().get())['contacts'].values()
    return sorted({
        str(r['telegram_chat_id']) for r in rows
        if isinstance(r, dict) and r.get('user_uid') == uid
        and r.get('status') == 'Active' and r.get('sharing_enabled') == 1
        and str(r.get('telegram_chat_id', '')).isascii()
        and str(r.get('telegram_chat_id', '')).isdigit()
        and int(r['telegram_chat_id']) > 0
    })


def active_recipient_rows(uid):
    recipients = set(get_active_recipients(uid))
    rows = _state(_ref().get())['contacts'].values()
    return [dict(r) for r in rows if r.get('user_uid') == uid
            and r.get('status') == 'Active' and r.get('sharing_enabled') == 1
            and str(r.get('telegram_chat_id')) in recipients]
