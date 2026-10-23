# VedaRAG Database Migrations

This directory contains the SQL migration scripts for the VedaRAG project using Supabase (PostgreSQL).

## File Structure

| Migration File | Description |
|---|---|
| [`00_full_schema.sql`](file:///Users/yash/PycharmProjects/College%20Project/VedaRag/migrations/00_full_schema.sql) | Complete consolidated schema containing all tables, indexes, triggers, and RLS policies. |
| [`01_create_profiles.sql`](file:///Users/yash/PycharmProjects/College%20Project/VedaRag/migrations/01_create_profiles.sql) | Profiles table linked to `auth.users(id)` and automatic profile creation trigger. |
| [`02_create_conversations.sql`](file:///Users/yash/PycharmProjects/College%20Project/VedaRag/migrations/02_create_conversations.sql) | Conversation records, composite and partial indexes for rapid sidebar queries, and RLS. |
| [`03_create_messages.sql`](file:///Users/yash/PycharmProjects/College%20Project/VedaRag/migrations/03_create_messages.sql) | User and assistant message records, cascade foreign keys, and conversation update triggers. |
| [`04_create_message_citations.sql`](file:///Users/yash/PycharmProjects/College%20Project/VedaRag/migrations/04_create_message_citations.sql) | Grounded citations referencing retrieved passages from Qdrant/Elasticsearch. |
| [`05_create_message_feedback.sql`](file:///Users/yash/PycharmProjects/College%20Project/VedaRag/migrations/05_create_message_feedback.sql) | User rating (thumbs up / thumbs down) and feedback. |
| [`06_create_user_settings.sql`](file:///Users/yash/PycharmProjects/College%20Project/VedaRag/migrations/06_create_user_settings.sql) | User preferences for theme, language, and response length. |

## How to Execute

### Option 1: Supabase Web Dashboard (Recommended)
1. Go to your [Supabase Project Dashboard](https://supabase.com/dashboard).
2. Click on **SQL Editor** in the left navigation.
3. Open [`00_full_schema.sql`](file:///Users/yash/PycharmProjects/College%20Project/VedaRag/migrations/00_full_schema.sql) and paste its content.
4. Click **Run**.

### Option 2: Individual Migration Execution
If executing sequentially, run in this order:
1. `01_create_profiles.sql`
2. `02_create_conversations.sql`
3. `03_create_messages.sql`
4. `04_create_message_citations.sql`
5. `05_create_message_feedback.sql`
6. `06_create_user_settings.sql`

## Zero-Recode Optimizations Included
- **Partial B-Tree Indexes**: `idx_conversations_active_chats` filters out archived chats so sidebar fetching remains `O(1)` even at 100k+ total rows.
- **Server-Side Atomic Triggers**: Automatic updates to `last_message_at` and `updated_at` on message creation, avoiding client-side race conditions.
- **Strict Row-Level Security (RLS)**: Enforces that users can only select and mutate their own conversations, messages, and feedback.
