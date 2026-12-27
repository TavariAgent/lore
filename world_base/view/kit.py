"""Sounds, effects and icons that were bought, not made here: the HoaKit packs, by Hoa Pham.

They are CC0. Even so the packs themselves do not belong in a public repository, so what the
game uses is packed into one file, `world_assets/hoakit.bin`, which git leaves alone. Without
that file everything still runs, with sounds (`made.py`) and ground of our own, only plainer.

To use something new, name it below and pack again:

    python -m world_base.pack            # looks for the bought zips in Downloads
"""

import io
import json
import zipfile
from pathlib import Path
from typing import Final

from PIL import Image

BIN: Final = Path(__file__).parents[2] / "world_assets" / "hoakit.bin"

# What it is for, and which files will do. More than one, and they take turns.
_UI, _RETRO = "UI_SFX_Pack:WAV/", "Retro_SFX:WAV/"
SOUNDS: Final[dict[str, tuple[str, ...]]] = {
    "swing": (_UI + "whoosh/whoosh_swipe_01", _UI + "whoosh/whoosh_swipe_02", _UI + "whoosh/whoosh_swipe_03"),
    "stab": (_UI + "whoosh/whoosh_card_01", _UI + "whoosh/whoosh_card_02"),
    "cut": (_RETRO + "enemy/enemy_slime_01", _RETRO + "enemy/enemy_slime_02"),
    "burst": (_RETRO + "break/bubble_pop_01",),
    "countered": (_UI + "hit/hit_critical_01",),
    "blocked": (_UI + "hit/hit_metal_01", _UI + "hit/hit_metal_02"),
    "dodged": (_UI + "whoosh/whoosh_air_01", _UI + "whoosh/whoosh_air_02"),
    "hurt": (_UI + "hit/hit_punch_01", _UI + "hit/hit_punch_02", _UI + "hit/hit_punch_03"),
    "knocked out": (_RETRO + "powerup/power_down_01",),
    "level": (_UI + "jingle/jingle_levelup_01", _UI + "jingle/jingle_levelup_02"),
    "quest": (_UI + "jingle/jingle_quest_complete_01",),
    "skill": (_UI + "jingle/jingle_unlock_01",),
    "wield": (_UI + "ui_toggle/ui_switch_flip_01",),
    "no": (_UI + "ui_error/ui_error_thud_01",),
    "sit": (_UI + "magic/magic_shimmer_01",),
    "spirit": (_UI + "notification/notify_marimba_01",),
    "lost": (_UI + "magic/magic_fizzle_01",),
    "offer": (_UI + "magic/magic_spell_cast_01", _UI + "magic/magic_spell_cast_02"),
    "still": (_RETRO + "warp/time_warp_01",),
    "cleansed": (_UI + "jingle/jingle_achievement_01",),
    "laugh": (_UI + "text/text_blip_voice_01", _UI + "text/text_blip_voice_02", _UI + "text/text_blip_voice_03"),
    "crossed": (_RETRO + "magic/curse_01",),
    "sworn": (_UI + "jingle/jingle_fanfare_01", _UI + "jingle/jingle_fanfare_02"),
    "mourned": (_RETRO + "death/death_ghost_01",),
    "gather": (_UI + "powerup/powerup_charge_01",),
    "throw": (_RETRO + "magic/fireball_01", _RETRO + "magic/fireball_02"),
    "explode": (_UI + "explosion/explosion_short_01", _UI + "explosion/explosion_short_02", _UI + "explosion/explosion_short_03"),
    "blast": (_RETRO + "explosion/explode_bomb_01",),
    "dig": (_RETRO + "break/crumble_01", _RETRO + "break/crumble_02"),
    "grass": (_UI + "footstep/step_grass_01", _UI + "footstep/step_grass_02"),
    "stone": (_UI + "footstep/step_stone_01", _UI + "footstep/step_stone_02", _UI + "footstep/step_stone_03"),
    "wade": (_RETRO + "step/splash_01", _RETRO + "step/splash_02"),
    "jump": (_UI + "jump/jump_soft_01", _UI + "jump/jump_soft_02"),
    "land": (_UI + "jump/jump_land_01", _UI + "jump/jump_land_02"),
    "leap": (_RETRO + "bounce/boing_01", _RETRO + "bounce/boing_02"),
    "alert": (_RETRO + "enemy/enemy_alert_01",),
    "emerge": (_RETRO + "step/splash_01", _RETRO + "step/splash_02"),
    "rumble": (_RETRO + "explosion/explode_quake_01",),
    "overflow": (_RETRO + "enemy/boss_roar_01",),
}

SHEETS: Final[dict[str, str]] = {name.split("/")[1]: "Pixel_VFX:sheets/" + name for name in (
    "slashes/slash_swipe", "slashes/slash_heavy", "impacts/hit_spark",
    "projectiles/fireball_impact", "shields/parry_flash", "shields/hex_shield_hit", "water/water_splash",
    "water/geyser", "buffs/level_up", "portals/teleport_in", "status/status_alert",
    "smoke/smoke_poof", "fire/flame_spirit", "pickups/sparkle_twinkle", "magic/holy_beam")}

