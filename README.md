# Веб-система поликлиники

Веб-приложение на Django сохраняет сценарии старой Tkinter-программы: регистрация пациента, запись к врачу, перенос и отмена записи, расписание врача, отметка посещения и протокол осмотра. Пациенты, врачи и администраторы используют разные права доступа; администраторы управляют записями через Django Admin.

## Первый запуск

Из корня проекта выполните команды в PowerShell:

```powershell
py -m venv .venv --clear
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
$env:DJANGO_DEBUG = "true"
$env:DB_ENGINE = "django.db.backends.sqlite3"
python manage.py migrate
python manage.py import_legacy_db
python manage.py createsuperuser
python manage.py runserver
```

Откройте `http://127.0.0.1:8000/`. Команда импорта читает `hospital.db` и добавляет пользователей и записи в Django-базу `db.sqlite3`. Она повторно запускается безопасно: существующие логины и занятые слоты не перезаписываются. Пароли из старой базы сохраняются для входа, но в новой базе хранятся в хешированном виде. По умолчанию настройки теперь выбирают PostgreSQL; для локального SQLite явно задайте `DB_ENGINE` как в примере выше.

`python app.py` запускает тот же Django-сайт. Прежний настольный интерфейс сохранён как `legacy_tkinter_app.py`; для работы с сайтом запускайте `app.py` или `manage.py`.

## Запуск в Docker Compose на Linux VM

Для контейнерного стенда установите Docker Engine и Compose Plugin внутри Linux VM. Скопируйте `.env.example` в `.env`, задайте уникальные значения `DJANGO_SECRET_KEY` и `DB_PASSWORD`, затем укажите IP VM в `DJANGO_ALLOWED_HOSTS` (или используйте `localhost` при настроенном пробросе порта). Для локального HTTP-стенда оставьте `DJANGO_SECURE_SSL_REDIRECT=false` и `DJANGO_SECURE_COOKIES=false`; добавьте фактические HTTP origins в `DJANGO_CSRF_TRUSTED_ORIGINS`. Не отправляйте `.env` в Git.

Из корня проекта выполните:

```bash
docker compose config --quiet
docker compose up --build -d
docker compose ps
```

Приложение будет доступно на порту `8080` VM. Nginx принимает HTTP-запросы, Django запускается через Gunicorn, PostgreSQL сохраняет данные в named volume. Django миграции выполняются отдельным одноразовым сервисом до запуска сайта; готовность PostgreSQL проверяется healthcheck. Статика собирается в общий volume и раздаётся Nginx. Аватары продолжают обслуживаться Django с проверкой доступа.

Для просмотра логов используйте `docker compose logs -f web nginx db`. Остановка `docker compose down` сохраняет данные в volumes; `docker compose down -v` удаляет volumes, включая базу, и использовать эту команду для обычной остановки нельзя.

## Мониторинг и резервное копирование

Мониторинг запускается отдельным Compose-файлом после основного приложения, чтобы сервисы Prometheus, Grafana и exporters подключились к внутренней сети `hospital-web_data`:

```bash
mkdir -p backups
docker compose -f compose.yaml -f compose.monitoring.yaml config --quiet
docker compose -f compose.yaml -f compose.monitoring.yaml up -d
docker compose -f compose.yaml -f compose.monitoring.yaml ps
```

Перед запуском задайте в локальном `.env` уникальный `GRAFANA_PASSWORD`. Не используйте значение из `.env.example` и не отправляйте пароль в Git. Grafana и Prometheus привязаны к loopback VM на портах `3000` и `9090`; не меняйте адреса на `0.0.0.0` и не пробрасывайте эти порты через роутер.

Для просмотра с Windows откройте SSH-туннель после настройки VirtualBox-проброса SSH (порт хоста `2222` → порт VM `22`):

```powershell
ssh -p 2222 -L 3000:127.0.0.1:3000 -L 9090:127.0.0.1:9090 user@127.0.0.1
```

Пока это окно PowerShell открыто, Grafana доступна по `http://127.0.0.1:3000`, Prometheus — по `http://127.0.0.1:9090`. Логин Grafana — `admin`; пароль берётся из `.env`. Prometheus загружает правила из `monitoring/rules.yml`; их состояние видно в разделе Alerts, но отправка уведомлений требует отдельной настройки Alertmanager.

Резервные копии создаются контейнером `pg-backup` ежедневно в 03:00 по Москве в `~/hospital-web/backups`; хранятся последние 7 дней. Это копии на том же диске VM, а не внешняя резервная копия. Не удаляйте и не очищайте каталог `backups`, пока не проверили, что нужная копия существует и восстановление проверено отдельно.

