
import time


class AlertManager:
    def __init__(
        self,
        warning_timeout=6,
        recovery_time=3
    ):
        self.warning_timeout = warning_timeout
        self.recovery_time = recovery_time

        self.status = "Normal"
        self.warning_level = 0

        self.warning_started = None
        self.critical_started_at = None
        self.awake_started = None

    def update(self, prediction):
        now = time.monotonic()

        previous_status = self.status
        previous_level = self.warning_level

        if prediction == "Drowsy":
            self.awake_started = None

            if self.status == "Normal":
                self.status = "Warning"
                self.warning_level = 1
                self.warning_started = now

            elif self.status == "Warning":
                elapsed = now - self.warning_started

                if elapsed >= self.warning_timeout:
                    self.status = "Critical"
                    self.warning_level = 3
                    self.critical_started_at = now

                elif elapsed >= 4:
                    self.warning_level = 3

                elif elapsed >= 2:
                    self.warning_level = 2

                else:
                    self.warning_level = 1

        elif prediction == "Awake":
            if self.status != "Normal":
                if self.awake_started is None:
                    self.awake_started = now

                elif now - self.awake_started >= self.recovery_time:
                    self.status = "Normal"
                    self.warning_level = 0

        elif prediction == "Unknown":
            self.awake_started = None

        changed = self.status != previous_status

        result = {
            "status": self.status,
            "changed": changed,
            "warning_level": self.warning_level,
            "warning_level_changed": (
                self.warning_level != previous_level
            ),
            "warning_started": (
                previous_status == "Normal"
                and self.status == "Warning"
            ),
            "critical_started": (
                previous_status != "Critical"
                and self.status == "Critical"
            ),
            "recovered": (
                previous_status != "Normal"
                and self.status == "Normal"
            ),
            "duration": None,
            "warning_duration": None,
            "critical_duration": None
        }

        if result["recovered"]:
            end_time = now

            result["duration"] = round(
                end_time - self.warning_started, 2
            )

            if self.critical_started_at is not None:
                result["warning_duration"] = round(
                    self.critical_started_at
                    - self.warning_started, 2
                )

                result["critical_duration"] = round(
                    end_time - self.critical_started_at, 2
                )

            else:
                result["warning_duration"] = result["duration"]
                result["critical_duration"] = 0

            self.warning_started = None
            self.critical_started_at = None
            self.awake_started = None

        return result
