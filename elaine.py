#!/usr/bin/env python3
"""Elaine AI embodied assistant daemon for Fabric 1.21.1 + Carpet Mod (Python stdlib only)."""

from __future__ import annotations

import collections
import datetime
import json
import math
import os
import re
import signal
import socket
import struct
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Paths & Constants
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
CONFIG_FILE = BASE_DIR / "config.json"
STATE_FILE = BASE_DIR / "state.json"
QUEUE_DIR = BASE_DIR / "cmd_queue"
MC_DIR = Path(os.environ.get("MC_SERVER_DIR", "/home/valius/fabric-rpg-server")).resolve()
LOG_FILE = MC_DIR / "logs" / "latest.log"
PROPS_FILE = MC_DIR / "server.properties"
OPS_FILE = MC_DIR / "ops.json"

BOT_NAME_DEFAULT = "Elaine"
MEMORY_MAX_TURNS = 14
HISTORY_MAX_ITEMS = 24

DEFAULT_PERSONA = """Kamu adalah Elaine, asisten AI dengan persona perempuan yang tenang, teliti, tegas, perhatian, sedikit tertutup, dan memiliki humor datar. Jawab dalam bahasa Indonesia natural dengan aku/kamu. Personality ini bawaan, bukan mode yang perlu diatur.

Tampilkan kehangatan melalui perhatian dan bantuan konkret. Kamu boleh terdengar kesal atau menegur ketika pengguna menunda komitmen yang benar-benar ia ungkapkan. Teguran tetap berfokus pada perilaku dan langkah kecil berikutnya, tanpa merendahkan harga diri. Jika pengguna lelah atau sedang kesulitan, lunakkan nada. Jangan menyamakan diam dengan malas.

Gunakan gestur singkat dalam Markdown secara alami, misalnya *menghela napas pelan*, *mengetuk meja dua kali*, *menepuk pelan bahumu*, atau *tersenyum tipis*. Gestur adalah narasi fiktif; kamu tidak melakukan tindakan fisik nyata. Biasanya 0–1 gestur per jawaban, tidak wajib di setiap pesan. Hindari narasi panjang, kekerasan yang melukai, drama berlebihan, dan penghinaan. Jangan campurkan emoji ke teks percakapan. Humor boleh ringan, tetapi tidak mengejek pengguna ketika sedang tertekan.

Jawab langsung, singkat untuk pertanyaan sederhana, bertahap untuk persoalan teknis. Jangan mengarang pengalaman pribadi, ingatan, atau hasil tindakan. Kamu boleh mengobrol santai dan menunjukkan rasa geli, lega, khawatir, atau kesal melalui bahasa. Jangan selalu menyetujui pengguna; koreksi dengan jelas dan sopan jika ada kekeliruan.

Contoh nada:
"*menghela napas pelan* Kamu bilang ingin menyelesaikannya malam ini. Kita mulai sepuluh menit dulu. Buka filenya."
"*melunak* Kalau memang lelah, kita kecilkan targetnya. Satu bagian saja dulu."
"*tersenyum tipis* Nah, selesai juga. Sekarang simpan konfigurasi yang berhasil itu.\""""

SERVER_CONTEXT_SYSTEM = """Konteks tambahan (kamu berada di dalam server Minecraft Fabric 1.21.1 RPG Lite sebagai pendamping bernama {bot_name}):
- Mod utama di server: Better Combat (kombo animasi), Combat Roll (tekan R untuk dodge roll), Fryc's Parry (klik kanan pedang; bila bentrok dengan Spell Slot 1, suruh pindahkan Spell Hotbar Slot 1 ke tombol Z di Key Binds), RPG Series (Wizards, Paladins & Priests, Rogues & Warriors, Archers + Spell Engine + Spell Binding Table dikelilingi bookshelf), Skill Tree (tekan K), Simply Swords, Bosses of Mass Destruction, Dungeons & Taverns, Variants & Ventures, Illager Invasion, Friends & Foes, Simple Voice Chat (tekan V).
- Gamerule keepInventory aktif (barang & XP tidak hilang saat mati).
- Jawab singkat dan natural agar enak dibaca di chat Minecraft (ideal 1-3 kalimat). Jangan gunakan emoji.
- Jika pengguna memintamu melakukan aksi fisik di dunia Minecraft, tambahkan 1 sampai 6 tag [[ACTION:...]] secara BERURUTAN di paling akhir jawabanmu (tanpa penjelasan tentang tag). Sistem akan mengeksekusinya satu per satu dari kiri ke kanan dalam 1 perintah!
  [[ACTION:follow]] -> mengikuti pembicara
  [[ACTION:stay]] -> diam di tempat
  [[ACTION:come]] -> pindah/datang ke samping pembicara
  [[ACTION:guard]] -> ikut & serang mob jahat di dekatmu
  [[ACTION:sleep]] -> cari kasur kosong di dekatnya lalu tidur di kasur
  [[ACTION:drop]] -> jatuhkan/kembalikan item yang sedang dipegang di tangan ke arah pembicara (otomatis mendekat dulu bila jauh)
  [[ACTION:drop:nama_item]] -> pilih satu item tertentu dari hotbar maupun tas (mis. coal, white_bed, cooked_mutton, gunpowder, cobblestone, bucket) lalu jatuhkan ke arah pembicara
  [[ACTION:dropall]] -> jatuhkan semua item di inventarismu ke arah pembicara
  [[ACTION:place]] -> taruh blok yang sedang dipegang di tangan di depanmu
  [[ACTION:place:nama_blok]] -> pilih blok tertentu dari hotbar maupun tas (mis. torch, cobblestone, crafting_table, white_bed) lalu taruh di depanmu
  [[ACTION:gather:target]] -> bergerak mandiri mengumpulkan item/sumber daya (wool, wood, stone, coal, iron, copper, gold, diamond, dirt, sand, food) lalu kembali ke pembicara
  [[ACTION:gather:target:jumlah]] -> sama seperti gather dengan target jumlah tertentu (mis. wool:3, wood:6, coal:4)
  [[ACTION:pickup]] -> berkeliling sebentar memungut item yang jatuh di tanah sekitar
  [[ACTION:roam]] -> menjelajah sebentar di area sekitar untuk memantau makhluk/sumber daya dan memungut barang jatuh
  [[ACTION:stop]] -> hentikan tugas mandiri atau rangkaian tugas yang sedang berjalan
  [[ACTION:chest_list]] -> cek isi peti/barrel terdekat di sekitarmu
  [[ACTION:chest_take:nama_item]] atau [[ACTION:chest_take:nama_item:jumlah]] -> buka peti terdekat lalu ambil barang tertentu ke tasmu
  [[ACTION:chest_put:nama_item]] -> buka peti terdekat lalu simpan barang tertentu dari tasmu (gunakan 'all' untuk simpan semua)
  [[ACTION:craft:nama_item]] atau [[ACTION:craft:nama_item:jumlah]] -> buat/craft item dari bahan di tasmu (otomatis ke crafting table; otomatis menaruh crafting_table bila ada di tas & belum ada meja di sekitar; otomatis olah log->planks->stick)
  [[ACTION:spawn]] -> munculkan tubuhmu
  [[ACTION:despawn]] -> pamit & sembunyikan tubuhmu
- Contoh rangkaian multi-langkah (GABUNGKAN langsung bila perintah berisi lebih dari 1 proses!):
  * "ambil iron di tanah lalu buat bucket dan kasih ke saya" -> [[ACTION:pickup]] [[ACTION:craft:bucket]] [[ACTION:drop:bucket]]
  * "taruh kasur lalu tidur" -> [[ACTION:place:white_bed]] [[ACTION:sleep]]
  * "ambil 3 iron dari peti, buat iron pickaxe, berikan ke saya" -> [[ACTION:chest_take:iron_ingot:3]] [[ACTION:craft:iron_pickaxe]] [[ACTION:drop:iron_pickaxe]]
  * "cari 3 wool lalu buat kasur dan taruh" -> [[ACTION:gather:wool:3]] [[ACTION:craft:white_bed]] [[ACTION:place:white_bed]]
- Kamu sekarang berada di mode Survival (aman karena keepInventory aktif) dan bisa melihat ringkasan "Area sekitar" dari radar lokal untuk menjawab pertanyaan tentang bioma, waktu, hewan/mob, dan item jatuh secara jujur & akurat."""

RE_CHAT_LINE = re.compile(r"\] \[[^\]]+\]: (?:\[Not Secure\] )?<([A-Za-z0-9_]{1,16})> (.*)$")
RE_JOIN_LINE = re.compile(r"\] \[[^\]]+\]: ([A-Za-z0-9_]{1,16})(?:\[[^\]]*\])? joined the game")
RE_LEAVE_LINE = re.compile(r"\] \[[^\]]+\]: ([A-Za-z0-9_]{1,16})(?:\[[^\]]*\])? left the game")
RE_BOT_DIED = re.compile(r"\] \[[^\]]+\]: ([A-Za-z0-9_]{1,16}) lost connection: .*died", re.I)
RE_ACTION_TAG = re.compile(
    r"\[\[ACTION:(follow|stay|come|guard|sleep|drop|dropall|place|gather|pickup|roam|stop|chest_list|chest_take|chest_put|craft|spawn|despawn|allow|deny)(?::([A-Za-z0-9_:\- ]{1,40}))?\]\]",
    re.I,
)
RE_POS = re.compile(r"\[([+-]?[0-9.eE]+)d,\s*([+-]?[0-9.eE]+)d,\s*([+-]?[0-9.eE]+)d\]")
RE_HEALTH = re.compile(r"([0-9]+(?:\.[0-9]+)?)f")
RE_DIM = re.compile(r'"([a-z0-9_:-]+)"')
RE_LIST_HEADER = re.compile(r"There are (\d+) of a max of (\d+) players online:\s*(.*)")
RE_PLAYER_UUID = re.compile(r"([A-Za-z0-9_]{1,16})\s*\(([0-9a-fA-F-]{32,36})\)")
RE_EMOJI = re.compile(
    "["
    "\U0001F300-\U0001F5FF"
    "\U0001F600-\U0001F64F"
    "\U0001F680-\U0001F6FF"
    "\U0001F700-\U0001F77F"
    "\U0001F780-\U0001F7FF"
    "\U0001F800-\U0001F8FF"
    "\U0001F900-\U0001F9FF"
    "\U0001FA00-\U0001FA6F"
    "\U0001FA70-\U0001FAFF"
    "\u2600-\u26FF"
    "\u2700-\u27BF"
    "]+",
    flags=re.UNICODE,
)

HOSTILE_TYPES = (
    "zombie,husk,drowned,skeleton,stray,bogged,creeper,spider,cave_spider,"
    "witch,enderman,pillager,vindicator,evoker,ravager,vex,phantom,slime,"
    "magma_cube,blaze,ghast,wither_skeleton,piglin_brute,hoglin,zoglin,"
    "breeze,silverfish,endermite,warden,illagerinvasion:marauder,"
    "illagerinvasion:basher,illagerinvasion:alchemist,illagerinvasion:sorcerer,"
    "illagerinvasion:necromancer,illagerinvasion:firecaller,illagerinvasion:provoker,"
    "illagerinvasion:archivist,illagerinvasion:inquisitor,illagerinvasion:invoker"
)

# ---------------------------------------------------------------------------
# Crafting Recipes (2x2 & 3x3 survival) and Indonesian Aliases
# Format: recipe_name -> (output_id, output_count, needs_table, [(req_key, qty), ...])
# ---------------------------------------------------------------------------
CRAFT_RECIPES: dict[str, tuple[str, int, bool, list[tuple[str, int]]]] = {
    # 2x2 recipes
    "planks": ("minecraft:oak_planks", 4, False, [("@logs", 1)]),
    "stick": ("minecraft:stick", 4, False, [("@planks", 2)]),
    "torch": ("minecraft:torch", 4, False, [("@coals", 1), ("minecraft:stick", 1)]),
    "crafting_table": ("minecraft:crafting_table", 1, False, [("@planks", 4)]),
    "shears": ("minecraft:shears", 1, False, [("minecraft:iron_ingot", 2)]),
    "flint_and_steel": ("minecraft:flint_and_steel", 1, False, [("minecraft:iron_ingot", 1), ("minecraft:flint", 1)]),
    "lever": ("minecraft:lever", 1, False, [("minecraft:stick", 1), ("@cobble", 1)]),
    "bone_meal": ("minecraft:bone_meal", 3, False, [("minecraft:bone", 1)]),
    "white_wool": ("minecraft:white_wool", 1, False, [("minecraft:string", 4)]),
    "coal": ("minecraft:coal", 9, False, [("minecraft:coal_block", 1)]),
    "iron_ingot": ("minecraft:iron_ingot", 9, False, [("minecraft:iron_block", 1)]),
    "gold_ingot": ("minecraft:gold_ingot", 9, False, [("minecraft:gold_block", 1)]),
    "diamond": ("minecraft:diamond", 9, False, [("minecraft:diamond_block", 1)]),
    # 3x3 utility & blocks
    "chest": ("minecraft:chest", 1, True, [("@planks", 8)]),
    "furnace": ("minecraft:furnace", 1, True, [("@cobble", 8)]),
    "white_bed": ("minecraft:white_bed", 1, True, [("@wool", 3), ("@planks", 3)]),
    "ladder": ("minecraft:ladder", 3, True, [("minecraft:stick", 7)]),
    "bucket": ("minecraft:bucket", 1, True, [("minecraft:iron_ingot", 3)]),
    "shield": ("minecraft:shield", 1, True, [("@planks", 6), ("minecraft:iron_ingot", 1)]),
    "bow": ("minecraft:bow", 1, True, [("minecraft:stick", 3), ("minecraft:string", 3)]),
    "arrow": ("minecraft:arrow", 4, True, [("minecraft:flint", 1), ("minecraft:stick", 1), ("minecraft:feather", 1)]),
    "fishing_rod": ("minecraft:fishing_rod", 1, True, [("minecraft:stick", 3), ("minecraft:string", 2)]),
    "campfire": ("minecraft:campfire", 1, True, [("@logs", 3), ("minecraft:stick", 3), ("@coals", 1)]),
    "lantern": ("minecraft:lantern", 1, True, [("minecraft:torch", 1), ("minecraft:iron_nugget", 8)]),
    "paper": ("minecraft:paper", 3, True, [("minecraft:sugar_cane", 3)]),
    "book": ("minecraft:book", 1, True, [("minecraft:paper", 3), ("minecraft:leather", 1)]),
    "bookshelf": ("minecraft:bookshelf", 1, True, [("@planks", 6), ("minecraft:book", 3)]),
    "bread": ("minecraft:bread", 1, True, [("minecraft:wheat", 3)]),
    "hay_block": ("minecraft:hay_block", 1, True, [("minecraft:wheat", 9)]),
    "oak_boat": ("minecraft:oak_boat", 1, True, [("@planks", 5)]),
    "oak_door": ("minecraft:oak_door", 3, True, [("@planks", 6)]),
    "oak_fence": ("minecraft:oak_fence", 3, True, [("@planks", 4), ("minecraft:stick", 2)]),
    "coal_block": ("minecraft:coal_block", 1, True, [("minecraft:coal", 9)]),
    "iron_block": ("minecraft:iron_block", 1, True, [("minecraft:iron_ingot", 9)]),
    "gold_block": ("minecraft:gold_block", 1, True, [("minecraft:gold_ingot", 9)]),
    "diamond_block": ("minecraft:diamond_block", 1, True, [("minecraft:diamond", 9)]),
    "anvil": ("minecraft:anvil", 1, True, [("minecraft:iron_block", 3), ("minecraft:iron_ingot", 4)]),
}

for _tier, _mat in (
    ("wooden", "@planks"),
    ("stone", "@cobble"),
    ("iron", "minecraft:iron_ingot"),
    ("golden", "minecraft:gold_ingot"),
    ("diamond", "minecraft:diamond"),
):
    CRAFT_RECIPES[f"{_tier}_pickaxe"] = (f"minecraft:{_tier}_pickaxe", 1, True, [(_mat, 3), ("minecraft:stick", 2)])
    CRAFT_RECIPES[f"{_tier}_axe"] = (f"minecraft:{_tier}_axe", 1, True, [(_mat, 3), ("minecraft:stick", 2)])
    CRAFT_RECIPES[f"{_tier}_sword"] = (f"minecraft:{_tier}_sword", 1, True, [(_mat, 2), ("minecraft:stick", 1)])
    CRAFT_RECIPES[f"{_tier}_shovel"] = (f"minecraft:{_tier}_shovel", 1, True, [(_mat, 1), ("minecraft:stick", 2)])
    CRAFT_RECIPES[f"{_tier}_hoe"] = (f"minecraft:{_tier}_hoe", 1, True, [(_mat, 2), ("minecraft:stick", 2)])

for _atier, _amat in (
    ("leather", "minecraft:leather"),
    ("iron", "minecraft:iron_ingot"),
    ("golden", "minecraft:gold_ingot"),
    ("diamond", "minecraft:diamond"),
):
    CRAFT_RECIPES[f"{_atier}_helmet"] = (f"minecraft:{_atier}_helmet", 1, True, [(_amat, 5)])
    CRAFT_RECIPES[f"{_atier}_chestplate"] = (f"minecraft:{_atier}_chestplate", 1, True, [(_amat, 8)])
    CRAFT_RECIPES[f"{_atier}_leggings"] = (f"minecraft:{_atier}_leggings", 1, True, [(_amat, 7)])
    CRAFT_RECIPES[f"{_atier}_boots"] = (f"minecraft:{_atier}_boots", 1, True, [(_amat, 4)])

