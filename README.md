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

## Try the newsroom

Open **Latest** to read an independent piece by Jamie Byrne and a story from Old Trafford Dispatch. Both appear in **The Weekly Read**. A reader can follow either source under **My sources**.

For the editorial workflow, sign in as a journalist and choose **My newsroom → Submit a story**. An editor can request changes or approve the story in **Review queue**. When the writer edits a published piece, it goes back for review and disappears from public pages until approved again.

## Set up

I used Python 3.13 on macOS. If you have the submission ZIP, extract it, open the `red_devils_newsroom` folder containing `manage.py` and skip the two Git commands below.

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

To populate the homepage with optional sample content, load the demo fixture once
after migrating and before adding your own accounts or content.

```bash
python manage.py loaddata demo_content
```

The fixture adds a publication, journalist and editor accounts, two approved
sample articles, and a published newsletter. The names and articles are examples for the demo.
Use a fresh database because the fixture uses fixed record IDs. The sample accounts
have unusable passwords, so create your own accounts to try the role-based flows.

Start the development server. The three newsroom roles are available directly on the site.

```bash
python manage.py runserver
```

Open `http://127.0.0.1:8000/`. Select **Join** and choose a role. A Django administrator account is optional.

1. Register a **Journalist**, then sign out.
2. Register an **Editor** and choose **Publications → Create publication**. Enter the publication name and description, tick the journalist and save. The editor becomes a member automatically.
3. Sign back in as the journalist. Under **My newsroom → Submit a story**, select the publication and send the story for review.
4. A **Reader** can follow that publication under **My sources**. As the editor, open **Review queue** to approve the article. It now appears on the publication page.

Editor registration is open in the local demo. Set `EDITOR_SIGNUP_CODE` in the environment to require an invitation. With `DJANGO_DEBUG=false`, editor registration always requires a configured code. Before hosting publicly, set a private `DJANGO_SECRET_KEY`, disable debug and restrict allowed hosts. None of the sign-up choices grants Django administrator access.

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

The tests use a separate database. They cover permissions, article reviews, subscriptions, email recipients, newsletters and API responses. The HTTP call for approval logging is mocked in the unit tests.

```bash
python manage.py test
```

## API

The API requires token authentication, except for the token-issuing endpoint. Obtain a token at `POST /api/token/` with a username and password, then include it with subsequent requests as `Authorization: Token <token>`.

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
| `POST /api/newsletters/` | Create an issue as a journalist or editor |
| `GET`, `PUT`, `PATCH`, `DELETE /api/newsletters/<id>/` | Read or manage an issue according to role and ownership |
| `POST /api/newsletters/<id>/publish/` | Publish an issue and email followers |
| `GET /api/approved/` | Check approval records as an editor |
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
CREATE USER 'newsroom_user'@'127.0.0.1' IDENTIFIED BY 'your-local-database-password';
GRANT ALL PRIVILEGES ON red_devils_newsroom.* TO 'newsroom_user'@'127.0.0.1';
GRANT ALL PRIVILEGES ON test_red_devils_newsroom.* TO 'newsroom_user'@'127.0.0.1';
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

For a fresh MariaDB demo, run `python manage.py loaddata demo_content` after migrating. Migrations create the tables. They do not copy existing SQLite records.

Stop the local service when it is not needed with `brew services stop mariadb`.

`PyMySQL` provides the MySQL-compatible driver used by Django. The `.venv`, local database, and secrets are excluded from the project files.

## Project files

- `news/` contains the data models, forms, pages, API, permissions and tests.
- `newsroom/` contains project settings and URL routing.
- `Planning/` contains the project plan, data model and approval sequence.

