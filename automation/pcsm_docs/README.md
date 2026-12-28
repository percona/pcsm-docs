# PCSM documentation events

This workflow runs on GitHub-hosted runners with the Jira, GitHub, and OpenAI Responses APIs.
Configure a model supported by the OpenAI Responses API.

## Regenerate a draft from existing test results

Use this option to create a separate draft for a ticket already in **In QA** or **In Doc**.
The ticket must be on board 141 with **Needs Doc** set to **Yes** and one Fix version
that names an existing documentation branch. The Jira description must identify the
tested version, for example `PCSM v1.2.0`, and include the results to use.

1. Open [PCSM documentation event](https://github.com/percona/pcsm-docs/actions/workflows/pcsm-documentation.yml) and select **Run workflow**.
2. Choose `main` and leave `event_json` at `{}`.
3. Set `mode` to `regenerate`, enter the Jira key in `issue_key`, and enter the tested PCSM version
   in `tested_version` (for example, `1.2.0`).
4. Optionally, paste a public GitHub attachment link in `test_results_url` for the tested version.
   Use a sanitized `.txt`, `.log` or `.pdf` file under `https://github.com/user-attachments/files/`.
   The worker checks the URL format and links the file without fetching it. With no link,
   the description points to the results in Jira. Regeneration does not run PCSM tests.
5. Select **Run workflow**. Open the run summary for the new draft link or any validation errors.

The tested version identifies the recorded results. The Fix version determines the PR base.
The worker reads Jira and the release files, runs documentation checks and opens a new draft
on its own branch. It does not run product tests, modify existing PRs, create release branches,
or write to Jira. Review comments and checks apply to the new draft only.

Each new dispatch requests a separate draft. **Re-run jobs** on a completed run reuses its
checkpoint and does not generate another draft. The normal Jira transition workflow still
checks for existing PRs.

## Event flow

Jira Automation dispatches a workflow when a ticket enters an eligible status.
The validation job checks board membership, Needs Doc, Fix version, and the last status transition.
The worker uses the exact Fix version name as the documentation branch. It treats that Fix Version as the intended release for linked implementation PRs and commits unless a source explicitly targets another release. This default does not prove that a feature shipped or became available.

The worker collects implementation PRs and commits linked in Jira descriptions, comments, remote links, and the **Pull requests** and **Commits** tabs. It reads public source repositories in the connected `percona` and `Percona-Lab` organizations. Linked build and packaging PRs count as evidence alongside PCSM code PRs. The worker excludes PRs and commits from `percona/pcsm-docs` because those changes document product behavior rather than implement it. Each resolved implementation PR records its discovery source and includes its description, commit messages, final diff, changed test files, human reviews, and discussion. Human Jira comments include author and timestamp; bot-authored PR comments and reviews are excluded. The worker withholds identifiers and content from private or unverified repositories and reports gaps without exposing hidden identifiers.

The worker scans Jira-linked commit messages for user-facing changes. If a commit belongs to a resolved PR in the same repository, the worker uses that PR's final diff and relevant tests to verify behavior and skips fetching the individual commit patch. It fetches patches for uncovered commits, including standalone commits and backports, and leaves out duplicate patches and patches that only change repository administration files. Build and packaging changes can affect what users install and stay in scope.

When Jira Development links are unavailable or incomplete, the worker searches the configured implementation repository by ticket key and marks the lookup incomplete. It compares reported PR and commit counts with the resolved sources. Documentation-repository PRs and commits appear in excluded-source counts. A doc-only commit does not satisfy the implementation-source requirement. Linked implementation PRs and commits inherit the Jira Fix Version unless a source explicitly targets another release. This default sets intended documentation scope, not proof that a feature shipped. The worker asks about a conflicting release only when it changes the draft. Missing source evidence prompts a question only when it could change documented behavior. The worker supplies changed test patches when present, but it does not collect CI check-run results. Generated docs must not claim tests passed without an explicit source.
Every generated documentation PR title starts with `[Automation] [Doc]`.
If there is no implementation PR, the worker processes the ticket only when its summary starts with `[Doc]` (case-insensitive).
That marker opts into an editorial-only path, which preserves technical meaning and blocks requests that require unsupported behavior claims.
The model receives the ticket summary, full description, relevant Jira comments with their IDs, authors, and timestamps, every resolved implementation PR, and target-branch documentation. It considers comments that clarify scope or behavior and ignores unrelated status chatter. Explicit upstream links in Jira and human PR discussion are fetched only from approved official documentation hosts and paths. The worker uses no credentials for upstream requests, follows no redirects, and enforces per-page, total-size, and batch-time limits. PCSM manual links use the selected release checkout. Unsupported or unavailable links appear as unavailable references for human clarification when relevant. PR file patches do not contribute upstream links.

The worker checks Markdown paths, unique page names, PCSM manual links and PCSM docs GitHub file links in the Jira summary, description and comments. It reads the files from the selected release checkout. A link to an earlier revision identifies the file without changing the release under review. Named files take priority over optional background pages and can exceed the usual 80,000-character selection budget. If the required files exceed the draft input allowance, the run reports the paths and stops before publication.

For repository-wide requests such as “scan all Markdown pages”, the worker checks every
Markdown page under `docs/` on the target release. Pages matching quoted text, inline code
or a named page title join the required files before optional pages are ranked.
The worker treats search text as literal text and skips symbolic links.

For a documentation-only request to remove standalone version admonitions across all pages,
the worker can remove empty notices for one specified version directly. It preserves fenced
examples and ordinary version references. Notices with a body go through editorial drafting
to preserve the guidance. The worker scans again before publishing and runs the usual Vale,
strict build and link checks. The run summary records the affected pages and counts.

Both drafting passes must account for each named file with an edit or a reason for leaving it unchanged. The worker verifies the supporting quote against the unchanged file. The worker allows up to ten replacements per named page and ten total on other pages. The detailed report lists unchanged files and missing or ambiguous paths. When the ticket includes test results, the draft must preserve the tested values and identify the version used for those tests.

The worker edits existing Markdown pages under `docs/`. To request changes to the contributor guide, name `CONTRIBUTING.md` explicitly or link to the root file in this repository using a release tag, commit, or branch name without slashes. The worker reads the target release's copy and applies the same example and Vale checks as for other Markdown files. Otherwise, the guide remains read-only. The worker cannot create the guide, follow a symlink to it, or edit other root files in a documentation draft.

If an implementation PR changes during drafting, the worker refreshes the evidence and regenerates the draft up to two times. For stably merged PRs, a changed target-branch SHA alone does not count as an implementation update. If the source keeps changing, the worker creates a best-effort draft from the latest complete evidence and adds a clear human-review question instead of blocking PR creation.
For implementation PRs, bot-authored comments and reviews are excluded because they can be stale or speculative; human-authored discussion and reviews remain available.
This lets it compare user-facing intent and acceptance criteria with the implementation and cite the ticket.
Account metadata and remote-link details are excluded from model input.
Only process tickets approved for the configured model service. The prompt prohibits publishing credentials, customer details, or confidential ticket content.
Two model passes draft and revise edits to existing Markdown pages.
Before drafting, the worker reads implementation Markdown at each linked PR revision. For PCSM sources, it reads `pcsm/README.md`, `ha/README.md`, and `README.md` from the `release-X.Y.Z` branch when available. If the branch is absent, it uses the pinned PR revision as context. That text does not establish release guidance or availability. The worker prioritizes the target documentation branch's CLI, API, and usage pages.
After Pass 2, the worker checks edited pages against Jira scope, source findings, and upstream README guidance. It checks MongoDB privileges against documented roles. For changed defaults, it states the old behavior, new behavior, and first supported version. It checks delayed failures, status fields, logs, finalization fields, and recovery by failure stage. It checks version availability for flags and API fields. It checks whether older or mixed servers ignore unsupported options. It checks reserved names, size limits, page placement, anchors, and examples. The audit includes the authentication guide and older workflow pages. Repairs use claims supported by source evidence. Code-only behavior stays out of user documentation. The worker follows relevant Markdown links within bounded request, time, and excerpt limits. Missing source evidence prompts a focused question when it could change the docs. Supported edits remain in the draft. The worker does not claim release availability without release-specific proof. Vale and the strict build validate selected edits before publication.
After Pass 2, the worker compares edited pages with Jira scope, implementation findings, and available upstream README guidance. It checks privileges, defaults, delayed failures, status and finalization fields, version availability, older or mixed versions, limits, recovery, page placement, anchors, and examples. It audits the authentication guide and older workflow pages alongside the API, CLI, and usage pages. It repairs source-backed gaps and structural issues, while keeping behavior found only in code or tests out of user documentation. It follows relevant Markdown links within bounded request, time, and excerpt limits. Missing or incomplete evidence flags only the affected details; supported edits remain in the draft. The worker does not claim release availability without release-specific proof. Vale and the strict build validate the selected edits before publication.
The worker runs Vale 3.24.0 with the committed target-branch configuration and styles, without `vale sync`.
It blocks new errors and reports new warnings and suggestions in the run summary for human review.
Baseline alerts match only unchanged lines and column spans, accounting for shifted line numbers.
The worker builds baseline and updated documentation in containers without service credentials or network access.
The draft description links to Jira and shows a one-sentence summary, up to three claims with
their sources and up to two open questions. **Checks and full evidence** opens the workflow run.
Jira citations name the sections that directly support each claim. For example, a claim about
filtering and reset might cite **Filter collections / Reset replication**. The worker checks
the titles against the ticket headings and requests corrections for numeric references or
unknown headings. For unstructured or sensitive sections, use a short public topic label.
Comment IDs and implementation file references retain their original meaning.

The `documentation-evidence` artifact contains the complete source map,
file review, questions and scorecard. Each draft in a stack has its own Markdown file.
The run summary also shows each report up to 350,000 bytes.
These reports stay outside the repository.
After processing succeeds, GitHub Actions queues [Claude editorial review](../../.github/workflows/claude-editorial-review.yml)
for each published draft, including both parts of a stack. Reused PRs and completed-event replays
do not queue another review. Claude waits for reported checks on the draft commit to pass before
sending the Markdown diff for editorial feedback. If no checks are reported, it proceeds after
a short registration window. A failed check, pending checks that time out, or unavailable Claude
leaves the draft and Jira backlink available. Begin human review after the editorial comment
appears or after the editorial run reports why it could not complete.

Claude updates one short comment with the reviewed commit, the status of any wording edits
and a link to the editorial workflow run. Read the full review in the run summary or download
the `claude-editorial-review` artifact for suggested wording and technical questions.
GitHub applies the repository's retention policy to workflow artifacts.

The editorial workflow uses the existing `ANTHROPIC_API_KEY` secret. To review an existing draft
or retry the editorial step, dispatch **Claude editorial review** from `main` with the draft PR number.
When verified implementation findings exceed the first draft's input budget, the worker can publish one continuation draft for distinct changes. The continuation targets the first draft's branch and has its own claim-to-source map and verified Jira backlink. Each draft goes through review, Vale, and a strict build. Evidence that remains uncertain stays in the first draft's review questions.
When evidence needs SME clarification, unsupported claims are withheld and the draft PR is still
created. Complete source-backed behavior remains in the draft when release inclusion is uncertain;
the PR asks concise questions only when answers could change the documentation. The number of relevant questions is not capped. Unanswered questions do not block the draft. With an implementation PR, the worker drafts from its description, diff, tests, Jira
acceptance criteria, and target-branch docs. It follows explicit upstream references when their
contents are supplied; otherwise, it puts the link and a question in the PR for human review.
The model follows the [Percona Style Guide](https://github.com/percona/doc-style-guide/tree/main/docs)
and the target release branch's `CONTRIBUTING.md`, `.vale.ini`, and `.github/styles`; these local
rules are supplied directly and are checked by Vale before PR creation. The separate
`revision-style.txt` applies the user's Minimal Styling Rule only in Pass 2, and only to edited or
added documentation text. Pass 1 and unchanged text do not receive those strict rules.
The prompt's draft completeness and preservation checks require the model to act on each page that the
ticket's documentation notes name, correct statements of earlier behavior, keep accurate existing
text, and cover privileges, delayed failures, status fields, warnings, and recovery when sources
support them. The report lists named pages left unchanged and statements removed.
The PR description shows **Needs dev confirmation** only for open questions. Evidence gaps do not bypass exact-edit, source, Vale, or strict-build validation.
Bot summaries such as Qodo are not treated as technical evidence; humans resolve open questions.
The worker never merges PRs or changes Jira status.

Only operational failures, unsupported page or navigation changes, invalid edits, or failed strict
builds stop PR creation. The PR description flags unresolved claims for human review.

## Notifications

The worker posts the outcome on the documentation PR through the GitHub comments API.
The comment contains the Jira link, target release, backlink status, and workflow-run link. Human review is required; the worker does not process review feedback.
The comment omits the confirmation reminder because reviewers can resolve questions and remove
the section after publication. Check the current PR description for outstanding questions.
A failed run posts a blocked outcome if a documentation PR is available.

Progress and failures before PR creation appear in the GitHub Actions run summary.
Failed Git, Docker image-build, and MkDocs commands report the tool, exit status or timeout, and sanitized output in the workflow log and summary.
Each output stream includes at most its final 4,000 characters after sanitization. Diagnostics redact configured credentials, URL credentials and query strings, and authorization headers.
The worker does not create a placeholder PR just to post a notification.

Each event has a stable comment marker. The worker matches markers only on comments authored by the configured GitHub App bot.
An outcome change updates the same comment.

The worker matches documentation PRs by ticket and release, regardless of author. If an unmerged match exists, it posts a comment on that PR stating that it already exists and creates no duplicate. If all matching PRs are merged, it creates a new draft PR on an event-specific branch. Completed-event replay creates no additional comment. A different eligible event can add its own outcome comment to the matching unmerged PR.

Subscribe to the PR or watch the repository to receive GitHub notifications.
Email delivery depends on your [GitHub notification settings](https://docs.github.com/en/subscriptions-and-notifications/get-started/configuring-notifications).
The worker requires no SMTP service, mail credentials, sender address, or recipient configuration.

## Repository configuration

Keep `PCSM_DOCS_ENABLED` false during setup. Enable it after the documentation owner approves production activation and the Jira dispatch is verified.
Configure credentials through your approved secret-management process.
Do not place credentials in tickets, source files, or dispatch payloads.

| Repository variable | Purpose |
| --- | --- |
| `PCSM_BOARD_FILTER_ID` | Saved filter ID for board 141. The worker verifies the match against Jira. |
| `PCSM_DOCS_ENABLED` | Production activation flag. Leave `false` or unset during setup. |
| `PCSM_DOCS_APP_ID` | GitHub App ID, installed on `percona/pcsm-docs`. |
| `PCSM_DOCS_MODEL` | OpenAI model with Responses structured-output support. |

| Repository secret | Purpose |
| --- | --- |
| `PCSM_JIRA_EMAIL`, `PCSM_JIRA_API_TOKEN` | Jira service identity with board, filter, ticket, history, and comment access; permission to add a remote link. |
| `PCSM_DOCS_APP_PRIVATE_KEY` | GitHub App installation token generation. Grant Contents and Pull requests write permissions on this repository. |
| `PCSM_SOURCE_TOKEN` | Optional read-only token for public implementation and build repositories. It authenticates source reads and reduces anonymous API rate-limit failures. The worker checks repository visibility without this token and withholds private or unverified sources. |
| `PCSM_OPENAI_API_KEY` | API project with permission to process the selected ticket and code evidence. |

Pull requests write permission covers outcome comments through the GitHub issue-comments API.
Each draft uses an initial proposal, a pass-two review, and up to one correction per invalid proposal. These requests are limited to 12,000 output tokens each. Oversized implementation evidence is read in separate research batches before drafting.
The workflow timeout is 45 minutes.
Configure an API project budget separately.
The workflow uses the official OpenAI Python SDK with a timeout and one retry for transient request failures. Select a model that supports structured output through the Responses API.

### Release selection

The ticket must have exactly one Fix version. Linked implementation PRs and commits inherit that intended release unless a source explicitly targets another release.
The worker uses that exact name as the target documentation branch for every release.
No release number or release-to-branch mapping belongs in workflow configuration.

The branch owner prepares the matching branch and verifies its release content and metadata before processing.
If a new release should start from `main`, add the `pcsm-docs-create-release-branch` Jira label before moving the ticket to **In QA** or **In Doc**. Use an unreleased, active Fix version in `major.minor.patch` format, such as `1.3.0`. If the exact branch is missing, validation checks that `main` is available. The processing job creates the release branch from `main` and verifies it before drafting. If the branch already exists, the worker uses its current commit.
The worker uses the target branch's returned commit for drafts and builds. That branch supplies the versioned `.vale.ini`, Vale styles, and contribution guidance used for the change.

Missing or multiple Fix versions stop validation.
A missing or inaccessible matching branch stops validation for tickets outside the branch creation path.
Before publication and PR follow-ups, the worker rechecks eligibility, Fix version, target branch, and commit.
Any change stops the attempt.

The dispatch `ref: main` selects workflow code.
The generated documentation PR targets the ticket's Fix version branch.

### Version selector tickets

Use a `[Doc]` title containing `version selector` and describe the requested changes to `mkdocs-base.yml`, `variables.yml`, and `.github/workflows/`. Set **Needs Doc** to **Yes** and use the target release as the sole Fix Version. The release draft enables the selector, sets the full release version, updates the Versions section and removes requests for known missing assets. The automation app only writes documentation and configuration to the release draft. It does not need permission to modify workflows.

The manual **Build PCSM versioned documentation** workflow supports read-only previews from a review branch. Only `main` can publish. Choose **preview** and provide both reviewed commit SHAs. Keep `latest` set to `previous` until the release team approves the rollout. The builder stages the navigation and asset fixes in temporary worktrees for both versions without changing the source commits.

For the 1.2 series, the original branch tip is `7e74ee35b0ded55b063e75a82ca6c9ec595cb95d`. Render built the release merge `7e10a6c2b0d4a1710b69ea2f7f8baf5a3bd2ce59` on December 21, 2026. These revisions have identical documentation and build configuration. Use the reviewed branch tip when testing against the restored source branch.

Chrome checks the generated archive before upload. It verifies the current version check mark and accessible state, both switching directions, the default alias, bookmarks, and release notes. If the newer sitemap has a page missing from the older one, the test checks the fallback to the older home page. Keep the selector files in `automation/pcsm_docs/selector/` in sync with the release draft. Generation stops for manual review if existing files differ.

To preview both series before merging the selector draft, fetch the reviewed earlier release commit and the draft head. Run the following command from a fresh repository checkout after installing `requirements.txt` and configuring a local Git author for Mike commits.

```bash
python automation/pcsm_docs/versioned_docs.py \
  --previous-sha "$PREVIOUS_DOCS_SHA" --release-sha "$DRAFT_DOCS_SHA" \
  --latest previous --output ./versioned-docs-preview
```

Extract `site.tar` and serve the resulting directory. Check `versions.json`, switching in both directions, the fallback for a missing destination page, and direct links to the previous release notes and `latest`. Mike uses the release value in each source to keep patch releases in the same version slot. The preview builder normalizes the version homepage entries in the sitemap so Material can find equivalent pages while keeping existing `.html` links. Use a fresh checkout for each invocation because the preview creates a local build branch.

#### Render checks in draft descriptions

When Render staging is configured, new draft descriptions immediately show that the preview is being generated. The automation queues **Check PCSM Render staging** with the PR number. To rerun a draft, select this workflow on `main`, enter the PR number, and optionally pin the full head SHA. The workflow builds the release series from the PR target and uses the highest earlier release branch for `latest`. The version label changes only in the preview worktree if the source metadata still refers to the previous release.

Open **Checks → Render preview** on the draft to find both version links. The check attaches to the exact draft commit once both home pages match the deployed build. If a later file or browser check fails, the check retains the links and points to the failed run. Successful verification replaces the message with both links and the test results. If the build, deployment or verification fails, the message links to the workflow run instead.

Configure a separate Render static site for branch `staging/pcsm-draft-previews` with automatic deployments on commit, build command `true`, and output directory `public`. Set `PCSM_DRAFT_RENDER_URL` to its HTTPS origin. Each PR and commit gets a separate directory. The workflow waits for the deployed revision, compares every staged file, and tests navigation in Chrome. If a file temporarily returns HTTP 404, 502, 503 or 504, the check retries that file up to four times within two minutes of the first temporary error. The log identifies the affected path. A changed draft commit prevents the update. This path has no production publishing step.

For a pre-merge trial, a repository administrator can temporarily set `PCSM_PREVIEW_TRIAL_SHA` to the exact reviewed workflow commit. A manual run from that revision also requires the full draft SHA. Clear the variable after the trial.

#### Shared snapshot checks

Leave the PR number blank to verify an existing combined snapshot. Set `PCSM_RENDER_STAGING_URL` to the separate combined site on Render, including `/percona-clustersync-for-mongodb/`.

The snapshot on `staging/pcsm-version-preview` must record the two source series in its commit message, older first. Use full commit hashes in place of the placeholders. For a combined preview, join the release hashes with ` and `.

```text
1.2 source <previous-sha>
1.3 sources <first-draft-sha> and <second-draft-sha>
```

The versioned preview workflow checks its pinned sources. If staging updates later, send a `pcsm-render-staging-ready` repository dispatch after deployment or run **Check PCSM Render staging** on `main`. The standalone check expects `latest` to point to the previous series.

The check compares page content, selector files, sitemaps and version metadata against the snapshot, then runs Chrome on Render. Only successful checks on `main` can add links and results to matching open automation PRs. Review branches show the proposed results in the run summary. A different head, a failed check or a hand-written Render section leaves the description alone.

#### Publish and verify the site

1. After release approval, run **publish** on `main` with reviewed inputs. Only the publish job needs repository contents write access. Confirm that the `publish` branch contains `versions.json`, both release directories, and the default alias.
2. On a staging Render static site, select `publish` as the source branch. Use a no-op build command such as `true` and serve the repository root (`.`). The branch contains the built site. Running `mkdocs build` against `main` and serving `site/` only builds one version.
3. Verify the staging site under the PCSM site prefix. Serve existing files before fallback rules. Preserve symlinks or map `latest/` to the selected release. Keep the version directories and `latest/` reachable. Mike sends the root to `latest/`. Static redirects preserve bookmarks, query strings, and fragments.
4. Record the original branch, build command, and publish directory before switching the production service. Use the verified staging settings only after approval. Restore the recorded settings if the public checks fail.

After the hosting change, verify the public site with Chrome and Python 3.12 from a checkout that contains both commits. Use the same full SHAs and default release as the build. The hosted check only reads the public site.

```bash
python -m pip install playwright==1.56.0
PREVIOUS_SHA="$PREVIOUS_DOCS_SHA" RELEASE_SHA="$DRAFT_DOCS_SHA" \
  python automation/pcsm_docs/check_version_preview.py --hosted \
  --latest previous
```

## Jira rule and API destination

Use an event rule for board 141 with Needs Doc = Yes.
The worker accepts `In QA` (status ID `10045`) and `In Doc` (status ID `10043`).
The Needs Doc field is `customfield_10066`.
Confirm these IDs and the board filter during provisioning.
The rule needs no schedule or separate email action.

Configure the Jira listener to send eligible board 141 transitions to mode `process`.
Include implementation PR links in the ticket when available. Jira Development activity can also trigger lookup by ticket key. If the PR or commit inventory is incomplete, the worker asks for missing source evidence only when it could change the documentation; unanswered questions do not block draft creation. If Jira reports no implementation PR activity, the worker processes the ticket only when its summary starts with `[Doc]`.
For `[Doc]` tickets without an implementation PR, the worker can make editorial changes supported by Jira and the target-branch docs, or apply the version selector recipe described above. Product behavior changes require implementation evidence.
All generated documentation PR titles start with `[Automation] [Doc]`. For the same ticket and release, a merged PR does not prevent a new draft PR. An unmerged matching PR is reused unless it has the `wontfix` or `pcsm-docs-ignore-existing` label. If every matching PR has either label, the worker creates a new draft PR. Each new PR uses an event-specific branch. The worker recognizes legacy `[Doc]` and `[TEST]` titles when checking for existing PRs. It does not follow related Jira issues to discover implementation PRs.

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
    "mode": "process",
    "event_json": {{eventPayload.asJsonString}}
  }
}
```

Capture transition values before any issue refresh or edit that changes `issue.updated`.
Retries must reuse the captured event body and ID.
Verify the rendered JSON in the Jira or ScriptRunner execution logs.
An accepted dispatch confirms request acceptance; inspect the GitHub run for the result.

## Activation

1. Merge the workflow after its pull request checks pass.
2. Confirm Jira credentials, board filter, GitHub App permissions, and model configuration.
3. Ensure the Jira listener dispatches only eligible board 141 transitions to mode `process`.
4. Set `PCSM_DOCS_ENABLED` to `true` and enable the listener.
5. Inspect the resulting draft PR, source map, Jira backlink, and workflow comment.

The workflow never merges documentation PRs or changes Jira status.

## Replay and recovery

To replay a failed transition with corrected automation, dispatch the original `event_json`
in `process` mode on `main`. Select `jira_read_only` to skip the Jira backlink and prevent
Jira writes. The default transition flow still adds a backlink.

Event checkpoints use the `automation/pcsm-event-state` branch and a hash of event ID and mode.
Checkpoints contain outcome stages, run IDs, public PR or comment URLs, and Git object IDs for prepared stacks.
Private ticket descriptions and model evidence stay in the runner's temporary directory.
Protect the state branch from deletion and restrict edits to automation owners.

The processing job's GitHub Actions concurrency group serializes runs for each ticket, including replay cleanup.
It does not cancel a running job. Run processing through this workflow; independent worker invocations do not have this protection.
An atomic `automation/pcsm-lock-pcsm-<number>` Git ref records ownership across interrupted workflow runs.
The lock points to an event-specific marker commit recorded in the checkpoint before the ref is created.
Concurrent runs for the same ticket stop for operator review.
On replay, a completed event removes only the lock whose commit matches its checkpoint.
A missing lock or a lock held by another event is a harmless no-op for completed replay.
A missing owner marker leaves the lock untouched for manual reconciliation.
A retryable event releases its recorded lock before acquiring another; it preserves the old marker if recovery fails.
Deterministic checkpoint writes reconcile shared-branch conflicts with bounded retries.
For a prepared stack, replay checks the event-specific heads and PR markers before publishing any missing draft. It verifies both Jira links and reuses links already present.

The existing-PR check searches only `percona/pcsm-docs`. Implementation PRs in `percona/percona-clustersync-mongodb` are collected as evidence and are not candidates for reuse.

The existing-PR check requires the ticket key at the start of the PR title, after any legacy `[TEST]`, `[Automation]`, or `[Doc]` prefix. A ticket mentioned only in the PR description does not establish a match. Only PRs targeting the exact Fix version branch count, and a candidate must have a documentation title marker such as `[Automation] [Doc]`, `[Doc]`, `[Docs]`, or `[Documentation]` (including the legacy `[TEST]` prefix), or the automation marker in its body. A generic occurrence of `docs` in an otherwise unrelated title is not enough. The `pcsm-docs-ignore-existing` label marks a false-positive candidate. The `wontfix` label marks a documentation PR that should not block a replacement draft. The worker skips either label and continues matching; if no other matching PR remains, it creates a draft. Remove either label to make that PR eligible for reuse again. Merged PRs are history only and do not block a new PR. Any unmerged eligible match is reused with an explanatory comment, including closed, unmerged PRs.

An interrupted attempt with publication or other external writes in progress keeps its lock. An interrupted prepared stack can recover the lock and resume publication when the same eligible event is replayed through the workflow.
If completion was checkpointed before lock cleanup, replay verifies and removes only the matching owned lock.
Completion is reported only after the checkpoint save succeeds or an uncertain save is verified by read-back.
If completion cannot be verified, the lock stays and the run reports manual reconciliation, not automatic replay.
Inspect its workflow run, checkpoint, branch, PRs, Jira links, and event-marked comment before replay.
A timed-out comment write triggers a read to check whether GitHub accepted the comment.
An unverified write requires reconciliation; the worker does not blindly create another comment.
Reconcile the checkpoint before removing a stale lock, and confirm that no run is active.

The workflow's validation job still requires the latest Jira transition. If Jira has moved on, an old completed event cannot reach replay cleanup. Use manual recovery:

1. Disable the Jira dispatch rule and `PCSM_DOCS_ENABLED`. Wait for all active processing jobs for the ticket to finish, and cancel pending dispatches before editing any lock.
2. Read the persisted checkpoint on `automation/pcsm-event-state`. Verify its event digest, `completed` status, publication outcome, and recorded `lock` and `lock_sha` against the run and PR. An in-memory completion message is not sufficient.
3. Read the ticket lock ref. Remove it only if its commit exactly matches that verified completed checkpoint's `lock_sha`. Do not remove another event's lock. Unknown, running, or uncertain checkpoints require reconciliation of their external writes first.
4. Restore only the previously approved activation setting and dispatch the latest eligible event. Do not rewrite the old event payload to bypass validation.

The worker retries a temporary Jira or GitHub API read failure once within the same run. This includes the read-only Jira issue search. Optional evidence reads with their own timeout keep that limit. If a service asks the worker to wait longer than 10 seconds before retrying, the worker stops that request. GitHub and Jira writes continue to use the existing read-back and reconciliation checks.

If no verified PR exists, use the run summary for failure details. Preparation failures before publication are checkpointed as `retryable` and release the ticket lock before outcome notification. After correcting the cause, replay the same captured event while it remains eligible. If interrupted before release, replay recovers that recorded owner first. Publication or uncertain writes remain blocked for reconciliation.
For a terminal GitHub HTTP error, the worker log and run summary include the request method, API path, and status. They also include the GitHub request ID, endpoint permissions, and a sanitized error message when available. The checkpoint keeps the generic failure status for recovery.
A failed comment request leaves the verified PR intact and the run blocked for review.
The worker does not process review feedback; outcome comments state that human review is required.

References:

- [Workflow dispatch API](https://docs.github.com/en/rest/actions/workflows#create-a-workflow-dispatch-event)

- [Issue and PR comments API](https://docs.github.com/en/rest/issues/comments)

- [GitHub Actions job summaries](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-commands#adding-a-job-summary)

- [Responses API](https://developers.openai.com/api/reference/resources/responses/methods/create)

## First-draft quality pilot

Reviewers use GitHub as usual. Leave inline comments, submit a review or discuss the
draft in the conversation. No checkboxes, keywords or manual scores are required.
The AI estimate and the summary of human feedback are separate. Neither approves a PR.

### How to audit the estimate

The worker runs a separate model call on the final proposed Markdown. The scorecard
links to the first commit, the target release and available implementation revisions.
Expand **Evidence and calculations** to see each rating, the matching draft line,
the source or criterion, and the model's explanation.

* **Technical accuracy** checks distinct claims in the written draft. Each needs a
  unique draft excerpt and a matching implementation or test excerpt. Jira establishes
  scope, not product behavior. For documentation-only tickets without implementation
  docs, the scorer can also read the public PCSM `main.go` and `config/config.go` at
  the exact release tag resolved to a commit. It never guesses a different release.
  This additional evidence is for assessment only and cannot authorize new edits.
* **Requirement coverage** uses the separate, deduplicated requirements collected
  during drafting and revision. Count addressed work even when a claim is incorrect.
  Cite the requirement in Jira or implementation evidence and a draft passage.
  For an omission, cite the stale passage or relevant section in the target page,
  which can be unchanged. The model must explain what is missing. Missing pages,
  unsupported quotes or unavailable sources yield unverified, not zero.
  An empty inventory leaves coverage pending. Coverage is relative to that inventory,
  so reviewers should check it against Jira. The coverage target is 95%. Missing requirements receive zero credit.
  Any unverified coverage item keeps the assessment pending.
* Editorial quality uses the five [existing criteria](quality.py): task clarity,
  structure, style, examples and links. Each rating needs a unique draft excerpt.
  A matching quote proves that the text exists. It cannot prove the interpretation,
  command execution or completeness of the inventory.

The proposed pilot weights are 1 for supported, 0.5 for partial and 0 for
contradicted claims or missing requirements. They are design choices, not calibrated accuracy measurements.
Divide the points by the item count for each dimension separately. Unknown items
stay in the denominator. Show both bounds by assigning each unknown 0 and then 1.
With no verifiable items, show pending. For example, three supported items, one
partial and one unknown give 3.5 to 4.5 points out of 5, or 70% to 90%.
Targets are 95% technical accuracy, 95% requirement coverage and 80% editorial quality. Treat any critical risk as
requiring engineering review regardless of the estimate.

Unavailable or oversized assessments (over 60 combined claims and requirements or the model
input limit) do not prevent publication. The original estimate stays in the workflow report.
Review comments never overwrite it.

### How to read reviewer feedback

The [feedback workflow](../../.github/workflows/pcsm-review-feedback.yml) runs
on review and comment events for automation PRs. It reads the current discussion
and updates a single bot comment. It uses the existing PCSM model and API key.
Only the latest 25 written human comments (first 3,000 characters each) go to
the model. It assigns a topic and intent, and selects an excerpt. The script
checks excerpts against the GitHub text and builds permalinks from comment IDs.
Missing matches are unverified. A comment count includes replies and earlier
revisions. A resolved thread can still appear. Silence and approval without text
provide no item-level evidence. No scores are inferred from comment counts.

To refresh a summary after a missed event, run **Summarize PCSM documentation
reviews** on main with the PR number. No Jira event is needed.

### Optional independent benchmark

The offline pilot remains separate for comparison with independent human results.
Use one original draft per ticket, in delivery order. For stacked drafts, assess
the first PR and count omissions even if a later PR covers them. Do not enter AI
estimates as human results. Unknown technical items count in the denominator.
Critical failures prevent a passing result. Report failed deliveries separately.

The worker checks shell and JSON syntax, compares API examples against available
implementation evidence during the coverage pass, runs Vale and the strict MkDocs build,
and detects new broken relative links and anchors in the rendered site. Syntax failures go through the existing proposal correction pass. These checks
do not execute examples, prove semantic correctness, or check remote link availability.
Human reviewers supply the quality results.

Run the offline scorer with human results. It accepts a JSON array via standard input
and reports per-draft scores, pending reviews, and how many of the first 20 drafts met both targets.

```bash
python automation/pcsm_docs/quality.py < reviews.json
```

Each JSON record has `ticket`, the full `draft_sha`, a `technical` array of verdicts,
`critical_failure` (Boolean), and an `editorial` object with Boolean results for
`task_clarity`, `structure`, `style`, `examples`, and `links`. Use `null` for a pending
technical or editorial review. A pending review receives no passing result.
