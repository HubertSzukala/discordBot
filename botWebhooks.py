import urllib.parse
import aiohttp
from aiohttp import web
import discord
from discord.ext import tasks

# ==========================================
# CONFIGURATION — replace before running
# ==========================================
DISCORD_TOKEN = "YOUR_DISCORD_BOT_TOKEN"
RIOT_API_KEY = "YOUR_RIOT_API_KEY"
FACEIT_API_KEY = "YOUR_FACEIT_SERVER_SIDE_KEY"
CHANNEL_ID = 123456789012345678  # Shared channel for both LoL and FACEIT

# FACEIT Webhook server settings (use the port assigned by your host)
WEBHOOK_PORT = 8080
WEBHOOK_SECRET = "YOUR_WEBHOOK_SECRET"  # Leave "" to disable header verification

# League of Legends settings
ACCOUNT_REGION = "europe"
PLATFORM_REGION = "eun1"  # e.g. eun1, euw1
LOL_PLAYERS_TO_TRACK = [
    ("PlayerOne", "EUNE"),
    ("PlayerTwo", "EUNE"),
]

# FACEIT (CS2) settings
FACEIT_PLAYERS_TO_TRACK = [
    "Nick1",
    "Nick2",
]

# Embed colors
COLOR_START = 0x3498DB   # Blue
COLOR_WIN = 0x2ECC71     # Green
COLOR_LOSS = 0xE74C3C    # Red
COLOR_REMAKE = 0xF1C40F  # Yellow

# ==========================================
# LEAGUE OF LEGENDS CONSTANTS & CACHES
# ==========================================
QUEUE_TYPES = {
    400: "Normal Draft",
    420: "Ranked Solo/Duo",
    430: "Normal Blind",
    440: "Ranked Flex",
    450: "ARAM",
    490: "Quickplay",
    1700: "Arena",
    2400: "ARAM Mayhem",
}

SOLO_DUO_QUEUE_ID = 420

TIER_VALUES = {
    "IRON": 0,
    "BRONZE": 400,
    "SILVER": 800,
    "GOLD": 1200,
    "PLATINUM": 1600,
    "EMERALD": 2000,
    "DIAMOND": 2400,
    "MASTER": 2800,
    "GRANDMASTER": 2800,
    "CHALLENGER": 2800,
}

RANK_VALUES = {
    "IV": 0,
    "III": 100,
    "II": 200,
    "I": 300,
}

puuid_cache = {}
champion_map = {}         # {championId: {"name": "Lee Sin", "id": "LeeSin"}}
ddragon_version = None
active_lol_matches = {}   # Grouped by game_id

# ==========================================
# FACEIT CACHES
# ==========================================
faceit_player_cache = {}    # {nickname: {"player_id", "nickname", "elo", "level", "avatar"}}
faceit_last_match = {}      # {player_id: last_processed_finished_match_id}
active_faceit_matches = {}  # {match_id: {"players": {player_id: info}}}
webhook_started = False

# ==========================================
# DISCORD CLIENT
# ==========================================
intents = discord.Intents.default()
client = discord.Client(intents=intents)


# ==========================================
# LEAGUE OF LEGENDS HELPERS
# ==========================================
def rank_to_total_lp(tier, rank, lp):
  if tier in ("MASTER", "GRANDMASTER", "CHALLENGER"):
    return TIER_VALUES[tier] + lp
  return TIER_VALUES.get(tier, 0) + RANK_VALUES.get(rank, 0) + lp


def format_lp_change(before, after):
  if not before or not after:
    return None

  before_total = rank_to_total_lp(before["tier"], before["rank"], before["lp"])
  after_total = rank_to_total_lp(after["tier"], after["rank"], after["lp"])
  diff = after_total - before_total

  sign = "+" if diff >= 0 else ""
  diff_str = f"{sign}{diff} LP"

  if before["tier"] != after["tier"] or before["rank"] != after["rank"]:
    after_label = (
        f"{after['tier'].title()} {after['rank']}"
        if after["tier"] not in ("MASTER", "GRANDMASTER", "CHALLENGER")
        else after["tier"].title()
    )
    return f"{diff_str} → **{after_label} {after['lp']} LP**"
  return diff_str


