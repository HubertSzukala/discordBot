# discordBot

An asynchronous Discord bot built with Python (`discord.py` and `aiohttp`) that tracks friends' matches in **League of Legends** and **Counter-Strike 2 (FACEIT)**, posting clean, color-coded Discord Embeds to a single shared channel.

---

## Features

### League of Legends (`[LoL]`)
- **Live Match Start Alerts** — Detects when a tracked player enters a game via `SPECTATOR-V5`, displaying the game mode and champion thumbnail (loaded dynamically from Data Dragon).
- **End-of-Match Summaries** — Posts victory, defeat, or remake results with KDA, match duration, and champion icons via `MATCH-V5`.
- **Solo/Duo LP Tracking** — Calculates LP gains/losses and detects rank promotions or demotions via `LEAGUE-V4`.
- **Smart Stack Grouping** — When two or more tracked players queue together (Duo, Flex, ARAM), they are grouped into a single Discord message with separate champion thumbnails.
- **Rotating Mode Support** — Includes custom queue mappings (such as `ARAM Mayhem`, Queue `2400`) and a retry limit for `MATCH-V5` so the bot does not stall on delayed or unsupported event modes.

### Counter-Strike 2 — FACEIT (`[CS2]`)
- **Live Match Start Alerts (Webhooks)** — Uses a built-in `aiohttp.web` server to receive official `match_status_configuring` and `match_status_ready` events directly from FACEIT Webhooks without polling unofficial endpoints.
- **Official Data API v4 Integration** — Tracks finished matches via `/players`, `/history?game=cs2`, and `/matches/{id}/stats`.
- **Detailed Match Summary** — Displays the map name, final score, K/D/A, ELO gain/loss, current ELO, and FACEIT skill level along with player avatars.
- **Party Grouping** — Tracked players participating in the same FACEIT match (`match_id`) are grouped into a single message for both start and end alerts.

### Embed Color Coding
| Event | Hex Color | Description |
|---|---|---|
| Match Started | `#3498DB` (Blue) | Player(s) entered a LoL or FACEIT CS2 game |
| Victory | `#2ECC71` (Green) | Match won (LoL / CS2) |
| Defeat | `#E74C3C` (Red) | Match lost (LoL / CS2) |
| Remake | `#F1C40F` (Yellow) | Early surrender or game under 5 minutes (LoL) |

---

## Prerequisites

- **Python 3.10+** installed on your machine or hosting server
- A **Discord account** with permissions to manage a server (to invite the bot)
- A **Riot Games account** (to generate a Riot API key)
- A **FACEIT account** (to generate a FACEIT Server-side API key and configure Webhooks)

---

## Step-by-Step Setup Tutorial