Полезные команды:

```bash
docker compose -f compose.yaml -f compose.monitoring.yaml logs --tail=100 prometheus grafana pg-backup
ls -lh backups
```

После входа администратора откройте `/admin/`, создайте учётные записи врачей и назначьте им роль «Врач». Регистрация на сайте создаёт только пациентские учётные записи.

## Публичная часть сайта

Главная страница показывает последние новости, информацию о поликлинике и список активных врачей. Страницы `/about/` и `/news/` доступны без входа. Администратор публикует новости в `/admin/` → «Новости»: заполните заголовок и текст, включите «Опубликовано» и сохраните запись. Черновики и новости с будущей датой публикации посетителям не показываются. Для новых моделей выполните `python manage.py migrate`.

## Настройки для публикации

Перед запуском на сервере задайте `DJANGO_SECRET_KEY` уникальным секретом, `DJANGO_ALLOWED_HOSTS` списком доменов через запятую и `DJANGO_DEBUG=false`. Для PostgreSQL задайте `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST` и `DB_PORT`. При HTTPS включите `DJANGO_SECURE_COOKIES=true` и `DJANGO_SECURE_SSL_REDIRECT=true`; для HTTP установите их в `false`. Укажите внешние origins в `DJANGO_CSRF_TRUSTED_ORIGINS`. Не публикуйте `hospital.db`, `db.sqlite3`, резервные копии или секретный ключ в открытом доступе.

### Перенос текущих данных из SQLite в PostgreSQL

Перед переносом сделайте отдельную резервную копию `db.sqlite3` и остановите сайт, чтобы данные не менялись во время экспорта. В PowerShell используйте временный файл вне репозитория:

```powershell
$env:DJANGO_DEBUG = "true"
$env:DB_ENGINE = "django.db.backends.sqlite3"
$env:DB_NAME = (Join-Path (Get-Location) "db.sqlite3")
$fixture = Join-Path $env:TEMP "clinic-sqlite-export.json"
python manage.py dumpdata --natural-foreign --natural-primary --exclude contenttypes --exclude auth.permission --exclude sessions --exclude admin.logentry --indent 2 -o $fixture

$env:DB_ENGINE = "django.db.backends.postgresql"
$env:DB_NAME = "clinic_db"
python manage.py migrate
python manage.py loaddata $fixture
python manage.py shell -c "from django.apps import apps; print({m.__name__: m.objects.count() for m in apps.get_models() if m._meta.managed})"
Remove-Item -LiteralPath $fixture
```

Экспорт включает пользователей и связанные записи приложения; пароли пользователей переносятся в виде уже сохранённых хешей. Сам файл экспорта содержит персональные данные — храните его только временно и удалите после успешной сверки. Не переключайте production на PostgreSQL до проверки количества записей и входа тестового пользователя.

Настройки из локального `.env` загружаются автоматически библиотекой `python-dotenv`. Скопируйте `.env.example` в `.env`, задайте собственные секреты и не добавляйте `.env` в Git.

## CI/CD (GitHub Actions)

Workflow: `.github/workflows/ci.yml`.

### Что проверяется на Pull Request в `devops/docker-compose`

1. **Конфигурация Compose** — `docker compose config --quiet` для `compose.yaml` (сервисы `db`, `migrate`, `web`, `nginx`) и отдельно для `compose.monitoring.yaml` (Prometheus, Grafana, экспортеры). Для приложения `.env` собирается копированием `.env.example`; для мониторинга подставляются фиктивные `GRAFANA_PASSWORD`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`.
2. **Django** — `python manage.py check`, `python manage.py makemigrations --check --dry-run` (ловит изменения моделей без миграций), `python manage.py migrate --noinput` на SQLite.
3. **Сборка Docker-образа** — `docker build` из корня репозитория, без публикации.

### Публикация

Выполняется только при `push` в `devops/docker-compose` (после merge Pull Request). Образ публикуется в GitHub Container Registry:

- `ghcr.io/<owner>/<repo>:<commit-sha>` — версия, привязанная к коммиту;
- `ghcr.io/<owner>/<repo>:devops-docker-compose` — плавающий тег ветки.

Pull Request публикацию не выполняет. Деплой на VM workflow не делает — образ только публикуется.

### Где смотреть результат

- Логи проверок — вкладка **Actions** в репозитории → запуск `CI` для PR или коммита.
- Опубликованные образы — вкладка **Packages** → пакет с именем репозитория.
