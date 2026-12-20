"""Hinglish lexicons for ambiguity cues, ingredients, cooking context and checkpoints.

Everything here is deterministic data. Keys are stable identifiers that end up in the
calibration key (speaker + phrase + ingredient + context), so do not rename them casually.
"""

from __future__ import annotations

# Categories stored on ambiguity_cues.category.
SUBJECTIVE_QUANTITY = "SUBJECTIVE_QUANTITY"
DEICTIC_QUANTITY = "DEICTIC_QUANTITY"  # "itna", "aise": the amount was shown, not said
TO_TASTE = "TO_TASTE"

# phrase_key -> (category, surface variants). Variants are matched case-insensitively on
# word boundaries, longest first, so "bas thoda sa" wins over "thoda sa".
AMBIGUOUS_PHRASES: dict[str, tuple[str, tuple[str, ...]]] = {
    "mutthi_bhar": (
        SUBJECTIVE_QUANTITY,
        ("ek mutthi bhar", "mutthi bhar", "muthi bhar", "ek mutthi", "ek muthi", "mutthi bhar ke"),
    ),
    "chutki_bhar": (
        SUBJECTIVE_QUANTITY,
        ("ek chutki bhar", "chutki bhar", "ek chutki", "chutki", "pinch of", "a pinch"),
    ),
    "thoda_sa": (
        SUBJECTIVE_QUANTITY,
        (
            "bas thoda sa",
            "thoda sa",
            "thodi si",
            "thode se",
            "thoda",
            "thodi",
            "thode",
            "thodasa",
            "a little",
            "little bit",
        ),
    ),
    "zara_sa": (SUBJECTIVE_QUANTITY, ("zara sa", "zara si", "jara sa", "jara si", "zara")),
    "bahut_saara": (
        SUBJECTIVE_QUANTITY,
        ("bahut saara", "bahut sara", "achha khaasa", "accha khasa", "kaafi saara", "kafi sara"),
    ),
    "ek_kadchi": (SUBJECTIVE_QUANTITY, ("ek kadchi", "kadchi bhar", "ek karchi")),
    "andaaz_se": (
        SUBJECTIVE_QUANTITY,
        ("andaaz se", "andaz se", "andaaze se", "andaze se", "apne andaaz se"),
    ),
    "itna": (DEICTIC_QUANTITY, ("itna sa", "itni si", "itna", "itni", "itne", "utna", "utni")),
    "aise": (DEICTIC_QUANTITY, ("aise hi", "aise", "aisa", "is tarah")),
    "swaad_anusaar": (
        TO_TASTE,
        ("swaad anusaar", "swad anusar", "swaad ke hisaab se", "swad ke hisab se", "to taste"),
    ),
}

# ingredient_key (English, used in calibration rules) -> surface variants.
INGREDIENTS: dict[str, tuple[str, ...]] = {
    "salt": ("namak", "salt"),
    "sugar": ("cheeni", "chini", "shakkar", "sugar"),
    "jaggery": ("gud", "gur", "jaggery"),
    "oil": ("tel", "oil"),
    "ghee": ("ghee", "ghi"),
    "butter": ("makhan", "makkhan", "butter"),
    "milk": ("doodh", "dudh", "milk"),
    "cream": ("malai", "cream"),
    "yogurt": ("dahi", "curd", "yogurt"),
    "water": ("paani", "pani", "water"),
    "turmeric": ("haldi", "turmeric"),
    "red chilli powder": ("lal mirch", "laal mirch", "mirchi powder", "chilli powder"),
    "green chilli": ("hari mirch", "green chilli"),
    "cumin": ("jeera", "zeera", "cumin"),
    "mustard seeds": ("rai", "sarson", "mustard seeds"),
    "coriander": ("dhaniya", "dhania", "coriander"),
    "garam masala": ("garam masala",),
    "asafoetida": ("hing", "heeng", "asafoetida"),
    "cardamom": ("elaichi", "ilaichi", "cardamom"),
    "saffron": ("kesar", "saffron"),
    "fenugreek": ("methi", "fenugreek"),
    "carom seeds": ("ajwain", "carom"),
    "ginger": ("adrak", "ginger"),
    "garlic": ("lehsun", "lahsun", "garlic"),
    "onion": ("pyaaz", "pyaz", "kanda", "onion"),
    "tomato": ("tamatar", "tomato"),
    "potato": ("aloo", "alu", "potato"),
    "carrot": ("gajar", "gaajar", "carrot", "carrots"),
    "peas": ("matar", "mattar", "peas"),
    "wheat flour": ("aata", "atta", "gehun ka aata", "wheat flour"),
    "refined flour": ("maida", "refined flour"),
    "gram flour": ("besan", "gram flour"),
    "semolina": ("sooji", "suji", "rava", "semolina"),
    "rice": ("chawal", "chaawal", "rice"),
    # Bare "dal"/"daal" is also the verb "put" ("daal do"), so only named lentils count.
    "lentils": (
        "toor dal",
        "arhar dal",
        "moong dal",
        "masoor dal",
        "urad dal",
        "chana dal",
        "lentils",
    ),
    "khoya": ("khoya", "khoa", "mawa"),
    "cashews": ("kaju", "cashew", "cashews"),
    "raisins": ("kishmish", "raisins"),
    "almonds": ("badam", "baadam", "almonds"),
    "tea leaves": ("chai patti", "chai ki patti", "tea leaves"),
    "lemon": ("nimbu", "neembu", "lemon"),
}

