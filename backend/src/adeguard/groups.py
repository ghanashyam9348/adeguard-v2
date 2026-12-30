"""Sort report groups (clusters) into areas a clinician would look under.

Clustering knows nothing about medicine: it puts "expired product" next to "fainting". These keyword
rules place each group by its coded symptoms. They stand in for the MedDRA hierarchy, which needs a
licence.
"""

import re
from collections.abc import Iterable
from typing import Literal

Kind = Literal["health", "protection", "handling", "mixed"]

# The first pattern that matches a term decides where it counts.
PATTERNS: list[tuple[Kind, str, str]] = [
    (
        "protection",
        "Illness despite vaccination",
        r"vaccination failure|drug ineffective|breakthrough|zoster|covid-19|sars-cov"
        r"|influenza(?! like)|syncytial|rotavirus|varicella",
    ),
    ("handling", "Storage and expiry", r"storage|expired|distribution|availability"),
    (
        "handling",
        "Preparation and equipment",
        r"preparation|syringe|needle|device|contaminat|exposure via",
    ),
    (
        "handling",
        "Timing and number of doses",
        r"schedule|incomplete course|extra dose|dose omission|interchange",
    ),
    (
        "handling",
        "Wrong product, dose, person or site",
        r"wrong|underdose|overdose|incorrect|inappropriate|prescribing|off label"
        r"|administration error|vaccination error|product use",
    ),
    (
        "health",
        "Injection site and arm",
        r"(injection|vaccination) site|cellulitis|limb|extremity|joint injury"
        r"|peripheral swelling|skin warm|mobility",
    ),
    (
        "health",
        "Fainting and dizziness",
        r"syncope|dizz|consciousness|pallor|unresponsive",
    ),
    (
        "health",
        "Skin and allergy",
        r"rash|urticaria|prurit|anaphyla|erythema|blister|hypersens",
    ),
    (
        "health",
        "Heart and chest",
        r"card|atrial|palpitation|chest pain|dyspnoea|pulmonary",
    ),
    (
        "health",
        "Nerves, seizures and hearing",
        r"seizure|convulsion|guillain|weakness|tinnitus|deaf|hypoacusis|lumbar|paraesthesia"
        r"|gait|electroenceph|audiogram|immunoglobulin therapy",
    ),
    (
        "health",
        "Fever, aches and feeling unwell",
        r"pyrexia|chills|headache|fatigue|malaise|nausea|vomiting|myalgia|arthralgia|^pain$"
        r"|feeling abnormal|influenza like|illness",
    ),
]
RULES = [(kind, area, re.compile(pattern, re.IGNORECASE)) for kind, area, pattern in PATTERNS]

# Below this share of reports, the coded symptoms say too little about the group as a whole.
MIN_SHARE = 0.25
# An error that harmed nobody is rarely serious. Above this rate, the codes may be hiding harm.
MAX_SERIOUS_HANDLING = 0.10

UNCLEAR: tuple[Kind, str] = ("mixed", "Needs a closer look")


def place(symptoms: Iterable[tuple[str, float]], serious_rate: float) -> tuple[Kind, str]:
    """The kind and area whose terms are most common in the group."""
    totals: dict[tuple[Kind, str], float] = {}
    for term, share in symptoms:
        for kind, area, pattern in RULES:
            if pattern.search(term):
                totals[kind, area] = totals.get((kind, area), 0) + share
                break
    if not totals or sum(totals.values()) < MIN_SHARE:
        return UNCLEAR
    best = max(totals, key=lambda key: totals[key])
    if best[0] == "handling" and serious_rate >= MAX_SERIOUS_HANDLING:
        return UNCLEAR
    return best
