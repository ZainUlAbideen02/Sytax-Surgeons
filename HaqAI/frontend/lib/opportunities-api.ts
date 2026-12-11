import { ApiError, getApiBaseUrl } from "@/lib/api";

export type OpportunityStatus = "active" | "closed" | "expired" | "unknown";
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
}

export interface Opportunity {
  id: string;
  category: OpportunityCategory;
  title: string;
  description: string;
  benefits: string[];
  eligibility: string[];
  required_documents: string[];
  application_procedure: string | null;
  deadline: string | null;
  status: OpportunityStatus;
  verification_status: VerificationStatus;
  verified_at: string | null;
  last_verified_at: string | null;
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
  title: string;
  description: string;
  benefits: string[];
  eligibility: string[];
  required_documents: string[];
  application_procedure: string | null;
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
  status?: OpportunityStatus | "all";
  limit?: number;
  offset?: number;
} = {}) {
  return request<OpportunityPage>(`/opportunities${queryString({
    query: filters.query?.trim(),
    category: filters.category,
    region_id: filters.region_id,
    status: filters.status ?? "active",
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
