# Kudos for the employee portal

**Decision:** Approved for implementation after moderation review. This is an isolated demonstration using fictional employees and local accounts.

## Feature request and review

The initial request was to let employees choose a colleague, write a short thank-you and publish it to a shared dashboard. The first design included an employee directory and a Kudos table with sender, recipient, message and creation time.

The review raised a missing decision: who can remove inappropriate posts? The approved scope adds an administrator story, two moderation actions, server-side access checks and a visibility flag. “Public feed” means visible to all signed-in employees of the portal.

## Approved requirements

| Story | Acceptance criteria |
| --- | --- |
| As an employee, I want to thank a colleague. | A signed-in employee chooses an existing colleague other than themselves, enters 1–280 characters after trimming and submits. A valid submission persists once for that request and appears in the feed. Invalid input shows a reason and creates no row. The server obtains the sender from the session. |
| As an employee, I want to see recent recognition. | The dashboard shows the 20 most recent visible messages, newest first, with sender, recipient, text and UTC time. An ID tie-breaker makes equal timestamps deterministic. Reloading the page shows current database state. Signed-out visitors must sign in. |
| As an administrator, I want to moderate inappropriate recognition. | An administrator can view all posts, including hidden ones, in a separate moderation view. Hiding sets visibility to false and removes a post from the shared feed. Deleting permanently removes it after a confirmation step. An employee cannot perform either action or read the moderation view. |

## Design

Python serves HTML forms and pages through WSGI. SQLite holds the data. The role is read from the employee record for each authenticated request. Form mutations require a session-bound token. Text is stored as text and escaped at render time.

| Table | Fields and constraints |
| --- | --- |
| employees | id (primary key), name, unique login, password salt and hash, role (employee or admin). Both roles can give kudos. |
| sessions | opaque random token (primary key), employee_id (foreign key), form token, expiry timestamp. Signing out removes the session. |
| kudos | id (primary key), sender_id and recipient_id (employee foreign keys), message (1–280 trimmed characters enforced by the service), created_at (UTC), **is_visible BOOLEAN NOT NULL DEFAULT TRUE**. The database also enforces distinct sender and recipient. |

Dashboard queries filter on visibility before limiting results. An index on visibility, descending creation time and descending ID supports this query. Moderation checks the role server-side before processing a post ID. Delete confirmation reads the current record, then a separate POST removes it.

## Implementation plan and acceptance

1. Establish the schema, fixtures and session handling.
2. Implement the signed-in dashboard, composition form and newest-first feed.
3. Implement the administrator queue, hide action and explicit delete confirmation.
4. Test authentication, form validation, visibility, ordering, persistence, role boundaries and deletion. Exercise both employee and administrator workflows through a real browser.

The repository includes a local launcher and setup instructions. The demo uses generated credentials and binds to the loopback interface. Production identity-provider integration and deployment are outside this exercise.
