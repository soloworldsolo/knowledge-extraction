"""Single active collaborative discovery timeout configuration contract."""
import re

# Active startup may only shorten the incumbent per-provider-call budget.
COLLABORATIVE_DISCOVERY_TIMEOUT_SECONDS = 120


def configured_discovery_timeout(env):
    value = env.get("KE_DISCOVERY_TIMEOUT_SECONDS", str(COLLABORATIVE_DISCOVERY_TIMEOUT_SECONDS))
    if (type(value) is not str or not re.fullmatch(r"[1-9][0-9]{0,2}", value)
            or not 1 <= int(value) <= COLLABORATIVE_DISCOVERY_TIMEOUT_SECONDS):
        raise ValueError("Invalid collaborative discovery timeout")
    return int(value)
