# PCSM documentation events

This workflow runs on GitHub-hosted runners with the Jira, GitHub, and OpenAI Responses APIs.
Configure a model supported by the OpenAI Responses API.

## Event flow

Jira Automation dispatches a workflow when a ticket enters an eligible status.
The validation job checks board membership, Needs Doc, Fix version, and the last status transition.
The worker uses the exact Fix version name as the documentation branch.

The worker discovers implementation PRs from Jira descriptions, comments, remote links, and Jira's Development panel. It reads every Development-panel PR URL and linked commit from Jira's internal `dev-status` detail endpoint, then verifies each PR through GitHub and includes its commits, diff, reviews, and discussion as draft evidence. This Jira endpoint is undocumented and unsupported. If it is unavailable or returns incomplete data, the worker falls back to ticket-key search in the configured implementation repository and marks the lookup incomplete. It compares the resolved PR and commit counts with Jira's summary. If a lookup is incomplete or either count differs, the worker still creates an otherwise valid draft and adds the evidence gap to the PR description and outcome comment for human review.
Every generated documentation PR title starts with `[Automation] [Doc]`, whether or not an implementation PR is linked. Controlled-test PRs start with `[TEST] [Automation] [Doc]`.
If there is no implementation PR, the worker processes the ticket only when its summary starts with `[Doc]` (case-insensitive).
That marker opts into an editorial-only path, which preserves technical meaning and blocks requests that require unsupported behavior claims.
The model receives the ticket summary, description, and comment bodies with their IDs, alongside implementation PR evidence and target-branch documentation.
If an implementation PR changes during drafting, the worker refreshes the evidence and regenerates the draft up to two times. For stably merged PRs, a changed target-branch SHA alone does not count as an implementation update. If the source keeps changing, the worker creates a best-effort draft from the latest complete evidence and adds a clear human-review question instead of blocking PR creation.
For implementation PRs, bot-authored comments and reviews are excluded because they can be stale or speculative; human-authored discussion and reviews remain available.
This lets it compare user-facing intent and acceptance criteria with the implementation and cite the ticket.
Account metadata and remote-link details are excluded from model input.
Only process tickets approved for the configured model service. The prompt prohibits publishing credentials, customer details, or confidential ticket content.
Two model passes draft and revise edits to existing Markdown pages.
The worker runs Vale 3.24.0 with the committed target-branch configuration and styles, without `vale sync`.
It blocks new errors and reports new warnings and suggestions in the run summary for human review.
Baseline alerts match only unchanged lines and column spans, accounting for shifted line numbers.
The worker builds baseline and updated documentation in containers without service credentials or network access.
A successful run creates a draft PR with a claim-to-source map and a verified Jira backlink.
When evidence needs SME clarification, unsupported claims are withheld and the draft PR is still
created. With an implementation PR, the worker drafts from its description, diff, tests, Jira
acceptance criteria, and target-branch docs. It follows explicit upstream references when their
contents are supplied; otherwise, it puts the link and a question in the PR for human review.
The PR description and outcome comment list focused questions under “Needs SME input before
publication.” Evidence gaps do not bypass exact-edit, source, Vale, or strict-build validation.
Bot summaries such as Qodo are not treated as technical evidence; humans resolve open questions.
The worker never merges PRs or changes Jira status.

Only operational failures, unsupported page or navigation changes, invalid edits, or failed strict
builds stop PR creation. Uncertainty about a claim goes into the PR description and comments for
human review instead.

## Notifications

The worker posts the outcome on the documentation PR through the GitHub comments API.
The comment contains the Jira link, target release, backlink status, and workflow-run link. Human review is required; the worker does not process review feedback.
A failed run posts a blocked outcome if a documentation PR is available.

Progress and failures before PR creation appear in the GitHub Actions run summary.
Failed Git, Docker image-build, and MkDocs commands report the tool, exit status or timeout, and sanitized output in the workflow log and summary.
Each output stream includes at most its final 4,000 characters after sanitization. Diagnostics redact configured credentials, URL credentials and query strings, and authorization headers.
The worker does not create a placeholder PR just to post a notification.

