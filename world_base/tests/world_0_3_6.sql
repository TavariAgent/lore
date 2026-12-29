-- A world as 0.3.6 wrote it down: two people, seven pieces, a hole, and a large ghoul with a name. Its seal key, for this world alone: f4a5e85cb9fb2ea83522affe68feac5f200d01a9f468d69e9bac14602c7c3471
PRAGMA user_version = 1;
BEGIN TRANSACTION;
CREATE TABLE codes (number INTEGER PRIMARY KEY, code INTEGER NOT NULL) STRICT;
CREATE TABLE elites (number INTEGER PRIMARY KEY, what TEXT NOT NULL) STRICT;
INSERT INTO "elites" VALUES(649562111998,'{"number": 649562111998, "kind": 3, "named": 35666, "rank": 2, "level": 7, "size": 3614, "x": 32932282368, "y": 37637230592, "z": 130376, "falls": 0, "kin": 0}');
CREATE TABLE facts (name TEXT PRIMARY KEY, what TEXT NOT NULL) STRICT;
INSERT INTO "facts" VALUES('age','19389');
CREATE TABLE fates (
    name TEXT NOT NULL, kind INTEGER NOT NULL, draw INTEGER NOT NULL, PRIMARY KEY (name, kind)
) STRICT;
INSERT INTO "fates" VALUES('Ada',0,391256);
INSERT INTO "fates" VALUES('Ada',1,51627);
INSERT INTO "fates" VALUES('Ada',2,678223);
INSERT INTO "fates" VALUES('Ada',3,679132);
INSERT INTO "fates" VALUES('Ada',4,299063);
INSERT INTO "fates" VALUES('Ada',5,883844);
INSERT INTO "fates" VALUES('Bo',0,227265);
INSERT INTO "fates" VALUES('Bo',1,939375);
INSERT INTO "fates" VALUES('Bo',2,543006);
INSERT INTO "fates" VALUES('Bo',3,304571);
INSERT INTO "fates" VALUES('Bo',4,648332);
INSERT INTO "fates" VALUES('Bo',5,245503);
CREATE TABLE holes (
    number INTEGER PRIMARY KEY, by TEXT NOT NULL,
    x INTEGER NOT NULL, y INTEGER NOT NULL, z INTEGER NOT NULL, radius INTEGER NOT NULL
) STRICT;
INSERT INTO "holes" VALUES(1,'Ada',32931770368,37637230592,130757,6502);
CREATE TABLE keys (name TEXT PRIMARY KEY COLLATE NOCASE, key BLOB NOT NULL) STRICT;
CREATE TABLE people (
    name TEXT PRIMARY KEY COLLATE NOCASE, x INTEGER NOT NULL, y INTEGER NOT NULL, z INTEGER NOT NULL
, life TEXT, seal TEXT NOT NULL DEFAULT '', host TEXT NOT NULL DEFAULT '', left REAL NOT NULL DEFAULT 0) STRICT;
INSERT INTO "people" VALUES('Ada',32931770368,37637230592,124416,'{"species": 0, "vigour": 6400, "stamina": 6400, "winded": 0, "mana": 0, "focus": 0, "held": 0, "attacking": 0, "defending": 57600, "health": 0, "endurance": 0, "trapping": 0, "magics": 0, "meditation": 0, "ranging": 0, "gathering": 0, "woodcutting": 0, "mining": 0, "crafting": 0, "smithing": 0, "fletching": 0, "building": 0, "alchemy": 0, "cornered": 0, "countered": 4, "blocked": 0, "falls": 2, "felled": 0, "cuts": 0, "burst": 0, "casts": 0, "rested": 0, "stillness": 0, "touches": 0, "best": 0, "cleansed": 0, "fleeting": 0, "predation": 0, "wisdom": 0, "ember": 0, "tide": 0, "moss": 0, "gale": 0, "dawn": 0, "dusk": 0, "ally_0": 0, "ally_1": 0, "ally_2": 0, "hale_0": 0, "hale_1": 0, "hale_2": 0, "met_0": 0, "met_1": 0, "met_2": 0, "met_3": 0, "met_4": 0, "met_5": 0, "low_0": 0, "low_1": 0, "low_2": 0, "low_3": 0, "low_4": 0, "low_5": 0, "masks": 0, "fooled": 0, "bound": 0, "walks": 0, "hale_3": 0, "back": 0, "sworn": 0, "mourned": 0, "crossed": 0, "bag": [3, 40, 77, 3, 103, 1, 241, 1], "worn": [241], "keys": [], "found": 151115727451828646838280, "picked": [], "fed": 3903, "watered": 3005, "breath": 6400, "toxin": 0, "chill": -600, "survival": 1, "steam": 0, "toil": 0, "burn": 17, "sweat": 9, "eaten": 0, "burnt": 1, "drunk": 0, "lost": 3, "eaten_was": 0, "burnt_was": 0, "drunk_was": 0, "lost_was": 0, "day": 1, "steady": 65536, "diet": 15360, "meal": 0, "laid": 0, "staked": 0, "winged": 0, "netted": 0, "warded": 0, "famed": 0, "physique": 0, "doused": 0, "unlit": 0, "hunted": 0, "culled": 0, "clung": 0, "spared": 0, "hitched": 0, "lived": 5004, "orb": 0, "charge": 0, "course": 0, "goal_x": 0, "goal_y": 0, "over_health": 4, "over_stamina": 4, "over_mana": 0, "over_focus": 0, "bed_x": 32931770368, "bed_y": 37637230592, "bed_z": 130853, "riding": 0, "host": 0, "seat": 0, "way_x": 0, "way_y": 0}','92bb31cb228dc2a855586e1d68611512','',0.0);
INSERT INTO "people" VALUES('Bo',32931831808,37637230592,129493,'{"species": 0, "vigour": 6400, "stamina": 6400, "winded": 0, "mana": 0, "focus": 0, "held": 9, "attacking": 0, "defending": 0, "health": 0, "endurance": 19200, "trapping": 0, "magics": 0, "meditation": 0, "ranging": 0, "gathering": 0, "woodcutting": 0, "mining": 0, "crafting": 0, "smithing": 0, "fletching": 0, "building": 0, "alchemy": 0, "cornered": 0, "countered": 0, "blocked": 0, "falls": 0, "felled": 0, "cuts": 0, "burst": 0, "casts": 0, "rested": 0, "stillness": 0, "touches": 0, "best": 0, "cleansed": 0, "fleeting": 0, "predation": 0, "wisdom": 0, "ember": 0, "tide": 0, "moss": 0, "gale": 0, "dawn": 0, "dusk": 0, "ally_0": 0, "ally_1": 0, "ally_2": 0, "hale_0": 0, "hale_1": 0, "hale_2": 0, "met_0": 0, "met_1": 0, "met_2": 0, "met_3": 0, "met_4": 0, "met_5": 0, "low_0": 0, "low_1": 0, "low_2": 0, "low_3": 0, "low_4": 0, "low_5": 0, "masks": 0, "fooled": 0, "bound": 0, "walks": 0, "hale_3": 0, "back": 0, "sworn": 0, "mourned": 0, "crossed": 0, "bag": [1, 12, 50, 1], "worn": [], "keys": [], "found": 1125899906842626, "picked": [], "fed": 6399, "watered": 6397, "breath": 6400, "toxin": 0, "chill": -104, "survival": 1, "steam": 0, "toil": 0, "burn": 22, "sweat": 8, "eaten": 0, "burnt": 1, "drunk": 0, "lost": 3, "eaten_was": 0, "burnt_was": 0, "drunk_was": 0, "lost_was": 0, "day": 0, "steady": 65536, "diet": 15360, "meal": 0, "laid": 0, "staked": 0, "winged": 0, "netted": 0, "warded": 0, "famed": 0, "physique": 0, "doused": 0, "unlit": 0, "hunted": 0, "culled": 0, "clung": 0, "spared": 0, "hitched": 0, "lived": 5, "orb": 0, "charge": 0, "course": 0, "goal_x": 0, "goal_y": 0, "over_health": 5, "over_stamina": 5, "over_mana": 0, "over_focus": 0, "bed_x": 32931831808, "bed_y": 37637230592, "bed_z": 129493, "riding": 0, "host": 0, "seat": 0, "way_x": 0, "way_y": 0}','2465d4d44d17eba193f18cbaf93818cb','',0.0);
CREATE TABLE pools (
    across INTEGER NOT NULL, along INTEGER NOT NULL, x INTEGER NOT NULL, y INTEGER NOT NULL, z INTEGER NOT NULL,
    wide INTEGER NOT NULL, born REAL NOT NULL, ends REAL NOT NULL, waves INTEGER NOT NULL, done INTEGER NOT NULL,
    over INTEGER NOT NULL, held TEXT NOT NULL, stilled INTEGER NOT NULL DEFAULT 0, level INTEGER NOT NULL DEFAULT 0, molten INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (across, along)
) STRICT;
CREATE TABLE reviews (
    name TEXT NOT NULL, kind INTEGER NOT NULL, at REAL NOT NULL, touches INTEGER NOT NULL, crossed INTEGER NOT NULL,
    masks INTEGER NOT NULL, fooled INTEGER NOT NULL, best INTEGER NOT NULL, lived INTEGER NOT NULL, PRIMARY KEY (name, kind)
) STRICT;
CREATE TABLE styles (name TEXT PRIMARY KEY COLLATE NOCASE, title TEXT NOT NULL, icon TEXT NOT NULL, colours TEXT NOT NULL) STRICT;
CREATE TABLE taken (across INTEGER NOT NULL, along INTEGER NOT NULL, place INTEGER NOT NULL, at REAL NOT NULL,
    PRIMARY KEY (across, along, place)) STRICT;