_SOIL: Final = "Seamless_Textures:"  # colour, and how high every dot stands
TILES: Final[dict[str, tuple[str, str]]] = {name: (f"{_SOIL}{family}/512/{which}_01_512", f"{_SOIL}{family}/1024/{which}_01_height_1024") for name, family, which in (
    ("grass", "grass", "grass_lush"), ("dry_grass", "grass", "grass_dry"), ("dirt", "dirt", "dirt_brown"), ("rock", "rock", "rock_slate_layers"),
    ("sand", "sand", "sand_dunes_gold"), ("snow", "snow", "snow_drifts"), ("strata", "rock", "rock_cliff_strata"),
    # and these are for what grows and what is built: see skins.py
    ("bark", "wood", "wood_bark_pine"), ("planks", "wood_planks", "planks_oak"), ("blocks", "bricks", "bricks_castle_blocks"), ("granite", "rock", "rock_granite_pink"),
    ("thatch", "roof", "roof_thatch"), ("hammered", "metal", "metal_hammered_copper"), ("pebbles", "dirt", "dirt_pebbles"), ("cooled", "lava", "lava_cooled"))}

_KEYS: Final = "Pixel_Input_Prompts:light/24px/"
ICONS: Final[dict[str, str]] = {
    **{f"key {key}": f"{_KEYS}keyboard/key_{key}" for key in "123456789abcdefghijklmnopqrstuvwxyz"},
    "key left": _KEYS + "mouse/mouse_left_pressed", "key right": _KEYS + "mouse/mouse_right_pressed", "key tab": _KEYS + "keyboard/key_tab",
    "sword": "Pixel_RPG_Item_Icons:icons_3x/weapons/sword_iron", "wand": "Pixel_RPG_Item_Icons:icons_3x/magic/wand_orange",
    "Health": "Game_UI_Icons:color/png/32/hud/stat_health", "Stamina": "Game_UI_Icons:color/png/32/hud/stat_stamina",
    "Mana": "Game_UI_Icons:color/png/32/hud/stat_mana", "Focus": "Game_UI_Icons:color/png/32/hud/stat_accuracy",
    "Spirit": "Game_UI_Icons:color/png/32/hud/star_full", "beads": "Pixel_RPG_Item_Icons:icons_3x/jewelry/amulet_white",
}


class Kit:
    """What is in the packed file. Everything in it may be missing."""

    def __init__(self, where: Path = BIN) -> None:
        self._files: dict[str, bytes] = {}
        if where.is_file():
            with zipfile.ZipFile(where) as packed:
                self._files = {name: packed.read(name) for name in packed.namelist()}
        self._icons: dict[tuple[str, int], Image.Image | None] = {}

    def __bool__(self) -> bool:
        return bool(self._files)

    def sounds(self, name: str) -> list[bytes]:
        """Each way it may sound, as a WAV file."""
        return [self._files[path] for source in SOUNDS[name] if (path := f"{packed_as(source)}.wav") in self._files]

    def sheet(self, name: str) -> tuple[list[Image.Image], float]:
        """An effect's pictures in order, and how many a second. No pictures if it is missing."""
        path = packed_as(SHEETS[name])
        if f"{path}.png" not in self._files:
            return [], 1.0
        whole = Image.open(io.BytesIO(self._files[f"{path}.png"])).convert("RGBA")
        about = json.loads(self._files[f"{path}.json"])
        frames = about["frames"].values() if isinstance(about["frames"], dict) else about["frames"]
        boxes = [each["frame"] for each in frames]
        return ([whole.crop((b["x"], b["y"], b["x"] + b["w"], b["y"] + b["h"])) for b in boxes],
                float(about["meta"].get("fps", 12)))

    def soil(self, name: str) -> tuple[Image.Image, Image.Image] | None:
        """What a kind of ground looks like, and how high each dot of it stands, both of one size."""
        paths = [f"{packed_as(source)}.png" for source in TILES[name]]
        if not all(path in self._files for path in paths):
            return None
        colour, high = (Image.open(io.BytesIO(self._files[path])) for path in paths)
        return colour.convert("RGB"), high.convert("L").resize(colour.size, Image.Resampling.BOX)

    def icon(self, name: str, tall: int) -> Image.Image | None:
        """An icon at a height in pixels, still as crisp as it was drawn."""
        if (name, tall) not in self._icons:
            path = f"{packed_as(ICONS[name])}.png" if name in ICONS else ""
            if path in self._files:
                image = Image.open(io.BytesIO(self._files[path])).convert("RGBA")
                size = max(1, round(image.width * tall / image.height)), tall
                self._icons[name, tall] = image.resize(size, Image.Resampling.NEAREST)
            else:
                self._icons[name, tall] = None
        return self._icons[name, tall]


def packed_as(source: str) -> str:
    """A file's name in the packed file, from where it is in the packs."""
    return source.replace(":", "/")
