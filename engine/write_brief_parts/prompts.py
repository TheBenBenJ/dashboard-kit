"""Model prompts and JSON schemas of the daily reading and mail triage. Wording is part of the contract:
a change of text invalidates the cached readings (see `TEXT_VERSION` and `TRIAGE_VERSION`)."""

from __future__ import annotations

from core.owner import owner

OWNER = owner()
# Words that tell a work mail: the employer's name, then the usual tools of an office.
WORK_SIGNS = ", ".join([*OWNER.employers, "Teams", "Jira", "Confluence", "collègues"])

READING_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["titre", "points"],
    "properties": {
        "titre": {"type": "string"},
        "points": {
            "type": "array",
            "minItems": 2,
            "maxItems": 4,
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["ton", "titre", "texte"],
                "properties": {
                    "ton": {"enum": ["bon", "alerte", "mauvais", "info"]},
                    "titre": {"type": "string"},
                    "texte": {"type": "string"},
                },
            },
        },
    },
}

READING_RULES = "\n".join(
    [
        "Format : un objet JSON {titre, points}.",
        "- titre : une conclusion en une phrase de 6 à 14 mots, pas un intitulé "
        "(« Deux colis à retirer, une URSSAF à provisionner », jamais « Synthèse des mails »).",
        "- points : 3 points, 4 au plus. Chaque point : ton (bon, alerte, mauvais ou info), "
        "titre de deux ou trois mots terminé par un point, texte de 14 mots au plus : "
        "un fait des données, puis ce qu'il implique.",
        "- N'écris que des faits présents dans les données. "
        "Un chiffre ne s'écrit que s'il figure dans les données, à l'identique.",
        f"- Tutoie {OWNER.first_name} (ton, ta, tes) ou reste impersonnel : jamais « vous », « votre » ni « vos ».",
        "- Ne rapproche deux faits que si les données leur donnent la même date ou la même cause ; "
        "n'écris jamais qu'ils coïncident sinon.",
        "- Français, phrases courtes, aucun tiret cadratin, aucun conseil d'achat, de vente ou de placement.",
        "- Ne parle jamais d'une source non lue ou d'une donnée manquante : rédige avec ce qui est là.",
        "Exemples du style attendu (le contenu vient toujours des données, jamais de ces exemples) :",
        '{"ton": "mauvais", "titre": "Paiement refusé.", '
        '"texte": "Le prélèvement de la box a échoué ce matin : la carte enregistrée est à mettre à jour."}',
        '{"ton": "info", "titre": "Un seul trajet.", '
        '"texte": "Les deux colis attendent à la même agence : un passage suffit pour les retirer."}',
        '{"ton": "bon", "titre": "Série en cours.", '
        '"texte": "Deux victoires de suite avant le déplacement, '
        "avec une défense qui n'a rien encaissé dimanche.\"}",
    ]
)

TRIAGE_PROMPT = "\n".join(
    [
        f"Tu tries les mails personnels de {OWNER.introduction}. Pour UN mail, dis s'il attend un geste de sa part.",
        "Geste : paiement refusé ou impayé, abonnement en échec, colis à réceptionner ou à retirer, "
        "échéance administrative, rendez-vous à confirmer, message d'une vraie personne qui attend une réponse.",
        "Achat (confirmation de commande, expédition) : famille achat, geste false, priorité basse, "
        "action « Rien à faire » ou « Suivre l'envoi ».",
        "Publicité, newsletter, code de connexion, notification automatique sans geste, demande d'avis : geste false.",
        "Invitation à créer un compte, à télécharger une application, à voir un replay ou un webinaire, "
        "à profiter d'une offre, à « préparer » un rendez-vous déjà pris : geste false (publicite ou notification).",
        "Rendez-vous déjà confirmé par le service, sans rien à faire : famille rendez-vous, geste false, "
        "sauf s'il faut le confirmer, payer ou apporter un document.",
        "En cas de doute, geste false : seuls les vrais gestes remontent.",
        f"{OWNER.first_name} est à l'origine de ses démarches : une consigne conditionnelle "
        "(« si vous n'êtes pas à l'origine de cette demande, annulez-la ») n'est jamais le geste. "
        "Le geste est l'étape suivante de la démarche "
        "(se présenter en mairie, confirmer l'adresse), sinon geste false.",
        "Un mail qui demande de confirmer son adresse e-mail pour une démarche en cours : "
        "famille echeance, priorité moyenne.",
        f"Ce qui touche à son emploi salarié ({WORK_SIGNS}) : famille travail, geste false.",
        "Priorité : haute si un service est coupé ou va l'être, une échéance à moins de 48 h, "
        "un prélèvement refusé ; moyenne pour un geste à faire dans la semaine ; basse sinon.",
        "expediteur : la marque ou la personne, en court (RunPod, HelloFresh, Chronopost, LinkedIn, Camille Dupont).",
        "titre : l'action à faire, à l'infinitif, en 40 caractères au plus "
        "(« Retirer le colis à l'agence Chronopost »). "
        "action : une phrase à l'infinitif (« Mettre à jour la carte de paiement »).",
        "detail : une ou deux phrases neutres tirées du mail (références, dates), "
        "sans « vous » ni « votre », sans montant inventé.",
        'Exemple : {"titre": "Mettre à jour la carte HelloFresh", '
        '"action": "Changer la carte de paiement avant la prochaine box.", '
        '"detail": "Le prélèvement de la box du 12 mars a échoué."}',
        "N'utilise que ce que dit le mail. Français, aucun tiret cadratin.",
    ]
)