def get_champion_icon_url(champ_key):
  if not ddragon_version or not champ_key:
    return None
  return f"https://ddragon.leagueoflegends.com/cdn/{ddragon_version}/img/champion/{champ_key}.png"


async def load_champions(session):
  global ddragon_version
  versions_url = "https://ddragon.leagueoflegends.com/api/versions.json"
  async with session.get(versions_url) as resp:
    if resp.status != 200:
      return
    ddragon_version = (await resp.json())[0]

  champ_url = f"https://ddragon.leagueoflegends.com/cdn/{ddragon_version}/data/en_US/champion.json"
  async with session.get(champ_url) as resp:
    if resp.status != 200:
      return
    data = (await resp.json())["data"]
    for champ in data.values():
      champion_map[int(champ["key"])] = {
          "name": champ["name"],
          "id": champ["id"],
      }

  print(f"[LoL] Loaded {len(champion_map)} champions (patch {ddragon_version})")


async def get_puuid(session, game_name, tag_line):
  name = urllib.parse.quote(game_name)
  tag = urllib.parse.quote(tag_line)
  url = f"https://{ACCOUNT_REGION}.api.riotgames.com/riot/account/v1/accounts/by-riot-id/{name}/{tag}"
  headers = {"X-Riot-Token": RIOT_API_KEY}

  async with session.get(url, headers=headers) as resp:
    if resp.status == 200:
      return (await resp.json()).get("puuid")
    if resp.status == 403:
      print("[LoL] 403: Riot API key is invalid or expired.")
    return None


async def get_solo_duo_rank(session, puuid):
  url = f"https://{PLATFORM_REGION}.api.riotgames.com/lol/league/v4/entries/by-puuid/{puuid}"
  headers = {"X-Riot-Token": RIOT_API_KEY}

  async with session.get(url, headers=headers) as resp:
    if resp.status != 200:
      return None

    for entry in await resp.json():
      if entry.get("queueType") == "RANKED_SOLO_5x5":
        return {
            "tier": entry.get("tier"),
            "rank": entry.get("rank"),
            "lp": entry.get("leaguePoints", 0),
        }
    return None


async def get_active_lol_game(session, puuid):
  url = f"https://{PLATFORM_REGION}.api.riotgames.com/lol/spectator/v5/active-games/by-summoner/{puuid}"
  headers = {"X-Riot-Token": RIOT_API_KEY}

  async with session.get(url, headers=headers) as resp:
    if resp.status == 200:
      return await resp.json()
    return None


async def get_lol_match_results(session, match_id, target_puuids):
  full_match_id = f"{PLATFORM_REGION.upper()}_{match_id}"
  url = f"https://{ACCOUNT_REGION}.api.riotgames.com/lol/match/v5/matches/{full_match_id}"
  headers = {"X-Riot-Token": RIOT_API_KEY}

  async with session.get(url, headers=headers) as resp:
    if resp.status != 200:
      print(f"[LoL] MATCH-V5 error {resp.status} for {full_match_id}")
      return None

    data = await resp.json()
    info = data.get("info", {})
    game_duration = info.get("gameDuration", 0)
    participants = info.get("participants", [])

    is_remake = game_duration < 300 or any(
        p.get("gameEndedInEarlySurrender", False) for p in participants
    )

    player_results = {}
    for p in participants:
      puuid = p.get("puuid")
      if puuid in target_puuids:
        player_results[puuid] = {
            "win": p.get("win", False),
            "kills": p.get("kills", 0),
            "deaths": p.get("deaths", 0),
            "assists": p.get("assists", 0),
            "champion": p.get("championName", "Unknown"),
        }

    return {
        "duration": game_duration,
        "is_remake": is_remake,
        "players": player_results,
    }


# ==========================================
# FACEIT HELPERS & WEBHOOK SERVER
# ==========================================
async def faceit_get(session, url):
  headers = {"Authorization": f"Bearer {FACEIT_API_KEY}"}
  async with session.get(url, headers=headers) as resp:
    if resp.status == 200:
      return await resp.json()
    if resp.status == 401:
      print("[FACEIT] 401: FACEIT API key is invalid.")
    else:
      print(f"[FACEIT] API error {resp.status}: {url}")
    return None


