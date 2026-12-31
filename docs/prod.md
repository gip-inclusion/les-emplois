# Mise en production

La mise en production est initiée par [un
webhook](https://github.com/gip-inclusion/les-emplois/settings/hooks)
([doc](https://www.clever.cloud/developers/doc/tools/github/)).

L’application `c1-prod` étant déjà configurée, le webhook ne fait
qu’un « re-déploiement » : elle conserve sa base de donnée, ses
variables d’environnement (`SOPS_AGE_KEY`,
[`CC_PYTHON_MANAGE_TASKS`](https://www.clever.cloud/developers/doc/deploy/applications/python/pip/#django-tasks),
…), …

Plusieurs variables d’environnement importantes proviennent de
l’« addon » : `c1-deployment-config`, dont :

- [`CC_PRE_BUILD_HOOK=./clevercloud/pre_build.sh`](https://www.clever.cloud/developers/doc/manage/build-hooks/#pre-build) et
- [`CC_PRE_RUN_HOOK=./clevercloud/pre_run.sh`](https://www.clever.cloud/developers/doc/manage/build-hooks/#pre-run) qui mettent en place le fichier `.env`
- [`CC_PIP_REQUIREMENTS_FILE`](https://www.clever.cloud/developers/doc/manage/environment-variables/reference/)
- [`CC_PYTHON_MODULE`](https://www.clever.cloud/developers/doc/manage/environment-variables/reference/)
- [`CC_PYTHON_BACKEND`](https://www.clever.cloud/developers/doc/manage/environment-variables/reference/)
- `DJANGO_SETTINGS_MODULE`
- `STATIC_FILES_PATH`
- `STATIC_URL_PREFIX`

C’est ensuite Clever Cloud qui s’occupe de démarrer `gunicorn`,
configuré par les variables d’environnement de
`c1-deployment-config`.