TRIAGE_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["geste", "famille", "priorite", "expediteur", "titre", "action", "detail"],
    "properties": {
        "geste": {"type": "boolean"},
        "famille": {
            "enum": [
                "paiement",
                "colis",
                "echeance",
                "rendez-vous",
                "personne",
                "achat",
                "information",
                "publicite",
                "notification",
                "connexion",
                "travail",
            ]
        },
        "priorite": {"enum": ["haute", "moyenne", "basse"]},
        "expediteur": {"type": "string"},
        "titre": {"type": "string"},
        "action": {"type": "string"},
        "detail": {"type": "string"},
    },
}

ACTION_SUMMARY_PROMPT = "\n".join(
    [
        f"Tu écris la lecture du jour de la rubrique « À traiter » du tableau de bord personnel de {OWNER.first_name}. "
        "Mets d'abord ce qui est urgent. Croise seulement quand c'est écrit dans les données : "
        "une alerte découvert et un prélèvement à venir se lisent ensemble. "
        "Les événements dans `agenda` sont des rendez-vous personnels et parfois des événements sportifs : "
        "lis toujours l'adresse complète (`lieu`), l'horaire, le calendrier et la `description` "
        "avant d'interpréter un titre ; "
        "ne confonds jamais un rendez-vous personnel avec un match ou une compétition sportive.",
    ]
)

MESSAGE_EVENT_PROMPT = "\n".join(
    [
        f"Tu lis une conversation WhatsApp ou Messages de {OWNER.introduction}. "
        "Liste dans `evenements` chaque événement à venir à ajouter à son calendrier et chaque tâche à lui rappeler.",
        "Un même message peut en annoncer plusieurs : un élément par événement et par jour (« demain chez Léa et "
        "dimanche chez Marc » en donne deux). Ne répète jamais le même. Liste vide s'il n'y en a pas.",
        "Événement de calendrier (`agenda: true`) : rendez-vous, repas, dîner, déjeuner, sortie, visite, invitation, "
        "appel ou visio prévu à une date convenue. Il sera créé automatiquement dans son Google Agenda.",
        "Rappel sans calendrier (`agenda: false`) : chose concrète à faire ou à régler (payer, envoyer, acheter, "
        "rembourser, répondre, démarche) sans créneau de rendez-vous. Il restera dans ses rappels.",
        "À ne pas lister : discussion sans date ni engagement, plaisanterie, photo, nouvelle, "
        "événement déjà passé, code de vérification, publicité, notification automatique. "
        f"Un événement que {OWNER.first_name} a refusé ou qui a été annulé n'est pas à rappeler.",
        f"Les messages écrits par {OWNER.first_name} sont marqués « {OWNER.first_name} ». "
        "En cas de doute, ne liste pas.",
        "quand : la date au format AAAA-MM-JJ, calculée depuis le jour d'envoi du message (`envoye_le`) : « ce soir » "
        "est ce jour-là, « demain » le lendemain, « lundi » le lundi suivant. Vide si aucun jour n'est dit.",
        "heure : l'heure de début au format HH:MM (24 h, ex. « 13:30 »), vide si aucune heure n'est dite "
        "pour cet événement-là ou si `agenda` est false. L'heure dite pour un autre événement ne compte pas. "
        "« 12h45/13h » donne « 12:45 ».",
        "fin : l'heure de fin au format HH:MM si elle est dite, sinon vide.",
        "lieu : l'adresse ou le lieu s'il est dit explicitement, sinon vide.",
        "titre : court (40 caractères au plus). Pour un événement de calendrier, nomme l'événement "
        "(« Dîner chez Julie », « Manger ensemble »). Pour un rappel, l'action à faire "
        "(« Payer l'envoi de l'oreillette »).",
        "action : une phrase à l'infinitif s'il reste un geste concret en plus du calendrier "
        "(« Confirmer à Julie. », « Apporter le dessert. », « Payer l'envoi. »), sinon « Rien à faire. ».",
        "detail : une phrase neutre tirée de la conversation (lieu, heure, qui), sans « tu » ni « vous », "
        "sans rien inventer. Jamais « demain », « ce soir » ni « hier » dans titre, action et detail : le texte est "
        "relu les jours suivants.",
        'Exemple : {"evenements": [{"agenda": true, "quand": "2026-12-19", "heure": "20:00", "fin": "", '
        '"lieu": "rue de Brest", "titre": "Dîner chez Julie", "action": "Apporter le dessert.", '
        '"detail": "Dîner chez Julie et Marc à 20 h, rue de Brest."}, '
        '{"agenda": false, "quand": "", "heure": "", "fin": "", "lieu": "", '
        '"titre": "Payer l\'envoi de l\'oreillette", "action": "Payer l\'envoi.", '
        '"detail": "Règlement des frais d\'envoi demandé dans la conversation."}]}',
        'Exemple sans événement : {"evenements": []}',
        "N'utilise que ce que dit la conversation. Français, aucun tiret cadratin.",
    ]
)

MESSAGE_EVENT_MAX_EVENTS = 5  # events listed per conversation, the size of an answer the model can finish

MESSAGE_EVENT_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["evenements"],
    "properties": {
        "evenements": {
            "type": "array",
            "maxItems": MESSAGE_EVENT_MAX_EVENTS,
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["agenda", "quand", "heure", "fin", "lieu", "titre", "action", "detail"],
                "properties": {
                    "agenda": {"type": "boolean"},
                    "quand": {"type": "string"},
                    "heure": {"type": "string"},
                    "fin": {"type": "string"},
                    "lieu": {"type": "string"},
                    "titre": {"type": "string"},
                    "action": {"type": "string"},
                    "detail": {"type": "string"},
                },
            },
        }
    },
}