Each event has a stable comment marker. The worker matches markers only on comments authored by the configured GitHub App bot.
An outcome change updates the same comment.

The worker reuses a documentation PR only when its author is the configured GitHub App bot and its description contains the automation ownership marker.
A matching human-authored PR stops for manual review.
Completed-event replay creates no additional comment.
A different eligible event can add its own outcome comment to the same PR.

Subscribe to the PR or watch the repository to receive GitHub notifications.
Email delivery depends on your [GitHub notification settings](https://docs.github.com/en/subscriptions-and-notifications/get-started/configuring-notifications).
The worker requires no SMTP service, mail credentials, sender address, or recipient configuration.

## Repository configuration

Keep `PCSM_DOCS_ENABLED` false until the controlled acceptance test succeeds and the documentation owner approves production activation.
Enable `PCSM_DOCS_TEST_ENABLED` and the ticket-restricted Jira rule only for the controlled test, then disable them as described below.
Configure credentials through your approved secret-management process.
Do not place credentials in tickets, source files, or dispatch payloads.

| Repository variable | Purpose |
| --- | --- |
| `PCSM_BOARD_FILTER_ID` | Saved filter ID for board 141. The worker verifies the match against Jira. |
| `PCSM_DOCS_ENABLED` | Production activation flag. Leave `false` or unset during setup. |
| `PCSM_DOCS_TEST_ENABLED` | Controlled-test activation flag. Leave `false` or unset during setup. |
| `PCSM_DOCS_TEST_ISSUE` | Approved test ticket key, required for `test-pr` mode. All other tickets are rejected in that mode. |
| `PCSM_DOCS_APP_ID` | GitHub App ID, installed on `percona/pcsm-docs`. |
| `PCSM_DOCS_MODEL` | OpenAI model with Responses structured-output support. |

| Repository secret | Purpose |
| --- | --- |
| `PCSM_JIRA_EMAIL`, `PCSM_JIRA_API_TOKEN` | Jira service identity with board, filter, ticket, history, and comment access; permission to add a remote link. |
| `PCSM_DOCS_APP_PRIVATE_KEY` | GitHub App installation token generation. Grant Contents and Pull requests write permissions on this repository. |
| `PCSM_SOURCE_TOKEN` | Optional read-only credential for the implementation repository. |
| `PCSM_OPENAI_API_KEY` | API project with permission to process the selected ticket and code evidence. |

Pull requests write permission covers outcome comments through the GitHub issue-comments API.
Model usage has a limit of four requests per draft attempt: an initial draft, a pass-two review, and at most one correction for each invalid proposal. Each request is limited to 12,000 output tokens.
The workflow timeout is 45 minutes.
Configure an API project budget separately.
The workflow uses the official OpenAI Python SDK with timeouts and SDK retries disabled; model names are selected by Responses API capability, not by name substring.

### Release selection

The ticket must have exactly one Fix version.
The worker uses that exact name as the target documentation branch for every release.
No release number or release-to-branch mapping belongs in workflow configuration.

The branch owner prepares the matching branch and verifies its release content and metadata before processing.
The worker checks branch existence and uses the returned commit for drafts and builds. That branch also supplies the versioned `.vale.ini`, Vale styles, and contribution guidance used for the change.
The worker does not create release branches or fall back to `main`.

Missing or multiple Fix versions stop validation.
A missing or inaccessible matching branch also stops validation.
Before publication and PR follow-ups, the worker rechecks eligibility, Fix version, target branch, and commit.
Any change stops the attempt.

The dispatch `ref: main` selects workflow code.
The generated documentation PR targets the ticket's Fix version branch.

## Jira rule and API destination

Use an event rule for board 141 with Needs Doc = Yes.
The worker accepts `In QA` (status ID `10045`) and `In Doc` (status ID `10043`).
The Needs Doc field is `customfield_10066`.
Confirm these IDs and the board filter during provisioning.
The rule needs no schedule or separate email action.

Restrict the controlled-test rule to the ticket configured in `PCSM_DOCS_TEST_ISSUE`.
Include implementation PR links in the ticket when available. Jira Development activity can also trigger lookup by ticket key. If the summary count exceeds the resolved set, or lookup is incomplete, the worker adds a clarification to the draft and asks a human to identify missing PRs; it does not block draft creation for this gap. If Jira reports no implementation PR activity, the worker processes the ticket only when its summary starts with `[Doc]`.
`[Doc]` tickets without an implementation PR are limited to editorial changes supported by the ticket and existing target-branch documentation; technical behavior changes still require implementation evidence.
All generated documentation PR titles start with `[Automation] [Doc]`; controlled-test PRs start with `[TEST] [Automation] [Doc]`. The worker also recognizes existing PRs with legacy `[Doc]` titles to prevent duplicates. It does not follow related Jira issues to discover implementation PRs.

After the workflow reaches `main`, open the [workflow page](https://github.com/percona/pcsm-docs/actions/workflows/pcsm-documentation.yml).
Jira must send requests to the dispatch API, not the workflow page:

```text
POST https://api.github.com/repos/percona/pcsm-docs/actions/workflows/pcsm-documentation.yml/dispatches
```

Use `Accept: application/vnd.github+json`, `Content-Type: application/json`, and a hidden `Authorization: Bearer <dispatch-credential>` header.
The dispatch credential requires Actions write access to this repository.
For GitHub App tokens, configure token renewal through an approved integration.
Do not paste an App private key into Jira's Authorization header.

Create a Jira Automation variable named `eventPayload` from [jira-event.json.template](jira-event.json.template).
The template includes JSON-escaped status names and a stable event ID.
Use [jira-dispatch.json.template](jira-dispatch.json.template) as the request body:

```json
{
  "ref": "main",
  "inputs": {
    "mode": "validate",
    "event_json": {{eventPayload.asJsonString}}
  }
}
```

Capture transition values before any issue refresh or edit that changes `issue.updated`.
Retries must reuse the captured event body and ID.
Verify the rendered JSON in Jira's audit log during the controlled test.
Local fixtures cannot verify Jira smart-value expansion.
An accepted dispatch confirms request acceptance; inspect the GitHub run for the result.

## Acceptance test

1. Merge the reviewed workflow to `main` with both activation flags false and the Jira rule disabled.
   Select Run workflow, mode `self-test`, and event JSON `{}`.
   Fixture tests require no service credentials or external writes.

2. Configure Jira credentials and the board filter.
   Choose an approved test ticket and set `PCSM_DOCS_TEST_ISSUE` to its key.
   Coordinate a genuine eligible transition and capture its rendered event.
   Run `validate` with that event.
   Wrong-board, Needs Doc No, stale, and mismatched events must fail without writes.

3. Configure the remaining credentials and model.
   Confirm the test ticket contains a relevant implementation PR link, has its PR visible in Jira's Development summary, or starts with `[Doc]`, and has exactly one Fix version.
   Verify that the matching documentation branch exists with appropriate release content.
   Set `PCSM_DOCS_TEST_ENABLED` to `true`; leave `PCSM_DOCS_ENABLED` false.

4. Run `test-pr` with the verified event.
   Inspect the resulting draft PR, source map, target branch, Jira backlink, and outcome comment.
   The PR title includes `[TEST]` and `[Doc]`, and its description says Do not merge.
   Verify that the comment links to the workflow run and says human review is required.

5. Replay the same event.
   Confirm that the worker returns the same PR without another model request or comment.
   Other tickets must fail in `test-pr` mode.
   A production PR must not serve as a test PR.

6. Enable the Jira rule with its temporary test-ticket restriction and dispatch mode `test-pr`.
   Coordinate a fresh eligible transition for the configured test ticket.
   Inspect the Jira audit log and GitHub run.
   Disable the rule and reset `PCSM_DOCS_TEST_ENABLED` to false after the test.
   Do not merge the test PR.

7. Obtain the documentation owner's approval for production activation after the controlled test succeeds.
   Remove the temporary ticket restriction, change the rule's dispatch `mode` to `process`, set `PCSM_DOCS_ENABLED` to true, and enable the Jira rule.

Publication of workflow code does not activate the Jira rule or either processing mode.

## Replay and recovery

Event checkpoints use the `automation/pcsm-event-state` branch and a hash of event ID and mode.
Checkpoints contain outcome stages, run IDs, and public PR or comment URLs.
Private ticket descriptions and model evidence stay in the runner's temporary directory.
Protect the state branch from deletion and restrict edits to automation owners.

The processing job's GitHub Actions concurrency group serializes each ticket across test and production modes, including replay cleanup.
It does not cancel a running job. Run processing through this workflow; independent worker invocations do not have this protection.
An atomic `automation/pcsm-lock-pcsm-<number>` Git ref records ownership across interrupted workflow runs.
The lock points to an event-specific marker commit recorded in the checkpoint before the ref is created.
Concurrent runs for the same ticket stop for operator review.
On replay, a completed event removes only the lock whose commit matches its checkpoint.
A missing lock or a lock held by another event is a harmless no-op for completed replay.
A missing owner marker leaves the lock untouched for manual reconciliation.
A retryable event releases its recorded lock before acquiring another; it preserves the old marker if recovery fails.
Deterministic checkpoint writes reconcile shared-branch conflicts with bounded retries.
They do not retry PR or comment creation.

The duplicate check requires the ticket key at the start of the PR title, after any `[TEST]` prefix.
A ticket mentioned only in the PR description does not establish ownership.
Matches must use the exact release branch and test mode.
Multiple matches or a matching PR closed without merge require manual review by default. For a one-off test, the `allow_multiple_prs` workflow input is disabled by default; when explicitly enabled, the worker creates a fresh run-specific draft PR and leaves every existing PR unchanged. Disable and remove this temporary override after the test.

An interrupted attempt with publication or other external writes in progress keeps its lock.
If completion was checkpointed before lock cleanup, replay verifies and removes only the matching owned lock.
Completion is reported only after the checkpoint save succeeds or an uncertain save is verified by read-back.
If completion cannot be verified, the lock stays and the run reports manual reconciliation, not automatic replay.
Inspect its workflow run, checkpoint, branch, PRs, Jira links, and event-marked comment before replay.
A timed-out comment write triggers a read to check whether GitHub accepted the comment.
An unverified write requires reconciliation; the worker does not blindly create another comment.
Reconcile the checkpoint before removing a stale lock, and confirm that no run is active.

The workflow's validation job still requires the latest Jira transition. If Jira has moved on, an old completed event cannot reach replay cleanup. Use manual recovery:

1. Disable the Jira dispatch rule and both processing flags. Wait for all active processing jobs for the ticket to finish, and cancel pending dispatches before editing any lock.
2. Read the persisted checkpoint on `automation/pcsm-event-state`. Verify its event digest, `completed` status, publication outcome, and recorded `lock` and `lock_sha` against the run and PR. An in-memory completion message is not sufficient.
3. Read the ticket lock ref. Remove it only if its commit exactly matches that verified completed checkpoint's `lock_sha`. Do not remove another event's lock. Unknown, running, or uncertain checkpoints require reconciliation of their external writes first.
4. Restore only the previously approved activation settings and dispatch the latest eligible event. Do not rewrite the old event payload to bypass validation.

If no verified PR exists, use the run summary for failure details. Preparation failures before publication are checkpointed as `retryable` and release the ticket lock before outcome notification. After correcting the cause, replay the same captured event while it remains eligible. If interrupted before release, replay recovers that recorded owner first. Publication or uncertain writes remain blocked for reconciliation.
A failed comment request leaves the verified PR intact and the run blocked for review.
The worker does not process review feedback; outcome comments state that human review is required.

References:

- [Workflow dispatch API](https://docs.github.com/en/rest/actions/workflows#create-a-workflow-dispatch-event)

- [Issue and PR comments API](https://docs.github.com/en/rest/issues/comments)

- [GitHub Actions job summaries](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-commands#adding-a-job-summary)

- [Responses API](https://developers.openai.com/api/reference/resources/responses/methods/create)
