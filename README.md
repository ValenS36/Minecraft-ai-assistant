# Elaine — Minecraft AI Assistant

Lightweight embodied AI companion daemon for **Minecraft Fabric 1.21.1 + Carpet Mod**, written in pure **Python 3 standard library** (~15–20 MB RAM, zero external Python dependencies).

## Architecture (Hybrid Low-Token Design)

- **LLM Brain (1 request per chat):** Only called when a player talks to Elaine or gives a natural-language instruction. Supports any **OpenAI-compatible** API endpoint or **Anthropic** Messages API.
- **Local Python Executor (0 tokens):** Radar scanning, pathing, anti-stuck navigation, block placement, item pickup/gathering, chest access, survival crafting, auto-eating, combat weapon equipping, and multi-step sequential execution all run locally over localhost RCON + Carpet Mod.
- **No client-side mods required:** Players can join with their existing client setup.

## Features

- **Physical Presence & Custom Skin:** Spawns as a Carpet fake player (`Elaine`), supports custom skins via SkinRestorer (`elaine-skin.png` included).
- **Strict Permission Controls:** Distinguishes `master_players` (and server OPs when `ops_are_masters: true`), explicitly `allowed_players`, and unauthorized guests. Guests can chat only; physical actions and permission changes are hard-blocked in Python.
- **Survival Mode + Auto-Eat + Auto-Respawn:** Automatically ensures Survival mode on spawn, eats edible items from inventory when hungry or injured, and auto-respawns beside an authorized player after death (with anti-death-loop cooldown; respects manual despawns).
- **Local Environment Radar (`scan`):** Reports time of day, biome, nearby animals/hostile mobs (distance & cardinal direction), dropped items, and notable blocks (trees, beds, crafting table, chests, furnaces) using single-socket batched RCON queries.
- **Autonomous Tasks (`gather`, `pickup`, `roam`, `stop`):**
  - `wool` (shears sheep if holding shears, otherwise hunts & collects drops), `wood`, `stone`, `coal`, `iron`, `copper`, `gold`, `diamond`, `dirt`, `sand`, and `food`.
  - Validates pickaxe tier before mining stone/ores so blocks aren't wasted.
  - Anti-stuck jumping/strafing and low-HP retreat safety.
- **Block Placement & Inventory Management:**
  - `place_block` pauses the movement loop via `RLock`, prioritizes unobstructed adjacent floor spots, avoids player/bot hitbox overlap, supports 2-block beds, and retries candidate spots.
  - `drop` / `select_hotbar_for_item` can pick and drop specific items from both hotbar (0–8) and backpack (9–35) losslessly via `/item replace`, automatically walking closer to the player before dropping.
  - Bed sleeping (`sleep`) works cleanly alongside `playersSleepingPercentage`.
- **Chest / Barrel Access (`chest_list`, `chest_take`, `chest_put`):**
  - Supports single chests, double chests (54 slots), trapped chests, and barrels.
  - Brace-balanced NBT parser preserves deeply nested modded item components and enchantments during lossless `/item replace` transfers.
- **Survival Crafting (`craft`, 78 recipes):**
  - 2×2 recipes from hand and 3×3 recipes at a nearby crafting table (auto-places a crafting table if Elaine carries one).
  - Atomic dry-run auto-chain planner (e.g. `log → planks → stick → iron_pickaxe`) that deducts ingredients only after verifying every required item is present.
- **Guard Mode Auto-Equip:** Automatically switches to the best melee weapon (including modded swords/axes) when attacking nearby hostiles.
- **Multi-Step Action Pipelines:** Executes up to **6 sequential `[[ACTION:...]]` tags** from a single LLM response (e.g. `"ambil 3 iron dari peti, buat iron pickaxe, kasih ke saya"`), stopping cleanly if any step fails.

## Prerequisites