# context_key -> trigger words. The first matching context in the cue's segment wins.
CONTEXTS: dict[str, tuple[str, ...]] = {
    "tempering": ("tadka", "tadke", "chhaunk", "chhonk", "baghaar", "tempering"),
    "marination": ("marinate", "marinade", "lapet", "maslo mein rakh"),
    "dough": ("goondh", "gundh", "goondhna", "dough", "aata lagana"),
    "garnish": ("garnish", "upar se", "sajane", "sajaane"),
    "sweet": ("halwa", "kheer", "meetha", "ladoo", "laddu", "barfi"),
    "tea": ("chai",),
    "curry": ("sabzi", "sabji", "curry", "gravy", "tari", "masala bana"),
    "batter": ("ghol", "batter"),
}

# Action verbs that make a transcript line a cooking step rather than chatter.
ACTION_WORDS: tuple[str, ...] = (
    "daal",
    "daalo",
    "dalo",
    "daalna",
    "daalte",
    "daal do",
    "dal do",
    "daaliye",
    "dalein",
    "bhuno",
    "bhunna",
    "bhoon",
    "pakao",
    "pakana",
    "pakne",
    "pak",
    "milao",
    "milana",
    "mila",
    "chalao",
    "chalate",
    "chalana",
    "kaato",
    "kaat",
    "kaddukas",
    "ghis",
    "ubaal",
    "ubal",
    "garam karo",
    "garam kar",
    "dhak",
    "dhako",
    "nikaal",
    "nikalo",
    "rakh",
    "rakho",
    "chhaan",
    "pees",
    "goondh",
    "tal",
    "talo",
    "sek",
    "seko",
    "bhigo",
    "bhigona",
    "add",
    "cook",
    "stir",
    "mix",
    "fry",
    "boil",
    "heat",
    "chop",
    "grate",
    "simmer",
    "pour",
    "cover",
)

# Spoken visual/sensory checkpoints. Regex fragments, matched case-insensitively.
CHECKPOINT_PATTERNS: tuple[str, ...] = (
    r"jab tak [^.,;!?]+?(?:na ho jaye|ho jaye|ho jaaye|na ho|ho jata|ho jaata|aa jaye"
    r"|aane lage|chhod de|chhodne lage)",
    r"jab [^.,;!?]+?(?:ho jaye|ho jaaye|aa jaye|aane lage|chhod de|chhodne lage)(?: tab| toh)?",
    r"(?:tel|ghee) chhod(?:ne lage|de|ta hai)",
    r"until [^.,;!?]+",
    r"(?:sunehra|golden|brown|bhoora|naram|soft|gaadha|thick|halka bhoora)[^.,;!?]{0,40}",
    r"[^.,;!?]{0,30}(?:khushboo|smell|aroma) aane lage",
)

# Explicitly stated amounts ("2 cup doodh", "ek chammach ghee"). These are what the cook
# actually said, so they are recorded as STATED, never as calibrated.
NUMBER_WORDS: dict[str, str] = {
    "aadha": "0.5",
    "adha": "0.5",
    "half": "0.5",
    "paav": "0.25",
    "pav": "0.25",
    "ek": "1",
    "one": "1",
    "dedh": "1.5",
    "do": "2",
    "two": "2",
    "dhai": "2.5",
    "teen": "3",
    "three": "3",
    "chaar": "4",
    "char": "4",
    "four": "4",
    "paanch": "5",
    "panch": "5",
    "five": "5",
}
UNITS: tuple[str, ...] = (
    "cup",
    "cups",
    "katori",
    "katoriyan",
    "glass",
    "chammach",
    "chamach",
    "spoon",
    "spoons",
    "tsp",
    "tbsp",
    "teaspoon",
    "tablespoon",
    "gram",
    "grams",
    "g",
    "kg",
    "kilo",
    "ml",
    "litre",
    "liter",
    "l",
    "packet",
)

DISHES: dict[str, tuple[str, ...]] = {
    "Gajar ka Halwa": ("gajar ka halwa", "gajar halwa", "gaajar ka halwa"),
    "Masala Chai": ("masala chai", "adrak wali chai", "chai"),
    "Khichdi": ("khichdi", "khichri"),
    "Dal Tadka": ("dal tadka", "daal tadka"),
    "Sarson ka Saag": ("sarson ka saag", "saag"),
    "Til Ladoo": ("til ladoo", "til ke laddu"),
    "Kheer": ("kheer",),
    "Halwa": ("halwa",),
}
