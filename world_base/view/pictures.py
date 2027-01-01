"""Small pictures of things, painted here: gear from the very cells that make it up, the rest from a few simple shapes."""

from functools import lru_cache
from typing import Final

from PIL import Image, ImageDraw, ImageFilter

from ..world.figures import BLADE, CLOTH, EYE, GEM, GEMS, IN_HANDS, PLATE, ROBES, SHIELD_PART, STUFFS, WORN_PARTS, Box
from ..world.gems import GEMS as INLAID
from ..world.monsters import sign
from ..world.things import BOOTS, GEAR, HAMMER, HELM, MATERIALS, ORB, RUNE, SHIELD, TIERS, family_of, is_cloth, make_of, tier_of

type Rgb = tuple[int, int, int]

# What a material looks like: a shape, and its colour.
LOOKS: Final[dict[str, tuple[str, Rgb]]] = {
    "wood": ("log", (122, 88, 56)), "stick": ("rod", (140, 104, 66)), "fibre": ("strands", (166, 176, 92)), "stone": ("lump", (138, 138, 144)),
    "flint": ("shard", (92, 98, 112)), "herb": ("leaf", (92, 168, 74)), "mushroom": ("cap", (204, 80, 64)), "berries": ("dots", (196, 54, 92)),
    "hide": ("sheet", (168, 122, 78)), "bone": ("rod", (232, 224, 204)), "jelly": ("lump", (72, 196, 178)), "earth": ("lump", (112, 82, 54)),
    "coal": ("lump", (52, 52, 58)), "copper ore": ("ore", (214, 124, 70)), "tin ore": ("ore", (212, 218, 224)), "iron ore": ("ore", (180, 108, 80)),
    "mithril ore": ("ore", (130, 226, 240)), "plank": ("bar", (184, 140, 88)), "cord": ("strands", (206, 186, 136)), "leather": ("sheet", (140, 88, 50)),
    "brick": ("bar", (150, 148, 152)), "charcoal": ("log", (62, 58, 58)), "copper bar": ("bar", (214, 124, 70)), "bronze bar": ("bar", (204, 148, 76)),
    "iron bar": ("bar", (158, 158, 166)), "steel bar": ("bar", (204, 214, 228)), "mithril bar": ("bar", (132, 224, 240)), "arrow": ("arrow", (206, 206, 214)),
    "red draught": ("vial", (222, 58, 58)), "green draught": ("vial", (70, 196, 84)), "blue draught": ("vial", (72, 128, 240)),
    "ember glass": ("gem", (255, 122, 40)), "tide glass": ("gem", (72, 156, 255)), "moss glass": ("gem", (124, 232, 96)),
    "volcanic rock": ("lump", (70, 64, 68)), "glass": ("pane", (150, 214, 200)), "crucible": ("cup", (140, 118, 108)), "magma": ("molten", (255, 128, 40)),
    "boat": ("hull", (150, 104, 62)), "engine": ("engine", (188, 142, 74)), "lamp": ("lamp", (120, 126, 134)), "spirit lamp": ("lamp", (250, 226, 130)),
    "ice": ("cube", (150, 206, 230)), "raw meat": ("meat", (214, 92, 88)), "roast meat": ("meat", (156, 88, 48)), "stew": ("bowl", (198, 128, 58)),
    "flask": ("flask", (150, 104, 66)), "water flask": ("flask", (84, 144, 214)), "canvas": ("cloth", (222, 212, 186)), "blimp": ("blimp", (222, 208, 176)),
    "diamond": ("jewel", (206, 238, 250)), "ruby": ("jewel", (220, 40, 62)), "sapphire": ("jewel", (54, 100, 236)), "emerald": ("jewel", (36, 182, 96)), "sulfur": ("ore", (238, 212, 60)),
    "ember crystal": ("shard", (244, 112, 40)), "frost crystal": ("shard", (110, 190, 248)), "bone crystal": ("shard", (226, 220, 196)), "blood crystal": ("shard", (200, 30, 44)),
    "wing crystal": ("shard", (150, 110, 190)), "deep crystal": ("shard", (24, 96, 128)), "slime crystal": ("shard", (72, 190, 160)), "horn crystal": ("shard", (206, 170, 92)),
    "amber": ("jewel", (240, 156, 32)), "quartz": ("jewel", (232, 222, 236)),
    "spectral hide": ("sheet", (120, 110, 226)), "frost hide": ("sheet", (188, 218, 240)), "infernal hide": ("sheet", (214, 84, 30)), "greens": ("leaf", (126, 190, 62)), "bandage": ("roll", (232, 224, 204)), "splint": ("splint", (168, 128, 82)),
    "hand torch": ("torch", (255, 170, 60)), "slime lantern": ("lamp", (110, 226, 170)), "crystal lantern": ("lamp", (255, 132, 54)),
    "seaweed": ("strands", (74, 104, 52)), "cotton": ("tuft", (236, 234, 224)), "wool": ("tuft", (226, 214, 190)), "cloth": ("cloth", (178, 150, 190)),
    "orthralite ore": ("ore", (120, 206, 112)), "instral ore": ("ore", (84, 108, 224)), "astral": ("ore", (255, 242, 186)), "resonium ore": ("ore", (202, 104, 246)),
    "void crystal": ("shard", (96, 62, 152)), "void dust": ("dust", (104, 72, 160)),
    **{f"{name} bar": ("bar", (round(red * 255), round(green * 255), round(blue * 255))) for name, (red, green, blue) in zip(TIERS[6:], STUFFS[6:], strict=True)},
    "war draught": ("vial", (196, 60, 60)), "hunt draught": ("vial", (150, 190, 70)), "mind draught": ("vial", (150, 110, 230)), "work draught": ("vial", (210, 160, 80)), "forge draught": ("vial", (240, 120, 50)),
    "bottled sprite": ("vial", (120, 180, 255)), "bottled sulfuric sprite": ("vial", (232, 232, 70)), "bottled calcite sprite": ("vial", (226, 236, 250)), "bottled thermite sprite": ("vial", (255, 120, 40)),
    "blasting charge": ("bomb", (150, 60, 44)), "frost bomb": ("bomb", (120, 196, 236)), "thermite charge": ("bomb", (236, 130, 48)), "storm jar": ("bomb", (130, 120, 240))}


