-- ==============================================================================
-- 05_create_message_feedback.sql
-- Table: message_feedback
-- Description: Allows users to provide feedback (thumbs up / down) on assistant messages.
-- ==============================================================================

CREATE TABLE IF NOT EXISTS public.message_feedback (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    message_id UUID NOT NULL REFERENCES public.messages(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    rating SMALLINT NOT NULL CHECK (rating IN (1, -1)),
    reason TEXT,
    comment TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc'::text, now()),
    CONSTRAINT uq_message_user_feedback UNIQUE (message_id, user_id)
);

-- Optimization: Fast lookup by message_id
CREATE INDEX IF NOT EXISTS idx_feedback_message_id 
    ON public.message_feedback (message_id);

CREATE INDEX IF NOT EXISTS idx_feedback_user_id 
    ON public.message_feedback (user_id);

-- Enable Row Level Security (RLS)
ALTER TABLE public.message_feedback ENABLE ROW LEVEL SECURITY;

-- RLS Policies
CREATE POLICY "Users can view their own feedback"
    ON public.message_feedback
    FOR SELECT
    USING (auth.uid() = user_id);

CREATE POLICY "Users can submit their own feedback"
    ON public.message_feedback
    FOR INSERT
    WITH CHECK (auth.uid() = user_id);

CREATE POLICY "Users can update their own feedback"
    ON public.message_feedback
    FOR UPDATE
    USING (auth.uid() = user_id)
    WITH CHECK (auth.uid() = user_id);

CREATE POLICY "Users can delete their own feedback"
    ON public.message_feedback
    FOR DELETE
    USING (auth.uid() = user_id);
