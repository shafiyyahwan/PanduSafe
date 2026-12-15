import json
import os
import time
from datetime import datetime, timezone
from threading import Lock

import paho.mqtt.client as mqtt


LED_CONTROL_TOPIC = 'pandusafe/led/control'
LED_STATUS_TOPIC = 'pandusafe/led/status'
LED_STALE_SECONDS = 10

_led_lock = Lock()
_led_state = None
_led_received_at = None


def _clear_led_status():
    global _led_state, _led_received_at

    with _led_lock:
        _led_state = None
        _led_received_at = None


def _save_led_status(data):
    global _led_state, _led_received_at

    if not isinstance(data, dict):
        raise ValueError('Invalid LED status object')

    status = data.get('status')
    yellow = data.get('yellow')
    red = data.get('red')

    if status not in ('Normal', 'Warning', 'Critical'):
        raise ValueError('Invalid driver status')

    if type(yellow) is not bool or type(red) is not bool:
        raise ValueError('LED state must be boolean')

    if (yellow, red) != (status == 'Warning', status == 'Critical'):
        raise ValueError('LED state does not match driver status')

    with _led_lock:
        _led_state = {
            'status': status,
            'yellow': yellow,
            'red': red,
            'updated_at': datetime.now(timezone.utc).isoformat(),
        }

        _led_received_at = time.monotonic()


def get_led_status(client):

    connected = client is not None and client.is_connected()

    with _led_lock:
        fresh = (
            connected
            and _led_state is not None
            and _led_received_at is not None
            and time.monotonic() - _led_received_at <= LED_STALE_SECONDS
        )

        if fresh:
            return {
                'online': True,
                'broker_connected': True,
                **_led_state
            }

        return {
            'online': False,
            'broker_connected': connected,
            'status': 'Unknown',
            'yellow': None,
            'red': None,
            'updated_at': _led_state['updated_at'] if _led_state else None,
        }


def start_mqtt():

    broker = os.getenv('MQTT_BROKER', 'pandusafe.local')
    port = int(os.getenv('MQTT_PORT', '1883'))
    username = os.getenv('MQTT_USERNAME')
    password = os.getenv('MQTT_PASSWORD')
    detection_topic = os.getenv('MQTT_TOPIC', 'pandusafe/detection')

    _clear_led_status()

    def on_connect(client, userdata, flags, reason_code, properties):

        if reason_code == 0:
            _clear_led_status()

            print('[MQTT] Connected to broker')

            client.subscribe(detection_topic, qos=1)
            client.subscribe(LED_STATUS_TOPIC, qos=1)

            print(f'[MQTT] Subscribed to {detection_topic}')
            print(f'[MQTT] Subscribed to {LED_STATUS_TOPIC}')

        else:
            print(f'[MQTT] Connection failed: {reason_code}')


    def on_message(client, userdata, msg):

        try:
            data = json.loads(msg.payload.decode('utf-8'))

            if msg.topic == detection_topic:
                print('[MQTT] Detection received')

            elif msg.topic == LED_STATUS_TOPIC:

                if msg.retain:
                    return

                _save_led_status(data)

                print('[MQTT] LED status received:', data)

        except (ValueError, UnicodeError) as e:

            print('[MQTT] Invalid message:', str(e))
            print('[MQTT] Topic:', msg.topic)
            print('[MQTT] Payload:', repr(msg.payload))


    def on_disconnect(client, userdata, flags, reason_code, properties):

        _clear_led_status()

        print(f'[MQTT] Disconnected: {reason_code}')


    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)

    if username:
        client.username_pw_set(username, password)

    client.on_connect = on_connect
    client.on_message = on_message
    client.on_disconnect = on_disconnect

    client.connect_async(broker, port, 60)
    client.loop_start()

    return client


def publish_led_status(client, status):

    if status not in ('Normal', 'Warning', 'Critical'):
        raise ValueError('Invalid driver status')

    if client is None or not client.is_connected():
        raise ConnectionError('MQTT broker disconnected')

    payload = {
        'status': status,
        'sent_at': time.time(),
    }

    result = client.publish(
        LED_CONTROL_TOPIC,
        json.dumps(payload),
        qos=1,
        retain=False,
    )

    if result.rc != mqtt.MQTT_ERR_SUCCESS:
        raise RuntimeError('MQTT publish failed')

    print('[MQTT] LED command queued:', status)