GLOWS: Final[tuple[Rgb, ...]] = ((0, 0, 0), (120, 150, 255), (244, 222, 90), (240, 140, 50), (90, 220, 130), (240, 70, 70))  # by quality


def _shade(colour: Rgb, much: float) -> Rgb:
    red, green, blue = (min(255, max(0, round(part * much))) for part in colour)
    return red, green, blue


def _material(shape: str, colour: Rgb) -> Image.Image:
    page = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
    pen, dark, light = ImageDraw.Draw(page), _shade(colour, 0.62), _shade(colour, 1.3)
    match shape:
        case "log":
            pen.polygon([(1, 10), (10, 3), (14, 7), (5, 14)], fill=colour, outline=dark)
            pen.ellipse((1, 9, 6, 14), fill=light, outline=dark)
        case "rod":
            for i in range(11):
                pen.rectangle((2 + i, 12 - i, 4 + i, 13 - i), fill=light if i % 4 == 0 else colour)
            pen.line((3, 14, 14, 3), fill=dark)
        case "strands":
            for i in range(4):
                pen.arc((1 + i * 2, 1 + i, 12 + i, 16 - i), 120, 330, fill=(colour, light, dark, colour)[i], width=1)
        case "shard":
            pen.polygon([(3, 14), (6, 4), (11, 1), (13, 8), (8, 14)], fill=colour, outline=dark)
            pen.line((6, 4, 8, 13), fill=light)
        case "leaf":
            for a, b in ((2, 5), (8, 1), (9, 8)):
                pen.ellipse((a, b, a + 5, b + 6), fill=colour, outline=dark)
                pen.point((a + 2, b + 2), fill=light)
            pen.line((7, 15, 8, 6), fill=dark)
        case "cup":
            pen.polygon([(2, 4), (13, 4), (11, 14), (4, 14)], fill=dark, outline=colour)
            pen.ellipse((2, 2, 13, 6), fill=(30, 26, 28), outline=light)
        case "hull":
            pen.polygon([(1, 8), (14, 6), (12, 13), (4, 14)], fill=colour, outline=dark)
            pen.line((1, 8, 14, 6), fill=light)
            pen.line((5, 3, 9, 13), fill=dark)
        case "engine":
            pen.rectangle((2, 7, 13, 11), fill=colour, outline=dark)
            pen.rectangle((2, 3, 6, 8), fill=(72, 88, 120), outline=dark)
            pen.rectangle((10, 4, 11, 7), fill=dark)
            pen.rectangle((13, 8, 14, 10), fill=(250, 226, 130))
            for i in (2, 6, 10):
                pen.ellipse((i, 10, i + 3, 13), fill=dark, outline=light)
        case "torch":
            pen.line((3, 14, 10, 7), fill=(140, 96, 56), width=2)
            pen.ellipse((8, 2, 14, 9), fill=colour, outline=dark)
            pen.ellipse((10, 4, 12, 7), fill=(255, 236, 150))
        case "lamp":
            pen.arc((5, 1, 10, 6), 180, 360, fill=(150, 132, 96))
            pen.rectangle((4, 4, 11, 5), fill=(150, 132, 96))
            pen.rectangle((5, 6, 10, 12), fill=colour, outline=dark)
            pen.rectangle((4, 13, 11, 14), fill=(150, 132, 96))
            pen.line((7, 8, 7, 10), fill=light)
        case "molten":
            pen.polygon([(2, 5), (13, 5), (11, 14), (4, 14)], fill=(96, 72, 66), outline=(60, 44, 42))
            pen.ellipse((2, 2, 13, 7), fill=colour, outline=light)
            pen.line((5, 4, 9, 4), fill=(255, 236, 150))
        case "pane":
            pen.polygon([(3, 2), (13, 1), (13, 13), (3, 14)], fill=(*colour, 120), outline=(*light, 255))
            pen.line((5, 10, 10, 4), fill=(255, 255, 255, 220))
        case "cap":
            pen.rectangle((6, 8, 9, 14), fill=(236, 226, 204))
            pen.pieslice((1, 1, 14, 15), 180, 360, fill=colour, outline=dark)
            for at in ((5, 4), (9, 3), (11, 6)):
                pen.point(at, fill=(250, 240, 220))
        case "tuft":
            for a, b in ((1, 7), (8, 7), (5, 2)):
                pen.ellipse((a, b, a + 6, b + 6), fill=colour, outline=dark)
                pen.arc((a + 1, b + 1, a + 4, b + 4), 180, 300, fill=light)
            pen.line((8, 13, 8, 15), fill=(96, 120, 60))
        case "dots":
            for a, b in ((2, 7), (7, 9), (8, 3)):
                pen.ellipse((a, b, a + 5, b + 5), fill=colour, outline=dark)
                pen.point((a + 2, b + 1), fill=light)
        case "sheet":
            pen.polygon([(2, 3), (6, 1), (10, 2), (14, 3), (12, 8), (14, 13), (8, 12), (2, 14), (4, 8)], fill=colour, outline=dark)
        case "bar":
            pen.polygon([(1, 11), (4, 5), (12, 5), (15, 11)], fill=colour, outline=dark)
            pen.line((5, 6, 11, 6), fill=light)
            pen.rectangle((1, 11, 15, 13), fill=dark)
        case "vial":
            pen.rectangle((6, 1, 9, 5), fill=(210, 214, 220))
            pen.ellipse((2, 4, 13, 15), fill=colour, outline=(220, 226, 232))
            pen.point((5, 7), fill=light)
        case "gem":
            pen.polygon([(8, 1), (14, 7), (8, 15), (2, 7)], fill=colour, outline=dark)
            pen.line((8, 2, 5, 7), fill=light)
        case "jewel":
            pen.polygon([(4, 3), (11, 3), (15, 7), (8, 15), (0, 7)], fill=colour, outline=dark)
            pen.line((0, 7, 15, 7), fill=dark)
            pen.polygon([(5, 4), (10, 4), (8, 7), (3, 7)], fill=light)
            pen.line((8, 7, 8, 14), fill=light)
        case "shard":
            for x, top, wide in ((3, 6, 3), (11, 7, 3), (6, 1, 4)):
                pen.polygon([(x, top + 2), (x + wide / 2, top), (x + wide, top + 2), (x + wide - 1, 14), (x + 1, 14)], fill=colour, outline=dark)
                pen.line((x + wide / 2, top + 2, x + wide / 2, 12), fill=light)
        case "dust":
            pen.polygon([(1, 14), (5, 8), (8, 5), (11, 8), (15, 14)], fill=colour, outline=dark)
            for at in ((8, 7), (6, 10), (10, 10), (4, 12), (8, 12), (12, 13), (3, 6), (12, 4)):
                pen.point(at, fill=light)
        case "cube":
            pen.polygon([(8, 1), (15, 4), (15, 11), (8, 15), (1, 11), (1, 4)], fill=colour, outline=dark)
            pen.polygon([(8, 1), (15, 4), (8, 8), (1, 4)], fill=light)
            pen.line((8, 8, 8, 14), fill=light)
        case "meat":
            pen.ellipse((1, 1, 11, 11), fill=colour, outline=dark)
            pen.ellipse((4, 3, 7, 6), fill=light)
            pen.line((10, 10, 14, 14), fill=(236, 228, 208), width=2)
            pen.rectangle((13, 12, 15, 13), fill=(236, 228, 208))
        case "bowl":
            pen.pieslice((1, 0, 14, 14), 0, 180, fill=(128, 88, 54), outline=(80, 54, 34))
            pen.ellipse((1, 4, 14, 9), fill=colour, outline=(80, 54, 34))
            pen.point([(5, 6), (8, 7), (10, 6)], fill=(236, 120, 70))
        case "flask":
            pen.rectangle((6, 0, 9, 3), fill=(210, 190, 150))
            pen.polygon([(5, 3), (10, 3), (14, 9), (12, 15), (3, 15), (1, 9)], fill=colour, outline=dark)
            pen.line((4, 9, 5, 12), fill=light)
        case "cloth":
            pen.polygon([(1, 5), (8, 2), (15, 5), (15, 11), (8, 14), (1, 11)], fill=colour, outline=dark)
            pen.line((1, 8, 8, 11), fill=dark)
            pen.line((8, 11, 15, 8), fill=dark)
        case "blimp":
            pen.ellipse((0, 1, 15, 9), fill=colour, outline=dark)
            pen.line((1, 5, 14, 5), fill=(190, 90, 70))
            pen.rectangle((5, 12, 10, 14), fill=(120, 82, 50))
            pen.line((5, 9, 5, 12), fill=dark)
            pen.line((10, 9, 10, 12), fill=dark)
        case "bomb":
            pen.ellipse((2, 4, 12, 14), fill=colour, outline=_shade(colour, 0.5))
            pen.rectangle((3, 8, 11, 9), fill=_shade(colour, 0.6))
            pen.line((9, 4, 12, 1), fill=(200, 180, 130))
            pen.point(((13, 1), (12, 0)), fill=(255, 220, 90))
            pen.point(((5, 6), (6, 6), (5, 7)), fill=(255, 255, 255))
        case "roll":
            pen.rectangle((4, 4, 12, 12), fill=colour, outline=dark)
            pen.ellipse((1, 4, 7, 12), fill=light, outline=dark)
            pen.ellipse((3, 7, 5, 9), fill=dark)
            pen.polygon([(9, 12), (15, 12), (15, 14), (9, 14)], fill=colour, outline=dark)
        case "splint":
            pen.rectangle((4, 1, 6, 14), fill=colour, outline=dark)
            pen.rectangle((9, 1, 11, 14), fill=colour, outline=dark)
            for low in (4, 10):
                pen.rectangle((3, low, 12, low + 1), fill=(206, 186, 136))
        case "arrow":
            pen.line((2, 14, 12, 4), fill=(140, 104, 66))
            pen.polygon([(14, 1), (9, 3), (13, 7)], fill=colour)
            pen.line((1, 12, 4, 15), fill=(240, 240, 240))
        case _:
            pen.polygon([(1, 10), (4, 4), (10, 2), (15, 8), (12, 14), (4, 14)], fill=(126, 122, 122) if shape == "ore" else colour,
                        outline=(80, 78, 80) if shape == "ore" else dark)
            for at in ((5, 7), (9, 5), (10, 10), (6, 11), (12, 8)):
                pen.rectangle((*at, at[0] + 1, at[1] + 1), fill=colour if shape == "ore" else light)
    return page


