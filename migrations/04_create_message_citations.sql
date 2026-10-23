-- ==============================================================================
-- 04_create_message_citations.sql
-- Table: message_citations
-- Description: Grounded retrieved source references supporting each AI answer.
-- ==============================================================================

CREATE TABLE IF NOT EXISTS public.message_citations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    message_id UUID NOT NULL REFERENCES public.messages(id) ON DELETE CASCADE,
    position INTEGER NOT NULL DEFAULT 1,
    chunk_id TEXT NOT NULL,
    source_title TEXT,
    source_url TEXT,
    file_name TEXT,
    page_number INTEGER,
    chapter TEXT,
    section TEXT,
    snippet TEXT,
    retrieval_score DOUBLE PRECISION,
    created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc'::text, now())
);

-- Optimization: Fast retrieval of ordered citations for an assistant message
CREATE INDEX IF NOT EXISTS idx_citations_message_pos 
    ON public.message_citations (message_id, position ASC);

-- Enable Row Level Security (RLS)
ALTER TABLE public.message_citations ENABLE ROW LEVEL SECURITY;

-- RLS Policies - verify access through the owning conversation
CREATE POLICY "Users can view citations for their messages"
    ON public.message_citations
    FOR SELECT
    USING (
        EXISTS (
            SELECT 1 FROM public.messages m
            JOIN public.conversations c ON c.id = m.conversation_id
            WHERE m.id = message_citations.message_id
            AND c.user_id = auth.uid()
        )
    );

CREATE POLICY "Users can insert citations for their messages"
    ON public.message_citations
    FOR INSERT
    WITH CHECK (
        EXISTS (
            SELECT 1 FROM public.messages m
            JOIN public.conversations c ON c.id = m.conversation_id
            WHERE m.id = message_citations.message_id
            AND c.user_id = auth.uid()
        )
    );
