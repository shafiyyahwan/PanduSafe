import os
import random
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import firebase_admin
from firebase_admin import credentials, db, auth
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent

load_dotenv(BASE_DIR / ".env")

DATABASE_URL = os.getenv("FIREBASE_DATABASE_URL")
CREDENTIALS_PATH = os.getenv(
    "FIREBASE_CREDENTIALS_PATH",
    "serviceAccountKey.json"
)

LOCAL_TZ = ZoneInfo("Asia/Kuala_Lumpur")
TOTAL_ALERTS = 50

# Initialise Firebase
cred = credentials.Certificate(
    str(BASE_DIR / CREDENTIALS_PATH)
)

firebase_admin.initialize_app(
    cred,
    {"databaseURL": DATABASE_URL}
)


def generate_alerts():
    alerts = {}
    now = datetime.now(LOCAL_TZ)

    rng = random.Random(42)

    for i in range(TOTAL_ALERTS):

        timestamp = now - timedelta(
            minutes=rng.randint(1, 30 * 24 * 60)
        )

        status = rng.choices(
            ["Warning", "Critical"],
            weights=[65, 35]
        )[0]

        if status == "Warning":
            warning_duration = rng.randint(2, 5)
            critical_duration = 0
        else:
            warning_duration = 6
            critical_duration = rng.randint(3, 20)

        duration = warning_duration + critical_duration

        end_time = timestamp + timedelta(
            seconds=duration
        )

        alert_id = f"demo_alert_{i + 1:03d}"

        alerts[alert_id] = {
            "id": alert_id,
            "date": timestamp.strftime("%d/%m/%Y"),
            "time": timestamp.strftime("%H:%M:%S"),
            "timestamp": timestamp.isoformat(),
            "end_time": end_time.isoformat(),
            "status": status,
            "duration": duration,
            "warningDuration": warning_duration,
            "criticalDuration": critical_duration,
            "warning_duration": warning_duration,
            "critical_duration": critical_duration,
            "gps_simulated": False,
            "simulated": True,
            "savedAt": int(now.timestamp() * 1000)
        }

    return alerts


def main():
    print("\nPanduSafe - Dummy Alert Generator\n")

    email = input("Enter test account email: ").strip()

    try:
        user = auth.get_user_by_email(email)
    except auth.UserNotFoundError:
        print("Account not found.")
        return

    uid = user.uid

    print(f"\nDriver: {user.display_name or 'Unnamed Driver'}")
    print(f"UID: {uid}")
    print(f"Records: {TOTAL_ALERTS}")
    print("Data type: Simulated")

    confirm = input(
        "\nGenerate dummy alerts for this test account? (y/n): "
    ).strip().lower()

    if confirm != "y":
        print("Cancelled.")
        return

    alerts = generate_alerts()

    db.reference(
        f"users/{uid}/alertHistory"
    ).update(alerts)

    print("\n50 dummy alerts generated successfully!")
    print("Open PanduSafe to view Alert History.")


if __name__ == "__main__":
    main()