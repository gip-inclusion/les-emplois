# Variables d’environnement

L’application devrait fonctionner sans configuration particulière. Les
variables d’environnement suivantes permettent d’adapter l’application à votre
environnement, et de paramétrer des composants optionnels du système.

L’inspection des [settings Django](../config/settings/) permet d’avoir la
référence complète des variables d’environnement. Les variables souvent
utilisées sont recensées dans ce document.


## Définir les variables d’environnement

Dans votre environnement de développement, l’utilisation de
[direnv](./developing.md#direnv) est recommandée.

En production, un fichier `.env` est généré au déploiement et chargé avec
l’utilitaire [`dotenv`](https://pypi.org/project/python-dotenv/). Cette
configuration est moins flexible que direnv, car les variables d’environnement
ne sont pas disponibles pour votre shell, ce qui empêche le chargement
automatique de l’environnement virtuel, ou de lancer `psql` sans spécifier les
arguments pour se connecter à la base de données.


## Variables notables

| Variable d’environnement            |
|-------------------------------------|--------------------------------------------------------------------------------|
| `GLOBAL_ALERT_MESSAGE`              | Bandeau d’information affiché à tout le monde                                  |
| `MAINTENANCE_DESCRIPTION`           | Message affiché en mode maintenance                                            |
| `MAINTENANCE_MODE`                  | Mettre à `True` pour passer dans un mode où seule une page statique est servie |
| `REQUIRE_MFA_FOR_PROS_BATCH`        | Permet de rendre obligatoire le MFA par tranche de 10 % en prod                |
| `REQUIRE_MFA_FOR_PROS`              | Permet de désactiver le MFA pour les pros en dev                               |
| `REQUIRE_OTP_FOR_STAFF`             | `True` par défaut en prod depuis mai 2025                                      |
| `SHOW_UPCOMING_MFA_FOR_PROS_BANNER` | Permet d’afficher un messages aux pros à propos du 2FA bientôt obligatoire     |
| `SKIP_POPULATE_DB`                  | Utilisée par les review-apps pour éviter d’exécuter deux fois populate_db      |


## Variables de confort

### PostgreSQL

Les variables suivantes permet d’accéder à la base de données définie dans le
[docker-compose.yml](../docker-compose.yml) simplement avec la commande `psql`.

Deux options:

#### Socket UNIX

La plus performante, et devrait bien fonctionner sur les systèmes
[*nix](https://fr.wikipedia.org/wiki/Type_Unix).

```bash
export PGDATABASE=itou
export PGHOST="${PWD}/docker/dev/postgres"
export PGUSER=postgres
# La connexion par la socket est autorisée par défaut.
```

#### TCP

```bash
export PGDATABASE=itou
export PGHOST=localhost
export PGUSER=postgres
export PGPASSWORD=password
```

### CleverCloud

La [_CLI_ CleverCloud](https://developers.clever-cloud.com/doc/cli/) peut
récupérer les informations de connexion depuis l’environnemnt :

```bash
export CLEVER_TOKEN=VOTRE_TOKEN
export CLEVER_SECRET=VOTRE_SECRET
```

## Systèmes externes

### ProConnect

Des variables d’environnement permettent de configurer la connexion avec
ProConnect, elles sont préfixées par `PRO_CONNECT_`.
Lorsque ProConnect est configuré, la connexion avec le SSO est obligatoire
pour tous les professionnels.

#### Mailjet

#### `API_MAILJET_KEY_APP` & `API_MAILJET_SECRET_APP`

Identifiants Mailjet de l’applicatif, utilisé lors de l’envoi d’emails.

### `MATOMO_BASE_URL`

Connexion à l’instance Matomo du GIP de l’inclusion. Le site par défaut dans
l’environnement de développement est un site dédié aux expérimentations.

### `REDIS_HOST`, `REDIS_PORT`, `REDIS_PASSWORD`, `REDIS_DB`, `REDIS_RETRIES`

Les valeurs par défaut en `dev` et en `test` sont :

```bash
export REDIS_HOST=localhost
export REDIS_PORT=6378
export REDIS_PASSWORD=""
export REDIS_DB=0
```

La valeur par défaut (tout environnement confondu) pour le
`ExponentialBackoff` est :

```bash
export REDIS_RETRIES=2
```
