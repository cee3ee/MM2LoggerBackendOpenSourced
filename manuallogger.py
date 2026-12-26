import time
import json
import requests
import subprocess
from datetime import datetime, timezone

# ===== CONFIG =====
SUPABASE_URL = "https://[FILL IN WITH DATABASE URL]/rest/v1/bot_status"
SUPABASE_KEY = "[DATABASE SECRET]"

JSON_STATUS_FILE = "/storage/emulated/0/Delta/Workspace/bot_status/[ACCOUNT USER ID].json" # I used a cloud phone so this was the local file saved on the phone - obviously replace with your file. User ID is redacted

DEEPLINK = "roblox://placeId=142823291"
PRIVATE_SERVER_URL = (
    "https://www.roblox.com/games/142823291/"
    "Murder-Mystery-2?privateServerLinkCode="
    "[REPLACE WITH YOUR PRIAVTE SERVER LINK]"
)

CHECK_INTERVAL = 10
IN_USE_REFRESH = 60
FORCE_RESTART_INTERVAL = 600
PRIVATE_JOIN_INTERVAL = 180
DEVICE_REBOOT_INTERVAL = 1800
OFFLINE_THRESHOLD = 30
# ==================

HEADERS = {
    "apikey": SUPABASE_KEY,
    "Authorization": f"Bearer {SUPABASE_KEY}",
    "Content-Type": "application/json",
    "Prefer": "resolution=merge-duplicates"
}

bots_in_use = {}
last_in_use_fetch = 0
last_force_restart = 0
last_private_join = 0
last_device_reboot = time.time()


def kill_roblox():
    subprocess.Popen(["pkill", "-f", "roblox"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.Popen(["pkill", "-f", "Roblox"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.Popen(["am", "force-stop", "com.roblox.client"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def open_mm2():
    subprocess.Popen(
        ["termux-open-url", DEEPLINK],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL
    )


def join_private_server():
    subprocess.Popen(
        [
            "am", "start",
            "-a", "android.intent.action.VIEW",
            "-d", PRIVATE_SERVER_URL,
            "-p", "com.roblox.client"
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL
    )


def restart_roblox():
    kill_roblox()
    time.sleep(2)
    open_mm2()


def reboot_device():
    subprocess.Popen(
        ["su", "-c", "reboot"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL
    )


# ===== NEW: Read JSON + Upsert to Supabase =====
def upsert_bot_status_from_file():
    try:
        with open(JSON_STATUS_FILE, "r") as f:
            data = json.load(f)

        # Expecting: { "userid": "timestamp" }
        # Convert first (and only) entry
        bot_id, last_seen = next(iter(data.items()))

        payload = [{
            "bot_id": bot_id,
            "last_seen": last_seen,
            "in_use": True
        }]

        r = requests.post(
            SUPABASE_URL,
            headers=HEADERS,
            data=json.dumps(payload),
            timeout=5
        )

        r.raise_for_status()

        bots_in_use[bot_id] = last_seen

    except Exception as e:
        print("Upsert failed:", e)


# ===== main loop =====
while True:
    now = time.time()

    # ===== Refresh from local JSON instead of DB =====
    if now - last_in_use_fetch >= IN_USE_REFRESH:
        upsert_bot_status_from_file()
        last_in_use_fetch = now

    # ===== Forced Roblox restart every 10 minutes =====
    if now - last_force_restart >= FORCE_RESTART_INTERVAL:
        restart_roblox()
        last_force_restart = now

    # ===== Join private server every 3 minutes =====
    if now - last_private_join >= PRIVATE_JOIN_INTERVAL:
        join_private_server()
        last_private_join = now

    # ===== Forced device reboot every 30 minutes =====
    if now - last_device_reboot >= DEVICE_REBOOT_INTERVAL:
        reboot_device()
        last_device_reboot = now
        time.sleep(30)

    # ===== Heartbeat offline monitor =====
    for bot_id, last_seen in bots_in_use.items():
        try:
            last_seen_dt = datetime.fromisoformat(
                last_seen.replace("Z", "+00:00")
            )
            age = (datetime.now(timezone.utc) - last_seen_dt).total_seconds()

            if age > OFFLINE_THRESHOLD:
                restart_roblox()
                last_force_restart = now
                break

        except Exception:
            pass

    time.sleep(CHECK_INTERVAL)
