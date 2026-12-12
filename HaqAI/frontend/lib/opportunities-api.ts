import { ApiError, getApiBaseUrl } from "@/lib/api";

export type OpportunityStatus = "active" | "closed" | "expired" | "unknown" | "upcoming" | "ongoing" | "paused";
export type VerificationStatus = "unverified" | "verified" | "needs_review" | "conflicting" | "rejected";
export type VerificationDecision = "verified" | "needs_review" | "conflicting" | "rejected";
export type OpportunitySourceType = "official" | "institution" | "secondary";

export interface OpportunityCategory {
  id: string;
  slug: string;
  name: string;
  description: string | null;
  sort_order: number;
  is_active?: boolean;
  created_at?: string;
}

export interface OpportunitySource {
  id?: string;
  url: string;
  domain?: string;
  title?: string | null;
  source_type: OpportunitySourceType;
  is_official: boolean;
  notes?: string | null;
  retrieved_at?: string | null;
  last_checked_at?: string | null;
  last_successful_check_at?: string | null;
  change_pending?: boolean;
}

export interface Opportunity {
  id: string;
  slug?: string;
  category: OpportunityCategory;
  title: string;
  organization: string | null;
  description: string;
  short_description?: string | null;
  government_level?: "federal" | "provincial" | "district";
  province?: string | null;
  eligible_regions?: string[];
  target_audience?: string[];
  keywords?: string[];
  funding_type?: "grant" | "scholarship" | "loan" | "subsidy" | "training" | "service" | "other";
  amount_or_benefit?: string | null;
  benefits: string[];
  eligibility: string[];
  required_documents: string[];
  application_procedure: string | null;
  application_method?: "online" | "in_person" | "institution" | "online_and_in_person" | "ongoing_registration" | "unknown";
  application_steps?: string[];
  application_url: string | null;
  information_url?: string | null;
  official_contact?: Record<string, string> | null;
  publication_date: string | null;
  opening_date: string | null;
  deadline: string | null;
  status: OpportunityStatus;
  closing_soon?: boolean;
  deadline_passed?: boolean;
  verification_status: VerificationStatus;
  verified_at: string | null;
  last_verified_at: string | null;
  source_review_pending?: boolean;
  location_ids: string[];
  region_names: string[];
  sources: OpportunitySource[];
  created_at: string;
  updated_at: string;
}

export interface OpportunityPage {
  items: Opportunity[];
  total: number;
  limit: number;
  offset: number;
}

export interface OpportunityInput {
  category_id: string;
  slug?: string | null;
  title: string;
  organization: string | null;
  description: string;
  short_description?: string | null;
  government_level?: "federal" | "provincial" | "district";
  province?: string | null;
  eligible_regions?: string[];
  target_audience?: string[];
  keywords?: string[];
  funding_type?: Opportunity["funding_type"];
  amount_or_benefit?: string | null;
  benefits: string[];
  eligibility: string[];
  required_documents: string[];
  application_procedure: string | null;
  application_method?: Opportunity["application_method"];
  application_steps?: string[];
  application_url: string | null;
  information_url?: string | null;
  official_contact?: Record<string, string> | null;
  publication_date: string | null;
  opening_date: string | null;
  deadline: string | null;
  status: OpportunityStatus;
  location_ids: string[];
  sources: Array<{
    url: string;
    title: string | null;
    source_type: OpportunitySourceType;
    is_official: boolean;
    notes: string | null;
  }>;
}

export interface ResearchCandidate {
  candidate_id: string | null;
  title: string;
  url: string;
  domain: string;
  content: string;
  score: number;
  source_classification: string;
  official_domain_candidate: boolean;
  retrieved_at: string;
  source_metadata: Record<string, unknown>;
  potential_conflicts: string[];
  review_status: string;
}

export interface ResearchResponse {
  query: string;
  retrieved_at: string;
  items: ResearchCandidate[];
}

export interface AdminResearchSource {
  id: string;
  slug: string;
  name: string;
  base_url: string;
  domain: string;
  query: string;
  category_id: string | null;
  location_id: string | null;
  enabled: boolean;
  interval_minutes: number;
  max_results: number;
  next_run_at: string | null;
  last_run_at: string | null;
}

export interface AdminResearchSourceInput {
  slug: string;
  name: string;
  base_url: string;
  query: string;
  category_id: string | null;
  location_id: string | null;
  enabled: boolean;
  interval_minutes: number;
  max_results: number;
}

export interface AdminResearchSourcePage {
  items: AdminResearchSource[];
  total: number;
  limit: number;
  offset: number;
}

interface RequestOptions {
  method?: string;
  token?: string | null;
  body?: unknown;
}

async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const headers: Record<string, string> = {};
  if (options.token) headers.Authorization = `Bearer ${options.token}`;
  if (options.body !== undefined) headers["Content-Type"] = "application/json";

  const response = await fetch(`${getApiBaseUrl()}${path}`, {
    method: options.method ?? "GET",
    headers,
    body: options.body === undefined ? undefined : JSON.stringify(options.body),
  });
  if (response.status === 204) return undefined as T;

  const text = await response.text();
  let result: unknown = null;
  if (text) {
    try {
      result = JSON.parse(text);
    } catch {
      result = null;
    }
  }
  if (!response.ok) {
    const detail = result && typeof result === "object" && "detail" in result
      ? String((result as { detail: unknown }).detail)
      : `Request failed with status ${response.status}`;
    throw new ApiError(detail, response.status);
  }
  return result as T;
}

function queryString(values: Record<string, string | number | undefined>) {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(values)) {
    if (value !== undefined && value !== "") params.set(key, String(value));
  }
  const encoded = params.toString();
  return encoded ? `?${encoded}` : "";
}

