# Image du service de prevision Tetouan Power (TP 9 et TP 10).
# 1. Image de depart : meme version de Python que l'entrainement (le modele est un pickle scikit-learn)
FROM python:3.11-slim
# 2. Dossier de travail dans l'image
WORKDIR /app
# 3. Les bibliotheques d'abord (elles changent rarement : couche mise en cache)
#    Versions figees, identiques a l'environnement d'entrainement
COPY requirements-api.txt .
RUN pip install --no-cache-dir -r requirements-api.txt
# 4. Puis le code et le modele (ils changent a chaque nouvelle version)
COPY api/ ./api/
COPY models/model.pkl models/model_info.json models/journees.csv ./models/
# 5. Pratique 7 : un utilisateur sans privileges, jamais root
RUN useradd --create-home app
USER app
# 6. Le port du service et la commande de demarrage
#    Pratique 3 : aucune cle dans l'image, elle est fournie au lancement (--env-file .env)
#    Pratique 1 : dans un deploiement reel, le HTTPS est assure devant le conteneur (passerelle, Ingress)
EXPOSE 8000
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
