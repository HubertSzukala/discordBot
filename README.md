# LigaBot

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
- **Official Data API v4 Integration** — Tracks finished matches via `/players`, `/history?game=cs2`, and `/matches/{id}/stats`.
- **Detailed Match Summary** — Displays the map name, final score, K/D/A, ELO gain/loss, current ELO, and FACEIT skill level along with player avatars.
- **Party Grouping** — Tracked players participating in the same FACEIT match (`match_id`) are grouped into a single message.

### Embed Color Coding
| Event | Hex Color | Description |
|---|---|---|
| Match Started | `#3498DB` (Blue) | Player(s) entered a LoL game |
| Victory | `#2ECC71` (Green) | Match won (LoL / CS2) |
| Defeat | `#E74C3C` (Red) | Match lost (LoL / CS2) |
| Remake | `#F1C40F` (Yellow) | Early surrender or game under 5 minutes (LoL) |

---

## Prerequisites

- **Python 3.10+**
- **Discord Bot Token** from the [Discord Developer Portal](https://discord.com/developers/applications)
  - Ensure the bot has **Send Messages** and **Embed Links** permissions in the target channel.
- **Riot Games API Key** from the [Riot Developer Portal](https://developer.riotgames.com/)
  - *Note:* Development keys expire every 24 hours.
- **FACEIT Server-side API Key** from [FACEIT for Developers](https://developers.faceit.com/)
  - Must be a **Server-side** key (Client-side keys are not supported).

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
   git clone [https://github.com/YOUR_USERNAME/YOUR_REPO_NAME.git](https://github.com/YOUR_USERNAME/YOUR_REPO_NAME.git)
   cd YOUR_REPO_NAME
