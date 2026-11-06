export interface User {
  id: string;
  name: string;
  username?: string;
  email: string;
  avatar_url?: string;
  role?: string;
  specialization?: string;
  institution?: string;
}

export interface AppSettings {
  topK: number;
  verbose: boolean;
  language: 'english';
  apiBaseUrl: string;
  fontSize: 'standard' | 'scholarly-large';
  autoScroll: boolean;
  theme: 'parchment' | 'midnight';
}

export interface ChatApiRequest {
  query: string;
  top_k: number;
  verbose: boolean;
  language: 'english';
  request_id?: string;
}

export interface PipelineStageEvent {
  request_id: string;
  stage: string;
  step: number;
  total_steps: number;
  progress: number;
  status: 'running' | 'completed' | 'failed' | 'cancelled' | string;
  message: string;
  detail?: string | null;
  elapsed_ms?: number;
  timestamp?: string;
  metadata?: Record<string, unknown>;
}

export interface RequestStatusResponse {
  request_id: string;
  query: string;
  state: 'queued' | 'running' | 'completed' | 'failed' | 'cancelled' | string;
  current_stage: string;
  step: number;
  total_steps: number;
  progress: number;
  message: string;
  detail?: string | null;
  elapsed_ms: number;
  stages: PipelineStageEvent[];
  result?: ChatApiResponse | null;
  error?: string | null;
  started_at?: string;
  updated_at?: string;
}

export interface PipelineStageDefinition {
  stage: string;
  step: number;
  total_steps: number;
  default_progress: number;
  title: string;
  description: string;
}

export interface RetrievedChunk {
  chunk_id: string;
  document_id?: string;
  text: string;
  score?: number;
  title?: string;
  author?: string;
  file_name?: string;
  page_number?: number;
  chapter?: string;
  section?: string;
  language?: string;
  source_url?: string | null;
  retrieval_stage?: string;
}

export interface MessageCitation {
  id?: string;
  position?: number;
  chunk_id?: string;
  document_id?: string;
  source_title?: string;
  title?: string;
  author?: string;
  source_url?: string | null;
  file_name?: string;
  page_number?: number;
  chapter?: string;
  section?: string;
  snippet?: string;
  text?: string;
  retrieval_score?: number;
  score?: number;
}

export interface CragEvaluation {
  decision: string;
  score?: number;
  reason?: string;
  diagnostic_reason?: string | null;
}

export interface QueryAnalysis {
  script?: string;
  language?: string;
  transliteration?: string | null;
}

export interface RetrievalRoutes {
  collections?: string[];
  indexes?: string[];
}

export interface VariantFusion {
  mode?: string;
  per_variant_weight?: number;
}

export interface NoiseFilterTrace {
  enabled?: boolean;
  dry_run?: boolean;
  before?: number;
  after?: number;
  reasons?: Record<string, unknown>;
  fallback_used?: boolean;
}

export interface ConceptDisambiguationTrace {
  applied?: boolean;
  deprioritized_chunk_ids?: string[];
  fallback_used?: boolean;
}

export interface RagTimingsMs {
  query_processing?: number;
  domain_classification?: number;
  target_routing?: number;
  query_expansion?: number;
  dense_query_embedding?: number;
  dense_vector_search?: number;
  bm25_search?: number;
  rrf_fusion?: number;
  candidate_transformation?: number;
  noise_filtering?: number;
  reranker_total?: number;
  reranker_inference?: number;
  reranker_initialization?: number;
  reranker_compute_score?: number;
  reranker_score_mapping?: number;
  concept_disambiguation?: number;
  crag_evaluation?: number;
  final_context_selection?: number;
  total_retrieval?: number;
  orchestration_unattributed?: number;
  [key: string]: number | undefined;
}

export interface RagTrace {
  domain_decision?: string;
  normalized_query?: string;
  final_query?: string;
  query_variants?: string[];
  query_analysis?: QueryAnalysis;
  retrieval_routes?: RetrievalRoutes;
  variant_fusion?: VariantFusion;
  rewrite_rejected?: string | null;
  crag?: CragEvaluation;
  rewrite_attempts?: number;
  candidate_broadened?: boolean;
  timings_ms?: RagTimingsMs;
  timing_groups?: Record<string, unknown>;
  timing_notes?: Record<string, string>;
  noise_filter?: NoiseFilterTrace;
  concept_disambiguation?: ConceptDisambiguationTrace;
  reranker_fallback?: string | null;
}

export interface ChatApiResponse {
  request_id?: string | null;
  query: string;
  answer: string;
  status: 'answered' | 'completed' | 'abstained' | 'out_of_scope' | 'error' | string;
  citations?: MessageCitation[];
  retrieved_chunks?: RetrievedChunk[];
  trace?: RagTrace;
  error?: string | null;
}

export interface HealthApiResponse {
  status: 'ok' | 'healthy' | 'online' | 'configured' | string;
  version?: string;
  service_initialized?: boolean;
  active_requests?: number;
  dependencies?: Record<string, string>;
  capabilities?: {
    streaming_sse?: boolean;
    status_polling?: boolean;
    request_cancellation?: boolean;
    max_top_k?: number;
    supported_languages?: string[];
  };
  detail?: string;
  [key: string]: unknown;
}

export interface Message {
  id: string;
  conversation_id?: string;
  role: 'user' | 'assistant' | 'system';
  content: string;
  status?: 'pending' | 'completed' | 'failed';
  api_status?: string;
  error?: string | null;
  model_name?: string;
  created_at?: string;
  citations?: MessageCitation[];
  retrieved_chunks?: RetrievedChunk[];
  trace?: RagTrace;
  retrieval_ms?: number;
  request_params?: {
    top_k: number;
    verbose: boolean;
    language: 'english';
  };
}

export interface Chat {
  id: string;
  user_id?: string;
  title: string;
  messages: Message[];
  created_at?: string;
  updated_at?: string;
  last_message_at?: string;
  is_archived?: boolean;
  is_pinned?: boolean;
}

export interface ChatMetadata {
  id: string;
  title: string;
  updated_at?: string;
  last_message_at?: string;
  is_archived?: boolean;
  is_pinned?: boolean;
}