async def get_faceit_player(session, nickname):
  encoded_nick = urllib.parse.quote(nickname)
  url = f"https://open.faceit.com/data/v4/players?nickname={encoded_nick}"
  data = await faceit_get(session, url)
  if not data:
    return None

  cs2_info = data.get("games", {}).get("cs2", {})
  return {
      "player_id": data.get("player_id"),
      "nickname": data.get("nickname"),
      "elo": cs2_info.get("faceit_elo", 0),
      "level": cs2_info.get("skill_level", 0),
      "avatar": data.get("avatar"),
  }


async def get_faceit_latest_match(session, player_id):
  url = f"https://open.faceit.com/data/v4/players/{player_id}/history?game=cs2&limit=1"
  data = await faceit_get(session, url)
  items = (data or {}).get("items", [])
  return items[0] if items else None


async def get_faceit_match_stats(session, match_id):
  url = f"https://open.faceit.com/data/v4/matches/{match_id}/stats"
  return await faceit_get(session, url)


async def get_faceit_match_details(session, match_id):
  url = f"https://open.faceit.com/data/v4/matches/{match_id}"
  return await faceit_get(session, url)


async def handle_faceit_webhook(request):
  if WEBHOOK_SECRET:
    header_secret = request.headers.get("X-Faceit-Secret")
    if header_secret != WEBHOOK_SECRET:
      return web.Response(status=401, text="Unauthorized")

  try:
    data = await request.json()
  except Exception:
    return web.Response(status=400, text="Invalid JSON")

  event = data.get("event")
  payload = data.get("payload", {})
  match_id = payload.get("id")

  if event not in ("match_status_configuring", "match_status_ready"):
    return web.Response(status=200, text="Ignored")

  if not match_id or match_id in active_faceit_matches:
    return web.Response(status=200, text="Already handled")

  tracked_by_id = {
      info["player_id"]: info for info in faceit_player_cache.values()
  }
  found_players = {}

  for team in payload.get("teams", []):
    for p in team.get("roster", []):
      pid = p.get("id")
      if pid in tracked_by_id:
        found_players[pid] = tracked_by_id[pid]

  if not found_players:
    return web.Response(status=200, text="No tracked players")

  active_faceit_matches[match_id] = {"players": found_players}

  channel = client.get_channel(CHANNEL_ID)
  if not channel:
    return web.Response(status=200, text="Channel not found")

  map_pick = "Voting / TBD"
  async with aiohttp.ClientSession() as session:
    details = await get_faceit_match_details(session, match_id)
    if details:
      picked = details.get("voting", {}).get("map", {}).get("pick", [])
      if picked:
        map_pick = picked[0]

  if len(found_players) == 1:
    p = next(iter(found_players.values()))
    embed = discord.Embed(
        title=f"🎮 [CS2] {p['nickname']} just started a match",
        description=f"**Map:** {map_pick} • **ELO:** {p['elo']} (lvl {p['level']})",
        color=COLOR_START,
    )
    if p.get("avatar"):
      embed.set_thumbnail(url=p["avatar"])
    await channel.send(embed=embed)
  else:
    embeds = []
    names = ", ".join(p["nickname"] for p in found_players.values())
    for idx, p in enumerate(found_players.values()):
      embed = discord.Embed(
          title=(
              f"🎮 [CS2] {names} started a match together"
              if idx == 0
              else None
          ),
          description=(
              f"**Map:** {map_pick} ({len(found_players)} players)"
              if idx == 0
              else None
          ),
          color=COLOR_START,
      )
      embed.add_field(
          name=p["nickname"],
          value=f"**ELO:** {p['elo']} (lvl {p['level']})",
          inline=True,
      )
      if p.get("avatar"):
        embed.set_thumbnail(url=p["avatar"])
      embeds.append(embed)
    await channel.send(embeds=embeds)

  return web.Response(status=200, text="OK")


async def start_webhook_server():
  app = web.Application()
  app.router.add_post("/faceit-webhook", handle_faceit_webhook)
  runner = web.AppRunner(app)
  await runner.setup()
  site = web.TCPSite(runner, "0.0.0.0", WEBHOOK_PORT)
  await site.start()
  print(f"[FACEIT] Webhook server listening on port {WEBHOOK_PORT}")


