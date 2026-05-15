import requests
import random

BASE_URL = "https://pokeapi.co/api/v2/"
REQUEST_TIMEOUT = 10
all_pokemon_list = []

# Dizionari di traduzione per i quiz
TYPE_MAP = {
    "fire": "Fuoco", "water": "Acqua", "grass": "Erba", "electric": "Elettro",
    "poison": "Veleno", "psychic": "Psico", "ghost": "Spettro", "flying": "Volante",
    "ground": "Terra", "rock": "Roccia", "ice": "Ghiaccio", "steel": "Acciaio",
    "dark": "Buio", "dragon": "Drago", "fairy": "Folletto", "normal": "Normale",
    "bug": "Coleottero", "fighting": "Lotta"
}

COLOR_MAP = {
    "black": "Nero", "blue": "Blu", "brown": "Marrone", "gray": "Grigio",
    "green": "Verde", "pink": "Rosa", "purple": "Viola", "red": "Rosso",
    "white": "Bianco", "yellow": "Giallo"
}

HABITAT_MAP = {
    "cave": "Grotta", "forest": "Foresta", "grassland": "Prateria", "mountain": "Montagna",
    "rare": "Raro", "sea": "Mare", "urban": "Città", "waters-edge": "Riva", "woods": "Bosco"
}

SHAPE_MAP = {
    "ball": "Sferica", "squiggles": "Serpeggiante", "fish": "Pesce", "arms": "Solo braccia",
    "blob": "Informe", "upright": "Bipede con coda", "legs": "Solo gambe", "quadruped": "Quadrupede",
    "wings": "Ali", "tentacles": "Tentacoli", "heads": "Teste multiple", "humanoid": "Umanoide",
    "bug-wings": "Ali da insetto", "armor": "Corazzata"
}

def clean_flavor_text(text):
    return " ".join(text.replace("\n", " ").replace("\f", " ").split())

def get_localized_value(value, mapping):
    if not value:
        return "Sconosciuto"
    return mapping.get(value, value.replace("-", " ").capitalize())

def format_pokemon_name(raw_name):
    """Trasforma nomi tecnici in nomi reali puliti (es: Mega Charizard X)"""
    # Puliamo il nome da trattini e lo rendiamo minuscolo per lavorarci meglio
    name = raw_name.lower().replace("-", " ")
    
    # Gestione Megaevoluzioni
    if "mega" in name:
        # Rimuoviamo la parola mega ovunque sia per ricostruirla correttamente all'inizio
        base = name.replace("mega", "").strip()
        suffix = ""
        if " x" in base: base = base.replace(" x", ""); suffix = " X"
        elif " y" in base: base = base.replace(" y", ""); suffix = " Y"
        return f"Mega {base.capitalize()}{suffix}"
    
    # Gestione Gigamax
    if "gmax" in name:
        base = name.replace("gmax", "").strip()
        return f"{base.capitalize()} Gigamax"
    
    # Gestione Forme Regionali
    for region in ["alola", "galar", "hisui", "paldea"]:
        if region in name:
            base = name.replace(region, "").strip()
            if base.endswith(" di"):
                base = base[:-3].strip()
            return f"{base.capitalize()} di {region.capitalize()}"
    
    return name.capitalize()

def load_all_pokemon():
    global all_pokemon_list
    if not all_pokemon_list:
        try:
            # Carichiamo fino a 2000 per includere varianti e mega
            response = requests.get(f"{BASE_URL}pokemon?limit=2000", timeout=REQUEST_TIMEOUT)
            response.raise_for_status()
            if response.status_code == 200:
                data = response.json()["results"]
                for p in data:
                    p_id = int(p["url"].split("/")[-2])
                    all_pokemon_list.append({"id": p_id, "name": p["name"]})
        except requests.RequestException as e:
            print(f"Errore caricamento lista Pokemon: {e}")