def _cells(boxes: tuple[Box, ...], paint: dict[int, Rgb], front: bool) -> Image.Image:
    """Cells seen from the front, or if they are held, from the side."""
    flat = [((box.x0, box.x1) if front else (box.y0, box.y1), (box.z0, box.z1), box.slot) for box in boxes]
    left, low = min(a[0] for a, _, _ in flat), min(b[0] for _, b, _ in flat)
    wide, tall = max(a[1] for a, _, _ in flat) - left, max(b[1] for _, b, _ in flat) - low
    page = Image.new("RGBA", (wide + 2, tall + 2), (0, 0, 0, 0))
    pen = ImageDraw.Draw(page)
    for (a0, a1), (b0, b1), slot in flat:
        pen.rectangle((a0 - left + 1, tall - (b1 - low) + 1, a1 - left, tall - (b0 - low)), fill=paint.get(slot, (150, 110, 70)))
    if wide > tall * 2:  # long things lie across the corner
        page = page.resize((page.width * 3, page.height * 3), Image.Resampling.NEAREST).rotate(45, expand=True)
    side = max(page.size)
    square = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    square.alpha_composite(page, ((side - page.width) // 2, (side - page.height) // 2))
    return square


@lru_cache(maxsize=1024)
def picture(thing: int, side: int) -> Image.Image:
    if thing < GEAR:
        page = _material(*LOOKS[MATERIALS[thing]])
    else:
        family, stuff = family_of(thing), STUFFS[tier_of(thing)]
        metal: Rgb = tuple(round(part * 255) for part in stuff)  # type: ignore[assignment]
        gem: Rgb = tuple(round(part * 255) for part in GEMS.get(family, (0.95, 0.8, 0.5)))  # type: ignore[assignment]
        paint = {BLADE: metal, PLATE: metal, GEM: gem, 7: (226, 190, 110), 6: metal, 5: (120, 80, 48), 2: gem, CLOTH: (150, 122, 170), EYE: (44, 34, 52)}
        if family in WORN_PARTS:
            boxes = tuple(box for part in (WORN_PARTS if tier_of(thing) else ROBES)[family] for box in part.boxes)
            if is_cloth(thing):  # what tells a hood from a skirt, and a pair of shoes from one
                boxes += (Box(-2, 3, 21, 2, 4, 28, EYE),) * (family == HELM) + (Box(-1, 3, 0, 1, 4, 4, EYE),) * (family == BOOTS)
            page = _cells(boxes, paint, True)
        elif family == HAMMER:
            page = _cells(_HAMMER, paint, False)
        elif family == RUNE:
            page = _rune(thing, metal)
        elif family == ORB:
            page = _orb(GLOWS[make_of(thing).quality])
        elif family == SHIELD:
            page = _cells(SHIELD_PART.boxes, paint, True)
        else:
            page = _cells(IN_HANDS[family][0].boxes, paint, False)
    page = page.resize((side, side), Image.Resampling.NEAREST if side >= page.width else Image.Resampling.BOX)
    return _slots(page, thing, side) if thing >= GEAR and make_of(thing).quality else page


_HAMMER: Final = (Box(5, -2, 12, 6, 9, 13, 5), Box(5, 8, 9, 6, 12, 16, BLADE))


def _orb(light: Rgb) -> Image.Image:
    """Glass with something in it, on a ring of copper."""
    page = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
    pen = ImageDraw.Draw(page)
    pen.ellipse((2, 1, 13, 12), fill=_shade(light, 0.45), outline=_shade(light, 0.8))
    pen.ellipse((5, 4, 10, 9), fill=light)
    pen.point(((5, 3), (6, 3), (5, 4)), fill=(255, 255, 255))
    pen.rectangle((4, 13, 11, 14), fill=(190, 116, 66))
    return page


def _rune(thing: int, metal: Rgb) -> Image.Image:
    """A sheet of metal with its sign on it."""
    page = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
    pen, mods = ImageDraw.Draw(page), make_of(thing).mods
    pen.rectangle((2, 1, 13, 14), fill=metal, outline=_shade(metal, 0.6))
    if mods:
        figure = sign(mods[0].which)
        red, green, blue = (round(part * 200) for part in figure.palette[0])
        for box in figure.parts[0].boxes:
            pen.point((7 + box.x0, 12 - box.z0), fill=(red, green, blue))
    return page


def _slots(page: Image.Image, thing: int, side: int) -> Image.Image:
    """Magic glows round the edges, and along the foot are the slots, with what is in them."""
    made = make_of(thing)
    glow = Image.new("RGBA", page.size, (*GLOWS[made.quality], 255))
    glow.putalpha(page.getchannel("A").filter(ImageFilter.GaussianBlur(max(side / 12, 1))).point([much * 3 // 4 for much in range(256)]))
    glow.alpha_composite(page)
    pen, wide = ImageDraw.Draw(glow), max(side // 5, 4)
    for i in range(made.slots):
        left, low = i * (wide + 1), side - wide
        inside = LOOKS[MATERIALS[INLAID[made.gems[i].gem - 1].thing]][1] if i < len(made.gems) else (24, 22, 30)
        pen.ellipse((left, low, left + wide - 1, side - 1), fill=inside, outline=(226, 200, 130))
    return glow
