"""České názvy bloků a mobů a formátování čísel."""

BLOCKS = {
    'stone': 'Kámen', 'deepslate': 'Hlubinná břidlice', 'cobblestone': 'Dlažební kámen',
    'dirt': 'Hlína', 'grass_block': 'Travní blok', 'sand': 'Písek', 'red_sand': 'Červený písek',
    'gravel': 'Štěrk', 'clay': 'Jíl', 'granite': 'Žula', 'diorite': 'Diorit', 'andesite': 'Andezit',
    'tuff': 'Tuf', 'calcite': 'Kalcit', 'sandstone': 'Pískovec', 'netherrack': 'Netherrack',
    'basalt': 'Čedič', 'blackstone': 'Černý kámen', 'soul_sand': 'Písek duší', 'end_stone': 'Endový kámen',
    'obsidian': 'Obsidián', 'ice': 'Led', 'packed_ice': 'Udusaný led', 'snow': 'Sníh', 'snow_block': 'Sněhový blok',
    'oak_log': 'Dubové dřevo', 'spruce_log': 'Smrkové dřevo', 'birch_log': 'Březové dřevo',
    'jungle_log': 'Tropické dřevo', 'acacia_log': 'Akáciové dřevo', 'dark_oak_log': 'Tmavé dubové dřevo',
    'mangrove_log': 'Mangrovové dřevo', 'cherry_log': 'Třešňové dřevo',
    'oak_leaves': 'Dubové listí', 'spruce_leaves': 'Smrkové listí', 'birch_leaves': 'Březové listí',
    'coal_ore': 'Uhelná ruda', 'deepslate_coal_ore': 'Uhelná ruda v břidlici',
    'iron_ore': 'Železná ruda', 'deepslate_iron_ore': 'Železná ruda v břidlici',
    'copper_ore': 'Měděná ruda', 'gold_ore': 'Zlatá ruda', 'redstone_ore': 'Redstonová ruda',
    'deepslate_redstone_ore': 'Redstonová ruda v břidlici', 'lapis_ore': 'Lazuritová ruda',
    'diamond_ore': 'Diamantová ruda', 'deepslate_diamond_ore': 'Diamantová ruda v břidlici',
    'nether_quartz_ore': 'Křemenná ruda', 'ancient_debris': 'Prastaré trosky',
    'wheat': 'Pšenice', 'carrots': 'Mrkev', 'potatoes': 'Brambory', 'sugar_cane': 'Cukrová třtina',
    'bamboo': 'Bambus', 'kelp_plant': 'Chaluha', 'melon': 'Meloun', 'pumpkin': 'Dýně',
    'short_grass': 'Tráva', 'grass': 'Tráva', 'torch': 'Pochodeň',
}

MOBS = {
    'creeper': 'Creeper', 'zombie': 'Zombie', 'skeleton': 'Kostlivec', 'spider': 'Pavouk',
    'cave_spider': 'Jeskynní pavouk', 'enderman': 'Enderman', 'witch': 'Čarodějnice', 'slime': 'Sliz',
    'drowned': 'Utopenec', 'husk': 'Husk', 'stray': 'Zbloudilec', 'phantom': 'Fantom', 'blaze': 'Blaze',
    'ghast': 'Ghast', 'magma_cube': 'Magmová kostka', 'piglin': 'Piglin', 'piglin_brute': 'Piglin surovec',
    'zombified_piglin': 'Zombifikovaný piglin', 'hoglin': 'Hoglin', 'wither_skeleton': 'Witherův kostlivec',
    'wither': 'Wither', 'ender_dragon': 'Drak z Endu', 'warden': 'Warden', 'guardian': 'Strážce',
    'elder_guardian': 'Prastarý strážce', 'pillager': 'Drancíř', 'vindicator': 'Obhájce',
    'evoker': 'Vyvolávač', 'vex': 'Vex', 'ravager': 'Pustošitel', 'zombie_villager': 'Zombie vesničan',
    'player': 'Jiný hráč', 'wolf': 'Vlk', 'iron_golem': 'Železný golem', 'bee': 'Včela',
    'goat': 'Koza', 'polar_bear': 'Lední medvěd', 'llama': 'Lama', 'breeze': 'Breeze', 'bogged': 'Bažinný kostlivec',
}


def pretty(name, table):
    """Český název; neznámé položky (třeba z modů) dostanou čitelnou podobu svého id."""
    return table.get(name) or name.split(':')[-1].replace('_', ' ').capitalize()


def number(value):
    """1234567 -> 1 234 567 (s pevnými mezerami)."""
    return f'{round(value):,}'.replace(',', '\u00a0')


def decimal(value):
    """Malá čísla na jedno desetinné místo, velká celá: 2,5 / 214."""
    if value >= 10 or value == int(value):
        return number(value)
    return f'{value:.1f}'.replace('.', ',')


def plural(value, one, few, many):
    """1 hodina, 3 hodiny, 5 hodin, 2,5 hodiny."""
    if value != int(value) and value < 10:
        return few
    value = round(value)
    if value == 1:
        return one
    return few if 2 <= value <= 4 else many


def duration(seconds):
    """Délka sezení: 7 h 20 min."""
    hours, minutes = divmod(int(seconds) // 60, 60)
    if hours and minutes:
        return f'{hours}\u00a0h {minutes}\u00a0min'
    return f'{hours}\u00a0h' if hours else f'{minutes}\u00a0min'


def distance(centimetres):
    if centimetres < 100_000:
        return f'{number(centimetres / 100)}\u00a0m'
    return f'{decimal(round(centimetres / 100_000, 1))}\u00a0km'
