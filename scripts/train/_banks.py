"""Synthetic entity banks for BanglaTau-Train.

Everything here is fictional and deliberately disjoint from the frozen v1.0
task set:

* names / occupations / cities are *not* the lists in ``scripts/taskgen.py``;
* phone numbers use suffixes the frozen DBs never use (9xx instead of 1xx);
* NID last-4s, DOBs and record ids use disjoint ranges too.

The banks are shared by ``build_train_dbs.py`` and ``gen_train_tasks.py`` so
that the DB and its tasks cannot drift apart.
"""

from __future__ import annotations

# New persona banks -- none of these strings appear in scripts/taskgen.py.
NAMES_TRAIN: tuple[str, ...] = (
    "Nazmul Karim",
    "Shamima Begum",
    "Arifuzzaman Khan",
    "Rehana Parvin",
    "Delwar Hossain",
    "Moushumi Akter",
    "Tanbir Rahman",
    "Julekha Begum",
    "Sabbir Ahmed",
    "Farzana Islam",
    "Kamal Uddin",
    "Nusrat Jahan",
    "Habibur Rahman",
    "Mariam Begum",
    "Iqbal Hossain",
    "Sultana Razia",
    "Rakibul Hasan",
    "Ayesha Siddika",
    "Mahfuzur Rahman",
    "Parveen Akter",
)

OCCUPATIONS_TRAIN: tuple[str, ...] = (
    "handloom weaver",
    "tea-stall owner",
    "college student",
    "auto-rickshaw driver",
    "tailor",
    "fish trader",
    "warehouse clerk",
    "beautician",
    "farm labourer",
    "bus conductor",
    "mobile repairer",
    "home tutor",
    "grocer",
    "nurse",
    "construction supervisor",
)

CITIES_TRAIN: tuple[str, ...] = (
    "Pabna",
    "Bhola",
    "Meherpur",
    "Naogaon",
    "Gopalganj",
    "Sherpur",
    "Bandarban",
    "Sunamganj",
    "Chapai Nawabganj",
    "Jhalokati",
    "Pirojpur",
    "Netrokona",
    "Joypurhat",
    "Barguna",
    "Kurigram",
)

TEMPERAMENTS_TRAIN: tuple[str, ...] = (
    "keeps asking for receipts",
    "speaks softly and slowly",
    "uses slang and jokes",
    "confused by digits on screen",
    "hurried and clipped",
    "wants everything in writing",
    "checks every number twice",
    "new to the app",
    "suspicious of automated replies",
    "polite but forgetful",
)

# Disjoint phone suffix block.  Frozen DBs use 101-112 (mfs) and 101-110/111
# (others); 9xx is reserved for training only.
PHONE_SUFFIX_START = 901

# Disjoint NID last-4 block; frozen DBs use values such as 4821/1092/7128.
NID_START = 9001

# Disjoint DOB block: 1982-1989 and 2000-2001 (frozen set uses 1978/1991/1996/1997).
DOB_YEARS: tuple[int, ...] = (1982, 1983, 1984, 1985, 1986, 1987, 1988, 2000, 2001)


def persona(index: int) -> str:
    """A fresh persona string, formatted differently from taskgen.persona_for."""
    name = NAMES_TRAIN[index % len(NAMES_TRAIN)]
    age = 24 + (index * 3) % 39
    occ = OCCUPATIONS_TRAIN[(index // 2) % len(OCCUPATIONS_TRAIN)]
    city = CITIES_TRAIN[(index // 3) % len(CITIES_TRAIN)]
    temp = TEMPERAMENTS_TRAIN[(index // 5) % len(TEMPERAMENTS_TRAIN)]
    return f"{name} | age {age} | {occ}, {city} | {temp}"


def nid_last4(index: int) -> str:
    return str(NID_START + (index % 900))


def dob(index: int) -> str:
    year = DOB_YEARS[index % len(DOB_YEARS)]
    month = 1 + (index // 3) % 12
    day = 2 + (index // 7) % 26
    return f"{year:04d}-{month:02d}-{day:02d}"


# Each domain gets its own 9xx sub-block so train domains are mutually disjoint too.
_SUFFIX_BASE: dict[str, int] = {
    "01000000": 901,  # mfs 901-930, utility_bill 931-960
    "01710000": 901,  # fcommerce 901-920, rideshare 921-940
    "01810000": 901,  # bank 901-920, eticket 921-940
    "01910000": 901,  # telecom 901-930
}


def phone(prefix: str, index: int, *, block: int = 0) -> str:
    """Build a train-only 11-digit phone number from a domain prefix.

    ``block`` selects a non-overlapping 30-number slice for domains that share
    a prefix (e.g. MFS and utility bill).
    """
    suffix = _SUFFIX_BASE[prefix] + block * 30 + (index % 30)
    return f"{prefix}{suffix:03d}"


MFS_PREFIX = "01000000"
FCOMMERCE_PREFIX = "01710000"
BANK_PREFIX = "01810000"
TELECOM_PREFIX = "01910000"
UTILITY_PREFIX = "01000000"  # same reserved pattern, different suffix block
RIDESHARE_PREFIX = "01710000"
ETICKET_PREFIX = "01810000"