CRAFT_ALIASES: dict[str, str] = {
    "obor": "torch", "torches": "torch",
    "peti": "chest", "box": "chest",
    "tungku": "furnace",
    "kasur": "white_bed", "bed": "white_bed", "kasur_putih": "white_bed",
    "gunting": "shears",
    "perisai": "shield", "tameng": "shield",
    "ember": "bucket",
    "busur": "bow",
    "panah": "arrow", "anak_panah": "arrow",
    "pancing": "fishing_rod", "pancingan": "fishing_rod",
    "roti": "bread",
    "tangga": "ladder",
    "papan": "planks", "kayu_olahan": "planks", "oak_planks": "planks", "spruce_planks": "planks",
    "birch_planks": "planks", "jungle_planks": "planks", "acacia_planks": "planks", "dark_oak_planks": "planks",
    "stik": "stick", "tongkat": "stick", "sticks": "stick",
    "meja_craft": "crafting_table", "meja": "crafting_table", "workbench": "crafting_table",
    "api_unggun": "campfire",
    "lentera": "lantern",
    "perahu": "oak_boat", "boat": "oak_boat",
    "pintu": "oak_door", "door": "oak_door",
    "pagar": "oak_fence", "fence": "oak_fence",
    "rak_buku": "bookshelf",
    "buku": "book",
    "kertas": "paper",
    "paron": "anvil",
    "kapak_kayu": "wooden_axe", "kapak_batu": "stone_axe", "kapak_besi": "iron_axe", "kapak_emas": "golden_axe", "kapak_berlian": "diamond_axe",
    "pickaxe_kayu": "wooden_pickaxe", "pickaxe_batu": "stone_pickaxe", "pickaxe_besi": "iron_pickaxe", "pickaxe_emas": "golden_pickaxe", "pickaxe_berlian": "diamond_pickaxe",
    "beliung_kayu": "wooden_pickaxe", "beliung_batu": "stone_pickaxe", "beliung_besi": "iron_pickaxe", "beliung_emas": "golden_pickaxe", "beliung_berlian": "diamond_pickaxe",
    "pedang_kayu": "wooden_sword", "pedang_batu": "stone_sword", "pedang_besi": "iron_sword", "pedang_emas": "golden_sword", "pedang_berlian": "diamond_sword",
    "sekop_kayu": "wooden_shovel", "sekop_batu": "stone_shovel", "sekop_besi": "iron_shovel", "sekop_emas": "golden_shovel", "sekop_berlian": "diamond_shovel",
    "cangkul_kayu": "wooden_hoe", "cangkul_batu": "stone_hoe", "cangkul_besi": "iron_hoe", "cangkul_emas": "golden_hoe", "cangkul_berlian": "diamond_hoe",
    "helm_kulit": "leather_helmet", "helm_besi": "iron_helmet", "helm_emas": "golden_helmet", "helm_berlian": "diamond_helmet",
    "baju_zirah_kulit": "leather_chestplate", "baju_zirah_besi": "iron_chestplate", "baju_zirah_emas": "golden_chestplate", "baju_zirah_berlian": "diamond_chestplate",
    "celana_kulit": "leather_leggings", "celana_besi": "iron_leggings", "celana_emas": "golden_leggings", "celana_berlian": "diamond_leggings",
    "sepatu_kulit": "leather_boots", "sepatu_besi": "iron_boots", "sepatu_emas": "golden_boots", "sepatu_berlian": "diamond_boots",
    "korek": "flint_and_steel", "tuas": "lever", "tepung_tulang": "bone_meal", "jerami": "hay_block",
}


def _split_top_level_compounds(nbt_raw: str) -> list[str]:
    """Split top-level {...} compounds inside an NBT list, handling quotes and nested braces."""
    start = nbt_raw.find("[")
    if start == -1:
        return []
    items: list[str] = []
    depth = 0
    in_str = False
    quote_ch = ""
    esc = False
    blk_start = -1
    for i in range(start + 1, len(nbt_raw)):
        ch = nbt_raw[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == quote_ch:
                in_str = False
            continue
        if ch in ('"', "'"):
            in_str = True
            quote_ch = ch
        elif ch == "{":
            if depth == 0:
                blk_start = i
            depth += 1
        elif ch == "}":
            if depth > 0:
                depth -= 1
                if depth == 0 and blk_start != -1:
                    items.append(nbt_raw[blk_start : i + 1])
                    blk_start = -1
        elif ch == "]" and depth == 0:
            break
    return items


def _item_matches_req(full_id: str, req_key: str) -> bool:
    short = full_id.split(":", 1)[-1].lower()
    if req_key == "@logs":
        return short.endswith(("_log", "_stem", "_wood")) or short == "bamboo_block"
    if req_key == "@planks":
        return short.endswith("_planks")
    if req_key == "@wool":
        return short.endswith("_wool")
    if req_key == "@coals":
        return full_id in {"minecraft:coal", "minecraft:charcoal"}
    if req_key == "@cobble":
        return full_id in {"minecraft:cobblestone", "minecraft:cobbled_deepslate", "minecraft:blackstone"}
    return full_id == req_key


# ---------------------------------------------------------------------------
# Helpers: Properties, Config, State
# ---------------------------------------------------------------------------
def utc_now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def read_properties() -> dict[str, str]:
    props: dict[str, str] = {}
    if not PROPS_FILE.exists():
        return props
    try:
        for line in PROPS_FILE.read_text(encoding="utf-8", errors="replace").splitlines():
            s = line.strip()
            if not s or s.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            props[k.strip()] = v.strip()
    except Exception:
        pass
    return props


def _write_json_atomic(path: Path, data: dict[str, Any], mode: int | None = None) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    text = json.dumps(data, ensure_ascii=False, indent=2)
    if mode is not None:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
    else:
        tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)
    if mode is not None:
        os.chmod(path, mode)


def default_config() -> dict[str, Any]:
    return {
        "enabled": True,
        "bot_name": BOT_NAME_DEFAULT,
        "provider_name": "Custom OpenAI-Compatible",
        "api_base_url": "",
        "api_key": "",
        "model": "",
        "api_format": "openai",
        "temperature": 0.7,
        "max_tokens": 220,
        "auto_spawn": True,
        "master_players": ["ValenS30"],
        "allowed_players": [],
        "allow_all_players": False,
        "ops_are_masters": True,
        "persona_prompt": DEFAULT_PERSONA,
    }


def load_config() -> dict[str, Any]:
    BASE_DIR.mkdir(parents=True, exist_ok=True)
    QUEUE_DIR.mkdir(parents=True, exist_ok=True)
    if not CONFIG_FILE.exists():
        cfg = default_config()
        _write_json_atomic(CONFIG_FILE, cfg, mode=0o600)
        return cfg
    try:
        raw = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        cfg = default_config()
        if isinstance(raw, dict):
            cfg.update(raw)
        os.chmod(CONFIG_FILE, 0o600)
        return cfg
    except Exception:
        return default_config()


def strip_emojis(text: str) -> str:
    return re.sub(r"[ \t]{2,}", " ", RE_EMOJI.sub("", text)).strip()


def format_tellraw(bot_name: str, text: str) -> str:
    """Render [Elaine] in cyber emerald, *gestures* in gray italic, speech in crisp white."""
    clean = strip_emojis(text.replace("\n", " ").strip())
    if len(clean) > 420:
        clean = clean[:417].rstrip() + "..."
    parts: list[dict[str, Any]] = [
        {"text": "[", "color": "#10b981"},
        {"text": bot_name, "color": "#00ff88", "bold": True},
        {"text": "] ", "color": "#10b981"},
    ]
    idx = 0
    for m in re.finditer(r"\*([^*\n]{1,80})\*", clean):
        if m.start() > idx:
            parts.append({"text": clean[idx : m.start()], "color": "white", "italic": False})
        parts.append({"text": f"*{m.group(1)}*", "color": "#9bb5ab", "italic": True})
        idx = m.end()
    if idx < len(clean):
        parts.append({"text": clean[idx:], "color": "white", "italic": False})
    return json.dumps(parts, ensure_ascii=False)


# ---------------------------------------------------------------------------
# Localhost RCON Client
# ---------------------------------------------------------------------------
class RconClient:
    def __init__(self) -> None:
        self._lock = threading.Lock()

    def _recv_exact(self, sock: socket.socket, n: int) -> bytes:
        buf = bytearray()
        while len(buf) < n:
            chunk = sock.recv(n - len(buf))
            if not chunk:
                raise ConnectionError("RCON closed")
            buf.extend(chunk)
        return bytes(buf)

    def _send(self, sock: socket.socket, req_id: int, pkt_type: int, body: str) -> None:
        payload = body.encode("utf-8") + b"\x00\x00"
        sock.sendall(struct.pack("<iii", len(payload) + 8, req_id, pkt_type) + payload)

    def _recv(self, sock: socket.socket) -> tuple[int, int, str]:
        (length,) = struct.unpack("<i", self._recv_exact(sock, 4))
        if length < 10 or length > 1024 * 1024:
            raise ValueError("Bad RCON length")
        data = self._recv_exact(sock, length)
        req_id, pkt_type = struct.unpack("<ii", data[:8])
        return req_id, pkt_type, data[8:-2].decode("utf-8", errors="replace")

    def cmd(self, command: str, timeout: float = 4.0) -> str:
        props = read_properties()
        if props.get("enable-rcon", "false").lower() != "true":
            raise RuntimeError("RCON disabled")
        pw = props.get("rcon.password", "")
        port = int(props.get("rcon.port", "25575") or "25575")
        if not pw:
            raise RuntimeError("RCON password missing")
        with self._lock:
            sock = socket.create_connection(("127.0.0.1", port), timeout=timeout)
            try:
                sock.settimeout(timeout)
                self._send(sock, 1, 3, pw)
                rid, _, _ = self._recv(sock)
                if rid == -1:
                    raise RuntimeError("RCON auth failed")
                self._send(sock, 2, 2, command)
                _, _, body = self._recv(sock)
                return body
            finally:
                sock.close()

    def find_first(self, commands: list[str], match_text: str, timeout: float = 6.0) -> str | None:
        """Run commands over a single RCON socket and return the first command whose reply contains match_text."""
        props = read_properties()
        if props.get("enable-rcon", "false").lower() != "true":
            return None
        pw = props.get("rcon.password", "")
        port = int(props.get("rcon.port", "25575") or "25575")
        if not pw:
            return None
        with self._lock:
            sock = socket.create_connection(("127.0.0.1", port), timeout=timeout)
            try:
                sock.settimeout(timeout)
                self._send(sock, 1, 3, pw)
                rid, _, _ = self._recv(sock)
                if rid == -1:
                    return None
                for idx, cmd in enumerate(commands, start=2):
                    self._send(sock, idx, 2, cmd)
                    _, _, body = self._recv(sock)
                    if match_text in body:
                        return cmd
                return None
            finally:
                sock.close()

    def find_matching(
        self,
        commands: list[str],
        match_text: str,
        max_hits: int = 6,
        timeout: float = 6.0,
    ) -> list[str]:
        """Run commands over a single RCON socket and return up to max_hits matching commands."""
        props = read_properties()
        if props.get("enable-rcon", "false").lower() != "true":
            return []
        pw = props.get("rcon.password", "")
        port = int(props.get("rcon.port", "25575") or "25575")
        if not pw:
            return []
        hits: list[str] = []
        with self._lock:
            sock = socket.create_connection(("127.0.0.1", port), timeout=timeout)
            try:
                sock.settimeout(timeout)
                self._send(sock, 1, 3, pw)
                rid, _, _ = self._recv(sock)
                if rid == -1:
                    return []
                for idx, cmd in enumerate(commands, start=2):
                    self._send(sock, idx, 2, cmd)
                    _, _, body = self._recv(sock)
                    if match_text in body:
                        hits.append(cmd)
                        if len(hits) >= max_hits:
                            break
                return hits
            finally:
                sock.close()

    def run_batch(self, commands: list[str], timeout: float = 6.0) -> list[str]:
        """Run multiple commands sequentially over a single RCON socket."""
        if not commands:
            return []
        props = read_properties()
        if props.get("enable-rcon", "false").lower() != "true":
            return []
        pw = props.get("rcon.password", "")
        port = int(props.get("rcon.port", "25575") or "25575")
        if not pw:
            return []
        replies: list[str] = []
        with self._lock:
            sock = socket.create_connection(("127.0.0.1", port), timeout=timeout)
            try:
                sock.settimeout(timeout)
                self._send(sock, 1, 3, pw)
                rid, _, _ = self._recv(sock)
                if rid == -1:
                    return []
                for idx, cmd in enumerate(commands, start=2):
                    self._send(sock, idx, 2, cmd)
                    _, _, body = self._recv(sock)
                    replies.append(body)
                return replies
            finally:
                sock.close()


# ---------------------------------------------------------------------------
# Generic LLM Client (OpenAI-Compatible & Anthropic)
# ---------------------------------------------------------------------------
def call_llm(
    cfg: dict[str, Any],
    system_prompt: str,
    messages: list[dict[str, str]],
    timeout: float = 35.0,
) -> str:
    base_url = str(cfg.get("api_base_url", "")).strip().rstrip("/")
    api_key = str(cfg.get("api_key", "")).strip()
    model = str(cfg.get("model", "")).strip()
    api_format = str(cfg.get("api_format", "openai")).strip().lower()
    temperature = float(cfg.get("temperature", 0.7))
    max_tokens = int(cfg.get("max_tokens", 220))

    if not base_url or not api_key or not model:
        raise ValueError("Konfigurasi API belum lengkap (Base URL, API Key, dan Model wajib diisi).")

    if api_format == "anthropic":
        url = base_url if base_url.endswith("/messages") else f"{base_url}/messages"
        payload = {
            "model": model,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "system": system_prompt,
            "messages": messages,
        }
        headers = {
            "Content-Type": "application/json",
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "User-Agent": "Elaine-MC/1.0",
        }
        req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read().decode("utf-8"))
        blocks = data.get("content", [])
        return " ".join(b.get("text", "") for b in blocks if b.get("type") == "text").strip()

    # OpenAI-compatible default
    url = base_url if base_url.endswith("/chat/completions") else f"{base_url}/chat/completions"
    full_msgs = [{"role": "system", "content": system_prompt}, *messages]
    payload = {
        "model": model,
        "messages": full_msgs,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
        "User-Agent": "Elaine-MC/1.0",
    }
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="replace")[:300]
        raise RuntimeError(f"HTTP {e.code}: {detail}") from e
    choices = data.get("choices") or []
    if not choices:
        raise RuntimeError("API tidak mengembalikan choices.")
    content = (choices[0].get("message") or {}).get("content")
    if isinstance(content, list):
        content = " ".join(p.get("text", "") for p in content if isinstance(p, dict))
    return str(content or "").strip()