def get_generation_info(pokemon_id):
    if 1 <= pokemon_id <= 151: return "Gen I", "Kanto"
    if 152 <= pokemon_id <= 251: return "Gen II", "Johto"
    if 252 <= pokemon_id <= 386: return "Gen III", "Hoenn"
    if 387 <= pokemon_id <= 493: return "Gen IV", "Sinnoh"
    if 494 <= pokemon_id <= 649: return "Gen V", "Unova"
    if 650 <= pokemon_id <= 721: return "Gen VI", "Kalos"
    if 722 <= pokemon_id <= 809: return "Gen VII", "Alola"
    if 810 <= pokemon_id <= 905: return "Gen VIII", "Galar"
    if 906 <= pokemon_id <= 1025: return "Gen IX", "Paldea"
    return "Speciale", "Sconosciuta"

def get_pokemon_details(pokemon_id_or_name):
    try:
        res = requests.get(f"{BASE_URL}pokemon/{pokemon_id_or_name}", timeout=REQUEST_TIMEOUT)
        res.raise_for_status()
        data = res.json()
        p_id = data["id"]
        s_id = int(data["species"]["url"].split("/")[-2])
        
        sprite = data["sprites"]["other"]["official-artwork"]["front_default"]
        if not sprite: sprite = data["sprites"]["other"]["home"]["front_default"]
        if not sprite: sprite = data["sprites"]["front_default"]
            
        stats_sum = sum([s["base_stat"] for s in data["stats"]])
        gen, region = get_generation_info(s_id)
        
        # Per la rarità cerchiamo la specie
        res_species = requests.get(data["species"]["url"], timeout=REQUEST_TIMEOUT)
        rarity = "Comune"
        description = ""
        color = "Sconosciuto"
        habitat = "Sconosciuto"
        shape = "Sconosciuta"
        capture_rate = None
        if res_species.status_code == 200:
            s_data = res_species.json()
            if s_data.get("is_mythical"): rarity = "Misterioso 🌟"
            elif s_data.get("is_legendary"): rarity = "Leggendario ✨"
            for lang in ["it", "en"]:
                for entry in s_data.get("flavor_text_entries", []):
                    if entry["language"]["name"] == lang:
                        description = clean_flavor_text(entry["flavor_text"])
                        break
                if description:
                    break
            color = get_localized_value(s_data.get("color", {}).get("name"), COLOR_MAP)
            habitat = get_localized_value((s_data.get("habitat") or {}).get("name"), HABITAT_MAP)
            shape = get_localized_value((s_data.get("shape") or {}).get("name"), SHAPE_MAP)
            capture_rate = s_data.get("capture_rate")
        
        return {
            "id": p_id, 
            "species_id": s_id,
            "name": format_pokemon_name(data["name"]), 
            "types": [t["type"]["name"] for t in data["types"]],
            "gen": gen, "region": region, "rarity": rarity, "power": stats_sum,
            "sprite": sprite, "description": description, "color": color,
            "habitat": habitat, "shape": shape, "capture_rate": capture_rate
        }
    except requests.RequestException as e:
        print(f"Errore dettagli Pokemon {pokemon_id_or_name}: {e}")
    return None

def get_random_pokemon():
    if not all_pokemon_list: load_all_pokemon()
    if not all_pokemon_list:
        return None
    p = random.choice(all_pokemon_list)
    return get_pokemon_details(p["id"])

def get_raid_boss():
    boss_ids = [
        150, 151, 249, 250, 382, 383, 384, 483, 484, 487, 493,
        10033, 10034, 10035, 10044, 10045, 10077, 10078, 10091, 10092
    ]
    p_id = random.choice(boss_ids)
    details = get_pokemon_details(p_id)
    if details:
        details["hp"] = details["power"] * 12
        # Il nome è già formattato da get_pokemon_details
        return details
    return None