# ==========================================
# LOOP 1: LEAGUE OF LEGENDS
# ==========================================
@tasks.loop(seconds=60)
async def check_lol_matches():
  channel = client.get_channel(CHANNEL_ID)
  if not channel:
    return

  async with aiohttp.ClientSession() as session:
    if not champion_map:
      await load_champions(session)

    current_games = {}

    for game_name, tag_line in LOL_PLAYERS_TO_TRACK:
      player_key = f"{game_name}#{tag_line}"

      if player_key not in puuid_cache:
        puuid = await get_puuid(session, game_name, tag_line)
        if not puuid:
          continue
        puuid_cache[player_key] = puuid

      puuid = puuid_cache[player_key]
      game_data = await get_active_lol_game(session, puuid)
      if not game_data:
        continue

      game_id = game_data.get("gameId")
      queue_id = game_data.get("gameQueueConfigId")
      mode_name = QUEUE_TYPES.get(queue_id, f"Queue {queue_id}")

      if game_id not in current_games:
        current_games[game_id] = {
            "queue_id": queue_id,
            "mode": mode_name,
            "players": {},
        }

      champ_name = "Unknown"
      champ_key = None
      for participant in game_data.get("participants", []):
        if participant.get("puuid") == puuid:
          champ_id = participant.get("championId")
          champ_entry = champion_map.get(champ_id)
          if champ_entry:
            champ_name = champ_entry["name"]
            champ_key = champ_entry["id"]
          else:
            champ_name = f"Champion #{champ_id}"
          break

      current_games[game_id]["players"][puuid] = {
          "name": game_name,
          "champion": champ_name,
          "champion_key": champ_key,
          "rank_before": None,
      }

    # --- Start Match Embeds ---
    for game_id, info in current_games.items():
      if game_id in active_lol_matches:
        continue

      if info["queue_id"] == SOLO_DUO_QUEUE_ID:
        for puuid, p_data in info["players"].items():
          p_data["rank_before"] = await get_solo_duo_rank(session, puuid)

      active_lol_matches[game_id] = info
      players = info["players"]
      mode = info["mode"]

      if len(players) == 1:
        p = next(iter(players.values()))
        embed = discord.Embed(
            title=f"🎮 [LoL] {p['name']} just started a match",
            description=f"**Mode:** {mode}",
            color=COLOR_START,
        )
        embed.add_field(name="Champion", value=p["champion"], inline=True)
        icon_url = get_champion_icon_url(p.get("champion_key"))
        if icon_url:
          embed.set_thumbnail(url=icon_url)
        await channel.send(embed=embed)
      else:
        embeds = []
        names = ", ".join(p["name"] for p in players.values())
        for idx, p in enumerate(players.values()):
          embed = discord.Embed(
              title=(
                  f"🎮 [LoL] {names} started a match together"
                  if idx == 0
                  else None
              ),
              description=(
                  f"**Mode:** {mode} ({len(players)} players)"
                  if idx == 0
                  else None
              ),
              color=COLOR_START,
          )
          embed.add_field(name=p["name"], value=p["champion"], inline=True)
          icon_url = get_champion_icon_url(p.get("champion_key"))
          if icon_url:
            embed.set_thumbnail(url=icon_url)
          embeds.append(embed)

        await channel.send(embeds=embeds)

    # --- End Match Embeds ---
    finished_ids = [gid for gid in active_lol_matches if gid not in current_games]

    for game_id in finished_ids:
      match_info = active_lol_matches[game_id]
      players = match_info["players"]
      target_puuids = set(players.keys())

      match_data = await get_lol_match_results(session, game_id, target_puuids)
      if not match_data or not match_data["players"]:
        match_info["attempts"] = match_info.get("attempts", 0) + 1
        if match_info["attempts"] >= 5:
          names = ", ".join(p["name"] for p in players.values())
          embed = discord.Embed(
              title=f"🏁 [LoL] Match ended — {names}",
              description=(
                  f"**Mode:** {match_info['mode']}\n"
                  "*Riot API did not return match results.*"
              ),
              color=COLOR_START,
          )
          await channel.send(embed=embed)
          del active_lol_matches[game_id]
        continue

      mode = match_info["mode"]
      is_remake = match_data["is_remake"]
      results = match_data["players"]
      is_solo_duo = match_info["queue_id"] == SOLO_DUO_QUEUE_ID

      lp_changes = {}
      if is_solo_duo and not is_remake:
        for puuid, p_info in players.items():
          rank_after = await get_solo_duo_rank(session, puuid)
          lp_text = format_lp_change(p_info.get("rank_before"), rank_after)
          if lp_text:
            lp_changes[puuid] = lp_text

      duration_min = match_data["duration"] // 60
      duration_sec = match_data["duration"] % 60
      duration_str = f"{duration_min}:{duration_sec:02d}"

      if is_remake:
        color = COLOR_REMAKE
        title_prefix = "🔄 [LoL] REMAKE"
      else:
        first_res = next(iter(results.values()))
        color = COLOR_WIN if first_res["win"] else COLOR_LOSS
        title_prefix = "🏆 [LoL] VICTORY" if first_res["win"] else "💀 [LoL] DEFEAT"

      if len(players) == 1:
        puuid = next(iter(target_puuids))
        p_info = players[puuid]
        res = results.get(puuid)
        if res:
          kda = f"{res['kills']}/{res['deaths']}/{res['assists']}"
          embed = discord.Embed(
              title=f"{title_prefix} — {p_info['name']}",
              description=f"**Mode:** {mode} • **Duration:** {duration_str}",
              color=color,
          )
          embed.add_field(name="Champion", value=p_info["champion"], inline=True)
          embed.add_field(name="KDA", value=kda, inline=True)
          if puuid in lp_changes:
            embed.add_field(name="LP Change", value=lp_changes[puuid], inline=True)
          icon_url = get_champion_icon_url(p_info.get("champion_key"))
          if icon_url:
            embed.set_thumbnail(url=icon_url)
          await channel.send(embed=embed)
      else:
        embeds = []
        names = ", ".join(p["name"] for p in players.values())
        for idx, (puuid, p_info) in enumerate(players.items()):
          res = results.get(puuid)
          if not res:
            continue
          kda = f"{res['kills']}/{res['deaths']}/{res['assists']}"
          value_lines = [
              f"**Champion:** {p_info['champion']}",
              f"**KDA:** {kda}",
          ]
          if puuid in lp_changes:
            value_lines.append(f"**LP:** {lp_changes[puuid]}")

          embed = discord.Embed(
              title=f"{title_prefix} — {names}" if idx == 0 else None,
              description=(
                  f"**Mode:** {mode} • **Duration:** {duration_str}"
                  if idx == 0
                  else None
              ),
              color=color,
          )
          embed.add_field(
              name=p_info["name"],
              value="\n".join(value_lines),
              inline=True,
          )
          icon_url = get_champion_icon_url(p_info.get("champion_key"))
          if icon_url:
            embed.set_thumbnail(url=icon_url)
          embeds.append(embed)

        if embeds:
          await channel.send(embeds=embeds)

      del active_lol_matches[game_id]


