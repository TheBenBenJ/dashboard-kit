"""Version-controlled football stadium backdrops and fallback club crests.

Merged with `routine-config.json` (`foot.stades`) at build time so production
deployments always receive every Ligue 1 and European stadium photo even when
the live server's `routine-config.json` is preserved across deploys.
"""

from __future__ import annotations

DEFAULT_STADIUMS: dict[str, dict[str, str]] = {
    "Roazhon Park": {
        "club": "Rennes",
        "image": "https://thumb.wikimedia.org/wikipedia/commons/thumb/d/d0/Le_Roazhon_Park_de_jour_en_2021.jpg/1280px-Le_Roazhon_Park_de_jour_en_2021.jpg",
        "credit": "Photo Wikimedia Commons, Le Roazhon Park de jour en 2021",
    },
    "Parc des Princes": {
        "club": "Paris-SG",
        "image": "https://thumb.wikimedia.org/wikipedia/commons/thumb/f/f4/Paris_Parc_des_Princes_1.jpg/1280px-Paris_Parc_des_Princes_1.jpg",
        "credit": "Photo Wikimedia Commons, Paris Parc des Princes 1",
    },
    "Stade Pierre-Mauroy": {
        "club": "Lille",
        "image": "https://thumb.wikimedia.org/wikipedia/commons/thumb/a/aa/Lille_vs_PSG_2019_-_Stade_Pierre_Mauroy.jpg/1280px-Lille_vs_PSG_2019_-_Stade_Pierre_Mauroy.jpg",
        "credit": "Photo Wikimedia Commons, Lille vs PSG 2019 - Stade Pierre Mauroy",
    },
    "Stade Charléty": {
        "club": "Paris FC",
        "image": "https://thumb.wikimedia.org/wikipedia/commons/thumb/e/eb/Paris_Stade_S%C3%A9bastien_Charl%C3%A9ty.jpg/1280px-Paris_Stade_S%C3%A9bastien_Charl%C3%A9ty.jpg",
        "credit": "Photo Wikimedia Commons, Paris Stade Sébastien Charléty",
    },
    "Stade Vélodrome": {
        "club": "Marseille",
        "image": "https://thumb.wikimedia.org/wikipedia/commons/thumb/f/fe/Marseille_Basilique_Notre-Dame-de-la-Garde_Vue_sur_le_V%C3%A9lodrome_2.jpg/1280px-Marseille_Basilique_Notre-Dame-de-la-Garde_Vue_sur_le_V%C3%A9lodrome_2.jpg",
        "credit": "Photo Wikimedia Commons, Marseille Basilique Notre-Dame-de-la-Garde Vue sur le Vélodrome 2",
    },
    "Groupama Stadium": {
        "club": "Lyon",
        "image": "https://thumb.wikimedia.org/wikipedia/commons/thumb/d/d2/Int%C3%A9rieur_POL.JPG/1280px-Int%C3%A9rieur_POL.JPG",
        "credit": "Photo Wikimedia Commons, Intérieur POL",
    },
    "Allianz Riviera": {
        "club": "Nice",
        "image": "https://thumb.wikimedia.org/wikipedia/fr/thumb/8/8c/Allianzrivierainauguration.jpg/1280px-Allianzrivierainauguration.jpg",
        "credit": "Photo Wikimedia Commons, Allianzrivierainauguration",
    },
    "Stade Louis-II": {
        "club": "Monaco",
        "image": "https://upload.wikimedia.org/wikipedia/commons/7/78/Panoramio_-_V%26A_Dudush_-_stade_Louis_II.jpg",
        "credit": "Photo Wikimedia Commons, Panoramio - V&A Dudush - stade Louis II",
    },
    "Stade Francis-Le Blé": {
        "club": "Brest",
        "image": "https://thumb.wikimedia.org/wikipedia/commons/thumb/f/fe/Vue_panoramique_du_stade_depuis_tribune_Eurodif.jpg/1280px-Vue_panoramique_du_stade_depuis_tribune_Eurodif.jpg",
        "credit": "Photo Wikimedia Commons, Vue panoramique du stade depuis tribune Eurodif",
    },
    "Stade du Moustoir": {
        "club": "Lorient",
        "image": "https://thumb.wikimedia.org/wikipedia/commons/thumb/b/b1/Stade_du_Moustoir.jpg/1280px-Stade_du_Moustoir.jpg",
        "credit": "Photo Wikimedia Commons, Stade du Moustoir",
    },
    "Stade Bollaert-Delelis": {
        "club": "Lens",
        "image": "https://thumb.wikimedia.org/wikipedia/commons/thumb/6/6d/Stade_Bollaert_Delelis.JPG/1280px-Stade_Bollaert_Delelis.JPG",
        "credit": "Photo Wikimedia Commons, Stade Bollaert Delelis",
    },
    "Stadium de Toulouse": {
        "club": "Toulouse",
        "image": "https://thumb.wikimedia.org/wikipedia/commons/thumb/e/e9/Stadium-Lory.jpg/1280px-Stadium-Lory.jpg",
        "credit": "Photo Wikimedia Commons, Stadium-Lory",
    },
    "Stade de l'Aube": {
        "club": "Troyes",
        "image": "https://thumb.wikimedia.org/wikipedia/fr/thumb/a/a2/Fa%C3%A7ade_du_stade_de_l%27Aube.jpeg/1280px-Fa%C3%A7ade_du_stade_de_l%27Aube.jpeg",
        "credit": "Photo Wikimedia Commons, Façade du stade de l'Aube",
    },
    "Stade de la Meinau": {
        "club": "Strasbourg",
        "image": "https://thumb.wikimedia.org/wikipedia/commons/thumb/f/f1/Stade_de_la_Meinau_-_Vue_depuis_les_gradins_-_pelouse_%281%29.jpg/1280px-Stade_de_la_Meinau_-_Vue_depuis_les_gradins_-_pelouse_%281%29.jpg",
        "credit": "Photo Wikimedia Commons, Stade de la Meinau - Vue depuis les gradins - pelouse (1)",
    },
    "Stade de l'Abbé-Deschamps": {
        "club": "Auxerre",
        "image": "https://upload.wikimedia.org/wikipedia/commons/9/91/Stade_de_l%27Abb%C3%A9_Deschamps.png",
        "credit": "Photo Wikimedia Commons, Stade de l'Abbé Deschamps",
    },
    "MMArena": {
        "club": "Le Mans",
        "image": "https://thumb.wikimedia.org/wikipedia/en/thumb/e/e2/20110514163046089_ULM.jpg/1280px-20110514163046089_ULM.jpg",
        "credit": "Photo Wikimedia Commons, 20110514163046089 ULM",
    },
    "Stade Raymond-Kopa": {
        "club": "Angers",
        "image": "https://thumb.wikimedia.org/wikipedia/commons/thumb/f/fb/Stade_Jean_Bouin_Angers_2.JPG/1280px-Stade_Jean_Bouin_Angers_2.JPG",
        "credit": "Photo Wikimedia Commons, Stade Jean Bouin Angers 2",
    },
    "Stade Océane": {
        "club": "Le Havre",
        "image": "https://upload.wikimedia.org/wikipedia/commons/5/5d/Int%C3%A9rieur_stade_Oc%C3%A9ane.jpg",
        "credit": "Photo Wikimedia Commons, Intérieur stade Océane",
    },
    "Goffertstadion": {
        "club": "NEC Nijmegen",
        "image": "https://thumb.wikimedia.org/wikipedia/commons/thumb/7/73/Goffertstadion_N.E.C._Nijmegen.jpg/1280px-Goffertstadion_N.E.C._Nijmegen.jpg",
        "credit": "Photo Wikimedia Commons, Goffertstadion N.E.C. Nijmegen",
    },
}

DEFAULT_CLUB_CRESTS: dict[str, str] = {
    "nec nijmegen": "https://a.espncdn.com/i/teamlogos/soccer/500/147.png",
    "nijmegen": "https://a.espncdn.com/i/teamlogos/soccer/500/147.png",
}