- **Minecraft Fabric 1.21.1** server with:
  - [`fabric-carpet`](https://modrinth.com/mod/carpet) (server-side fake players)
  - `skinrestorer` (optional, server-side custom skin for Elaine)
- In `server.properties`:
  ```properties
  enable-rcon=true
  rcon.port=25575
  rcon.password=<strong-localhost-password>
  broadcast-rcon-to-ops=false
  ```
  > Keep port `25575` bound to localhost / blocked by your firewall.
- **Python 3.10+** (no `pip install` needed).
- An **OpenAI-compatible** or **Anthropic** LLM API endpoint, key, and model ID.

## Quick Setup

1. Copy the example config and fill in your credentials and player name:
   ```bash
   cp config.example.json config.json
   chmod 600 config.json
   ```
   Edit `api_base_url`, `api_key`, `model`, and `master_players` inside `config.json`.

2. Run directly:
   ```bash
   MC_SERVER_DIR=/path/to/fabric-server python3 elaine.py
   ```

3. Or run as a systemd user service:
   ```bash
   cp elaine-ai.service.example ~/.config/systemd/user/elaine-ai.service
   # Edit WorkingDirectory, MC_SERVER_DIR, and ExecStart paths
   systemctl --user daemon-reload
   systemctl --user enable --now elaine-ai.service
   ```

## Files Included

| File | Description |
| --- | --- |
| `elaine.py` | Main daemon (RCON client, LLM adapter, radar, movement, tasks, chest access, crafting, pipelines) |
| `elaine-skin.png` | Custom skin texture for Elaine (optional, slim model) |
| `config.example.json` | Configuration template (copy to `config.json`; real config is gitignored) |
| `elaine-ai.service.example` | Sanitized `systemd --user` unit template |
| `.gitignore` | Excludes `config.json`, `state.json`, `cmd_queue/`, and cache files |

## Commands & Natural Chat

### Direct `!elaine` Commands (0 LLM tokens)

| Command | Access | Description |
| --- | --- | --- |
| `!elaine status` | All | Show presence, mode, and AI configuration status |
| `!elaine inv` | All | Show held item and full inventory |
| `!elaine scan` / `radar` / `sekitar` | All | Scan nearby biome, time, mobs, items, and notable blocks |
| `!elaine chest` / `peti` | All | Inspect contents of nearest chest/barrel |
| `!elaine perm` | All | Show master/allowed player permissions |
| `!elaine spawn` / `despawn` | Authorized | Spawn or despawn Elaine |
| `!elaine follow` / `guard` / `stay` / `come` | Authorized | Change movement/combat behavior |
| `!elaine sleep` / `tidur` | Authorized | Find an unoccupied nearby bed and sleep |
| `!elaine place [item]` / `taruh [item]` | Authorized | Place held block or selected item nearby |
| `!elaine drop [item]` / `dropall` | Authorized | Drop held/specific item (walks closer first) or all items |
| `!elaine hotbar <1-9>` | Authorized | Switch Elaine's active hotbar slot |
| `!elaine gather <target> [count]` / `cari` / `kumpul` | Authorized | Autonomously gather resources (`wool`, `wood`, `stone`, `coal`, `iron`, `copper`, `gold`, `diamond`, `dirt`, `sand`, `food`) |
| `!elaine pickup` / `pungut` | Authorized | Pick up nearby dropped items |
| `!elaine roam` / `jelajah` / `patrol` | Authorized | Scout nearby area and report sightings |
| `!elaine stop` / `cancel` / `batal` | Authorized | Stop the active autonomous task or pipeline |
| `!elaine ambil <item> [count]` / `chest take` | Authorized | Take specific item(s) from nearest chest/barrel |
| `!elaine simpan <item\|all>` / `chest put` | Authorized | Store item(s) or full inventory in nearest chest/barrel |
| `!elaine craft <item> [count]` / `buat` | Authorized | Craft item(s) using inventory ingredients (auto-chain & crafting table) |
| `!elaine reset` | Authorized | Clear conversation memory |
| `!elaine allow <player\|all>` / `deny <player\|all>` | Master only | Grant or revoke command permissions |

### Natural Chat Examples (Indonesian or English)

Mention `elaine` in chat (1 LLM call per message):
- `"elaine ada domba di sekitar sini?"`
- `"elaine ambil iron di tanah lalu buat bucket dan kasih ke saya"`
- `"elaine ambil 3 iron dari chest, buat iron pickaxe, berikan ke saya"`
- `"elaine taruh kasur lalu tidur"`
- `"elaine cari 3 wool lalu buat kasur dan taruh"`
- `"elaine mode berjaga jaga"`
- `"elaine berhenti"`

## Security Note

Never commit `config.json` (contains your LLM `api_key`), `state.json` (contains live chat logs), or `server.properties` (contains your RCON password). These are excluded via `.gitignore`.
