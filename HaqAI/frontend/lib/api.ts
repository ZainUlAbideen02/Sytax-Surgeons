export type LanguageCode = "ur" | "ps" | "en";

export interface UserRead {
  id: string;
  supabase_user_id: string | null;
  email: string | null;
  role: "citizen" | "admin" | "super_admin";
  display_name: string | null;
  preferred_language: LanguageCode | string;
  avatar_url: string | null;
  location_id: string | null;
  location_name: string | null;
  city_locality: string | null;
  interest_category_ids: string[];
}

export interface AccountDeletionStatus {
  request_id: string;
  status: "pending" | "processing" | "failed" | "completed" | string;
  requested_at: string;
  completed_at: string | null;
  error_code?: string | null;
}

export interface AccountDeletionRequest extends AccountDeletionStatus {
  status_token?: string | null;
}

export interface LocationRead {
  id: string;
  name: string;
  code: string;
  kind: string;
  parent_id: string | null;
}

export interface DocumentRead {
  id: string;
  original_filename: string;
  mime_type: string;
  file_size: number;
  processing_status: string;
  detected_language: string | null;
  extracted_text: string | null;
  ocr_engine: string | null;
  ocr_confidence: number | null;
  low_confidence: boolean;
  ocr_metadata: {
    page_count?: number;
    warnings?: string[];
    low_confidence?: boolean;
  } | null;
  error_message: string | null;
  processed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface DocumentExtractionRead {
  id: string;
  document_id: string;
  raw_text: string | null;
  reviewed_text: string | null;
  effective_text: string | null;
  is_user_edited: boolean;
  detected_language: string | null;
  ocr_engine: string | null;
  confidence: number | null;
  low_confidence: boolean;
  page_count: number | null;
  processing_status: string;
  extraction_metadata: {
    page_count?: number;
    warnings?: string[];
    low_confidence?: boolean;
    embedded_text_pages?: number[];
    scanned_ocr_pages?: number[];
  } | null;
  error_message: string | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface DocumentUploadResponse {
  document: DocumentRead;
  extraction: DocumentExtractionRead;
}

export interface DocumentSignedUrlResponse {
  document_id: string;
  signed_url: string;
  expires_in_seconds: number;
}

export interface AskDastakStructuredResponse {
  submitted_text: string | null;
  ocr_status: string | null;
  ocr_engine: string | null;
  ocr_confidence: number | null;
  ocr_warnings: string[];
  document_type: string | null;
  detected_language: string | null;
  summary: string;
  what_it_means: string;
  department: string | null;
  benefits: string[];
  eligibility: string[];
  geographic_scope: string | null;
  required_documents: string[];
  application_method: string | null;
  application_steps: string[];
  deadline: string | null;
  official_links: string[];
  important_warnings: string[];
  uncertainties: string[];
  next_steps: string[];
  extracted_facts: string[];
  ai_inferred_notes: string[];
  online_research_status: "not_requested" | "not_run_missing_question" | "results_found" | "no_results" | "unavailable";
  online_facts: { fact: string; source_ids: string[] }[];
  online_sources: {
    id: string;
    title: string;
    url: string;
    domain: string;
    source_classification: string;
    official_domain_candidate: boolean;
    page_inspected: boolean;
    programme_relevant: boolean;
    retrieved_at: string;
    snippet: string;
    potential_conflicts: string[];
  }[];
  domain_classification: {
    is_supported: boolean;
    detected_category: string;
    detected_language: string;
    confidence: number;
    rejection_reason: string | null;
    requires_clarification: boolean;
  } | null;
  programme_name: string | null;
  application_status: "open" | "upcoming" | "closing_soon" | "closed" | "ongoing_registration" | "no_fixed_deadline" | "temporarily_paused" | "unable_to_verify";
  opening_date: string | null;
  application_deadline: string | null;
  application_status_source_ids: string[];
  verification_status: "not_checked" | "government_domain_candidate" | "secondary_sources_only" | "conflicting_sources" | "unable_to_verify";
  last_verified_at: string | null;
  official_information_url: string | null;
  application_url: string | null;
  official_source_ids: string[];
  secondary_source_ids: string[];
  officially_required_documents: string[];
  mentioned_unconfirmed_documents: string[];
  document_requirements_not_specified: boolean;
  required_document_source_ids: string[];
  application_step_source_ids: string[];
}

export interface DocumentAnalysisRead {
  id: string;
  document_id: string | null;
  conversation_id: string | null;
  input_source: string;
  response_language: string;
  structured_response: AskDastakStructuredResponse | null;
  model_name: string | null;
  provider_name: string | null;
  prompt_tokens: number | null;
  completion_tokens: number | null;
  total_tokens: number | null;
  estimated_cost_usd: number | null;
  processing_status: string;
  error_message: string | null;
  created_at: string;
}

export interface ChatMessageRead {
  id: string;
  conversation_id: string;
  role: "user" | "assistant" | "system";
  content: string;
  document_id: string | null;
  analysis_id: string | null;
  analysis: DocumentAnalysisRead | null;
  created_at: string;
}

export interface ChatConversationSummary {
  id: string;
  title: string;
  preferred_language: string;
  document_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface ChatConversationDetail extends ChatConversationSummary {
  messages: ChatMessageRead[];
}

export interface AssistantChatResponse {
  conversation_id: string;
  user_message: ChatMessageRead;
  assistant_message: ChatMessageRead;
  analysis: DocumentAnalysisRead;
  pii_redacted_categories: string[];
}

export interface PiperVoice {
  id: string;
  language: "ur" | "en";
  label: string;
  default: boolean;
}

export interface PiperVoicesResponse {
  enabled: boolean;
  available: boolean;
  default_language: "ur" | "en";
  voices: PiperVoice[];
  error_message: string | null;
}

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

export function getApiBaseUrl(): string {
  const configured = process.env.NEXT_PUBLIC_API_URL?.trim();
  if (configured) {
    return configured.replace(/\/+$/, "");
  }
  if (process.env.NODE_ENV === "development") {
    return "http://localhost:8000/api/v1";
  }
  throw new Error("NEXT_PUBLIC_API_URL is not configured.");
}

async function apiRequest<T>(
  path: string,
  options: {
    method?: string;
    token?: string | null;
    body?: unknown;
    isFormData?: boolean;
    extraHeaders?: Record<string, string>;
  } = {}
): Promise<T> {
  const baseUrl = getApiBaseUrl();
  const headers: Record<string, string> = { ...options.extraHeaders };
  if (options.token) {
    headers["Authorization"] = `Bearer ${options.token}`;
  }
  if (!options.isFormData && options.body !== undefined) {
    headers["Content-Type"] = "application/json";
  }

  const response = await fetch(`${baseUrl}${path}`, {
    method: options.method ?? "GET",
    headers,
    body: options.isFormData
      ? (options.body as FormData)
      : options.body !== undefined
        ? JSON.stringify(options.body)
        : undefined,
  });

  if (response.status === 204) {
    return undefined as T;
  }

  const text = await response.text();
  let parsed: unknown = null;
  if (text) {
    try {
      parsed = JSON.parse(text);
    } catch {
      parsed = null;
    }
  }

  if (!response.ok) {
    const detail =
      parsed && typeof parsed === "object" && "detail" in parsed
        ? String((parsed as { detail: unknown }).detail)
        : `Request failed with status ${response.status}`;
    throw new ApiError(detail, response.status);
  }

  return parsed as T;
}

export function fetchMe(token: string) {
  return apiRequest<UserRead>("/auth/me", { token });
}

export function fetchProfile(token: string) {
  return apiRequest<UserRead>("/profile", { token });
}

export function fetchLocations() {
  return apiRequest<LocationRead[]>("/locations");
}

export function updateProfile(
  token: string,
  payload: {
    display_name?: string | null;
    preferred_language?: LanguageCode;
    city_locality?: string | null;
    interest_category_ids?: string[];
  }
) {
  return apiRequest<UserRead>("/profile", { method: "PUT", token, body: payload });
}

export function updateProfileLocation(token: string, locationId: string) {
  return apiRequest<UserRead>("/profile/location", {
    method: "PUT",
    token,
    body: { location_id: locationId },
  });
}

export function deleteAccount(token: string) {
  return apiRequest<AccountDeletionRequest>("/profile/account", { method: "DELETE", token });
}

export function fetchAccountDeletionStatus(statusToken: string) {
  return apiRequest<AccountDeletionStatus>("/profile/account/deletion", {
    extraHeaders: { "X-Account-Deletion-Token": statusToken },
  });
}

export function uploadDocument(
  token: string,
  file: File,
  languageHint?: LanguageCode
) {
  const formData = new FormData();
  formData.append("file", file);
  if (languageHint) {
    formData.append("language_hint", languageHint);
  }
  return apiRequest<DocumentUploadResponse>("/documents/upload", {
    method: "POST",
    token,
    body: formData,
    isFormData: true,
  });
}

export function fetchDocuments(token: string) {
  return apiRequest<DocumentRead[]>("/documents", { token });
}

export function fetchDocument(token: string, documentId: string) {
  return apiRequest<DocumentRead>(`/documents/${documentId}`, { token });
}

export function fetchDocumentExtraction(token: string, documentId: string) {
  return apiRequest<DocumentExtractionRead>(`/documents/${documentId}/extraction`, { token });
}

export function updateDocumentExtraction(
  token: string,
  documentId: string,
  reviewedText: string
) {
  return apiRequest<DocumentExtractionRead>(`/documents/${documentId}/extraction`, {
    method: "PUT",
    token,
    body: { reviewed_text: reviewedText },
  });
}

export function fetchDocumentSignedUrl(token: string, documentId: string) {
  return apiRequest<DocumentSignedUrlResponse>(`/documents/${documentId}/download-url`, {
    token,
  });
}

export async function fetchDocumentContentBlobUrl(
  token: string,
  documentId: string
): Promise<{ url: string; contentType: string }> {
  const baseUrl = getApiBaseUrl();
  const response = await fetch(`${baseUrl}/documents/${documentId}/content`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!response.ok) {
    throw new ApiError("Unable to load document preview.", response.status);
  }
  const blob = await response.blob();
  return {
    url: URL.createObjectURL(blob),
    contentType: response.headers.get("content-type") || blob.type,
  };
}

export function deleteDocument(token: string, documentId: string) {
  return apiRequest<void>(`/documents/${documentId}`, { method: "DELETE", token });
}

export function sendAssistantChat(
  token: string,
  payload: {
    conversation_id?: string | null;
    document_id?: string | null;
    question?: string | null;
    pasted_text?: string | null;
    input_source: "text" | "sms" | "document" | "document_plus_question";
    preferred_language: LanguageCode;
    include_online_research?: boolean;
  }
) {
  return apiRequest<AssistantChatResponse>("/assistant/chat", {
    method: "POST",
    token,
    body: payload,
  });
}

export function fetchPiperVoices(token: string) {
  return apiRequest<PiperVoicesResponse>("/assistant/tts/voices", { token });
}

export async function synthesizeAssistantSpeech(
  token: string,
  payload: { text: string; language?: "auto" | "mixed" | LanguageCode; voice_id?: string | null }
): Promise<Blob> {
  const response = await fetch(`${getApiBaseUrl()}/assistant/tts`, {
    method: "POST",
    headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!response.ok) {
    let message = `Speech request failed with status ${response.status}`;
    try {
      const body = await response.json();
      if (typeof body?.detail === "string") message = body.detail;
    } catch {
      // Keep the stable status message if the server did not return JSON.
    }
    throw new ApiError(message, response.status);
  }
  return response.blob();
}

export function retryAssistantResearch(token: string, analysisId: string, query?: string) {
  return apiRequest<DocumentAnalysisRead>("/assistant/research/retry", {
    method: "POST",
    token,
    body: { analysis_id: analysisId, query: query ?? null },
  });
}

export function fetchConversations(token: string) {
  return apiRequest<ChatConversationSummary[]>("/assistant/conversations", { token });
}

export function fetchConversationDetail(token: string, conversationId: string) {
  return apiRequest<ChatConversationDetail>(`/assistant/conversations/${conversationId}`, {
    token,
  });
}

export function deleteConversation(token: string, conversationId: string) {
  return apiRequest<void>(`/assistant/conversations/${conversationId}`, {
    method: "DELETE",
    token,
  });
}
