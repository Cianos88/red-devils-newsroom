# Data model

The model keeps accounts, publications, affiliations, subscriptions, articles, newsletters, and approval logs in separate tables. Foreign keys handle one-to-many links. Dedicated membership and subscription tables handle many-to-many links and prevent duplicate records.

```mermaid
erDiagram
    USER ||--o{ PUBLISHER_MEMBERSHIP : joins
    PUBLISHER ||--o{ PUBLISHER_MEMBERSHIP : includes
    USER ||--o{ PUBLISHER_SUBSCRIPTION : follows
    PUBLISHER ||--o{ PUBLISHER_SUBSCRIPTION : receives
    USER ||--o{ JOURNALIST_SUBSCRIPTION : follows
    USER ||--o{ JOURNALIST_SUBSCRIPTION : is_followed
    USER ||--o{ ARTICLE : submits
    USER o|--o{ ARTICLE : independently_authors
    PUBLISHER o|--o{ ARTICLE : publishes
    USER ||--o{ NEWSLETTER : creates
    NEWSLETTER ||--o{ NEWSLETTER_ARTICLE : contains
    ARTICLE ||--o{ NEWSLETTER_ARTICLE : appears_in
    ARTICLE ||--o| APPROVED_ARTICLE_LOG : logged
    USER ||--o{ APPROVED_ARTICLE_LOG : approves
```

`Article` has a database constraint requiring exactly one of `author` and `publisher`. `submitted_by` remains present for both article types so editors can see who sent a submission. `PublisherMembership` links a user to a publication and validates that the user is an editor or journalist. Subscription rows are valid only for reader accounts. Roles for journalists and editors remain on the user account rather than being repeated on membership or article rows.
