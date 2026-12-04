"""Import du fichier Agribalyse (CSV) dans la base PostgreSQL.

Stratégie : on vide complètement les tables avant l'import
(aucune hypothèse sur l'état de la base au lancement).
Prérequis : pip install psycopg2-binary
"""
import csv
import psycopg2

# ---- Paramètres codés en dur (autorisé par le sujet) ----
FICHIER_CSV = "agribalyse-31-detail-par-ingredient.csv"
BINOME = "04"  # <-- remplacer par votre numéro de binôme
CONNEXION = dict(
    host="appli-pfe.ec-nantes.fr",
    user=f"infoia_{BINOME}",
    password="claude",
    dbname=f"infoia_{BINOME}",
)

# Colonnes d'impact du CSV -> colonnes de la table composition (même ordre)
IMPACTS = [
    ("Score unique EF", "score_unique_ef"),
    ("Changement climatique", "changement_climatique"),
    ("Appauvrissement de la couche d'ozone", "appauvrissement_ozone"),
    ("Rayonnements ionisants", "rayonnements_ionisants"),
    ("Formation photochimique d'ozone", "formation_photochimique_ozone"),
    ("Particules fines", "particules_fines"),
    ("Effets toxicologiques sur la santé humaine : substances non-cancérogènes", "tox_non_cancerogenes"),
    ("Effets toxicologiques sur la santé humaine : substances cancérogènes", "tox_cancerogenes"),
    ("Acidification terrestre et eaux douces", "acidification"),
    ("Eutrophisation eaux douces", "eutrophisation_eaux_douces"),
    ("Eutrophisation marine", "eutrophisation_marine"),
    ("Eutrophisation terrestre", "eutrophisation_terrestre"),
    ("Écotoxicité pour écosystèmes aquatiques d'eau douce", "ecotoxicite_eau_douce"),
    ("Utilisation du sol", "utilisation_sol"),
    ("Épuisement des ressources eau", "epuisement_eau"),
    ("Épuisement des ressources énergétiques", "epuisement_energie"),
    ("Épuisement des ressources minéraux", "epuisement_mineraux"),
]


def main():
    try:
        conn = psycopg2.connect(**CONNEXION)
    except UnicodeDecodeError as e:
        # Le serveur renvoie son message d'erreur en Windows-1252 (accents) :
        # on le décode nous-mêmes pour afficher la vraie cause.
        print("Connexion refusée :", e.object.decode("cp1252", errors="replace"))
        return
    cur = conn.cursor()

    # 1) On vide la base (ordre inverse des clés étrangères grâce à CASCADE)
    cur.execute(
        "TRUNCATE composition, produit, ingredient, sous_groupe_aliment, "
        "groupe_aliment RESTART IDENTITY CASCADE"
    )

    # Dictionnaires nom -> id, pour ne créer chaque groupe/ingrédient qu'une fois
    groupes, sous_groupes, ingredients, produits = {}, {}, {}, set()

    # utf-8-sig : le fichier commence par un BOM qu'il faut ignorer
    with open(FICHIER_CSV, encoding="utf-8-sig", newline="") as f:
        for ligne in csv.DictReader(f):
            # 2) Groupe d'aliment
            g = ligne["Groupe d'aliment"]
            if g not in groupes:
                cur.execute(
                    "INSERT INTO groupe_aliment (nom_groupe) VALUES (%s) RETURNING id_groupe",
                    (g,),
                )
                groupes[g] = cur.fetchone()[0]

            # 3) Sous-groupe, rattaché à son groupe
            sg = ligne["Sous-groupe d'aliment"]
            if sg not in sous_groupes:
                cur.execute(
                    "INSERT INTO sous_groupe_aliment (nom_sous_groupe, id_groupe) "
                    "VALUES (%s, %s) RETURNING id_sous_groupe",
                    (sg, groupes[g]),
                )
                sous_groupes[sg] = cur.fetchone()[0]

            # 4) Produit (identifié par le code Ciqual AGB)
            code = ligne["Ciqual  AGB"]
            if code not in produits:
                cur.execute(
                    "INSERT INTO produit (code_agb, code_ciqual, nom_francais, lci_name, id_sous_groupe) "
                    "VALUES (%s, %s, %s, %s, %s)",
                    (code, ligne["Ciqual  code"], ligne["Nom Français"],
                     ligne["LCI Name"], sous_groupes[sg]),
                )
                produits.add(code)

            # 5) Ingrédient
            ing = ligne["Ingredients"]
            if ing not in ingredients:
                cur.execute(
                    "INSERT INTO ingredient (nom_ingredient) VALUES (%s) RETURNING id_ingredient",
                    (ing,),
                )
                ingredients[ing] = cur.fetchone()[0]

            # 6) Composition : le lien produit/ingrédient + ses 17 valeurs d'impact
            colonnes = ", ".join(c for _, c in IMPACTS)
            marqueurs = ", ".join(["%s"] * (len(IMPACTS) + 2))
            valeurs = [code, ingredients[ing]] + [float(ligne[c]) for c, _ in IMPACTS]
            cur.execute(
                f"INSERT INTO composition (code_agb, id_ingredient, {colonnes}) VALUES ({marqueurs})",
                valeurs,
            )

    conn.commit()  # on valide tout d'un coup : soit tout est importé, soit rien
    print(f"{len(groupes)} groupes, {len(sous_groupes)} sous-groupes, "
          f"{len(produits)} produits, {len(ingredients)} ingrédients importés.")
    cur.close()
    conn.close()


if __name__ == "__main__":
    main()
