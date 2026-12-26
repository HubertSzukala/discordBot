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
