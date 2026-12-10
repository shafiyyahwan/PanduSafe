import os
import json
import paho.mqtt.client as mqtt


def start_mqtt():

    broker = os.getenv("MQTT_BROKER", "pandusafe.local")
    port = int(os.getenv("MQTT_PORT", "1883"))
    username = os.getenv("MQTT_USERNAME")
    password = os.getenv("MQTT_PASSWORD")
    topic = os.getenv("MQTT_TOPIC", "pandusafe/detection")

    def on_connect(client, userdata, flags, reason_code, properties):
        if reason_code == 0:
            print("[MQTT] Connected to broker")
            client.subscribe(topic)
            print(f"[MQTT] Subscribed to {topic}")
        else:
            print(f"[MQTT] Connection failed: {reason_code}")

    def on_message(client, userdata, msg):
        try:
            data = json.loads(msg.payload.decode())
            print("[MQTT] Received:", data)

        except (ValueError, UnicodeError):
            print("[MQTT] Invalid JSON message")

    def on_disconnect(client, userdata, flags, reason_code, properties):
        print(f"[MQTT] Disconnected: {reason_code}")

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)

    client.username_pw_set(username, password)

    client.on_connect = on_connect
    client.on_message = on_message
    client.on_disconnect = on_disconnect

    client.connect_async(broker, port, 60)
    client.loop_start()

    return client