### Step 1: Create the Discord Bot and Get Its Token
1. Go to the [Discord Developer Portal](https://discord.com/developers/applications) and click **New Application**.
2. Give it a name (e.g., `LigaBot`) and confirm.
3. Open the **Bot** tab on the left menu.
4. Click **Reset Token** (or **View Token**), copy the generated token, and save it safely — you will need it for `DISCORD_TOKEN` in `bot.py`.
5. Scroll down to **Privileged Gateway Intents** — default intents are enough for this bot (no extra toggles required).

### Step 2: Invite the Bot to Your Discord Server
1. Go to **OAuth2** -> **URL Generator** in the left menu.
2. Under **Scopes**, check `bot`.
3. Under **Bot Permissions**, check:
   - `View Channels`
   - `Send Messages`
   - `Embed Links`
4. Copy the generated URL at the bottom, open it in your browser, select your server, and authorize the bot.

### Step 3: Get the Target Discord Channel ID
1. In Discord, open **User Settings** -> **Advanced** and enable **Developer Mode**.
2. Right-click the text channel where you want the bot to post match alerts.
3. Click **Copy Channel ID** — you will paste this number into `CHANNEL_ID` in `bot.py` (as an integer, without quotes).

### Step 4: Get Your Riot Games API Key
1. Go to the [Riot Developer Portal](https://developer.riotgames.com/) and sign in with your Riot account.
2. Copy your **Development API Key** (or apply for a Personal API Key if you want to avoid 24-hour expiration).
3. *Note:* Development API Keys expire every **24 hours** and must be regenerated when the bot logs `403: Riot API key is invalid or expired`.

### Step 5: Get Your FACEIT Server-Side API Key
1. Go to [FACEIT for Developers](https://developers.faceit.com/) and sign in.
2. Create a new application in your dashboard.
3. Navigate to the **API Keys** tab and generate a **Server-side** key (Client-side keys will return `401` and are not supported).
4. Copy the key for `FACEIT_API_KEY` in `bot.py`.

### Step 6: Clone the Repository and Install Dependencies
1. Clone this repository and open its folder:
   ```bash
   git clone https://github.com/YOUR_USERNAME/YOUR_REPO_NAME.git
   cd YOUR_REPO_NAME
   ```
2. Install the required Python packages:
   ```bash
   pip install -r requirements.txt
   ```

### Step 7: Configure `bot.py`
Open `bot.py` in a text editor and update the configuration section at the top of the file:

```python
DISCORD_TOKEN = "paste_your_discord_token_here"
RIOT_API_KEY = "paste_your_riot_api_key_here"
FACEIT_API_KEY = "paste_your_faceit_server_side_key_here"
CHANNEL_ID = 123456789012345678  # No quotes

# FACEIT Webhook server settings (use the port assigned by your host)
WEBHOOK_PORT = 8080
WEBHOOK_SECRET = "your_webhook_secret"  # Leave "" to disable header verification

ACCOUNT_REGION = "europe"        # europe, americas, asia
PLATFORM_REGION = "eun1"         # eun1, euw1, na1, etc.

# League of Legends players: (GameName, TagLine)
LOL_PLAYERS_TO_TRACK = [
    ("PlayerOne", "EUNE"),
    ("PlayerTwo", "EUNE"),
]

# FACEIT CS2 nicknames (case-sensitive)
FACEIT_PLAYERS_TO_TRACK = [
    "Nick1",
    "Nick2",
]
```

### Step 8: Configure FACEIT Webhooks on Hosting (Live CS2 Start Alerts)
To receive live match start notifications for FACEIT CS2, your bot must be hosted on a server with an open port (e.g., a Discord bot host or VPS).

1. Check the **IP address and assigned port** in your hosting panel (e.g., under the **Network** tab) and set `WEBHOOK_PORT` in `bot.py` to that exact port number.
2. Start or restart the bot and verify that the console displays:
   ```text
   [FACEIT] Webhook server listening on port YOUR_PORT
   ```
3. Open [FACEIT for Developers](https://developers.faceit.com/), navigate to **App Studio**, select your application, and open **Webhooks**.
4. Create a new subscription:
   - **Subscription Type:** `User` -> `Static list of other users`
   - **Users:** Paste the `player_id` (UUID) of each tracked player.
   - **Events:** Check `match_status_configuring` and `match_status_ready`.
   - **Callback URL:** `http://YOUR_HOST_IP:YOUR_PORT/faceit-webhook` (or `https://...` if using a domain or reverse proxy).
   - **Authentication (optional, recommended):** Select **Header**, set the header name to `X-Faceit-Secret`, and set its value to match `WEBHOOK_SECRET` in `bot.py`.
5. Save the webhook subscription.

### Step 9: Run the Bot
Start the bot from your terminal (or hosting panel):
```bash
python bot.py
```

If everything is configured correctly, you will see output similar to:
```text
Logged in as LigaBot#1234
[LoL] Loaded 173 champions (patch 16.24.1)
[FACEIT] Tracking Nick1 (lvl 8, 1537 ELO)
[FACEIT] Tracking Nick2 (lvl 5, 1196 ELO)
[FACEIT] Webhook server listening on port 8080
```

*(Optional)* **Running silently on Windows:** Rename `bot.py` to `bot.pyw` and double-click it to run the bot in the background without an open console window. To stop or restart it, end the `pythonw.exe` process in Task Manager.

---

## Troubleshooting

- **`403: Riot API key is invalid or expired`** — Regenerate your Development API Key at `developer.riotgames.com` and update `RIOT_API_KEY` in `bot.py`.
- **`401: FACEIT API key is invalid`** — Verify that you are using a **Server-side** key rather than a Client-side key.
- **No FACEIT end-of-match alerts right after startup** — Intentional behavior. On first launch, the bot caches each player's baseline ELO and latest `match_id` to avoid posting old games. Alerts begin with the next completed match.
- **FACEIT Webhook returns `401 Unauthorized`** — Ensure the `X-Faceit-Secret` header value configured in the FACEIT Developer Portal matches `WEBHOOK_SECRET` in `bot.py`.
- **FACEIT Webhook times out or fails to connect** — Double-check that `WEBHOOK_PORT` in `bot.py` matches the port assigned by your hosting provider and that the bot is running.
- **Missing result for a rotating LoL mode** — Some event queues delay or omit `MATCH-V5` data. After 5 retries (~5 minutes), the bot closes the match and posts a neutral notice.
- **Bot is online but does not send messages** — Double-check `CHANNEL_ID` and confirm the bot has `View Channels`, `Send Messages`, and `Embed Links` permissions in that channel.

---

## License

This project is open-source and free to modify for personal use.