export function fetchOpportunityCategories() {
  return request<OpportunityCategory[]>("/opportunities/categories");
}

export function fetchOpportunities(filters: {
  query?: string;
  category?: string;
  region_id?: string;
  status?: OpportunityStatus | "closing_soon" | "all";
  government_level?: Opportunity["government_level"];
  province?: string;
  funding_type?: Opportunity["funding_type"];
  audience?: string;
  sort?: "deadline" | "recently_verified" | "title";
  limit?: number;
  offset?: number;
} = {}) {
  return request<OpportunityPage>(`/opportunities${queryString({
    query: filters.query?.trim(),
    category: filters.category,
    region_id: filters.region_id,
    status: filters.status ?? "active",
    government_level: filters.government_level,
    province: filters.province,
    funding_type: filters.funding_type,
    audience: filters.audience,
    sort: filters.sort,
    limit: filters.limit ?? 20,
    offset: filters.offset ?? 0,
  })}`);
}

export function fetchOpportunity(opportunityId: string) {
  return request<Opportunity>(`/opportunities/${encodeURIComponent(opportunityId)}`);
}

export function fetchSavedOpportunities(token: string) {
  return request<{ items: Opportunity[] }>("/saved-opportunities", { token });
}

export function setOpportunitySaved(token: string, opportunityId: string, saved: boolean) {
  const method = saved ? "PUT" : "DELETE";
  return request<{ opportunity_id: string; saved: boolean } | void>(
    `/opportunities/${encodeURIComponent(opportunityId)}/saved`,
    { method, token }
  );
}

export function fetchAdminOpportunities(token: string, filters: {
  query?: string;
  category?: string;
  region_id?: string;
  status?: OpportunityStatus | "all";
  verification_status?: VerificationStatus | "all";
  limit?: number;
  offset?: number;
} = {}) {
  return request<OpportunityPage>(`/admin/opportunities${queryString({
    query: filters.query?.trim(),
    category: filters.category,
    region_id: filters.region_id,
    status: filters.status ?? "all",
    verification_status: filters.verification_status ?? "all",
    limit: filters.limit ?? 50,
    offset: filters.offset ?? 0,
  })}`, { token });
}

export function createOpportunity(token: string, payload: OpportunityInput) {
  return request<Opportunity>("/admin/opportunities", {
    method: "POST",
    token,
    body: payload,
  });
}

export function updateOpportunity(token: string, opportunityId: string, payload: OpportunityInput) {
  return request<Opportunity>(`/admin/opportunities/${encodeURIComponent(opportunityId)}`, {
    method: "PATCH",
    token,
    body: payload,
  });
}

export function verifyOpportunity(token: string, opportunityId: string, payload: {
  verification_status: VerificationDecision;
  notes: string | null;
}) {
  return request(`/admin/opportunities/${encodeURIComponent(opportunityId)}/verification`, {
    method: "POST",
    token,
    body: payload,
  });
}

export function fetchAdminCategories(token: string) {
  return request<OpportunityCategory[]>("/admin/opportunity-categories", { token });
}

export function createAdminCategory(token: string, payload: {
  slug: string;
  name: string;
  description: string | null;
  sort_order: number;
  is_active: boolean;
}) {
  return request<OpportunityCategory>("/admin/opportunity-categories", {
    method: "POST",
    token,
    body: payload,
  });
}

export function updateAdminCategory(token: string, categoryId: string, payload: {
  slug: string;
  name: string;
  description: string | null;
  sort_order: number;
  is_active: boolean;
}) {
  return request<OpportunityCategory>(`/admin/opportunity-categories/${encodeURIComponent(categoryId)}`, {
    method: "PATCH",
    token,
    body: payload,
  });
}

export function searchCitizenSources(token: string, query: string) {
  // Deliberately send only the query: documents and chat contents never go to web search.
  return request<ResearchResponse>("/research/search", {
    method: "POST",
    token,
    body: { query: query.trim() },
  });
}

export function searchAdminSources(token: string, query: string) {
  return request<ResearchResponse>("/admin/research", {
    method: "POST",
    token,
    body: { query: query.trim() },
  });
}

export function fetchAdminResearchSources(token: string, limit = 50, offset = 0) {
  return request<AdminResearchSourcePage>(`/admin/research-sources${queryString({ limit, offset })}`, { token });
}

export function createAdminResearchSource(token: string, payload: AdminResearchSourceInput) {
  return request<AdminResearchSource>("/admin/research-sources", {
    method: "POST",
    token,
    body: payload,
  });
}

export function updateAdminResearchSource(token: string, sourceId: string, payload: Partial<AdminResearchSourceInput>) {
  return request<AdminResearchSource>(`/admin/research-sources/${encodeURIComponent(sourceId)}`, {
    method: "PATCH",
    token,
    body: payload,
  });
}

export function disableAdminResearchSource(token: string, sourceId: string) {
  return request<AdminResearchSource>(`/admin/research-sources/${encodeURIComponent(sourceId)}`, {
    method: "DELETE",
    token,
  });
}

export function refreshAdminResearchSource(token: string, sourceId: string) {
  return request<unknown>(`/admin/research-sources/${encodeURIComponent(sourceId)}/refresh`, {
    method: "POST",
    token,
  });
}

export function fetchAdminResearchSourceLogs(token: string, sourceId: string) {
  return request<unknown>(`/admin/research-sources/${encodeURIComponent(sourceId)}/logs`, { token });
}

export function fetchAdminResearchIngestionLog(token: string, logId: string) {
  return request<unknown>(`/admin/research-ingestion-logs/${encodeURIComponent(logId)}`, { token });
}
