"""The usual strength exercises under their French names, so that a typed one finds its pictures and its muscles.

`reference` is the identifier in free-exercise-db (public domain), read by `collectors/exercises.py`; `group` is the
word the programme shows beside the exercise. A name may carry more than an exercise (« Squat 4 x 8 »): the longest
known name it holds wins, so « développé couché incliné » is never taken for « développé couché ».
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

CHEST, BACK, SHOULDERS, ARMS = "Pecs", "Dos", "Épaules", "Bras"
LEGS, HIPS, CALVES, TRUNK = "Jambes", "Ischios et fessiers", "Mollets", "Tronc"


@dataclass(frozen=True, slots=True)
class KnownExercise:
    """An exercise of the public database and the French names it goes by, without accents."""

    reference: str
    group: str
    names: tuple[str, ...]


KNOWN_EXERCISES = (
    KnownExercise("Barbell_Bench_Press_-_Medium_Grip", CHEST, ("developpe couche", "bench press")),
    KnownExercise("Dumbbell_Bench_Press", CHEST, ("developpe couche haltere",)),
    KnownExercise("Incline_Dumbbell_Press", CHEST, ("developpe incline", "developpe couche incline")),
    KnownExercise("Decline_Barbell_Bench_Press", CHEST, ("developpe decline", "developpe couche decline")),
    KnownExercise("Dumbbell_Flyes", CHEST, ("ecarte couche", "ecarte haltere", "ecarte")),
    KnownExercise("Butterfly", CHEST, ("pec deck", "butterfly")),
    KnownExercise("Machine_Bench_Press", CHEST, ("chest press", "presse pectoraux")),
    KnownExercise("Pushups", CHEST, ("pompe", "push up")),
    KnownExercise("Dips_-_Chest_Version", CHEST, ("dip", "dips")),
    KnownExercise("Pullups", BACK, ("traction", "pull up")),
    KnownExercise("Chin-Up", BACK, ("traction supination", "chin up")),
    KnownExercise("Wide-Grip_Lat_Pulldown", BACK, ("tirage vertical", "tirage poitrine", "tirage nuque")),
    KnownExercise("Seated_Cable_Rows", BACK, ("tirage horizontal", "rowing poulie", "rowing prise neutre")),
    KnownExercise("Bent_Over_Barbell_Row", BACK, ("rowing", "rowing barre")),
    KnownExercise("One-Arm_Dumbbell_Row", BACK, ("rowing haltere", "rowing unilateral")),
    KnownExercise("Barbell_Deadlift", BACK, ("souleve de terre", "deadlift")),
    KnownExercise("Hyperextensions_Back_Extensions", BACK, ("extension lombaire", "banc a lombaire", "lombaire")),
    KnownExercise("Dumbbell_Shoulder_Press", SHOULDERS, ("developpe militaire", "developpe epaule")),
    KnownExercise("Side_Lateral_Raise", SHOULDERS, ("elevation laterale",)),
    KnownExercise("Front_Dumbbell_Raise", SHOULDERS, ("elevation frontale",)),
    KnownExercise("Cable_Rear_Delt_Fly", SHOULDERS, ("rear deltoide", "oiseau poulie")),
    KnownExercise("Reverse_Flyes", SHOULDERS, ("oiseau", "elevation arriere")),
    KnownExercise("Face_Pull", SHOULDERS, ("face pull", "tirage visage")),
    KnownExercise("Barbell_Shrug", SHOULDERS, ("shrug", "haussement d epaule")),
    KnownExercise("Dumbbell_Bicep_Curl", ARMS, ("curl", "curl biceps", "curl haltere")),
    KnownExercise("Barbell_Curl", ARMS, ("curl barre",)),
    KnownExercise("Hammer_Curls", ARMS, ("curl marteau", "curl prise marteau")),
    KnownExercise("Triceps_Pushdown", ARMS, ("extension triceps", "triceps poulie", "triceps")),
    KnownExercise("Bench_Dips", ARMS, ("dips banc", "dip banc")),
    KnownExercise("Barbell_Squat", LEGS, ("squat",)),
    KnownExercise("Bodyweight_Squat", LEGS, ("squat sans poids", "squat poids du corps")),
    KnownExercise("Goblet_Squat", LEGS, ("goblet squat", "squat gobelet")),
    KnownExercise("Leg_Press", LEGS, ("presse a cuisse", "presse cuisse", "leg press")),
    KnownExercise("Dumbbell_Lunges", LEGS, ("fente",)),
    KnownExercise("Leg_Extensions", LEGS, ("leg extension", "extension de jambe")),
    KnownExercise("Lying_Leg_Curls", LEGS, ("leg curl", "flexion de jambe")),
    KnownExercise("Romanian_Deadlift", HIPS, ("souleve de terre roumain", "souleve de terre jambe tendue")),
    KnownExercise("Barbell_Hip_Thrust", HIPS, ("hip thrust",)),
    KnownExercise("Butt_Lift_Bridge", HIPS, ("pont fessier", "releve de bassin", "pont")),
    KnownExercise("Standing_Calf_Raises", CALVES, ("mollet", "extension mollet", "mollet debout")),
    KnownExercise("Seated_Calf_Raise", CALVES, ("mollet assis",)),
    KnownExercise("Plank", TRUNK, ("gainage", "planche")),
    KnownExercise("Side_Bridge", TRUNK, ("gainage lateral", "planche laterale", "gainage cote")),
    KnownExercise("Crunches", TRUNK, ("crunch", "abdo", "abdominaux")),
    KnownExercise("Hanging_Leg_Raise", TRUNK, ("releve de jambe",)),
    KnownExercise("Russian_Twist", TRUNK, ("russian twist", "rotation russe")),
    KnownExercise("Cat_Stretch", TRUNK, ("chat vache", "dos rond dos creux")),
    KnownExercise("Superman", TRUNK, ("superman",)),
)


def _plain(name: str) -> str:
    """Lower case words, without accents, punctuation nor plural: « Élévations latérales » → « elevation laterale »."""
    letters = unicodedata.normalize("NFKD", name.casefold())
    words = re.findall(r"[a-z0-9]+", "".join(letter for letter in letters if not unicodedata.combining(letter)))
    return " ".join(word.rstrip("s") for word in words)


_BY_NAME = {_plain(name): known for known in KNOWN_EXERCISES for name in known.names}
_LONGEST_FIRST = sorted(_BY_NAME, key=len, reverse=True)


def known_exercise(name: str) -> KnownExercise | None:
    """The exercise of the public database a typed name speaks of, None for one it does not know."""
    said = f" {_plain(name)} "
    return next((_BY_NAME[known] for known in _LONGEST_FIRST if f" {known} " in said), None)
