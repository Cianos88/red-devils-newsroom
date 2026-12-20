# Article approval flow

```mermaid
sequenceDiagram
    actor Editor
    participant Site as Django site
    participant DB as Database
    participant Mail as Django email backend
    participant API as Local REST API

    Editor->>Site: Approve article
    Site->>DB: Save approved state and editor
    Site->>Mail: Email subscribers of the article's journalist or publisher
    Site->>API: POST /api/approved/ with editor token
    API->>DB: Create approval log
    API-->>Site: 201 Created
    Site-->>Editor: Show approval result
```

The article remains approved if email delivery or the local API call fails. The site reports the delivery issue so the editor can see that the integration needs attention. Automated tests mock the email and HTTP layers.