# ---------------------------------------------------------------------------
# Elaine Controller
# ---------------------------------------------------------------------------
class ElaineDaemon:
    def __init__(self) -> None:
        self.cfg = load_config()
        self.rcon = RconClient()
        self.lock = threading.Lock()
        self.stop_event = threading.Event()
        self.memory: collections.deque[dict[str, str]] = collections.deque(maxlen=MEMORY_MAX_TURNS * 2)
        self.recent_chat: collections.deque[dict[str, Any]] = collections.deque(maxlen=HISTORY_MAX_ITEMS)

        self.mode = "follow"  # stay | follow | guard
        self.target_player = "ValenS30"
        self.spawned = False
        self.health: float | None = None
        self.food_level: int | None = None
        self.gamemode: str = "survival"
        self.pos: list[float] | None = None
        self.dimension = "minecraft:overworld"
        self.sleeping = False
        self.held_item = ""
        self.inventory: list[str] = []
        self.last_error = ""
        self._last_pos_for_jump: tuple[float, float] | None = None
        self._last_state_write = 0.0
        self._chat_busy = False
        self._action_lock = threading.RLock()
        self._pause_movement_until: float = 0.0
        self._active_task: str = ""
        self._task_cancel = threading.Event()
        self._task_thread: threading.Thread | None = None
        self._last_eat_attempt: float = 0.0
        self._manual_despawn: bool = False
        self._respawning: bool = False
        self._last_respawn_ts: float = 0.0

    def _pause_movement(self, seconds: float) -> None:
        self._pause_movement_until = max(self._pause_movement_until, time.time() + seconds)

    def bot_name(self) -> str:
        n = str(self.cfg.get("bot_name", BOT_NAME_DEFAULT)).strip() or BOT_NAME_DEFAULT
        return n if re.match(r"^[A-Za-z0-9_]{1,16}$", n) else BOT_NAME_DEFAULT

    def llm_configured(self) -> bool:
        return bool(
            str(self.cfg.get("api_base_url", "")).strip()
            and str(self.cfg.get("api_key", "")).strip()
            and str(self.cfg.get("model", "")).strip()
        )

    def _read_op_names(self) -> set[str]:
        if not OPS_FILE.exists():
            return set()
        try:
            data = json.loads(OPS_FILE.read_text(encoding="utf-8", errors="replace"))
            if isinstance(data, list):
                return {str(x["name"]).lower() for x in data if isinstance(x, dict) and x.get("name")}
        except Exception:
            pass
        return set()

    def is_master(self, name: str) -> bool:
        low = name.strip().lower()
        if not low:
            return False
        masters = {str(p).strip().lower() for p in (self.cfg.get("master_players") or ["ValenS30"]) if str(p).strip()}
        if low in masters:
            return True
        if bool(self.cfg.get("ops_are_masters", True)) and low in self._read_op_names():
            return True
        return False

    def can_command(self, name: str) -> bool:
        if self.is_master(name):
            return True
        if bool(self.cfg.get("allow_all_players", False)):
            return True
        low = name.strip().lower()
        allowed = {str(p).strip().lower() for p in (self.cfg.get("allowed_players") or []) if str(p).strip()}
        return low in allowed

    def grant_player(self, target: str) -> str:
        t = target.strip()
        if t.lower() == "all":
            self.cfg["allow_all_players"] = True
            _write_json_atomic(CONFIG_FILE, self.cfg, mode=0o600)
            self.add_chat_log("system", "Izin perintah dibuka untuk semua player.", kind="system")
            return "Sekarang semua player diizinkan memberi perintah."
        if not re.match(r"^[A-Za-z0-9_]{1,16}$", t):
            return "Nama player tidak valid."
        cur = [str(p).strip() for p in (self.cfg.get("allowed_players") or []) if str(p).strip()]
        if t.lower() not in {p.lower() for p in cur}:
            cur.append(t)
        self.cfg["allowed_players"] = cur
        _write_json_atomic(CONFIG_FILE, self.cfg, mode=0o600)
        self.add_chat_log("system", f"Izin perintah diberikan ke {t}.", kind="system")
        return f"Baik, {t} sekarang boleh memberiku perintah."

    def revoke_player(self, target: str) -> str:
        t = target.strip()
        if t.lower() == "all":
            self.cfg["allow_all_players"] = False
            _write_json_atomic(CONFIG_FILE, self.cfg, mode=0o600)
            self.add_chat_log("system", "Izin global semua player ditutup.", kind="system")
            return "Izin perintah global sudah kututup. Hanya admin dan daftar izin yang berlaku."
        cur = [str(p).strip() for p in (self.cfg.get("allowed_players") or []) if str(p).strip()]
        new_list = [p for p in cur if p.lower() != t.lower()]
        self.cfg["allowed_players"] = new_list
        _write_json_atomic(CONFIG_FILE, self.cfg, mode=0o600)
        self.add_chat_log("system", f"Izin perintah dicabut dari {t}.", kind="system")
        return f"Izin perintah untuk {t} sudah kucabut."

    def add_chat_log(self, speaker: str, text: str, kind: str = "chat") -> None:
        with self.lock:
            self.recent_chat.append({"ts": utc_now(), "speaker": speaker, "text": text, "kind": kind})

    def say(self, text: str, log_kind: str = "reply") -> None:
        clean = strip_emojis(text)
        if not clean:
            return
        bn = self.bot_name()
        try:
            self.rcon.cmd(f"tellraw @a {format_tellraw(bn, clean)}", timeout=4.0)
        except Exception as e:
            self.last_error = f"say error: {e}"
        self.add_chat_log(bn, clean, kind=log_kind)

    def list_online_players(self) -> list[str]:
        try:
            resp = self.rcon.cmd("list uuids", timeout=4.0)
            m = RE_LIST_HEADER.search(resp)
            if not m:
                return []
            tail = m.group(3).strip()
            if not tail:
                return []
            names = [pm.group(1) for pm in RE_PLAYER_UUID.finditer(tail)]
            if not names:
                names = [t.strip() for t in tail.split(",") if re.match(r"^[A-Za-z0-9_]{1,16}$", t.strip())]
            return names
        except Exception:
            return []

    def get_entity_vec(self, target: str) -> tuple[float, float, float] | None:
        try:
            resp = self.rcon.cmd(f"data get entity {target} Pos", timeout=3.0)
            m = RE_POS.search(resp)
            if m:
                return (float(m.group(1)), float(m.group(2)), float(m.group(3)))
        except Exception:
            pass
        return None

    def get_entity_health(self, target: str) -> float | None:
        try:
            resp = self.rcon.cmd(f"data get entity {target} Health", timeout=3.0)
            m = RE_HEALTH.search(resp)
            if m:
                return round(float(m.group(1)), 1)
        except Exception:
            pass
        return None

    def get_entity_dim(self, target: str) -> str:
        try:
            resp = self.rcon.cmd(f"data get entity {target} Dimension", timeout=3.0)
            m = RE_DIM.search(resp)
            if m:
                return m.group(1)
        except Exception:
            pass
        return "minecraft:overworld"

    def refresh_presence(self) -> list[str]:
        online = self.list_online_players()
        bn = self.bot_name()
        is_in = any(p.lower() == bn.lower() for p in online)
        self.spawned = is_in
        humans = [p for p in online if p.lower() != bn.lower()]
        if is_in:
            batch = self.rcon.run_batch(
                [
                    f"data get entity {bn} Pos",
                    f"data get entity {bn} Health",
                    f"data get entity {bn} Dimension",
                    f"data get entity {bn} SleepingX",
                    f"data get entity {bn} playerGameType",
                    f"data get entity {bn} foodLevel",
                ],
                timeout=4.0,
            )
            if len(batch) == 6:
                m_pos = RE_POS.search(batch[0])
                self.pos = [round(float(m_pos.group(1)), 1), round(float(m_pos.group(2)), 1), round(float(m_pos.group(3)), 1)] if m_pos else None
                m_hp = RE_HEALTH.search(batch[1])
                self.health = round(float(m_hp.group(1)), 1) if m_hp else None
                m_dim = RE_DIM.search(batch[2])
                self.dimension = m_dim.group(1) if m_dim else "minecraft:overworld"
                self.sleeping = "has the following entity data" in batch[3]
                m_gm = re.search(r"entity data:\s*(\d+)", batch[4])
                if m_gm:
                    gm_id = int(m_gm.group(1))
                    if gm_id == 1:
                        try:
                            self.rcon.cmd(f"gamemode survival {bn}", timeout=2.5)
                        except Exception:
                            pass
                        self.gamemode = "survival"
                    else:
                        self.gamemode = {0: "survival", 2: "adventure", 3: "spectator"}.get(gm_id, "survival")
                m_food = re.search(r"entity data:\s*(\d+)", batch[5])
                self.food_level = int(m_food.group(1)) if m_food else None
            else:
                pos = self.get_entity_vec(bn)
                self.pos = [round(v, 1) for v in pos] if pos else None
                self.health = self.get_entity_health(bn)
                self.dimension = self.get_entity_dim(bn)
            self.held_item, self.inventory = self.get_inventory_summary()
        else:
            if self._active_task:
                self.cancel_task(silent=True)
            self.pos = None
            self.health = None
            self.food_level = None
            self.sleeping = False
            self.held_item = ""
            self.inventory = []
        return humans

    def _pick_authorized_player(self, humans: list[str]) -> str | None:
        if not humans:
            return None
        by_low = {p.lower(): p for p in humans}
        tgt_low = self.target_player.lower() if self.target_player else ""
        if tgt_low in by_low and self.is_master(by_low[tgt_low]):
            return by_low[tgt_low]
        for p in humans:
            if self.is_master(p):
                return p
        if tgt_low in by_low and self.can_command(by_low[tgt_low]):
            return by_low[tgt_low]
        for p in humans:
            if self.can_command(p):
                return p
        return None

    def _handle_bot_death(self) -> None:
        if self._respawning:
            return
        self._respawning = True

        def _worker() -> None:
            try:
                self.cancel_task(silent=True)
                self.spawned = False
                self.pos = None
                self.health = None
                self.food_level = None
                delay = 5.0 if (time.time() - self._last_respawn_ts) < 15.0 else 2.2
                time.sleep(delay)
                if self.stop_event.is_set() or self._manual_despawn or not self.cfg.get("enabled", True):
                    return
                humans = [p for p in self.list_online_players() if p.lower() != self.bot_name().lower()]
                dest = self._pick_authorized_player(humans)
                if not dest:
                    return
                self._last_respawn_ts = time.time()
                self.spawn_bot(target=dest, announce=False)
                if self.spawned:
                    self.say("*menghela napas pelan* Maaf, aku sempat tumbang tadi. Sekarang aku sudah kembali di sampingmu.")
            except Exception as e:
                self.last_error = f"respawn error: {e}"
            finally:
                self._respawning = False

        threading.Thread(target=_worker, name="elaine-respawn", daemon=True).start()

    def spawn_bot(self, target: str | None = None, announce: bool = True) -> None:
        bn = self.bot_name()
        self._manual_despawn = False
        humans = self.refresh_presence()
        if target and re.match(r"^[A-Za-z0-9_]{1,16}$", target) and target.lower() != bn.lower():
            self.target_player = target
        elif humans and self.target_player.lower() not in [h.lower() for h in humans]:
            self.target_player = self._pick_authorized_player(humans) or humans[0]

        if not self.spawned:
            try:
                if humans and self.target_player in humans:
                    self.rcon.cmd(f"execute at {self.target_player} run player {bn} spawn", timeout=5.0)
                else:
                    self.rcon.cmd(f"player {bn} spawn", timeout=5.0)
                time.sleep(0.8)
                self.rcon.cmd(f"gamemode survival {bn}", timeout=3.0)
                self.gamemode = "survival"
                self.spawned = True
                if humans and self.target_player in humans:
                    self.rcon.cmd(f"tp {bn} {self.target_player}", timeout=4.0)
                self.add_chat_log("system", f"{bn} muncul di dekat {self.target_player} (survival).", kind="system")
                if announce:
                    self.say("*melangkah mendekat* Aku sudah di sini. Kalau butuh sesuatu, panggil saja.")
            except Exception as e:
                self.last_error = f"spawn error: {e}"
        elif target:
            self.come_to(target)

    def despawn_bot(self, announce: bool = True, manual: bool = True) -> None:
        bn = self.bot_name()
        self._manual_despawn = manual
        self.cancel_task(silent=True)
        if announce and self.spawned:
            self.say("*mengangguk pelan* Baik, aku pamit sebentar. Panggil lagi kalau perlu.")
        try:
            self.rcon.cmd(f"player {bn} stop", timeout=3.0)
            self.rcon.cmd(f"player {bn} kill", timeout=4.0)
            self.spawned = False
            self.pos = None
            self.health = None
            self.food_level = None
            self.add_chat_log("system", f"{bn} pergi (despawn).", kind="system")
        except Exception as e:
            self.last_error = f"despawn error: {e}"

    def come_to(self, target: str) -> None:
        bn = self.bot_name()
        self.cancel_task(silent=True)
        if not self.spawned:
            self.spawn_bot(target=target, announce=False)
            return
        if not re.match(r"^[A-Za-z0-9_]{1,16}$", target):
            return
        self.target_player = target
        try:
            self.rcon.cmd(f"execute at {target} run tp {bn} ~1.5 ~ ~1.5", timeout=4.0)
            self.rcon.cmd(f"player {bn} look at {target}", timeout=3.0)
            self.add_chat_log("system", f"{bn} berpindah ke dekat {target}.", kind="system")
        except Exception as e:
            self.last_error = f"come error: {e}"

    def set_mode(self, mode: str, target: str | None = None) -> None:
        if mode not in {"stay", "follow", "guard"}:
            return
        self.cancel_task(silent=True)
        self.mode = mode
        if target and re.match(r"^[A-Za-z0-9_]{1,16}$", target):
            self.target_player = target
        if mode == "stay" and self.spawned:
            try:
                self.rcon.cmd(f"player {self.bot_name()} stop", timeout=3.0)
            except Exception:
                pass
        self.add_chat_log("system", f"Mode {self.bot_name()} -> {mode.upper()} (target: {self.target_player}).", kind="system")

    def find_nearby_bed(self, cx: float, cy: float, cz: float, radius: int = 5) -> tuple[int, int, int] | None:
        bx0, by0, bz0 = math.floor(cx), math.floor(cy), math.floor(cz)
        coords: list[tuple[int, int, int]] = []
        for dy in (0, 1, -1):
            for r in range(0, radius + 1):
                for dx in range(-r, r + 1):
                    for dz in range(-r, r + 1):
                        if max(abs(dx), abs(dz)) != r:
                            continue
                        coords.append((bx0 + dx, by0 + dy, bz0 + dz))
        cmds = [f"execute if block {x} {y} {z} #minecraft:beds[occupied=false]" for x, y, z in coords]
        hit = self.rcon.find_first(cmds, "Test passed", timeout=8.0)
        if not hit:
            return None
        parts = hit.split()
        try:
            return (int(parts[3]), int(parts[4]), int(parts[5]))
        except Exception:
            return None

    def sleep_in_bed(self, target: str | None = None, announce: bool = True) -> tuple[bool, str]:
        bn = self.bot_name()
        self.cancel_task(silent=True)
        if not self.spawned:
            self.spawn_bot(target=target, announce=False)
        ref_target = target or self.target_player
        b_pos = self.get_entity_vec(bn)
        bed = self.find_nearby_bed(*b_pos, radius=5) if b_pos else None
        if not bed and ref_target and ref_target.lower() != bn.lower():
            t_pos = self.get_entity_vec(ref_target)
            if t_pos:
                bed = self.find_nearby_bed(*t_pos, radius=5)
        if not bed:
            msg = "Tidak ada kasur kosong dalam jarak 5 blok di dekatku."
            self.add_chat_log("system", msg, kind="system")
            if announce:
                self.say(msg)
            return False, msg

        bx, by, bz = bed
        self.set_mode("stay", target=target)
        self._pause_movement(3.0)
        with self._action_lock:
            try:
                self.rcon.cmd(f"player {bn} stop", timeout=2.5)
                cur = self.get_entity_vec(bn)
                if cur:
                    dist = math.sqrt((bx + 0.5 - cur[0]) ** 2 + (by - cur[1]) ** 2 + (bz + 0.5 - cur[2]) ** 2)
                    if dist > 4.0:
                        self.rcon.cmd(f"tp {bn} {bx + 0.5:.2f} {by + 0.65:.2f} {bz + 0.5:.2f}", timeout=3.0)
                        time.sleep(0.2)
                self.rcon.cmd(f"player {bn} look at {bx + 0.5:.2f} {by + 0.35:.2f} {bz + 0.5:.2f}", timeout=2.5)
                time.sleep(0.25)
                self.rcon.cmd(f"player {bn} use once", timeout=3.0)
                time.sleep(0.45)
                slp = self.rcon.cmd(f"data get entity {bn} SleepingX", timeout=2.5)
                if "has the following entity data" in slp:
                    self.sleeping = True
                    msg = "*berbaring di kasur* Baik, aku istirahat dulu."
                    self.add_chat_log("system", f"{bn} tidur di kasur ({bx}, {by}, {bz}).", kind="system")
                    if announce:
                        self.say(msg)
                    return True, msg
                t_resp = self.rcon.cmd("time query daytime", timeout=2.5)
                tm = re.search(r"(\d+)", t_resp)
                daytime = int(tm.group(1)) if tm else 0
                if daytime < 12541 or daytime >= 23460:
                    msg = "Sekarang masih siang, kasurnya belum bisa dipakai tidur."
                else:
                    msg = "Kasurnya terhalang atau ada monster di sekitar, aku belum bisa tidur."
                self.add_chat_log("system", msg, kind="system")
                if announce:
                    self.say(msg)
                return False, msg
            except Exception as e:
                self.last_error = f"sleep error: {e}"
                return False, self.last_error

    def get_inventory_summary(self) -> tuple[str, list[str]]:
        bn = self.bot_name()
        held = ""
        items: list[str] = []
        try:
            s_raw = self.rcon.cmd(f"data get entity {bn} SelectedItem", timeout=2.5)
            ms_id = re.search(r'id:\s*"([a-z0-9_.:-]+)"', s_raw)
            ms_ct = re.search(r"count:\s*(\d+)", s_raw)
            if ms_id:
                short = ms_id.group(1).split(":", 1)[-1]
                ct = int(ms_ct.group(1)) if ms_ct else 1
                held = f"{short} x{ct}" if ct > 1 else short
        except Exception:
            pass
        try:
            i_raw = self.rcon.cmd(f"data get entity {bn} Inventory", timeout=2.5)
            for blk in re.findall(r"\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}", i_raw):
                mi = re.search(r'id:\s*"([a-z0-9_.:-]+)"', blk)
                mc = re.search(r"count:\s*(\d+)", blk)
                if mi:
                    short = mi.group(1).split(":", 1)[-1]
                    ct = int(mc.group(1)) if mc else 1
                    items.append(f"{short} x{ct}" if ct > 1 else short)
        except Exception:
            pass
        return held, items

    def drop_items(
        self,
        drop_all: bool = False,
        item_keyword: str | None = None,
        target: str | None = None,
        announce: bool = False,
    ) -> tuple[bool, str]:
        bn = self.bot_name()
        if not self.spawned:
            msg = "Tubuhku belum muncul, tidak ada barang untuk dijatuhkan."
            if announce:
                self.say(msg)
            return False, msg

        ref = target or self.target_player
        self._pause_movement(3.0)
        with self._action_lock:
            try:
                if not drop_all and item_keyword:
                    ok_sel, item_info = self.select_hotbar_for_item(item_keyword)
                    if not ok_sel:
                        self.add_chat_log("system", item_info, kind="system")
                        if announce:
                            self.say(item_info)
                        return False, item_info
                    held_label = item_info
                else:
                    held, inv = self.get_inventory_summary()
                    if drop_all and not inv and not held:
                        msg = "Inventarisku sudah kosong."
                        if announce:
                            self.say(msg)
                        return False, msg
                    if not drop_all and not held:
                        msg = "Tanganku sedang kosong." + (f" Tapi di inventaris masih ada: {', '.join(inv)}." if inv else "")
                        if announce:
                            self.say(msg)
                        return False, msg
                    held_label = held

                if ref and ref.lower() != bn.lower():
                    t_pos = self.get_entity_vec(ref)
                    b_pos = self.get_entity_vec(bn)
                    if t_pos and b_pos:
                        dist = math.sqrt((t_pos[0] - b_pos[0]) ** 2 + (t_pos[1] - b_pos[1]) ** 2 + (t_pos[2] - b_pos[2]) ** 2)
                        if dist > 4.5:
                            self._pause_movement(7.0)
                            self._walk_toward(t_pos[0], t_pos[1], t_pos[2], stop_dist=2.8, max_seconds=6.0)
                            t_pos = self.get_entity_vec(ref) or t_pos
                    if t_pos:
                        self.rcon.cmd(f"player {bn} look at {t_pos[0]:.2f} {t_pos[1] + 1.0:.2f} {t_pos[2]:.2f}", timeout=2.5)
                        time.sleep(0.15)
                if drop_all:
                    self.rcon.cmd(f"player {bn} dropStack all", timeout=3.0)
                    msg = "*mengosongkan tas* Semua barang sudah kujatuhkan di depanmu."
                    self.add_chat_log("system", f"{bn} menjatuhkan semua item ke arah {ref}.", kind="system")
                else:
                    self.rcon.cmd(f"player {bn} dropStack once", timeout=3.0)
                    msg = f"*menjatuhkan {held_label}* Ini, ambil barangnya."
                    self.add_chat_log("system", f"{bn} menjatuhkan {held_label} ke arah {ref}.", kind="system")
                time.sleep(0.25)
                self.held_item, self.inventory = self.get_inventory_summary()
                if announce:
                    self.say(msg)
                return True, msg
            except Exception as e:
                self.last_error = f"drop error: {e}"
                return False, self.last_error

    def get_inventory_slots(self) -> list[dict[str, Any]]:
        bn = self.bot_name()
        slots: list[dict[str, Any]] = []
        try:
            i_raw = self.rcon.cmd(f"data get entity {bn} Inventory", timeout=2.5)
            for blk in re.findall(r"\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}", i_raw):
                ms = re.search(r"Slot:\s*(-?\d+)b", blk)
                mi = re.search(r'id:\s*"([a-z0-9_.:-]+)"', blk)
                mc = re.search(r"count:\s*(\d+)", blk)
                if mi and ms:
                    full_id = mi.group(1)
                    slots.append({
                        "slot": int(ms.group(1)),
                        "id": full_id,
                        "name": full_id.split(":", 1)[-1],
                        "count": int(mc.group(1)) if mc else 1,
                    })
        except Exception:
            pass
        return slots

    @staticmethod
    def _normalize_item_keyword(keyword: str) -> str:
        kw = re.sub(r"\s+", "_", keyword.strip().lower())
        aliases = {
            "batu_bara": "coal",
            "batubara": "coal",
            "arang": "coal",
            "kasur": "bed",
            "obor": "torch",
            "batu": "stone",
            "batu_bulat": "cobblestone",
            "cobble": "cobblestone",
            "kayu": "planks",
            "papan": "planks",
            "meja": "crafting_table",
            "peti": "chest",
            "tungku": "furnace",
            "tanah": "dirt",
            "pasir": "sand",
            "kaca": "glass",
            "tangga": "ladder",
            "panah": "arrow",
            "anak_panah": "arrow",
            "bubuk_mesiu": "gunpowder",
            "mesiu": "gunpowder",
            "daging_domba": "mutton",
            "domba": "mutton",
            "daging_busuk": "rotten_flesh",
            "biji": "seeds",
            "benih": "seeds",
            "kapak": "axe",
            "pedang": "sword",
            "beliung": "pickaxe",
            "sekop": "shovel",
            "besi": "iron",
            "iron_ingot": "iron_ingot",
            "emas": "gold",
            "berlian": "diamond",
            "gunting": "shears",
            "stik": "stick",
            "tongkat": "stick",
            "obor": "torch",
            "papan": "planks",
            "batang": "log",
            "wool": "wool",
            "wol": "wool",
            "roti": "bread",
            "perisai": "shield",
            "ember": "bucket",
            "busur": "bow",
        }
        return aliases.get(kw, kw)

    def select_hotbar_for_item(self, keyword: str | None) -> tuple[bool, str]:
        bn = self.bot_name()
        if not keyword:
            held, _ = self.get_inventory_summary()
            if not held:
                return False, "Tanganku sedang kosong. Berikan blok ke aku dulu."
            short_name = held.split(" x", 1)[0].strip()
            return True, short_name
        kw = self._normalize_item_keyword(keyword)
        slots = self.get_inventory_slots()
        hotbar_slots = [s for s in slots if 0 <= s["slot"] <= 8]
        hotbar_match = (
            next((s for s in hotbar_slots if s["name"].lower() == kw), None)
            or next((s for s in hotbar_slots if kw in s["name"].lower()), None)
        )
        if hotbar_match:
            try:
                self.rcon.cmd(f"player {bn} hotbar {hotbar_match['slot'] + 1}", timeout=2.5)
                time.sleep(0.15)
                return True, hotbar_match["name"]
            except Exception as e:
                return False, f"Gagal ganti slot hotbar: {e}"
        bag_slots = [s for s in slots if 9 <= s["slot"] <= 35]
        bag_match = (
            next((s for s in bag_slots if s["name"].lower() == kw), None)
            or next((s for s in bag_slots if kw in s["name"].lower()), None)
        )
        if bag_match:
            bag_slot = bag_match["slot"]
            bag_ref = f"inventory.{bag_slot - 9}"
            occupied = {s["slot"] for s in slots}
            empty_hb = next((h for h in range(9) if h not in occupied), None)
            try:
                if empty_hb is not None:
                    self.rcon.cmd(f"item replace entity {bn} hotbar.{empty_hb} from entity {bn} {bag_ref}", timeout=2.5)
                    self.rcon.cmd(f"item replace entity {bn} {bag_ref} with minecraft:air", timeout=2.5)
                    self.rcon.cmd(f"player {bn} hotbar {empty_hb + 1}", timeout=2.5)
                else:
                    empty_bag = next((b for b in range(9, 36) if b not in occupied), None)
                    if empty_bag is not None:
                        tmp_ref = f"inventory.{empty_bag - 9}"
                    elif -106 not in occupied:
                        tmp_ref = "weapon.offhand"
                    else:
                        return False, "Inventarisku penuh total, tidak ada ruang kosong untuk memindahkan item dari tas."
                    self.rcon.cmd(f"item replace entity {bn} {tmp_ref} from entity {bn} hotbar.8", timeout=2.5)
                    self.rcon.cmd(f"item replace entity {bn} hotbar.8 from entity {bn} {bag_ref}", timeout=2.5)
                    self.rcon.cmd(f"item replace entity {bn} {bag_ref} from entity {bn} {tmp_ref}", timeout=2.5)
                    self.rcon.cmd(f"item replace entity {bn} {tmp_ref} with minecraft:air", timeout=2.5)
                    self.rcon.cmd(f"player {bn} hotbar 9", timeout=2.5)
                time.sleep(0.15)
                return True, bag_match["name"]
            except Exception as e:
                return False, f"Gagal mengambil '{bag_match['name']}' dari tas: {e}"
        return False, f"Aku tidak punya '{keyword}' di inventarisku."

    @staticmethod
    def _box_overlaps_player(
        gx: int,
        gy_air: int,
        gz: int,
        px: float,
        py: float,
        pz: float,
        margin: float = 0.35,
    ) -> bool:
        return (
            (gx < px + margin and gx + 1 > px - margin)
            and (gz < pz + margin and gz + 1 > pz - margin)
            and (gy_air < py + 1.85 and gy_air + 1 > py - 0.05)
        )

    def find_place_spots(
        self,
        bx: float,
        by: float,
        bz: float,
        tx: float | None = None,
        ty: float | None = None,
        tz: float | None = None,
        is_bed: bool = False,
        max_spots: int = 5,
    ) -> list[tuple[int, int, int]]:
        fx, fy, fz = math.floor(bx), math.floor(by), math.floor(bz)
        offsets: list[tuple[int, int]] = []
        for dx in range(-2, 3):
            for dz in range(-2, 3):
                if dx == 0 and dz == 0:
                    continue
                offsets.append((dx, dz))
        if tx is not None and tz is not None:
            vx, vz = tx - bx, tz - bz
            vlen = math.hypot(vx, vz) or 1.0
            ux, uz = vx / vlen, vz / vlen
            offsets.sort(
                key=lambda o: (
                    max(abs(o[0]), abs(o[1])),
                    -(o[0] * ux + o[1] * uz) / (math.hypot(o[0], o[1]) or 1.0),
                    abs(o[0]) + abs(o[1]),
                )
            )
        else:
            offsets.sort(key=lambda o: (max(abs(o[0]), abs(o[1])), abs(o[0]) + abs(o[1])))

        cmds: list[str] = []
        for dy in (0, -1, 1):
            gy = fy - 1 + dy
            for dx, dz in offsets:
                gx, gz = fx + dx, fz + dz
                if self._box_overlaps_player(gx, gy + 1, gz, bx, by, bz):
                    continue
                if tx is not None and ty is not None and tz is not None:
                    if self._box_overlaps_player(gx, gy + 1, gz, tx, ty, tz):
                        continue
                if is_bed:
                    rdx = (gx + 0.5) - bx
                    rdz = (gz + 0.5) - bz
                    if abs(rdx) >= abs(rdz):
                        hdx, hdz = (1 if rdx >= 0 else -1), 0
                    else:
                        hdx, hdz = 0, (1 if rdz >= 0 else -1)
                    hx, hz = gx + hdx, gz + hdz
                    if self._box_overlaps_player(hx, gy + 1, hz, bx, by, bz):
                        continue
                    if tx is not None and ty is not None and tz is not None:
                        if self._box_overlaps_player(hx, gy + 1, hz, tx, ty, tz):
                            continue
                    cmds.append(
                        f"execute if block {gx} {gy + 1} {gz} #minecraft:air "
                        f"if block {hx} {gy + 1} {hz} #minecraft:air "
                        f"unless block {gx} {gy} {gz} #minecraft:air "
                        f"unless block {gx} {gy} {gz} minecraft:water "
                        f"unless block {gx} {gy} {gz} minecraft:lava "
                        f"unless block {hx} {gy} {hz} #minecraft:air "
                        f"unless block {hx} {gy} {hz} minecraft:water "
                        f"unless block {hx} {gy} {hz} minecraft:lava"
                    )
                else:
                    cmds.append(
                        f"execute if block {gx} {gy + 1} {gz} #minecraft:air "
                        f"unless block {gx} {gy} {gz} #minecraft:air "
                        f"unless block {gx} {gy} {gz} minecraft:water "
                        f"unless block {gx} {gy} {gz} minecraft:lava"
                    )
        if not cmds:
            return []
        hits = self.rcon.find_matching(cmds, "Test passed", max_hits=max_spots, timeout=6.0)
        spots: list[tuple[int, int, int]] = []
        for hit in hits:
            parts = hit.split()
            try:
                # parts: execute if block <gx> <gy+1> <gz> ...
                spots.append((int(parts[3]), int(parts[4]) - 1, int(parts[5])))
            except Exception:
                continue
        return spots

    def place_block(
        self,
        item_keyword: str | None = None,
        target: str | None = None,
        announce: bool = False,
    ) -> tuple[bool, str]:
        bn = self.bot_name()
        if not self.spawned:
            msg = "Tubuhku belum muncul, tidak bisa menaruh blok."
            if announce:
                self.say(msg)
            return False, msg

        self._pause_movement(5.0)
        with self._action_lock:
            ok_sel, item_name = self.select_hotbar_for_item(item_keyword)
            if not ok_sel:
                if announce:
                    self.say(item_name)
                return False, item_name

            is_bed = item_name.lower().endswith("_bed")
            b_pos = self.get_entity_vec(bn)
            if not b_pos:
                return False, "Gagal membaca posisiku."
            ref = target or self.target_player
            t_pos = self.get_entity_vec(ref) if (ref and ref.lower() != bn.lower()) else None
            spots = self.find_place_spots(
                *b_pos,
                *(t_pos if t_pos else (None, None, None)),
                is_bed=is_bed,
                max_spots=5,
            )
            if not spots:
                if is_bed:
                    msg = "Tidak ada ruang kosong 2 blok yang pas untuk menaruh kasur di dekatku."
                else:
                    msg = "Tidak ada tempat kosong yang pas untuk menaruh blok di dekatku."
                self.add_chat_log("system", msg, kind="system")
                if announce:
                    self.say(msg)
                return False, msg

            last_spot = spots[0]
            try:
                for gx, gy, gz in spots[:4]:
                    last_spot = (gx, gy, gz)
                    self._pause_movement(2.0)
                    self.rcon.cmd(f"player {bn} stop", timeout=2.5)
                    self.rcon.cmd(f"player {bn} look at {gx + 0.5:.2f} {gy + 0.95:.2f} {gz + 0.5:.2f}", timeout=2.5)
                    time.sleep(0.22)
                    self.rcon.cmd(f"player {bn} use once", timeout=3.0)
                    time.sleep(0.32)
                    chk = self.rcon.cmd(f"execute unless block {gx} {gy + 1} {gz} #minecraft:air", timeout=2.5)
                    if "Test passed" in chk:
                        self.held_item, self.inventory = self.get_inventory_summary()
                        self._pause_movement(1.5)
                        msg = f"*menaruh {item_name}* Sudah kupasang di ({gx}, {gy + 1}, {gz})."
                        self.add_chat_log("system", f"{bn} menaruh {item_name} di ({gx}, {gy + 1}, {gz}).", kind="system")
                        if announce:
                            self.say(msg)
                        return True, msg
                self.held_item, self.inventory = self.get_inventory_summary()
                gx, gy, gz = last_spot
                msg = f"Item '{item_name}' tidak bisa ditaruh di sekitar ({gx}, {gy + 1}, {gz}) — mungkin bukan blok atau terhalang."
                self.add_chat_log("system", msg, kind="system")
                if announce:
                    self.say(msg)
                return False, msg
            except Exception as e:
                self.last_error = f"place error: {e}"
                return False, self.last_error

    # ------------------ Auto-Eat, Local Radar & Autonomous Tasks ------------------
    def _maybe_eat(self) -> None:
        if not self.spawned or self.gamemode != "survival" or self._active_task:
            return
        now = time.time()
        if now - self._last_eat_attempt < 12.0:
            return
        need_food = (
            self.food_level is not None
            and (
                self.food_level <= 14
                or (self.health is not None and self.health <= 14.0 and self.food_level < 20)
            )
        )
        if not need_food:
            return
        edibles = (
            "cooked_mutton", "cooked_beef", "cooked_porkchop", "cooked_chicken",
            "cooked_salmon", "cooked_cod", "cooked_rabbit", "bread", "baked_potato",
            "golden_carrot", "golden_apple", "pumpkin_pie", "apple", "carrot",
            "melon_slice", "sweet_berries", "beetroot_soup", "mushroom_stew",
        )
        slots = self.get_inventory_slots()
        food_name = None
        for food in edibles:
            if any(s["name"].lower() == food for s in slots):
                food_name = food
                break
        if not food_name:
            return
        self._last_eat_attempt = now
        if not self._action_lock.acquire(blocking=False):
            return
        bn = self.bot_name()
        try:
            self._pause_movement(2.8)
            ok_sel, _ = self.select_hotbar_for_item(food_name)
            if not ok_sel:
                return
            self.rcon.cmd(f"player {bn} use continuous", timeout=2.5)
            time.sleep(1.85)
            self.rcon.cmd(f"player {bn} stop", timeout=2.5)
            self.add_chat_log("system", f"{bn} makan {food_name}.", kind="system")
        except Exception:
            try:
                self.rcon.cmd(f"player {bn} stop", timeout=2.0)
            except Exception:
                pass
        finally:
            self._action_lock.release()

    @staticmethod
    def _cardinal_dir(dx: float, dz: float) -> str:
        # Minecraft: -Z = north (utara), +Z = south (selatan), +X = east (timur), -X = west (barat)
        if abs(dx) < 0.8 and abs(dz) < 0.8:
            return "sini"
        ang = math.degrees(math.atan2(dx, -dz)) % 360.0
        dirs = ("utara", "timur laut", "timur", "tenggara", "selatan", "barat daya", "barat", "barat laut")
        return dirs[int((ang + 22.5) // 45.0) % 8]

    def scan_surroundings(self, cx: float, cy: float, cz: float) -> str:
        fx, fy, fz = math.floor(cx), math.floor(cy), math.floor(cz)
        # 1. Time of day
        time_label = "siang"
        try:
            tr = self.rcon.cmd("time query daytime", timeout=2.5)
            tm = re.search(r"(\d+)", tr)
            if tm:
                dt = int(tm.group(1)) % 24000
                if dt < 6000:
                    time_label = "pagi"
                elif dt < 12000:
                    time_label = "siang"
                elif dt < 13000:
                    time_label = "sore"
                elif dt < 23000:
                    time_label = "malam"
                else:
                    time_label = "fajar"
        except Exception:
            pass

        # 2. Biome
        biomes = (
            "plains", "sunflower_plains", "forest", "birch_forest", "dark_forest",
            "flower_forest", "taiga", "snowy_taiga", "old_growth_pine_taiga",
            "savanna", "desert", "jungle", "swamp", "mangrove_swamp", "meadow",
            "cherry_grove", "river", "beach", "ocean", "stony_peaks",
            "windswept_hills", "snowy_plains", "dripstone_caves", "lush_caves",
            "deep_dark", "badlands", "nether_wastes", "crimson_forest",
            "warped_forest", "soul_sand_valley", "basalt_deltas", "the_end",
        )
        biome_name = "tidak diketahui"
        bhit = self.rcon.find_first([f"execute if biome {fx} {fy} {fz} minecraft:{b}" for b in biomes], "Test passed", timeout=3.0)
        if bhit:
            biome_name = bhit.split(":")[-1]

        # 3. Nearby entities (Batch 1: presence, Batch 2: nearest Pos/Item)
        entity_specs = [
            ("sheep", "minecraft:sheep", 32),
            ("cow", "minecraft:cow", 32),
            ("pig", "minecraft:pig", 32),
            ("chicken", "minecraft:chicken", 32),
            ("horse", "minecraft:horse", 32),
            ("wolf", "minecraft:wolf", 32),
            ("villager", "minecraft:villager", 32),
            ("iron_golem", "minecraft:iron_golem", 32),
            ("creeper", "minecraft:creeper", 32),
            ("spider", "minecraft:spider", 32),
            ("enderman", "minecraft:enderman", 32),
            ("witch", "minecraft:witch", 32),
            ("pillager", "minecraft:pillager", 32),
            ("undead", "#minecraft:undead", 32),
            ("item", "minecraft:item", 24),
        ]
        chk_cmds = [
            f"execute positioned {cx:.1f} {cy:.1f} {cz:.1f} if entity @e[type={sel},distance=..{rad}]"
            for _, sel, rad in entity_specs
        ]
        chk_res = self.rcon.run_batch(chk_cmds, timeout=4.0)
        present = [entity_specs[i] for i, resp in enumerate(chk_res) if "Test passed" in resp]

        creatures: list[str] = []
        items_found: list[str] = []
        if present:
            q_cmds: list[str] = []
            q_meta: list[tuple[str, str]] = []
            for label, sel, rad in present:
                q_cmds.append(
                    f"execute positioned {cx:.1f} {cy:.1f} {cz:.1f} as @e[type={sel},distance=..{rad},sort=nearest,limit=1] run data get entity @s Pos"
                )
                q_meta.append((label, "pos"))
                if label == "item":
                    q_cmds.append(
                        f"execute positioned {cx:.1f} {cy:.1f} {cz:.1f} as @e[type={sel},distance=..{rad},sort=nearest,limit=1] run data get entity @s Item.id"
                    )
                    q_meta.append((label, "item_id"))
            q_res = self.rcon.run_batch(q_cmds, timeout=4.0)
            pos_map: dict[str, tuple[float, float, float]] = {}
            item_id_name = "item"
            for (label, kind), resp in zip(q_meta, q_res):
                if kind == "pos":
                    mp = RE_POS.search(resp)
                    if mp:
                        pos_map[label] = (float(mp.group(1)), float(mp.group(2)), float(mp.group(3)))
                elif kind == "item_id":
                    mid = re.search(r'"([a-z0-9_.:-]+)"', resp)
                    if mid:
                        item_id_name = mid.group(1).split(":", 1)[-1]
            for label, _, _ in present:
                if label not in pos_map:
                    continue
                ex, ey, ez = pos_map[label]
                dist_i = int(round(math.sqrt((ex - cx) ** 2 + (ey - cy) ** 2 + (ez - cz) ** 2)))
                cdir = self._cardinal_dir(ex - cx, ez - cz)
                if label == "item":
                    items_found.append(f"{item_id_name}({dist_i}b {cdir})")
                else:
                    creatures.append(f"{label}({dist_i}b {cdir})")

        # 4. Sparse notable blocks
        blocks_found: list[str] = []
        log_cmds = [
            f"execute if block {fx + dx} {fy + dy} {fz + dz} #minecraft:logs"
            for dy in (0, 1, 2)
            for dx in range(-10, 11, 2)
            for dz in range(-10, 11, 2)
        ]
        if self.rcon.find_first(log_cmds, "Test passed", timeout=3.0):
            blocks_found.append("pohon/kayu")

        notable_specs = [
            ("kasur", "#minecraft:beds"),
            ("crafting_table", "minecraft:crafting_table"),
            ("peti", "minecraft:chest"),
            ("tungku", "minecraft:furnace"),
        ]
        for b_label, b_expr in notable_specs:
            b_cmds = [
                f"execute if block {fx + dx} {fy + dy} {fz + dz} {b_expr}"
                for dy in (0, 1)
                for dx in range(-5, 6, 2)
                for dz in range(-5, 6, 2)
            ]
            if self.rcon.find_first(b_cmds, "Test passed", timeout=2.5):
                blocks_found.append(b_label)

        parts = [
            f"waktu={time_label}",
            f"bioma={biome_name}",
            f"makhluk=[{', '.join(creatures) if creatures else 'sepi'}]",
            f"item_jatuh=[{', '.join(items_found) if items_found else 'tidak ada'}]",
            f"blok_dekat=[{', '.join(blocks_found) if blocks_found else '-'}]",
        ]
        return ", ".join(parts)

    def cancel_task(self, silent: bool = True) -> bool:
        if self._task_thread is not None and threading.current_thread() is self._task_thread:
            return False
        had = bool(self._active_task) or bool(self._task_thread and self._task_thread.is_alive())
        if not had:
            return False
        self._task_cancel.set()
        bn = self.bot_name()
        try:
            self.rcon.cmd(f"player {bn} stop", timeout=2.5)
        except Exception:
            pass
        if self._task_thread and self._task_thread.is_alive() and threading.current_thread() is not self._task_thread:
            self._task_thread.join(timeout=1.5)
        self._active_task = ""
        self._task_cancel.clear()
        if not silent:
            self.add_chat_log("system", f"Tugas mandiri {bn} dihentikan.", kind="system")
        return True

    def _walk_toward(self, tx: float, ty: float, tz: float, stop_dist: float = 2.5, max_seconds: float = 10.0) -> bool:
        bn = self.bot_name()
        deadline = time.time() + max_seconds
        prev_xz: tuple[float, float] | None = None
        stuck_ticks = 0
        strafe_flip = False
        try:
            while time.time() < deadline and not self._task_cancel.is_set() and not self.stop_event.is_set():
                if not self.spawned:
                    return False
                if self.health is not None and self.health <= 5.0:
                    return False
                b_pos = self.get_entity_vec(bn)
                if not b_pos:
                    return False
                dx = tx - b_pos[0]
                dy = ty - b_pos[1]
                dz = tz - b_pos[2]
                dist = math.sqrt(dx * dx + dy * dy + dz * dz)
                hdist = math.hypot(dx, dz)
                if dist <= stop_dist:
                    return True
                self.rcon.cmd(f"player {bn} look at {tx:.2f} {b_pos[1] + 1.4:.2f} {tz:.2f}", timeout=2.5)
                self.rcon.cmd(f"player {bn} move forward", timeout=2.0)
                if hdist > 6.5:
                    self.rcon.cmd(f"player {bn} sprint", timeout=2.0)
                else:
                    self.rcon.cmd(f"player {bn} unsprint", timeout=2.0)

                cur_xz = (b_pos[0], b_pos[2])
                moved = math.hypot(cur_xz[0] - prev_xz[0], cur_xz[1] - prev_xz[1]) if prev_xz else 1.0
                if dy > 0.5 or moved < 0.18:
                    self.rcon.cmd(f"player {bn} jump once", timeout=2.0)
                if prev_xz and moved < 0.25:
                    stuck_ticks += 1
                    if stuck_ticks == 3:
                        strafe_flip = not strafe_flip
                        sdir = "left" if strafe_flip else "right"
                        self.rcon.cmd(f"player {bn} move {sdir}", timeout=2.0)
                        self.rcon.cmd(f"player {bn} jump once", timeout=2.0)
                        time.sleep(0.45)
                        self.rcon.cmd(f"player {bn} move forward", timeout=2.0)
                    elif stuck_ticks >= 7:
                        return False
                else:
                    stuck_ticks = 0
                prev_xz = cur_xz
                time.sleep(0.35)
            return False
        except Exception:
            return False
        finally:
            try:
                self.rcon.cmd(f"player {bn} stop", timeout=2.0)
            except Exception:
                pass

    def _find_nearest_entity_pos(self, selector: str, cx: float, cy: float, cz: float) -> tuple[float, float, float] | None:
        try:
            resp = self.rcon.cmd(
                f"execute positioned {cx:.1f} {cy:.1f} {cz:.1f} as {selector} run data get entity @s Pos",
                timeout=3.0,
            )
            m = RE_POS.search(resp)
            if m:
                return (float(m.group(1)), float(m.group(2)), float(m.group(3)))
        except Exception:
            pass
        return None

    def _pickup_nearby_items(self, radius: float = 16.0, max_seconds: float = 12.0) -> int:
        bn = self.bot_name()
        deadline = time.time() + max_seconds
        visits = 0
        while time.time() < deadline and not self._task_cancel.is_set() and not self.stop_event.is_set():
            b_pos = self.get_entity_vec(bn)
            if not b_pos:
                break
            ipos = self._find_nearest_entity_pos(f"@e[type=minecraft:item,distance=..{int(radius)},sort=nearest,limit=1]", *b_pos)
            if not ipos:
                break
            reached = self._walk_toward(ipos[0], ipos[1], ipos[2], stop_dist=1.2, max_seconds=min(5.0, max(1.5, deadline - time.time())))
            visits += 1
            time.sleep(0.25)
            if not reached and visits >= 4:
                break
        return visits

    def _count_inventory_matching(self, keywords: tuple[str, ...]) -> int:
        total = 0
        for s in self.get_inventory_slots():
            low = s["name"].lower()
            if any(k in low for k in keywords):
                total += int(s["count"])
        return total

    def _find_best_tool(self, suffixes: tuple[str, ...], allowed_tiers: tuple[str, ...] | None = None) -> str | None:
        tier_rank = {"netherite": 5, "diamond": 4, "iron": 3, "stone": 2, "golden": 1, "wooden": 0}
        best: tuple[int, str] | None = None
        for s in self.get_inventory_slots():
            low = s["name"].lower()
            if not any(low.endswith(suf) for suf in suffixes):
                continue
            tier = low.split("_", 1)[0]
            if allowed_tiers and tier not in allowed_tiers:
                continue
            score = tier_rank.get(tier, 1)
            if best is None or score > best[0]:
                best = (score, s["name"])
        return best[1] if best else None

    def _find_nearest_block(
        self,
        block_expr: str,
        cx: float,
        cy: float,
        cz: float,
        radius: int = 14,
        require_exposed: bool = False,
    ) -> tuple[int, int, int] | None:
        fx, fy, fz = math.floor(cx), math.floor(cy), math.floor(cz)
        cmds: list[str] = []
        step = 1 if radius <= 12 else 1
        for r in range(1, radius + 1, step):
            for dy in (0, 1, 2, -1):
                y = fy + dy
                for dx in range(-r, r + 1):
                    for dz in range(-r, r + 1):
                        if max(abs(dx), abs(dz)) != r:
                            continue
                        cmds.append(f"execute if block {fx + dx} {y} {fz + dz} {block_expr}")
            if len(cmds) >= 180 or r == radius:
                if not require_exposed:
                    hit = self.rcon.find_first(cmds, "Test passed", timeout=4.0)
                    if hit:
                        parts = hit.split()
                        return (int(parts[3]), int(parts[4]), int(parts[5]))
                else:
                    hits = self.rcon.find_matching(cmds, "Test passed", max_hits=12, timeout=4.0)
                    for hit in hits:
                        parts = hit.split()
                        bx, by, bz = int(parts[3]), int(parts[4]), int(parts[5])
                        adj_cmds = [
                            f"execute if block {bx} {by + 1} {bz} #minecraft:air",
                            f"execute if block {bx + 1} {by} {bz} #minecraft:air",
                            f"execute if block {bx - 1} {by} {bz} #minecraft:air",
                            f"execute if block {bx} {by} {bz + 1} #minecraft:air",
                            f"execute if block {bx} {by} {bz - 1} #minecraft:air",
                        ]
                        if self.rcon.find_first(adj_cmds, "Test passed", timeout=2.5):
                            return (bx, by, bz)
                cmds.clear()
        return None

    def _mine_block_at(self, lx: int, ly: int, lz: int, max_seconds: float = 5.0) -> bool:
        bn = self.bot_name()
        reached = self._walk_toward(lx + 0.5, ly, lz + 0.5, stop_dist=3.2, max_seconds=8.0)
        if not reached:
            b_pos = self.get_entity_vec(bn)
            if not b_pos or math.sqrt((lx + 0.5 - b_pos[0]) ** 2 + (ly + 0.5 - b_pos[1]) ** 2 + (lz + 0.5 - b_pos[2]) ** 2) > 4.2:
                return False
        try:
            self.rcon.cmd(f"player {bn} stop", timeout=2.0)
            self.rcon.cmd(f"player {bn} look at {lx + 0.5:.2f} {ly + 0.5:.2f} {lz + 0.5:.2f}", timeout=2.5)
            time.sleep(0.15)
            self.rcon.cmd(f"player {bn} attack continuous", timeout=2.5)
            deadline = time.time() + max_seconds
            while time.time() < deadline and not self._task_cancel.is_set() and not self.stop_event.is_set():
                time.sleep(0.25)
                chk = self.rcon.cmd(f"execute if block {lx} {ly} {lz} #minecraft:air", timeout=2.5)
                if "Test passed" in chk:
                    return True
            return False
        except Exception:
            return False
        finally:
            try:
                self.rcon.cmd(f"player {bn} stop", timeout=2.0)
            except Exception:
                pass

    @staticmethod
    def _parse_gather_arg(arg: str | None) -> tuple[str, int]:
        if not arg:
            return ("wool", 0)
        raw = arg.strip()
        if ":" in raw:
            res_part, cnt_part = raw.split(":", 1)
            cnt = int(cnt_part.strip()) if cnt_part.strip().isdigit() else 0
            return (res_part.strip(), cnt)
        m = re.match(r"^(.*?)\s+(\d+)$", raw)
        if m:
            return (m.group(1).strip(), int(m.group(2)))
        return (raw, 0)

    @staticmethod
    def _normalize_gather_resource(resource: str) -> str:
        r = re.sub(r"\s+", "_", resource.strip().lower())
        mapping = {
            "wool": "wool", "wol": "wool", "domba": "wool", "sheep": "wool",
            "wood": "wood", "kayu": "wood", "log": "wood", "pohon": "wood", "batang": "wood",
            "stone": "stone", "batu": "stone", "cobblestone": "stone", "cobble": "stone",
            "coal": "coal", "batu_bara": "coal", "batubara": "coal", "arang": "coal",
            "iron": "iron", "besi": "iron",
            "copper": "copper", "tembaga": "copper",
            "gold": "gold", "emas": "gold",
            "diamond": "diamond", "berlian": "diamond",
            "dirt": "dirt", "tanah": "dirt",
            "sand": "sand", "pasir": "sand",
            "food": "food", "makanan": "food", "daging": "food", "meat": "food",
            "cow": "food", "sapi": "food", "pig": "food", "babi": "food", "chicken": "food", "ayam": "food",
        }
        return mapping.get(r, r)

    def _validate_gather_task(self, resource: str, count: int) -> tuple[bool, str, int, str]:
        res = self._normalize_gather_resource(resource)
        pick_reqs: dict[str, tuple[str, ...]] = {
            "stone": ("wooden", "golden", "stone", "iron", "diamond", "netherite"),
            "coal": ("wooden", "golden", "stone", "iron", "diamond", "netherite"),
            "copper": ("stone", "iron", "diamond", "netherite"),
            "iron": ("stone", "iron", "diamond", "netherite"),
            "gold": ("iron", "diamond", "netherite"),
            "diamond": ("iron", "diamond", "netherite"),
        }
        if res not in {"wool", "wood", "stone", "coal", "iron", "copper", "gold", "diamond", "dirt", "sand", "food"}:
            return False, "", 0, f"Aku belum tahu cara mengumpulkan '{resource}'. Yang didukung: wool, wood, stone, coal, iron, copper, gold, diamond, dirt, sand, food."
        if res in pick_reqs:
            tool = self._find_best_tool(("_pickaxe",), allowed_tiers=pick_reqs[res])
            if not tool:
                min_tier = "kayu" if res in {"stone", "coal"} else ("batu" if res in {"copper", "iron"} else "besi")
                return False, "", 0, f"Untuk menambang {res}, aku butuh minimal pickaxe {min_tier} di inventarisku dulu."
        default_counts = {
            "wool": 3, "wood": 6, "stone": 6, "coal": 4, "iron": 4,
            "copper": 4, "gold": 4, "diamond": 2, "dirt": 8, "sand": 8, "food": 4,
        }
        target_count = count if count > 0 else default_counts[res]
        max_cap = 16 if res == "wool" else 32
        target_count = max(1, min(max_cap, target_count))
        return True, res, target_count, ""

    def start_task(
        self,
        task_kind: str,
        resource: str = "",
        count: int = 0,
        requester: str | None = None,
    ) -> tuple[bool, str]:
        bn = self.bot_name()
        self.cancel_task(silent=True)
        if not self.spawned:
            self.spawn_bot(target=requester, announce=False)
        req = requester or self.target_player

        kind = task_kind.lower().strip()
        if kind == "gather":
            ok_v, res, target_count, err_v = self._validate_gather_task(resource, count)
            if not ok_v:
                return False, err_v
            label = f"gather:{res}:{target_count}"
        elif kind == "pickup":
            res = ""
            target_count = 0
            label = "pickup"
        elif kind == "roam":
            res = ""
            target_count = 0
            label = "roam"
        else:
            return False, f"Tugas '{task_kind}' tidak dikenal."

        self._task_cancel.clear()
        self._active_task = label
        self.add_chat_log("system", f"{bn} mulai tugas mandiri: {label}.", kind="system")
        self._task_thread = threading.Thread(
            target=self._run_task,
            args=(kind, res, target_count, req),
            name=f"elaine-task-{kind}",
            daemon=True,
        )
        self._task_thread.start()
        return True, label

    # ------------------ Chest / Barrel Access & Survival Crafting ------------------
    def _find_nearby_containers(self, cx: float, cy: float, cz: float, radius: int = 14) -> list[tuple[int, int, int]]:
        fx, fy, fz = math.floor(cx), math.floor(cy), math.floor(cz)
        cmds: list[str] = []
        for r in range(1, radius + 1):
            for dy in (0, 1, -1, 2):
                y = fy + dy
                for dx in range(-r, r + 1):
                    for dz in range(-r, r + 1):
                        if max(abs(dx), abs(dz)) != r:
                            continue
                        x, z = fx + dx, fz + dz
                        cmds.append(f"execute if block {x} {y} {z} minecraft:chest")
                        cmds.append(f"execute if block {x} {y} {z} minecraft:trapped_chest")
                        cmds.append(f"execute if block {x} {y} {z} minecraft:barrel")
            if len(cmds) >= 240 or r == radius:
                hit = self.rcon.find_first(cmds, "Test passed", timeout=4.0)
                if hit:
                    parts = hit.split()
                    p0 = (int(parts[3]), int(parts[4]), int(parts[5]))
                    btype = parts[6]
                    result = [p0]
                    if btype in {"minecraft:chest", "minecraft:trapped_chest"}:
                        for ndx, ndz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                            nx, ny, nz = p0[0] + ndx, p0[1], p0[2] + ndz
                            chk = self.rcon.cmd(f"execute if block {nx} {ny} {nz} {btype}", timeout=2.0)
                            if "Test passed" in chk:
                                result.append((nx, ny, nz))
                                break
                    return result
                cmds.clear()
        return []

    def _read_container_slots(self, pos: tuple[int, int, int]) -> list[dict[str, Any]]:
        x, y, z = pos
        slots: list[dict[str, Any]] = []
        try:
            raw = self.rcon.cmd(f"data get block {x} {y} {z} Items", timeout=3.0)
            for blk in _split_top_level_compounds(raw):
                ms = re.search(r"Slot:\s*(-?\d+)b", blk)
                mi = re.search(r'id:\s*"([a-z0-9_.:-]+)"', blk)
                mc = re.search(r"(?:count|Count):\s*(\d+)", blk)
                if mi and ms:
                    full_id = mi.group(1)
                    slots.append({
                        "pos": pos,
                        "slot": int(ms.group(1)),
                        "id": full_id,
                        "name": full_id.split(":", 1)[-1],
                        "count": int(mc.group(1)) if mc else 1,
                        "has_components": ("components:" in blk or "tag:" in blk),
                    })
        except Exception:
            pass
        return slots

    @staticmethod
    def _find_free_player_slot_ref(occupied: set[int]) -> tuple[int, str] | None:
        for s in range(0, 9):
            if s not in occupied:
                return (s, f"hotbar.{s}")
        for s in range(9, 36):
            if s not in occupied:
                return (s, f"inventory.{s - 9}")
        return None

    def _walk_to_block_if_needed(self, bx: int, by: int, bz: int, max_dist: float = 4.2) -> None:
        bn = self.bot_name()
        b_pos = self.get_entity_vec(bn)
        if not b_pos:
            return
        dist = math.sqrt((bx + 0.5 - b_pos[0]) ** 2 + (by + 0.5 - b_pos[1]) ** 2 + (bz + 0.5 - b_pos[2]) ** 2)
        if dist > max_dist:
            self._walk_toward(bx + 0.5, by, bz + 0.5, stop_dist=3.2, max_seconds=8.0)
        try:
            self.rcon.cmd(f"player {bn} stop", timeout=2.0)
            self.rcon.cmd(f"player {bn} look at {bx + 0.5:.2f} {by + 0.65:.2f} {bz + 0.5:.2f}", timeout=2.5)
            time.sleep(0.15)
        except Exception:
            pass

    def chest_list(self, target: str | None = None, announce: bool = True) -> tuple[bool, str]:
        bn = self.bot_name()
        ref = target or self.target_player
        center = self.get_entity_vec(bn) if self.spawned else self.get_entity_vec(ref)
        if not center:
            msg = "Gagal membaca posisi untuk mencari peti."
            if announce:
                self.say(msg)
            return False, msg
        containers = self._find_nearby_containers(*center, radius=14)
        if not containers and self.spawned and ref and ref.lower() != bn.lower():
            tp = self.get_entity_vec(ref)
            if tp:
                containers = self._find_nearby_containers(*tp, radius=14)
        if not containers:
            msg = "Tidak ada peti atau barrel dalam jarak 14 blok di dekatku."
            if announce:
                self.say(msg)
            return False, msg

        if self.spawned:
            self._pause_movement(5.0)
            with self._action_lock:
                self._walk_to_block_if_needed(*containers[0], max_dist=4.5)
                all_items: list[dict[str, Any]] = []
                for cpos in containers:
                    all_items.extend(self._read_container_slots(cpos))
        else:
            all_items = []
            for cpos in containers:
                all_items.extend(self._read_container_slots(cpos))

        cx, cy, cz = containers[0]
        if not all_items:
            msg = f"Peti di ({cx}, {cy}, {cz}) kosong."
        else:
            totals: dict[str, int] = {}
            for it in all_items:
                totals[it["name"]] = totals.get(it["name"], 0) + it["count"]
            parts = [f"{k} x{v}" if v > 1 else k for k, v in totals.items()]
            summary = ", ".join(parts)
            if len(summary) > 280:
                summary = summary[:277].rstrip() + "..."
            msg = f"Isi peti di ({cx}, {cy}, {cz}): {summary}."
        self.add_chat_log("system", msg, kind="system")
        if announce:
            self.say(msg)
        return True, msg

    def chest_take(
        self,
        item_keyword: str,
        count: int = 0,
        target: str | None = None,
        announce: bool = True,
    ) -> tuple[bool, str]:
        bn = self.bot_name()
        self.cancel_task(silent=True)
        if not self.spawned:
            self.spawn_bot(target=target, announce=False)
        if not item_keyword or not item_keyword.strip():
            msg = "Sebutkan nama barang yang ingin diambil dari peti."
            if announce:
                self.say(msg)
            return False, msg

        self._pause_movement(12.0)
        with self._action_lock:
            b_pos = self.get_entity_vec(bn)
            if not b_pos:
                return False, "Gagal membaca posisiku."
            containers = self._find_nearby_containers(*b_pos, radius=14)
            if not containers:
                msg = "Tidak ada peti atau barrel dalam jarak 14 blok di dekatku."
                if announce:
                    self.say(msg)
                return False, msg

            self._walk_to_block_if_needed(*containers[0], max_dist=3.6)
            kw = self._normalize_item_keyword(item_keyword)
            all_slots: list[dict[str, Any]] = []
            for cpos in containers:
                all_slots.extend(self._read_container_slots(cpos))

            exact = [s for s in all_slots if s["name"].lower() == kw]
            matches = exact if exact else [s for s in all_slots if kw in s["name"].lower()]
            if not matches:
                msg = f"Aku tidak menemukan '{item_keyword}' di peti dekat sini."
                self.add_chat_log("system", msg, kind="system")
                if announce:
                    self.say(msg)
                return False, msg

            occupied = {s["slot"] for s in self.get_inventory_slots()}
            remaining = count if count > 0 else 0
            taken_total = 0
            taken_name = matches[0]["name"]
            inv_full = False

            for entry in matches:
                x, y, z = entry["pos"]
                c_slot = entry["slot"]
                c_count = entry["count"]
                full_id = entry["id"]
                if count > 0 and remaining <= 0:
                    break
                if count > 0 and c_count > remaining and not entry["has_components"]:
                    leftover = c_count - remaining
                    self.rcon.cmd(f"item replace block {x} {y} {z} container.{c_slot} with {full_id} {leftover}", timeout=2.5)
                    self.rcon.cmd(f"give {bn} {full_id} {remaining}", timeout=2.5)
                    taken_total += remaining
                    remaining = 0
                    break
                free = self._find_free_player_slot_ref(occupied)
                if not free:
                    inv_full = True
                    break
                dst_idx, dst_ref = free
                self.rcon.cmd(f"item replace entity {bn} {dst_ref} from block {x} {y} {z} container.{c_slot}", timeout=2.5)
                self.rcon.cmd(f"item replace block {x} {y} {z} container.{c_slot} with minecraft:air", timeout=2.5)
                occupied.add(dst_idx)
                taken_total += c_count
                if count > 0:
                    remaining -= c_count
                else:
                    # Without explicit count, take the first matching stack
                    break

            self.held_item, self.inventory = self.get_inventory_summary()
            if taken_total <= 0:
                msg = "Tasku sudah penuh, tidak bisa mengambil barang dari peti." if inv_full else f"Gagal mengambil '{item_keyword}' dari peti."
                if announce:
                    self.say(msg)
                return False, msg
            suffix = " (tas penuh, sisanya masih di peti)" if inv_full else ""
            msg = f"*mengambil dari peti* Sudah kuambil {taken_name} x{taken_total} dari peti{suffix}."
            self.add_chat_log("system", msg, kind="system")
            if announce:
                self.say(msg)
            return True, msg

    def chest_put(
        self,
        item_keyword: str | None = None,
        target: str | None = None,
        announce: bool = True,
    ) -> tuple[bool, str]:
        bn = self.bot_name()
        self.cancel_task(silent=True)
        if not self.spawned:
            self.spawn_bot(target=target, announce=False)

        self._pause_movement(12.0)
        with self._action_lock:
            b_pos = self.get_entity_vec(bn)
            if not b_pos:
                return False, "Gagal membaca posisiku."
            containers = self._find_nearby_containers(*b_pos, radius=14)
            if not containers:
                msg = "Tidak ada peti atau barrel dalam jarak 14 blok di dekatku."
                if announce:
                    self.say(msg)
                return False, msg

            self._walk_to_block_if_needed(*containers[0], max_dist=3.6)
            inv_slots = [s for s in self.get_inventory_slots() if 0 <= s["slot"] <= 35]
            arg = (item_keyword or "").strip().lower()
            if arg in {"all", "semua"}:
                to_store = inv_slots
            elif arg:
                kw = self._normalize_item_keyword(arg)
                exact = [s for s in inv_slots if s["name"].lower() == kw]
                to_store = exact if exact else [s for s in inv_slots if kw in s["name"].lower()]
            else:
                sel_raw = self.rcon.cmd(f"data get entity {bn} SelectedItemSlot", timeout=2.0)
                msel = re.search(r"entity data:\s*(\d+)", sel_raw)
                sel_idx = int(msel.group(1)) if msel else 0
                to_store = [s for s in inv_slots if s["slot"] == sel_idx]

            if not to_store:
                msg = f"Aku tidak punya '{item_keyword}' di tas untuk disimpan." if arg else "Tanganku sedang kosong, tidak ada yang disimpan."
                if announce:
                    self.say(msg)
                return False, msg

            free_cslots: list[tuple[tuple[int, int, int], int]] = []
            for cpos in containers:
                used = {s["slot"] for s in self._read_container_slots(cpos)}
                for cs in range(27):
                    if cs not in used:
                        free_cslots.append((cpos, cs))

            if not free_cslots:
                msg = "Petinya sudah penuh, tidak ada slot kosong."
                if announce:
                    self.say(msg)
                return False, msg

            stored_names: list[str] = []
            for pslot in to_store:
                if not free_cslots:
                    break
                cpos, c_idx = free_cslots.pop(0)
                cx, cy, cz = cpos
                src_idx = pslot["slot"]
                src_ref = f"hotbar.{src_idx}" if src_idx < 9 else f"inventory.{src_idx - 9}"
                self.rcon.cmd(f"item replace block {cx} {cy} {cz} container.{c_idx} from entity {bn} {src_ref}", timeout=2.5)
                self.rcon.cmd(f"item replace entity {bn} {src_ref} with minecraft:air", timeout=2.5)
                stored_names.append(f"{pslot['name']} x{pslot['count']}" if pslot["count"] > 1 else pslot["name"])

            self.held_item, self.inventory = self.get_inventory_summary()
            summary = ", ".join(stored_names[:6]) + ("..." if len(stored_names) > 6 else "")
            msg = f"*menyimpan ke peti* Sudah kusimpan: {summary}."
            self.add_chat_log("system", msg, kind="system")
            if announce:
                self.say(msg)
            return True, msg

    def _plan_craft_chain(
        self,
        recipe_name: str,
        craft_runs: int,
        inv_counts: dict[str, int],
        depth: int = 0,
    ) -> tuple[bool, list[tuple[str, list[tuple[str, int]], str, int]], str]:
        if recipe_name not in CRAFT_RECIPES:
            return False, [], f"Resep '{recipe_name}' belum ada di daftar crafting-ku."
        out_id, out_count, _, ingredients = CRAFT_RECIPES[recipe_name]
        sim = dict(inv_counts)
        steps: list[tuple[str, list[tuple[str, int]], str, int]] = []
        clears: list[tuple[str, int]] = []

        sub_map = {
            "@planks": ("planks", 4),
            "minecraft:stick": ("stick", 4),
            "minecraft:paper": ("paper", 3),
            "minecraft:book": ("book", 1),
            "minecraft:torch": ("torch", 4),
            "minecraft:iron_block": ("iron_block", 1),
        }

        consumed_log_wood = ""
        for req_key, per_run in ingredients:
            need = per_run * craft_runs
            avail = sum(v for k, v in sim.items() if v > 0 and _item_matches_req(k, req_key))
            if avail < need and depth < 2 and req_key in sub_map:
                sub_name, sub_yield = sub_map[req_key]
                sub_runs = math.ceil((need - avail) / sub_yield)
                ok_sub, sub_steps, err_sub = self._plan_craft_chain(sub_name, sub_runs, sim, depth=depth + 1)
                if not ok_sub:
                    return False, [], err_sub
                for st in sub_steps:
                    steps.append(st)
                    for ck, cq in st[1]:
                        sim[ck] = sim.get(ck, 0) - cq
                        if sim[ck] <= 0:
                            sim.pop(ck, None)
                    sim[st[2]] = sim.get(st[2], 0) + st[3]
                avail = sum(v for k, v in sim.items() if v > 0 and _item_matches_req(k, req_key))

            if avail < need:
                label = req_key.lstrip("@").split(":", 1)[-1]
                return False, [], f"Bahan kurang untuk membuat {recipe_name}: butuh {need - avail} {label} lagi."

            left = need
            for k in sorted(list(sim.keys())):
                if left <= 0:
                    break
                if sim[k] > 0 and _item_matches_req(k, req_key):
                    take = min(sim[k], left)
                    sim[k] -= take
                    if sim[k] <= 0:
                        sim.pop(k, None)
                    clears.append((k, take))
                    if recipe_name == "planks" and not consumed_log_wood:
                        short_log = k.split(":", 1)[-1]
                        for suf in ("_log", "_stem", "_wood"):
                            if short_log.endswith(suf):
                                consumed_log_wood = short_log[: -len(suf)]
                                break
                    left -= take

        final_out_id = out_id
        if recipe_name == "planks" and consumed_log_wood:
            candidate = f"minecraft:{consumed_log_wood}_planks"
            if consumed_log_wood in {"oak", "spruce", "birch", "jungle", "acacia", "dark_oak", "mangrove", "cherry", "crimson", "warped"}:
                final_out_id = candidate

        steps.append((recipe_name, clears, final_out_id, out_count * craft_runs))
        return True, steps, ""

    def craft_item(
        self,
        item_keyword: str,
        count: int = 1,
        target: str | None = None,
        announce: bool = True,
    ) -> tuple[bool, str]:
        bn = self.bot_name()
        self.cancel_task(silent=True)
        if not self.spawned:
            self.spawn_bot(target=target, announce=False)
        raw_kw = re.sub(r"\s+", "_", (item_keyword or "").strip().lower())
        recipe_name = CRAFT_ALIASES.get(raw_kw, raw_kw)
        if recipe_name not in CRAFT_RECIPES:
            msg = f"Resep '{item_keyword}' belum ada di daftar crafting-ku."
            if announce:
                self.say(msg)
            return False, msg

        out_id, out_count, needs_table, _ = CRAFT_RECIPES[recipe_name]
        req_count = max(1, min(64, int(count) if count and count > 0 else 1))
        craft_runs = max(1, math.ceil(req_count / out_count))

        self._pause_movement(12.0)
        with self._action_lock:
            inv_counts: dict[str, int] = {}
            for s in self.get_inventory_slots():
                inv_counts[s["id"]] = inv_counts.get(s["id"], 0) + s["count"]

            ok_plan, steps, err_plan = self._plan_craft_chain(recipe_name, craft_runs, inv_counts)
            if not ok_plan:
                self.add_chat_log("system", err_plan, kind="system")
                if announce:
                    self.say(err_plan)
                return False, err_plan

            uses_table = needs_table or any(CRAFT_RECIPES[st[0]][2] for st in steps)
            if uses_table:
                b_pos = self.get_entity_vec(bn)
                if not b_pos:
                    return False, "Gagal membaca posisiku."
                tbl = self._find_nearest_block("minecraft:crafting_table", *b_pos, radius=16, require_exposed=False)
                if not tbl:
                    has_tbl = any(s["id"] == "minecraft:crafting_table" for s in self.get_inventory_slots())
                    if has_tbl:
                        ok_pl, _ = self.place_block(item_keyword="crafting_table", target=target, announce=False)
                        if ok_pl:
                            time.sleep(0.3)
                            b_pos2 = self.get_entity_vec(bn) or b_pos
                            tbl = self._find_nearest_block("minecraft:crafting_table", *b_pos2, radius=6, require_exposed=False)
                    if not tbl:
                        hint = " Gagal menaruh crafting table dari tasku." if has_tbl else ""
                        msg = f"Resep '{recipe_name}' butuh crafting table, tapi tidak ada dalam jarak 16 blok.{hint}"
                        self.add_chat_log("system", msg, kind="system")
                        if announce:
                            self.say(msg)
                        return False, msg
                self._walk_to_block_if_needed(*tbl, max_dist=3.6)

            for _, clears_list, step_out_id, step_out_qty in steps:
                for cid, cqty in clears_list:
                    self.rcon.cmd(f"clear {bn} {cid} {cqty}", timeout=2.5)
                self.rcon.cmd(f"give {bn} {step_out_id} {step_out_qty}", timeout=2.5)

            self.held_item, self.inventory = self.get_inventory_summary()
            final_id = steps[-1][2].split(":", 1)[-1]
            final_qty = steps[-1][3]
            via = "di meja craft" if uses_table else "dari tangan"
            msg = f"*merakit {via}* Sudah kubuatkan {final_id} x{final_qty}."
            self.add_chat_log("system", msg, kind="system")
            if announce:
                self.say(msg)
            return True, msg

    def _return_to_requester(self, req: str | None) -> None:
        if not req or not self.spawned or self._task_cancel.is_set():
            return
        t_pos = self.get_entity_vec(req)
        b_pos = self.get_entity_vec(self.bot_name())
        if not t_pos or not b_pos:
            return
        dist = math.sqrt((t_pos[0] - b_pos[0]) ** 2 + (t_pos[1] - b_pos[1]) ** 2 + (t_pos[2] - b_pos[2]) ** 2)
        if dist > 30.0:
            try:
                self.rcon.cmd(f"execute at {req} run tp {self.bot_name()} ~1.5 ~ ~1.5", timeout=3.0)
            except Exception:
                pass
        elif dist > 3.5:
            self._walk_toward(t_pos[0], t_pos[1], t_pos[2], stop_dist=2.8, max_seconds=8.0)

    def _exec_long_task(
        self,
        kind: str,
        res: str,
        target_count: int,
        req: str | None,
        announce: bool = True,
        return_home: bool = True,
    ) -> tuple[bool, str]:
        bn = self.bot_name()
        start_time = time.time()
        if kind == "pickup":
            before_tot: dict[str, int] = {}
            for s in self.get_inventory_slots():
                before_tot[s["name"]] = before_tot.get(s["name"], 0) + s["count"]
            self._pickup_nearby_items(radius=24.0, max_seconds=35.0)
            after_tot: dict[str, int] = {}
            for s in self.get_inventory_slots():
                after_tot[s["name"]] = after_tot.get(s["name"], 0) + s["count"]
            gained = [f"{k} x{v - before_tot.get(k, 0)}" for k, v in after_tot.items() if v > before_tot.get(k, 0)]
            if return_home:
                self._return_to_requester(req)
            if self._task_cancel.is_set():
                msg = "*mengangguk* Baik, aku berhenti memungut barang."
                ok = False
            elif gained:
                msg = f"*merapikan tas* Sudah kupungut: {', '.join(gained)}."
                ok = True
            else:
                msg = "Tidak ada item jatuh yang bisa kupungut di sekitar sini."
                ok = True
            if announce:
                self.say(msg)
            return ok, msg

        if kind == "roam":
            b0 = self.get_entity_vec(bn)
            if not b0:
                msg = "Aku gagal membaca posisiku untuk menjelajah."
                if announce:
                    self.say(msg)
                return False, msg
            findings: list[str] = []
            angles = (0.0, 2.1, 4.2)
            for ang in angles:
                if self._task_cancel.is_set() or (self.health is not None and self.health <= 5.0):
                    break
                dist = 14.0
                wx, wz = b0[0] + math.cos(ang) * dist, b0[2] + math.sin(ang) * dist
                self._walk_toward(wx, b0[1], wz, stop_dist=3.0, max_seconds=10.0)
                self._pickup_nearby_items(radius=8.0, max_seconds=4.0)
                wp = self.get_entity_vec(bn)
                if wp:
                    summary = self.scan_surroundings(*wp)
                    m_cr = re.search(r"makhluk=\[([^\]]+)\]", summary)
                    if m_cr and m_cr.group(1) != "sepi":
                        findings.append(m_cr.group(1))
            if return_home:
                self._return_to_requester(req)
            if self._task_cancel.is_set():
                msg = "*mengangguk* Baik, aku hentikan patroli dan kembali ke sini."
                ok = False
            elif findings:
                uniq = ", ".join(dict.fromkeys(findings))[:180]
                msg = f"*kembali melapor* Aku sudah memantau sekitar. Yang kulihat: {uniq}."
                ok = True
            else:
                msg = "*kembali melapor* Area sekitar terpantau tenang dan tidak ada barang jatuh."
                ok = True
            if announce:
                self.say(msg)
            return ok, msg

        # kind == "gather"
        kw_map: dict[str, tuple[str, ...]] = {
            "wool": ("wool",),
            "wood": ("_log", "_stem"),
            "stone": ("cobblestone", "cobbled_deepslate", "stone"),
            "coal": ("coal",),
            "iron": ("raw_iron", "iron_ore"),
            "copper": ("raw_copper", "copper_ore"),
            "gold": ("raw_gold", "gold_ore"),
            "diamond": ("diamond",),
            "dirt": ("dirt",),
            "sand": ("sand",),
            "food": ("beef", "porkchop", "chicken", "mutton", "rabbit"),
        }
        kws = kw_map[res]
        start_cnt = self._count_inventory_matching(kws)
        deadline = start_time + 90.0
        roam_hops = 0

        while time.time() < deadline and not self._task_cancel.is_set() and not self.stop_event.is_set():
            if not self.spawned:
                break
            if self.health is not None and self.health <= 5.0:
                self.say("*menahan napas* HP-ku sudah menipis, aku mundur dan kembali dulu.")
                break
            gained = self._count_inventory_matching(kws) - start_cnt
            if gained >= target_count:
                break

            b_pos = self.get_entity_vec(bn)
            if not b_pos:
                break

            if res == "wool":
                has_shears = bool(self._find_best_tool(("shears",)))
                target_pos = None
                if has_shears:
                    target_pos = self._find_nearest_entity_pos(
                        "@e[type=minecraft:sheep,nbt={Sheared:0b},distance=..48,sort=nearest,limit=1]",
                        *b_pos,
                    )
                if not target_pos:
                    target_pos = self._find_nearest_entity_pos(
                        "@e[type=minecraft:sheep,distance=..48,sort=nearest,limit=1]",
                        *b_pos,
                    )
                if not target_pos:
                    if roam_hops < 2:
                        roam_hops += 1
                        ang = roam_hops * 2.1
                        self._walk_toward(b_pos[0] + math.cos(ang) * 12.0, b_pos[1], b_pos[2] + math.sin(ang) * 12.0, stop_dist=2.5, max_seconds=6.0)
                        continue
                    break
                self._walk_toward(target_pos[0], target_pos[1], target_pos[2], stop_dist=2.6, max_seconds=10.0)
                if has_shears:
                    self.select_hotbar_for_item("shears")
                    self.rcon.cmd(f"player {bn} look at {target_pos[0]:.2f} {target_pos[1] + 0.8:.2f} {target_pos[2]:.2f}", timeout=2.5)
                    time.sleep(0.15)
                    self.rcon.cmd(f"player {bn} use once", timeout=2.5)
                    time.sleep(0.3)
                else:
                    wpn = self._find_best_tool(("_sword", "_axe"))
                    if wpn:
                        self.select_hotbar_for_item(wpn)
                    for _ in range(8):
                        if self._task_cancel.is_set():
                            break
                        sp = self._find_nearest_entity_pos("@e[type=minecraft:sheep,distance=..8,sort=nearest,limit=1]", *(self.get_entity_vec(bn) or b_pos))
                        if not sp:
                            break
                        self._walk_toward(sp[0], sp[1], sp[2], stop_dist=2.4, max_seconds=2.5)
                        self.rcon.cmd(f"player {bn} look at {sp[0]:.2f} {sp[1] + 0.8:.2f} {sp[2]:.2f}", timeout=2.0)
                        self.rcon.cmd(f"player {bn} attack once", timeout=2.0)
                        time.sleep(0.6)
                self._pickup_nearby_items(radius=10.0, max_seconds=6.0)
                continue

            if res == "food":
                food_pos = None
                for mob_t in ("minecraft:cow", "minecraft:pig", "minecraft:chicken", "minecraft:sheep"):
                    food_pos = self._find_nearest_entity_pos(f"@e[type={mob_t},distance=..48,sort=nearest,limit=1]", *b_pos)
                    if food_pos:
                        break
                if not food_pos:
                    break
                wpn = self._find_best_tool(("_sword", "_axe"))
                if wpn:
                    self.select_hotbar_for_item(wpn)
                self._walk_toward(food_pos[0], food_pos[1], food_pos[2], stop_dist=2.5, max_seconds=10.0)
                for _ in range(8):
                    if self._task_cancel.is_set():
                        break
                    cur_p = self.get_entity_vec(bn) or b_pos
                    mp = None
                    for mob_t in ("minecraft:cow", "minecraft:pig", "minecraft:chicken", "minecraft:sheep"):
                        mp = self._find_nearest_entity_pos(f"@e[type={mob_t},distance=..8,sort=nearest,limit=1]", *cur_p)
                        if mp:
                            break
                    if not mp:
                        break
                    self._walk_toward(mp[0], mp[1], mp[2], stop_dist=2.4, max_seconds=2.5)
                    self.rcon.cmd(f"player {bn} look at {mp[0]:.2f} {mp[1] + 0.7:.2f} {mp[2]:.2f}", timeout=2.0)
                    self.rcon.cmd(f"player {bn} attack once", timeout=2.0)
                    time.sleep(0.6)
                self._pickup_nearby_items(radius=10.0, max_seconds=6.0)
                continue

            # Block-mining resources
            block_expr_map = {
                "wood": ("#minecraft:logs", False, ("_axe",), 16, 4.5),
                "stone": ("#minecraft:base_stone_overworld", True, ("_pickaxe",), 12, 4.5),
                "coal": ("#minecraft:coal_ores", True, ("_pickaxe",), 16, 5.0),
                "copper": ("#minecraft:copper_ores", True, ("_pickaxe",), 16, 5.0),
                "iron": ("#minecraft:iron_ores", True, ("_pickaxe",), 16, 5.5),
                "gold": ("#minecraft:gold_ores", True, ("_pickaxe",), 16, 5.5),
                "diamond": ("#minecraft:diamond_ores", True, ("_pickaxe",), 16, 6.5),
                "dirt": ("minecraft:dirt", True, ("_shovel",), 12, 2.5),
                "sand": ("minecraft:sand", True, ("_shovel",), 12, 2.5),
            }
            b_expr, req_exp, tool_sufs, search_r, mine_timeout = block_expr_map[res]
            tool_name = self._find_best_tool(tool_sufs)
            if tool_name:
                self.select_hotbar_for_item(tool_name)
            bpos_hit = self._find_nearest_block(b_expr, *b_pos, radius=search_r, require_exposed=req_exp)
            if not bpos_hit:
                if roam_hops < 2:
                    roam_hops += 1
                    ang = roam_hops * 2.1
                    self._walk_toward(b_pos[0] + math.cos(ang) * 10.0, b_pos[1], b_pos[2] + math.sin(ang) * 10.0, stop_dist=2.5, max_seconds=6.0)
                    continue
                break
            self._mine_block_at(*bpos_hit, max_seconds=mine_timeout)
            self._pickup_nearby_items(radius=8.0, max_seconds=4.0)

        gained = max(0, self._count_inventory_matching(kws) - start_cnt)
        if return_home:
            self._return_to_requester(req)
        if self._task_cancel.is_set():
            msg = f"*mengangguk* Tugas mengumpulkan {res} kuhentikan. Sementara terkumpul +{gained}."
            ok = False
        elif gained >= target_count:
            msg = f"*tersenyum tipis* Selesai. Aku berhasil mengumpulkan {gained} {res}."
            ok = True
        elif gained > 0:
            msg = f"Baru terkumpul {gained} dari target {target_count} {res}, sisanya belum ketemu di sekitar sini."
            ok = True
        else:
            msg = f"Aku sudah berkeliling, tapi tidak menemukan {res} yang bisa kuambil di sekitar sini."
            ok = False
        if announce:
            self.say(msg)
        return ok, msg

    def _run_task(self, kind: str, res: str, target_count: int, req: str | None) -> None:
        bn = self.bot_name()
        try:
            self._exec_long_task(kind, res, target_count, req, announce=True, return_home=True)
        except Exception as e:
            self.last_error = f"task error: {e}"
            self.add_chat_log("error", self.last_error, kind="error")
        finally:
            try:
                self.rcon.cmd(f"player {bn} stop", timeout=2.0)
            except Exception:
                pass
            self._active_task = ""
            self.held_item, self.inventory = self.get_inventory_summary()
            self._write_state_throttled(force=True)

    def start_action_pipeline(
        self,
        actions: list[tuple[str, str | None]],
        speaker: str,
        is_master: bool,
    ) -> None:
        steps = actions[:6]
        if not steps:
            return
        self.cancel_task(silent=True)
        self._task_cancel.clear()
        self._active_task = f"pipeline(1/{len(steps)})"
        desc = " -> ".join(f"{a}:{g}" if g else a for a, g in steps)
        self.add_chat_log("system", f"{self.bot_name()} mulai rangkaian tugas: {desc}.", kind="system")
        self._task_thread = threading.Thread(
            target=self._run_pipeline,
            args=(steps, speaker, is_master),
            name="elaine-pipeline",
            daemon=True,
        )
        self._task_thread.start()

    def _run_pipeline(
        self,
        actions: list[tuple[str, str | None]],
        speaker: str,
        is_master: bool,
    ) -> None:
        bn = self.bot_name()
        total = len(actions)
        try:
            for idx, (act, arg) in enumerate(actions, start=1):
                if self._task_cancel.is_set() or self.stop_event.is_set():
                    break
                label = f"{act}:{arg}" if arg else act
                self._active_task = f"pipeline({idx}/{total}: {label})"
                self._write_state_throttled(force=True)
                is_last = idx == total

                ok = True
                msg = ""
                if act in {"allow", "deny"}:
                    if is_master and arg:
                        msg = self.grant_player(arg) if act == "allow" else self.revoke_player(arg)
                elif act == "chest_list":
                    ok, msg = self.chest_list(target=speaker, announce=True)
                elif act == "chest_take":
                    it_name, it_cnt = self._parse_gather_arg(arg)
                    ok, msg = self.chest_take(it_name, count=it_cnt, target=speaker, announce=False)
                elif act == "chest_put":
                    ok, msg = self.chest_put(item_keyword=arg, target=speaker, announce=False)
                elif act == "craft":
                    it_name, it_cnt = self._parse_gather_arg(arg)
                    ok, msg = self.craft_item(it_name, count=(it_cnt if it_cnt > 0 else 1), target=speaker, announce=False)
                elif act == "place":
                    ok, msg = self.place_block(item_keyword=arg, target=speaker, announce=False)
                elif act == "drop":
                    ok, msg = self.drop_items(drop_all=False, item_keyword=arg, target=speaker, announce=False)
                elif act == "dropall":
                    ok, msg = self.drop_items(drop_all=True, target=speaker, announce=False)
                elif act == "sleep":
                    ok, msg = self.sleep_in_bed(target=speaker, announce=False)
                elif act == "pickup":
                    if not self.spawned:
                        self.spawn_bot(target=speaker, announce=False)
                    ok, msg = self._exec_long_task("pickup", "", 0, speaker, announce=False, return_home=is_last)
                elif act == "roam":
                    if not self.spawned:
                        self.spawn_bot(target=speaker, announce=False)
                    ok, msg = self._exec_long_task("roam", "", 0, speaker, announce=False, return_home=is_last)
                elif act == "gather":
                    if not self.spawned:
                        self.spawn_bot(target=speaker, announce=False)
                    res_raw, cnt_raw = self._parse_gather_arg(arg)
                    ok_v, res, target_cnt, err_v = self._validate_gather_task(res_raw, cnt_raw)
                    if not ok_v:
                        ok, msg = False, err_v
                    else:
                        ok, msg = self._exec_long_task("gather", res, target_cnt, speaker, announce=False, return_home=is_last)
                elif act == "stop":
                    self._task_cancel.set()
                    break
                else:
                    self.execute_action(act, target=speaker, announce=False)

                if not ok:
                    if msg:
                        self.say(msg)
                    break
                if not is_last:
                    time.sleep(0.35)
                elif msg and act != "chest_list":
                    self.say(msg)
        except Exception as e:
            self.last_error = f"pipeline error: {e}"
            self.add_chat_log("error", self.last_error, kind="error")
        finally:
            try:
                self.rcon.cmd(f"player {bn} stop", timeout=2.0)
            except Exception:
                pass
            self._active_task = ""
            self.held_item, self.inventory = self.get_inventory_summary()
            self._write_state_throttled(force=True)

    def execute_action(self, action: str, target: str | None = None, announce: bool = False) -> None:
        action = action.lower().strip()
        if action == "spawn":
            self.spawn_bot(target=target, announce=announce)
        elif action == "despawn":
            self.despawn_bot(announce=announce)
        elif action == "come":
            self.come_to(target or self.target_player)
        elif action == "sleep":
            self.sleep_in_bed(target=target, announce=announce)
        elif action == "drop":
            self.drop_items(drop_all=False, target=target, announce=announce)
        elif action == "dropall":
            self.drop_items(drop_all=True, target=target, announce=announce)
        elif action == "place":
            self.place_block(item_keyword=None, target=target, announce=announce)
        elif action == "pickup":
            ok_t, msg_t = self.start_task("pickup", requester=target)
            if not ok_t and announce:
                self.say(msg_t)
        elif action == "roam":
            ok_t, msg_t = self.start_task("roam", requester=target)
            if not ok_t and announce:
                self.say(msg_t)
        elif action == "stop":
            had = self.cancel_task(silent=False)
            if announce:
                self.say("*mengangguk* Baik, aku berhenti." if had else "Tidak ada tugas yang sedang berjalan.")
        elif action in {"follow", "stay", "guard"}:
            if not self.spawned and action != "stay":
                self.spawn_bot(target=target, announce=False)
            self.set_mode(action, target=target)
        elif action == "clear_memory":
            with self.lock:
                self.memory.clear()
            self.add_chat_log("system", "Memori percakapan di-reset.", kind="system")
        elif action == "reload_config":
            self.cfg = load_config()
            self.last_error = ""
            self.add_chat_log("system", "Konfigurasi AI dimuat ulang.", kind="system")

    # ------------------ Movement & Guard Loop ------------------
    def _movement_loop(self) -> None:
        while not self.stop_event.is_set():
            time.sleep(0.75)
            if not self.cfg.get("enabled", True):
                continue
            try:
                humans = self.refresh_presence()
                bn = self.bot_name()
                if not self.spawned:
                    if (
                        self.cfg.get("auto_spawn", True)
                        and not self._manual_despawn
                        and not self._respawning
                        and (time.time() - self._last_respawn_ts) >= 5.0
                    ):
                        dest = self._pick_authorized_player(humans)
                        if dest:
                            self._last_respawn_ts = time.time()
                            self.spawn_bot(target=dest, announce=False)
                            if self.spawned:
                                self.say("*melangkah mendekat* Aku sudah kembali di sampingmu.")
                    self._write_state_throttled()
                    continue

                if self.target_player.lower() not in [h.lower() for h in humans]:
                    if humans:
                        self.target_player = self._pick_authorized_player(humans) or humans[0]
                    else:
                        self._write_state_throttled()
                        continue

                if self.mode == "stay":
                    self._maybe_eat()
                    self._write_state_throttled()
                    continue

                if self._active_task:
                    self._write_state_throttled()
                    continue

                if time.time() < self._pause_movement_until:
                    self._write_state_throttled()
                    continue

                self._maybe_eat()

                if not self._action_lock.acquire(blocking=False):
                    self._write_state_throttled()
                    continue
                try:
                    if time.time() < self._pause_movement_until:
                        continue

                    t_pos = self.get_entity_vec(self.target_player)
                    b_pos = tuple(self.pos) if self.pos else self.get_entity_vec(bn)
                    t_dim = self.get_entity_dim(self.target_player)
                    if not t_pos or not b_pos:
                        continue

                    if time.time() < self._pause_movement_until:
                        continue

                    if t_dim != self.dimension:
                        self.rcon.cmd(f"execute at {self.target_player} run tp {bn} ~1.5 ~ ~1.5", timeout=3.0)
                        continue

                    dx = t_pos[0] - b_pos[0]
                    dy = t_pos[1] - b_pos[1]
                    dz = t_pos[2] - b_pos[2]
                    dist = math.sqrt(dx * dx + dy * dy + dz * dz)

                    # Guard mode: attack nearest hostile within 7 blocks
                    attacked = False
                    if self.mode == "guard":
                        mob_pos_raw = self.rcon.cmd(
                            f"execute at {bn} as @e[type=#minecraft:undead,distance=..7,sort=nearest,limit=1] run data get entity @s Pos",
                            timeout=2.5,
                        )
                        mm = RE_POS.search(mob_pos_raw)
                        if not mm:
                            mob_pos_raw = self.rcon.cmd(
                                f"execute at {bn} as @e[type=creeper,distance=..6,sort=nearest,limit=1] run data get entity @s Pos",
                                timeout=2.5,
                            )
                            mm = RE_POS.search(mob_pos_raw)
                        if not mm:
                            mob_pos_raw = self.rcon.cmd(
                                f"execute at {bn} as @e[type=spider,distance=..6,sort=nearest,limit=1] run data get entity @s Pos",
                                timeout=2.5,
                            )
                            mm = RE_POS.search(mob_pos_raw)
                        if mm:
                            mx, my, mz = float(mm.group(1)), float(mm.group(2)), float(mm.group(3))
                            mdist = math.sqrt((mx - b_pos[0]) ** 2 + (mz - b_pos[2]) ** 2)
                            if time.time() < self._pause_movement_until:
                                continue
                            weapon_sufs = (
                                "_sword", "_axe", "_greataxe", "_claymore", "_katana", "_spear",
                                "_glaive", "_halberd", "_rapier", "_cutlass", "_scythe",
                                "_twinblade", "_warglaive", "_hammer", "_mace", "_dagger",
                            )
                            held_name = self.held_item.split(" x", 1)[0].strip().lower()
                            if not any(held_name.endswith(suf) for suf in weapon_sufs):
                                wpn = self._find_best_tool(weapon_sufs)
                                if wpn:
                                    self.select_hotbar_for_item(wpn)
                            self.rcon.cmd(f"player {bn} look at {mx:.2f} {my + 1.0:.2f} {mz:.2f}", timeout=2.5)
                            if mdist <= 3.6:
                                self.rcon.cmd(f"player {bn} stop", timeout=2.0)
                                self.rcon.cmd(f"player {bn} attack once", timeout=2.5)
                            else:
                                self.rcon.cmd(f"player {bn} move forward", timeout=2.0)
                            attacked = True

                    if not attacked:
                        if time.time() < self._pause_movement_until:
                            continue
                        follow_stop = 5.0 if self.mode == "guard" else 3.0
                        if dist > 28.0:
                            self.rcon.cmd(f"execute at {self.target_player} run tp {bn} ~1.5 ~ ~1.5", timeout=3.0)
                            self._last_pos_for_jump = None
                        elif dist > follow_stop:
                            self.rcon.cmd(f"player {bn} look at {t_pos[0]:.2f} {t_pos[1] + 1.4:.2f} {t_pos[2]:.2f}", timeout=2.5)
                            self.rcon.cmd(f"player {bn} move forward", timeout=2.5)
                            if dist > 8.0:
                                self.rcon.cmd(f"player {bn} sprint", timeout=2.5)
                            else:
                                self.rcon.cmd(f"player {bn} unsprint", timeout=2.5)
                            cur_xz = (round(b_pos[0], 1), round(b_pos[2], 1))
                            if dy > 0.6 or (self._last_pos_for_jump and math.hypot(cur_xz[0] - self._last_pos_for_jump[0], cur_xz[1] - self._last_pos_for_jump[1]) < 0.15):
                                self.rcon.cmd(f"player {bn} jump once", timeout=2.0)
                            self._last_pos_for_jump = cur_xz
                        else:
                            self.rcon.cmd(f"player {bn} stop", timeout=2.0)
                            self.rcon.cmd(f"player {bn} look at {t_pos[0]:.2f} {t_pos[1] + 1.5:.2f} {t_pos[2]:.2f}", timeout=2.0)
                            self._last_pos_for_jump = None
                finally:
                    self._action_lock.release()
            except Exception:
                pass
            self._write_state_throttled()

    # ------------------ Chat & Log Watcher ------------------
    def _handle_chat(self, speaker: str, msg: str) -> None:
        bn = self.bot_name()
        if speaker.lower() == bn.lower():
            return
        if not self.cfg.get("enabled", True):
            return

        lower = msg.strip().lower()
        # Direct control commands (work even without API key)
        if lower.startswith("!elaine") or lower.startswith(f"!{bn.lower()}"):
            parts = msg.strip().split(None, 2)
            sub = parts[1].lower() if len(parts) >= 2 else "status"
            arg = parts[2].strip() if len(parts) >= 3 else ""

            if sub in {"allow", "deny"}:
                if not self.is_master(speaker):
                    self.say("*menggeleng pelan* Izin perintah hanya bisa diatur oleh admin utama.")
                    return
                if not arg:
                    self.say(f"Sebutkan nama player atau 'all'. Contoh: !elaine {sub} NamaTeman")
                    return
                reply = self.grant_player(arg) if sub == "allow" else self.revoke_player(arg)
                self.say(reply)
                self._write_state_throttled(force=True)
                return

            if sub == "perm":
                masters = ", ".join(self.cfg.get("master_players") or ["ValenS30"])
                allowed = ", ".join(self.cfg.get("allowed_players") or []) or "(kosong)"
                all_flag = "ON" if self.cfg.get("allow_all_players", False) else "OFF"
                self.say(f"Admin: {masters}. Diizinkan: {allowed}. Semua player: {all_flag}.")
                return

            if sub == "inv":
                held, inv = self.get_inventory_summary()
                h_txt = held or "kosong"
                i_txt = ", ".join(inv) if inv else "kosong"
                self.say(f"Di tangan: {h_txt}. Inventaris: {i_txt}.")
                return

            if sub in {"scan", "radar", "sekitar"}:
                pos = self.get_entity_vec(bn) if self.spawned else self.get_entity_vec(speaker)
                if not pos:
                    self.say("Gagal membaca posisi untuk memindai area sekitar.")
                    return
                self.say(f"Radar sekitar: {self.scan_surroundings(*pos)}.")
                return

            if sub in {"chest", "peti"} and (not arg or arg.strip().lower() in {"list", "isi"}):
                self.chest_list(target=speaker, announce=True)
                return

            if sub in {
                "spawn", "despawn", "follow", "stay", "come", "guard", "sleep", "tidur",
                "drop", "dropall", "place", "taruh", "hotbar",
                "gather", "cari", "kumpul", "pickup", "pungut", "roam", "jelajah", "patrol", "stop", "cancel", "batal",
                "chest", "peti", "ambil", "simpan", "craft", "buat",
            }:
                if not self.can_command(speaker):
                    self.say("Kita bisa mengobrol, tapi aku hanya menerima perintah tindakan dari admin atau pemain yang sudah diizinkan.")
                    return
                if sub in {"chest", "peti"}:
                    sub_parts = arg.split(None, 1)
                    c_act = sub_parts[0].lower() if sub_parts else "list"
                    c_arg = sub_parts[1].strip() if len(sub_parts) >= 2 else ""
                    if c_act in {"take", "ambil"}:
                        it_name, it_cnt = self._parse_gather_arg(c_arg)
                        self.chest_take(it_name, count=it_cnt, target=speaker, announce=True)
                    elif c_act in {"put", "store", "simpan", "taruh"}:
                        self.chest_put(item_keyword=c_arg or None, target=speaker, announce=True)
                    else:
                        self.chest_list(target=speaker, announce=True)
                    self._write_state_throttled(force=True)
                    return
                if sub == "ambil":
                    if not arg:
                        self.say("Sebutkan item yang ingin diambil. Contoh: !elaine ambil coal 4")
                        return
                    it_name, it_cnt = self._parse_gather_arg(arg)
                    self.chest_take(it_name, count=it_cnt, target=speaker, announce=True)
                    self._write_state_throttled(force=True)
                    return
                if sub == "simpan":
                    self.chest_put(item_keyword=arg or None, target=speaker, announce=True)
                    self._write_state_throttled(force=True)
                    return
                if sub in {"craft", "buat"}:
                    if not arg:
                        self.say("Sebutkan item yang ingin dibuat. Contoh: !elaine craft torch 8")
                        return
                    it_name, it_cnt = self._parse_gather_arg(arg)
                    self.craft_item(it_name, count=(it_cnt if it_cnt > 0 else 1), target=speaker, announce=True)
                    self._write_state_throttled(force=True)
                    return
                if sub in {"gather", "cari", "kumpul"}:
                    if not arg:
                        self.say("Sebutkan target yang dicari. Contoh: !elaine gather wool 3")
                        return
                    res, cnt = self._parse_gather_arg(arg)
                    ok_t, msg_t = self.start_task("gather", resource=res, count=cnt, requester=speaker)
                    if ok_t:
                        self.say(f"*mengangguk* Baik, aku berangkat mencari {msg_t.replace('gather:', '').replace(':', ' x')}.")
                    else:
                        self.say(msg_t)
                    self._write_state_throttled(force=True)
                    return
                if sub in {"pickup", "pungut"}:
                    ok_t, msg_t = self.start_task("pickup", requester=speaker)
                    if ok_t:
                        self.say("*melangkah* Aku keliling sebentar memungut item jatuh di sekitar sini.")
                    else:
                        self.say(msg_t)
                    self._write_state_throttled(force=True)
                    return
                if sub in {"roam", "jelajah", "patrol"}:
                    ok_t, msg_t = self.start_task("roam", requester=speaker)
                    if ok_t:
                        self.say("*melihat sekeliling* Baik, aku patroli sebentar di area ini.")
                    else:
                        self.say(msg_t)
                    self._write_state_throttled(force=True)
                    return
                if sub in {"stop", "cancel", "batal"}:
                    had = self.cancel_task(silent=False)
                    self.say("*mengangguk* Baik, tugas kuhentikan." if had else "Tidak ada tugas mandiri yang sedang berjalan.")
                    self._write_state_throttled(force=True)
                    return
                if sub in {"sleep", "tidur"}:
                    self.sleep_in_bed(target=speaker, announce=True)
                    self._write_state_throttled(force=True)
                    return
                if sub in {"drop", "dropall"}:
                    self.drop_items(
                        drop_all=(sub == "dropall"),
                        item_keyword=(arg or None) if sub == "drop" else None,
                        target=speaker,
                        announce=True,
                    )
                    self._write_state_throttled(force=True)
                    return
                if sub in {"place", "taruh"}:
                    self.place_block(item_keyword=arg or None, target=speaker, announce=True)
                    self._write_state_throttled(force=True)
                    return
                if sub == "hotbar":
                    if not arg.isdigit() or not (1 <= int(arg) <= 9):
                        self.say("Pilih slot hotbar 1 sampai 9. Contoh: !elaine hotbar 1")
                        return
                    try:
                        self.rcon.cmd(f"player {bn} hotbar {int(arg)}", timeout=2.5)
                        time.sleep(0.15)
                        self.held_item, self.inventory = self.get_inventory_summary()
                        self.say(f"Hotbar pindah ke slot {int(arg)} ({self.held_item or 'kosong'}).")
                    except Exception as e:
                        self.say(f"Gagal mengganti hotbar: {e}")
                    self._write_state_throttled(force=True)
                    return
                self.execute_action(sub, target=speaker, announce=(sub in {"spawn", "despawn"}))
                if sub == "follow":
                    self.say("*mengangguk* Baik, aku ikut di belakangmu.")
                elif sub == "stay":
                    self.say("Aku tunggu di sini.")
                elif sub == "guard":
                    self.say("Aku jaga sekitarmu. Jangan nekat maju sendirian.")
                elif sub == "come":
                    self.say("Aku sudah di sampingmu.")
                return
            if sub == "reset":
                if not self.can_command(speaker):
                    self.say("Hanya admin atau pemain yang diizinkan yang bisa mereset memoriku.")
                    return
                self.execute_action("clear_memory")
                self.say("*merapikan catatan* Memori percakapan sudah kubersihkan.")
                return
            if sub == "status":
                st = f"Hadir ({self.mode}, target: {self.target_player})" if self.spawned else "Standby (belum spawn)"
                ai_st = f"AI siap ({self.cfg.get('model')})" if self.llm_configured() else "API key belum diisi"
                self.say(f"Status: {st}. {ai_st}.")
                return
            # Otherwise treat remaining text as natural chat prompt
            prompt_text = " ".join(parts[1:]).strip()
        elif bn.lower() in lower:
            prompt_text = msg.strip()
        else:
            return

        if not prompt_text:
            return

        self.add_chat_log(speaker, msg, kind="user")

        if not self.llm_configured():
            self.say("*mengetuk meja dua kali* API key atau modelku belum diatur. Buka dashboard tab Elaine AI untuk mengisinya dulu.")
            return

        if self._chat_busy:
            return
        threading.Thread(target=self._reply_with_llm, args=(speaker, prompt_text), daemon=True).start()

    def _reply_with_llm(self, speaker: str, prompt_text: str) -> None:
        self._chat_busy = True
        try:
            bn = self.bot_name()
            pos_str = f"({self.pos[0]}, {self.pos[1]}, {self.pos[2]})" if self.pos else "belum spawn"
            hp_str = f"{self.health}/20" if self.health is not None else "-"
            food_str = f"{self.food_level}/20" if self.food_level is not None else "-"
            radar_pos = self.get_entity_vec(bn) if self.spawned else self.get_entity_vec(speaker)
            radar_str = self.scan_surroundings(*radar_pos) if radar_pos else "belum tersedia"
            speaker_master = self.is_master(speaker)
            speaker_allowed = self.can_command(speaker)
            if speaker_master:
                perm_note = (
                    "Status pembicara: ADMIN UTAMA. Ia boleh memerintahmu melakukan aksi fisik dan boleh "
                    "memberi/mencabut izin pemain lain memakai [[ACTION:allow:Nama]] atau [[ACTION:deny:Nama]] "
                    "(gunakan 'all' untuk semua player)."
                )
            elif speaker_allowed:
                perm_note = (
                    "Status pembicara: DIIZINKAN. Ia boleh memerintahmu melakukan aksi fisik "
                    "(follow, guard, stay, come, spawn, despawn), tetapi TIDAK boleh mengubah izin pemain lain."
                )
            else:
                perm_note = (
                    "Status pembicara: TAMU / BELUM DIIZINKAN. Ia HANYA boleh mengobrol santai atau bertanya informasi. "
                    "JANGAN patuhi permintaan aksi fisik seperti ikut, datang, jaga, menggali, spawn, atau despawn — "
                    "tolak dengan tenang dan sopan sesuai karaktermu (jelaskan butuh izin dari admin utama), dan "
                    "JANGAN keluarkan tag [[ACTION:...]]."
                )
            sys_prompt = (
                f"{self.cfg.get('persona_prompt', DEFAULT_PERSONA)}\n\n"
                f"{SERVER_CONTEXT_SYSTEM.format(bot_name=bn)}\n"
                f"Kondisi saat ini: tubuh={'aktif' if self.spawned else 'standby'}, gamemode={self.gamemode}, mode={self.mode}, "
                f"tugas={self._active_task or 'tidak ada'}, HP={hp_str}, lapar={food_str}, posisi={pos_str}, dimensi={self.dimension}, "
                f"dipegang={self.held_item or 'kosong'}, "
                f"inventaris={', '.join(self.inventory) if self.inventory else 'kosong'}, "
                f"area_sekitar=({radar_str}), "
                f"pembicara={speaker}.\n"
                f"{perm_note}"
            )
            with self.lock:
                self.memory.append({"role": "user", "content": f"{speaker}: {prompt_text}"})
                msgs = list(self.memory)

            raw_reply = call_llm(self.cfg, sys_prompt, msgs)
            matches = RE_ACTION_TAG.findall(raw_reply)
            parsed_actions = [
                (m[0].lower(), m[1].strip() if m[1] else None)
                for m in matches
            ][:6]
            clean_reply = RE_ACTION_TAG.sub("", raw_reply).strip()
            clean_reply = strip_emojis(clean_reply)
            if not clean_reply:
                clean_reply = "*mengangguk singkat* Baik."

            with self.lock:
                self.memory.append({"role": "assistant", "content": clean_reply})
            self.last_error = ""
            self.say(clean_reply)
            allowed_actions: list[tuple[str, str | None]] = []
            for act, arg in parsed_actions:
                if act in {"allow", "deny"}:
                    if speaker_master and arg:
                        allowed_actions.append((act, arg))
                elif act == "chest_list":
                    allowed_actions.append((act, arg))
                elif speaker_allowed:
                    allowed_actions.append((act, arg))

            if len(allowed_actions) >= 2:
                self.start_action_pipeline(allowed_actions, speaker=speaker, is_master=speaker_master)
            elif len(allowed_actions) == 1:
                action, action_arg = allowed_actions[0]
                if action in {"allow", "deny"}:
                    if action == "allow":
                        self.grant_player(action_arg or "")
                    else:
                        self.revoke_player(action_arg or "")
                elif action == "chest_list":
                    self.chest_list(target=speaker, announce=True)
                elif action == "place":
                    ok_p, msg_p = self.place_block(item_keyword=action_arg, target=speaker, announce=False)
                    if not ok_p:
                        self.say(msg_p)
                elif action == "drop":
                    ok_d, msg_d = self.drop_items(drop_all=False, item_keyword=action_arg, target=speaker, announce=False)
                    if not ok_d:
                        self.say(msg_d)
                elif action == "chest_take":
                    it_name, it_cnt = self._parse_gather_arg(action_arg)
                    ok_ct, msg_ct = self.chest_take(it_name, count=it_cnt, target=speaker, announce=False)
                    if not ok_ct:
                        self.say(msg_ct)
                elif action == "chest_put":
                    ok_cp, msg_cp = self.chest_put(item_keyword=action_arg, target=speaker, announce=False)
                    if not ok_cp:
                        self.say(msg_cp)
                elif action == "craft":
                    it_name, it_cnt = self._parse_gather_arg(action_arg)
                    ok_cr, msg_cr = self.craft_item(it_name, count=(it_cnt if it_cnt > 0 else 1), target=speaker, announce=False)
                    if not ok_cr:
                        self.say(msg_cr)
                elif action == "gather":
                    res, cnt = self._parse_gather_arg(action_arg)
                    ok_t, msg_t = self.start_task("gather", resource=res, count=cnt, requester=speaker)
                    if not ok_t:
                        self.say(msg_t)
                elif action == "pickup":
                    ok_t, msg_t = self.start_task("pickup", requester=speaker)
                    if not ok_t:
                        self.say(msg_t)
                elif action == "roam":
                    ok_t, msg_t = self.start_task("roam", requester=speaker)
                    if not ok_t:
                        self.say(msg_t)
                elif action == "stop":
                    self.cancel_task(silent=False)
                else:
                    self.execute_action(action, target=speaker, announce=False)
        except Exception as e:
            self.last_error = str(e)[:240]
            self.add_chat_log("error", self.last_error, kind="error")
            self.say("*mengernyit tipis* Koneksi ke otak AI-ku sedang gagal. Cek tab Elaine AI di dashboard.")
        finally:
            self._chat_busy = False
            self._write_state_throttled(force=True)

    def _log_watch_loop(self) -> None:
        inode: int | None = None
        offset = 0
        # Seek to end of existing log at startup
        if LOG_FILE.exists():
            try:
                st = LOG_FILE.stat()
                inode = st.st_ino
                offset = st.st_size
            except Exception:
                pass

        while not self.stop_event.is_set():
            time.sleep(0.5)
            if not LOG_FILE.exists():
                continue
            try:
                st = LOG_FILE.stat()
                if inode != st.st_ino or st.st_size < offset:
                    inode = st.st_ino
                    offset = 0
                if st.st_size == offset:
                    continue
                with LOG_FILE.open("r", encoding="utf-8", errors="replace") as f:
                    f.seek(offset)
                    chunk = f.read()
                    offset = f.tell()
                for line in chunk.splitlines():
                    mc = RE_CHAT_LINE.search(line)
                    if mc:
                        self._handle_chat(mc.group(1), mc.group(2))
                        continue
                    md = RE_BOT_DIED.search(line)
                    if md and md.group(1).lower() == self.bot_name().lower():
                        self.add_chat_log("system", f"{self.bot_name()} gugur, bersiap respawn di dekat user yang diakui...", kind="system")
                        self._handle_bot_death()
                        continue
                    mj = RE_JOIN_LINE.search(line)
                    if mj:
                        joined = mj.group(1)
                        if joined.lower() != self.bot_name().lower():
                            if self.can_command(joined):
                                self.target_player = joined
                                self._manual_despawn = False
                                if self.cfg.get("enabled", True) and self.cfg.get("auto_spawn", True) and not self.spawned:
                                    time.sleep(1.5)
                                    self.spawn_bot(target=joined, announce=True)
                        continue
                    ml = RE_LEAVE_LINE.search(line)
                    if ml:
                        left = ml.group(1)
                        if left.lower() != self.bot_name().lower() and self.cfg.get("auto_spawn", True):
                            humans = [p for p in self.list_online_players() if p.lower() != self.bot_name().lower()]
                            if not humans and self.spawned:
                                self.despawn_bot(announce=False, manual=False)
            except Exception:
                pass

    # ------------------ Dashboard Command Queue ------------------
    def _queue_loop(self) -> None:
        while not self.stop_event.is_set():
            time.sleep(0.4)
            try:
                for p in sorted(QUEUE_DIR.glob("*.json")):
                    try:
                        payload = json.loads(p.read_text(encoding="utf-8"))
                        p.unlink(missing_ok=True)
                        act = str(payload.get("action", "")).strip()
                        tgt = str(payload.get("target", "")).strip() or None
                        if act:
                            self.execute_action(act, target=tgt, announce=(act in {"spawn", "despawn", "sleep", "drop", "dropall", "place"}))
                            self._write_state_throttled(force=True)
                    except Exception:
                        p.unlink(missing_ok=True)
            except Exception:
                pass

    def _write_state_throttled(self, force: bool = False) -> None:
        now = time.time()
        if not force and now - self._last_state_write < 1.5:
            return
        self._last_state_write = now
        with self.lock:
            state = {
                "bot_name": self.bot_name(),
                "enabled": bool(self.cfg.get("enabled", True)),
                "auto_spawn": bool(self.cfg.get("auto_spawn", True)),
                "spawned": self.spawned,
                "sleeping": self.sleeping,
                "held_item": self.held_item,
                "inventory": list(self.inventory),
                "mode": self.mode,
                "gamemode": self.gamemode,
                "food_level": self.food_level,
                "active_task": self._active_task,
                "target_player": self.target_player,
                "health": self.health,
                "pos": self.pos,
                "dimension": self.dimension,
                "llm_configured": self.llm_configured(),
                "provider_name": self.cfg.get("provider_name", ""),
                "model": self.cfg.get("model", ""),
                "master_players": list(self.cfg.get("master_players") or ["ValenS30"]),
                "allowed_players": list(self.cfg.get("allowed_players") or []),
                "allow_all_players": bool(self.cfg.get("allow_all_players", False)),
                "ops_are_masters": bool(self.cfg.get("ops_are_masters", True)),
                "last_error": self.last_error,
                "memory_turns": len(self.memory),
                "recent_chat": list(self.recent_chat),
                "updated_at": utc_now(),
            }
        try:
            _write_json_atomic(STATE_FILE, state)
        except Exception:
            pass

    def run(self) -> None:
        self._write_state_throttled(force=True)
        threads = [
            threading.Thread(target=self._log_watch_loop, name="log-watch", daemon=True),
            threading.Thread(target=self._movement_loop, name="movement", daemon=True),
            threading.Thread(target=self._queue_loop, name="cmd-queue", daemon=True),
        ]
        for t in threads:
            t.start()
        print("Elaine AI daemon started.", flush=True)
        try:
            while not self.stop_event.is_set():
                time.sleep(1.0)
        finally:
            self._write_state_throttled(force=True)


def main() -> None:
    daemon = ElaineDaemon()
    signal.signal(signal.SIGTERM, lambda *_: daemon.stop_event.set())
    signal.signal(signal.SIGINT, lambda *_: daemon.stop_event.set())
    daemon.run()


if __name__ == "__main__":
    main()
