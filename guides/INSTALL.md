# Guide d'installation rapide (Ubuntu / Debian)

À faire **une seule fois** si les outils ne sont pas déjà installés sur la machine :

```bash
# 1. Java 17 (requis par Spark / Scala)
sudo apt update && sudo apt install -y openjdk-17-jdk
sudo update-alternatives --config java  # sélectionner la ligne Java 17

# 2. sbt (outil de build Scala)
echo "deb [signed-by=/usr/share/keyrings/sbt-archive-keyring.gpg] [https://repo.scala-sbt.org/scalasbt/debian](https://repo.scala-sbt.org/scalasbt/debian) all main" | sudo tee /etc/apt/sources.list.d/sbt.list
curl -fsSL "[https://keyserver.ubuntu.com/pks/lookup?op=get&search=0x2EE0EA64E40A89B84B2DF73499E82A75642AC823](https://keyserver.ubuntu.com/pks/lookup?op=get&search=0x2EE0EA64E40A89B84B2DF73499E82A75642AC823)" | gpg --dearmor | sudo tee /etc/apt/keyrings/sbt-archive-keyring.gpg >/dev/null
sudo apt update && sudo apt install -y sbt

# 3. uv et Python 3.10 (Exercices 4 et 5)
curl -LsSf [https://astral.sh/uv/install.sh](https://astral.sh/uv/install.sh) | sh
source $HOME/.local/bin/env
uv python install 3.10

# 4. Droits Docker (uniquement si "permission denied" sur docker.sock)
sudo systemctl start docker
sudo usermod -aG docker $USER
newgrp docker

### Windows (recommandé : WSL2 + Docker Desktop)

1. Installer WSL2 (`wsl --install -d Ubuntu`) et **Docker Desktop** (activer l'intégration WSL2 dans *Settings > Resources > WSL Integration*).
2. Cloner le dépôt **dans le système de fichiers Linux** (`~/...`, éviter `/mnt/c/...` pour les performances Spark/sbt).
3. Suivre les commandes Ubuntu ci-dessus pour `uv`, Python 3.10, Java 17 et `sbt`.
