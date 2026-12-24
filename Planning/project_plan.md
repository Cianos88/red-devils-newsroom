# Red Devils Newsroom

## Project goal

Build a Django news site for Manchester United readers. Independent journalists can submit articles, editors review and approve submissions, and readers can follow journalists or publications. Approved articles are emailed to the matching subscribers and recorded through the application's REST API.

## Functional requirements

| Area | Planned behaviour |
| --- | --- |
| Articles | Store title, content, author, publication date, approval state, and optional publisher. An article belongs to either a journalist or a publisher. |
| Publishers | Each publisher can be linked to several editors and journalists. One journalist or editor can work with more than one publisher. |
| Newsletters | Journalists and editors can create newsletters from articles. Readers can browse published newsletters. |
| Roles | Readers browse and subscribe. Journalists submit and manage their own work. Editors review submissions and can approve, edit, or remove content. |
| Subscriptions | Readers can subscribe to publishers and journalists. They receive email when matching articles are approved. |
| API | Token authentication protects article, subscription, publisher, newsletter, and approval-log endpoints. |
| Database | SQLite supports local development and tests. The settings and setup guide also support MariaDB. |

## Non-functional requirements

- **Privacy**. Readers should never see an unpublished revision or another subscriber’s email address.
- **Reliability**. A failed API call should leave the article approved and tell the editor what went wrong.
- **Usability**. The navigation, article cards and review forms need to work on a phone and a desktop. Keyboard users need a visible focus indicator.
- **Maintainability**. The pages and API share the approval and mailing code. Migrations, pinned dependencies and tests make it possible to run the project on another machine.

## Roles and groups

Each account has one role and is placed in the matching Django group. The role field is the application's source of truth. Group permissions provide the matching Django model permissions, while views and API permissions enforce ownership rules. The Join page offers reader, journalist and editor accounts. Editor invitations are required outside local development. The editor can create a publication from the Publications page or review queue and select journalists to write for it. A reader cannot create publications or join the editorial team through this form.

A journalist can edit or delete articles and newsletters they created. Editors can review and manage submissions. Only editors can approve articles. Readers see published content and their subscribed feed.

## Data design

- `User` extends Django's `AbstractUser` and stores a role.
- `Publisher` stores publication details.
- `PublisherMembership` links users to publishers and prevents duplicate affiliations. It only accepts journalist and editor accounts.
- `PublisherSubscription` and `JournalistSubscription` link readers to the publications and journalists they follow.
- `Article` stores either a journalist author or a publisher, with a database constraint enforcing exactly one of these links. `submitted_by` records which account sent the submission for review.
- `Newsletter` stores its creator and selected articles through a many-to-many relation.
- `ApprovedArticleLog` records approval events received by the project's API endpoint.

Django many-to-many fields cannot store `None`. Non-reader accounts will have empty subscription relations, and reader accounts will not have journalist-only content ownership fields. Forms and API permissions will enforce which roles can use each relation.

## Main workflows

1. A reader registers, signs in, follows a journalist or publisher, and browses approved articles.
2. A journalist submits an independent article or a publisher article within an affiliation.
3. An editor reviews a submission and approves or rejects it.
4. Approval sends email to subscribers of the journalist or publisher and posts the approval details to `/api/approved/` using Python Requests.
5. Journalists and editors curate newsletters from articles. Readers can browse published newsletters and receive them by email.
6. Token-authenticated clients retrieve approved articles or the reader's subscribed feed.

The approval integration uses a shared function called by the site and API views. The approval view calls the local API endpoint. Tests mock the HTTP request and email delivery.

## Interface plan

The site uses a red, white, and charcoal palette with a clean newspaper layout. The home page has a top story, recent articles, publisher links, and a concise navigation bar. Article pages display the headline, byline, publication, approval status for staff, and readable article text. Readers get a subscription page. Journalists get submission and newsletter forms. Editors get an approval queue with clear approve and reject actions. Forms include accessible labels and validation messages.

Manchester United references will appear in sample article titles and editorial examples. The site will use original text and simple CSS rather than team logos or copied publication artwork.

## API plan

- `POST /api/token/` issues a DRF token after username and password authentication.
- `GET /api/articles/` returns approved articles to authenticated users.
- `GET /api/articles/subscribed/` returns approved articles from a reader's followed publishers and journalists.
- `GET`, `PUT`, and `DELETE /api/articles/<id>/` retrieve or manage one article with role and ownership checks.
- `POST /api/articles/` lets journalists submit articles.
- `POST /api/articles/<id>/approve/` lets editors approve an article.
- `GET /api/publishers/` and `GET /api/publishers/<id>/` return publication details.
- `GET /api/newsletters/` returns published newsletters.
- `POST /api/approved/` records an approved article sent by the approval workflow.
- `GET /api/me/` returns the authenticated user's safe profile details.

Serializers will be provided for users, publishers, articles, and newsletters. Draft article content will only be available to its submitting journalist and editors.

## Testing plan

Automated tests will cover model constraints, role and group assignment, registration, article submission, approval permissions, subscriber email recipients, approval API logging, token authentication, subscribed-feed filtering, ownership checks, newsletter behaviour, and invalid requests. Email and the internal HTTP request will be tested with Django's test email backend and mocks. Manual checks will cover each role's browser workflow and a local MariaDB migration where MariaDB is available.

## Setup decisions

The repository will include `requirements.txt`, `.gitignore`, a clone-first README, and migration files. Secrets and database credentials will be read from environment variables. A local `.env` file and virtual environment will not be included in the submission.
