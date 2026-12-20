# Red Devils Newsroom

A Django news application for Manchester United readers. Readers can follow independent journalists and publications. Journalists submit articles for review, editors approve them, and readers receive email when a followed source publishes a story.

## Features

- Reader, journalist and editor roles with matching Django groups.
- Publication membership and reader subscriptions to publications or journalists.
- Article submission, editorial approval, rejection, editing and deletion.
- Email delivery to readers who follow the article's source.
- Newsletters curated from approved articles.
- Token-authenticated REST API for articles, subscriptions, publications, newsletters and approval logs.
- SQLite for local development and tests, with a MariaDB configuration option.

## Set up

Clone the repository and enter the project folder.

```bash
git clone https://github.com/Cianos88/red-devils-newsroom.git
cd red-devils-newsroom
```

Create and activate a virtual environment.

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Install the project dependencies and create the local database.

```bash
python -m pip install -r requirements.txt
python manage.py migrate
```

Create an administrator account, then start the development server.

```bash
python manage.py createsuperuser
python manage.py runserver
```

Open `http://127.0.0.1:8000/`. The administrator can add journalist and editor accounts in Django Admin and assign them to publications. Reader accounts can be created from the site.

The development email backend prints messages in the terminal. To send live email, select Django's SMTP backend and set the SMTP environment variables before starting Django.

```bash
export EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
export EMAIL_HOST=smtp.example.com
export EMAIL_PORT=587
export EMAIL_HOST_USER=your-mailbox@example.com
export EMAIL_HOST_PASSWORD='your-smtp-password'
export EMAIL_USE_TLS=true
export DEFAULT_FROM_EMAIL=newsroom@example.com
```

## Run the tests

```bash
python manage.py test
```

## API

All API routes require a token. Obtain one at `POST /api/token/` with a username and password. Include it with subsequent requests as `Authorization: Token <token>`.

| Route | Use |
| --- | --- |
| `GET /api/articles/` | List approved articles |
| `GET /api/articles/<id>/` | Retrieve an article visible to the account |
| `POST /api/articles/` | Submit an article as a journalist |
| `PUT`, `PATCH`, `DELETE /api/articles/<id>/` | Manage an article where role and ownership allow |
| `GET /api/articles/subscribed/` | List a reader's followed-source articles |
| `GET`, `PUT /api/subscriptions/` | View or replace a reader's followed publications and journalists |
| `POST /api/articles/<id>/approve/` | Approve a submission as an editor |
| `GET /api/publishers/` | List publications and their newsroom members |
| `GET /api/newsletters/` | List published newsletters |
| `POST /api/approved/` | Record an editor's article approval |
| `GET /api/me/` | View the authenticated account's safe profile fields |

Approval sends an email to subscribers of the article's source and posts an authenticated request to this application's approval-log endpoint. The workflow uses the local database and the configured email backend.

## MariaDB

The default configuration uses SQLite. On macOS, install and start MariaDB, then create the database and application user.

```bash
brew install mariadb
brew services start mariadb
mariadb
```

At the MariaDB prompt, run the following SQL, choosing a password for the local database user.

```sql
CREATE DATABASE red_devils_newsroom CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'newsroom_user'@'localhost' IDENTIFIED BY 'your-local-database-password';
GRANT ALL PRIVILEGES ON red_devils_newsroom.* TO 'newsroom_user'@'localhost';
FLUSH PRIVILEGES;
EXIT;
```

Set the connection variables before running migrations.

```bash
export DB_ENGINE=mariadb
export DB_NAME=red_devils_newsroom
export DB_USER=newsroom_user
export DB_PASSWORD='your-local-database-password'
export DB_HOST=127.0.0.1
export DB_PORT=3306
python manage.py migrate
```

Stop the local service when it is not needed with `brew services stop mariadb`.

`PyMySQL` provides the MySQL-compatible driver used by Django. The `.venv`, local database, and secrets are excluded from the project files.

## Project files

- `news/` contains the data models, forms, pages, API, permissions and tests.
- `newsroom/` contains project settings and URL routing.
- `Planning/` contains the project plan, data model and approval sequence.