CREATE TABLE works (number INTEGER PRIMARY KEY, what TEXT NOT NULL) STRICT;
INSERT INTO "works" VALUES(17489377034216572,'{"number": 17489377034216572, "kind": 40, "x": 32931789824, "y": 37637236736, "z": 131072, "turn": 1, "owner": 185477756039359, "bag": [], "stands": true, "locked": false, "open": false, "hurt": 0, "poured": false, "look": 0, "size": 0, "fell": 0, "ward": 0, "aboard": false}');
INSERT INTO "works" VALUES(24882028365047542,'{"number": 24882028365047542, "kind": 59, "x": 32931792896, "y": 37637236736, "z": 130816, "turn": 2, "owner": 185477756039359, "bag": [], "stands": true, "locked": false, "open": false, "hurt": 0, "poured": false, "look": 0, "size": 0, "fell": 0, "ward": 0, "aboard": false}');
INSERT INTO "works" VALUES(28335501500854538,'{"number": 28335501500854538, "kind": 0, "x": 32931774464, "y": 37637236736, "z": 130816, "turn": 0, "owner": 185477756039359, "bag": [], "stands": true, "locked": false, "open": false, "hurt": 0, "poured": false, "look": 0, "size": 0, "fell": 0, "ward": 0, "aboard": false}');
INSERT INTO "works" VALUES(42636516340846735,'{"number": 42636516340846735, "kind": 26, "x": 32931786752, "y": 37637236736, "z": 131072, "turn": 0, "owner": 185477756039359, "bag": [25, 5], "stands": true, "locked": false, "open": false, "hurt": 0, "poured": false, "look": 0, "size": 0, "fell": 0, "ward": 0, "aboard": false}');
INSERT INTO "works" VALUES(46605576334610483,'{"number": 46605576334610483, "kind": 20, "x": 32931783680, "y": 37637236736, "z": 131072, "turn": 3, "owner": 185477756039359, "bag": [], "stands": true, "locked": false, "open": false, "hurt": 0, "poured": false, "look": 0, "size": 0, "fell": 0, "ward": 0, "aboard": false}');
INSERT INTO "works" VALUES(68971140754316728,'{"number": 68971140754316728, "kind": 21, "x": 32931780608, "y": 37637236736, "z": 130816, "turn": 2, "owner": 185477756039359, "bag": [], "stands": true, "locked": false, "open": false, "hurt": 0, "poured": false, "look": 0, "size": 0, "fell": 0, "ward": 0, "aboard": false}');
INSERT INTO "works" VALUES(68982978129584212,'{"number": 68982978129584212, "kind": 2, "x": 32931777536, "y": 37637236736, "z": 130816, "turn": 1, "owner": 185477756039359, "bag": [], "stands": true, "locked": false, "open": false, "hurt": 0, "poured": false, "look": 0, "size": 0, "fell": 0, "ward": 0, "aboard": false}');
COMMIT;
