import paho.mqtt.client as mqtt
from getpass import getpass

BROKER = "pandusafe.local"
PORT = 1883
TOPIC = "pandusafe/test"

def on_connect(client, userdata, flags, reason_code, properties):
    print("Connection:", reason_code)

    if reason_code == 0:
        client.subscribe(TOPIC)
        print("Subscribed to:", TOPIC)

def on_message(client, userdata, msg):
    print("Topic:", msg.topic)
    print("Message:", msg.payload.decode())

client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)

client.username_pw_set("pandusafe", getpass("MQTT password: "))

client.on_connect = on_connect
client.on_message = on_message

client.connect(BROKER, PORT, 60)
client.loop_forever()