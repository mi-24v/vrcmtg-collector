# Discord Webhook Sender Design

## Goal

Add a Discord sender for posts collected by `collect-posts`. The sender reads downloaded post images and source post URLs from `data/posts.json`, sends each unsent post to Discord through a webhook, and records successful sends so reruns do not duplicate messages.

## Scope

- Add a new CLI subcommand, `send-discord`.
- Use Discord Webhook first.
- Keep the transport boundary small so a Discord Bot Token transport can be added later without changing post loading, message building, or sent-state tracking.
- Send only posts that have not already been recorded as sent.
- Send one Discord message per collected post, attaching all local images for that post.

Out of scope:

- Creating or managing Discord webhooks.
- Using Discord Bot Token in the first implementation.
- Sending during `collect-posts`; collection and Discord sending remain separate commands.

## CLI

Example:

```bash
PYTHONPATH=src mise exec -- uv run python -m vrcmtg_collector.cli send-discord \
  --posts data/posts.json \
  --state-db data/discord_sent.sqlite3
```

`DISCORD_WEBHOOK_URL` supplies the webhook URL. Keeping it in the environment avoids putting the secret in shell history or process arguments.

Planned arguments:

- `--posts`: path to `posts.json`; default `data/posts.json`.
- `--state-db`: SQLite state database path; default `data/discord_sent.sqlite3`.
- `--dry-run`: optional verification mode that prints planned sends without calling Discord or updating state.

## Data Flow

1. Load rows from `posts.json`.
2. Parse each row into a sendable post view:
   - `post_url`
   - `circle_name`
   - `space_no`
   - `platform`
   - `account_id`
   - `local_image_paths`
3. Open or create the SQLite state database.
4. Skip rows whose `post_url` already exists in `sent_posts`.
5. Build one Discord message for each unsent post:
   - content includes circle name, space number, account, and source post URL
   - files are taken from `local_image_paths`
6. Send through Discord Webhook with `wait=true` so the Discord message id can be recorded.
7. Insert the state row only after Discord reports success.

## State Model

SQLite table:

```sql
create table if not exists sent_posts (
  post_url text primary key,
  sent_at text not null,
  message_id text,
  image_paths text not null
);
```

`post_url` is the idempotency key. `image_paths` stores the sent local image paths as JSON text. Failed sends are not recorded, so the next run retries them.

## Discord Transport

The sender uses `requests.post` against the webhook URL:

- `payload_json` contains the message content.
- `files` contains all local images for the post.
- `wait=true` is appended to the webhook URL request parameters to get a response body with the Discord message id.

The module boundary should keep transport details in a function or class such as `DiscordWebhookClient`. A future `DiscordBotClient` can implement the same local interface: accept content plus image paths and return a message id.

## Error Handling

- Missing `DISCORD_WEBHOOK_URL`: fail before reading posts.
- Missing `posts.json`: fail with a clear file path.
- Missing local image path: skip that post, print an error, and do not mark it sent.
- Discord HTTP error: print the post URL and status details, then continue with later posts.
- Attachment size or count failures are treated as Discord HTTP errors; the post remains unsent.

The first implementation will keep behavior simple: best-effort sending with per-post errors, no automatic backoff, and no splitting a post across multiple Discord messages.

## Testing

Add focused unit tests for:

- Loading unsent posts from `posts.json` while respecting SQLite state.
- Recording a sent post only after the send function succeeds.
- Dry-run not calling Discord and not updating state.
- Message content includes source post URL and circle metadata.
- Missing image paths are skipped and not recorded as sent.

Network calls will be mocked; tests will not call Discord.