def get_trivia_question():
    p_id = random.randint(1, 493)
    try:
        res = requests.get(f"{BASE_URL}pokemon/{p_id}", timeout=REQUEST_TIMEOUT)
        res.raise_for_status()
    except requests.RequestException as e:
        print(f"Errore quiz Pokemon {p_id}: {e}")
        return None
    data = res.json(); name = format_pokemon_name(data["name"])
    try:
        res_species = requests.get(data["species"]["url"], timeout=REQUEST_TIMEOUT)
    except requests.RequestException:
        res_species = None
    s_data = res_species.json() if res_species and res_species.status_code == 200 else {}
    q_type = random.choice(["type", "ability", "region", "gen", "rarity", "description", "color", "habitat", "shape"])
    
    if q_type == "description" and s_data:
        flavor_text = ""
        for lang in ["it", "en"]:
            for entry in s_data.get("flavor_text_entries", []):
                if entry["language"]["name"] == lang:
                    flavor_text = entry["flavor_text"].replace("\n", " ").replace("\f", " ")
                    flavor_text = flavor_text.replace(name, "???").replace(name.lower(), "???")
                    break
            if flavor_text: break
        if flavor_text:
            options = [name]
            while len(options) < 4:
                other_id = random.randint(1, 493)
                other_name = format_pokemon_name(all_pokemon_list[other_id]["name"]) if len(all_pokemon_list) > other_id else "Bulbasaur"
                if other_name not in options: options.append(other_name)
            random.shuffle(options)
            return {"question": f"CHI È QUESTO POKÉMON?\n\n\"{flavor_text}\"", "correct_answer": name, "options": options}
        q_type = "type"

    if q_type == "color" and s_data:
        eng_color = s_data.get("color", {}).get("name")
        if eng_color in COLOR_MAP:
            correct = COLOR_MAP[eng_color]; options = list(COLOR_MAP.values())
            question = f"Di che colore è principalmente {name}?"
        else: q_type = "type"
    elif q_type == "habitat" and s_data:
        eng_hab = s_data.get("habitat", {}).get("name")
        if eng_hab in HABITAT_MAP:
            correct = HABITAT_MAP[eng_hab]; options = list(HABITAT_MAP.values())
            question = f"In quale habitat vive solitamente {name}?"
        else: q_type = "type"
    elif q_type == "shape" and s_data:
        eng_shape = s_data.get("shape", {}).get("name")
        if eng_shape in SHAPE_MAP:
            correct = SHAPE_MAP[eng_shape]; options = list(SHAPE_MAP.values())
            question = f"Che forma ha il corpo di {name}?"
        else: q_type = "type"

    if q_type == "type":
        eng_type = data["types"][0]["type"]["name"].lower()
        correct = TYPE_MAP.get(eng_type, eng_type.capitalize()); options = list(TYPE_MAP.values())
        question = f"Di che tipo è {name}?"
    elif q_type == "ability":
        correct = data["abilities"][0]["ability"]["name"].replace("-", " ").capitalize()
        options = ["Erbaiuto", "Aiutofuoco", "Acquaiuto", "Statico", "Levitazione", "Vigore", "Fuocodentro", "Prepotenza", "Pressione", "Acceleratore"]
        question = f"Qual è una delle abilità di {name}?"
    elif q_type == "region":
        s_id = int(data["species"]["url"].split("/")[-2])
        _, region = get_generation_info(s_id)
        correct = region; options = ["Kanto", "Johto", "Hoenn", "Sinnoh", "Unova", "Kalos", "Alola", "Galar", "Paldea"]
        question = f"In quale regione è stato scoperto originariamente {name}?"
    elif q_type == "gen":
        s_id = int(data["species"]["url"].split("/")[-2])
        gen_info, _ = get_generation_info(s_id)
        correct = gen_info; options = ["Gen I", "Gen II", "Gen III", "Gen IV", "Gen V", "Gen VI", "Gen VII", "Gen VIII", "Gen IX"]
        question = f"A quale generazione appartiene {name}?"
    else:
        correct = "Comune"
        if s_data.get("is_mythical"): correct = "Misterioso"
        elif s_data.get("is_legendary"): correct = "Leggendario"
        question = f"Qual è la rarità di {name}?"; options = ["Comune", "Leggendario", "Misterioso", "Iniziale"]
        random.shuffle(options)
        return {"question": question, "correct_answer": correct, "options": options}

    if correct in options: options.remove(correct)
    final_opts = [correct]
    while len(final_opts) < 4:
        o = random.choice(options)
        if o not in final_opts: final_opts.append(o)
    random.shuffle(final_opts)
    return {"question": question, "correct_answer": correct, "options": final_opts}