# ==========================================
# LOOP 2: FACEIT (CS2) — FINISHED MATCHES
# ==========================================
@tasks.loop(seconds=60)
async def check_faceit_matches():
  channel = client.get_channel(CHANNEL_ID)
  if not channel:
    return

  async with aiohttp.ClientSession() as session:
    new_matches = {}

    for nickname in FACEIT_PLAYERS_TO_TRACK:
      if nickname not in faceit_player_cache:
        player = await get_faceit_player(session, nickname)
        if not player:
          continue
        faceit_player_cache[nickname] = player
        last = await get_faceit_latest_match(session, player["player_id"])
        if last:
          faceit_last_match[player["player_id"]] = last.get("match_id")
        print(
            f"[FACEIT] Tracking {player['nickname']} "
            f"(lvl {player['level']}, {player['elo']} ELO)"
        )
        continue

      cached = faceit_player_cache[nickname]
      player_id = cached["player_id"]

      latest = await get_faceit_latest_match(session, player_id)
      if not latest:
        continue

      match_id = latest.get("match_id")
      if not match_id or match_id == faceit_last_match.get(player_id):
        continue

      faceit_last_match[player_id] = match_id
      active_faceit_matches.pop(match_id, None)
      old_elo = cached["elo"]

      updated_player = await get_faceit_player(session, nickname)
      if updated_player:
        new_elo = updated_player["elo"]
        new_level = updated_player["level"]
        elo_diff = new_elo - old_elo
        avatar = updated_player.get("avatar") or cached.get("avatar")
        faceit_player_cache[nickname] = updated_player
      else:
        new_elo, new_level, elo_diff = old_elo, cached["level"], 0
        avatar = cached.get("avatar")

      if match_id not in new_matches:
        new_matches[match_id] = {}

      new_matches[match_id][player_id] = {
          "nickname": cached["nickname"],
          "elo_diff": elo_diff,
          "new_elo": new_elo,
          "new_level": new_level,
          "avatar": avatar,
      }

    for match_id, players in new_matches.items():
      stats_data = await get_faceit_match_stats(session, match_id)
      map_name = "Unknown"
      score_str = "-"
      winner_team = None
      player_stats_map = {}

      if stats_data and stats_data.get("rounds"):
        round_data = stats_data["rounds"][0]
        round_stats = round_data.get("round_stats", {})
        map_name = round_stats.get("Map", "Unknown")
        score_str = round_stats.get("Score", "-")
        winner_team = round_stats.get("Winner")

        for team in round_data.get("teams", []):
          team_id = team.get("team_id")
          for p in team.get("players", []):
            pid = p.get("player_id")
            if pid in players:
              ps = p.get("player_stats", {})
              player_stats_map[pid] = {
                  "kda": f"{ps.get('Kills', 0)}/{ps.get('Deaths', 0)}/{ps.get('Assists', 0)}",
                  "won": (team_id == winner_team),
              }

      first_pid = next(iter(players.keys()))
      first_won = player_stats_map.get(first_pid, {}).get("won", False)
      color = COLOR_WIN if first_won else COLOR_LOSS
      title_prefix = "🏆 [CS2] VICTORY" if first_won else "💀 [CS2] DEFEAT"

      if len(players) == 1:
        p_info = players[first_pid]
        p_stats = player_stats_map.get(first_pid, {"kda": "-"})
        sign = "+" if p_info["elo_diff"] >= 0 else ""

        embed = discord.Embed(
            title=f"{title_prefix} — {p_info['nickname']}",
            description=f"**Map:** {map_name} • **Score:** {score_str}",
            color=color,
        )
        embed.add_field(name="K/D/A", value=p_stats["kda"], inline=True)
        embed.add_field(
            name="ELO",
            value=f"{sign}{p_info['elo_diff']} ELO (**{p_info['new_elo']}** • lvl {p_info['new_level']})",
            inline=True,
        )
        if p_info.get("avatar"):
          embed.set_thumbnail(url=p_info["avatar"])
        await channel.send(embed=embed)
      else:
        embeds = []
        names = ", ".join(p["nickname"] for p in players.values())

        for idx, (pid, p_info) in enumerate(players.items()):
          p_stats = player_stats_map.get(pid, {"kda": "-"})
          sign = "+" if p_info["elo_diff"] >= 0 else ""

          embed = discord.Embed(
              title=f"{title_prefix} — {names}" if idx == 0 else None,
              description=(
                  f"**Map:** {map_name} • **Score:** {score_str}"
                  if idx == 0
                  else None
              ),
              color=color,
          )
          embed.add_field(
              name=p_info["nickname"],
              value=(
                  f"**K/D/A:** {p_stats['kda']}\n"
                  f"**ELO:** {sign}{p_info['elo_diff']} ELO (**{p_info['new_elo']}** • lvl {p_info['new_level']})"
              ),
              inline=True,
          )
          if p_info.get("avatar"):
            embed.set_thumbnail(url=p_info["avatar"])
          embeds.append(embed)

        if embeds:
          await channel.send(embeds=embeds)


@client.event
async def on_ready():
  global webhook_started
  print(f"Logged in as {client.user}")
  if not check_lol_matches.is_running():
    check_lol_matches.start()
  if not check_faceit_matches.is_running():
    check_faceit_matches.start()
  if not webhook_started:
    client.loop.create_task(start_webhook_server())
    webhook_started = True


client.run(DISCORD_TOKEN)