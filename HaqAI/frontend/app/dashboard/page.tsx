"use client";

import { useSupabaseAuth } from "@/components/auth/auth-provider";
import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BookmarkCheck, FileText, Loader2, MapPin, MessageSquare, Trash2, UserCheck } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { useForm, useWatch } from "react-hook-form";
import { z } from "zod";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  deleteDocument,
  deleteAccount,
  fetchAccountDeletionStatus,
  fetchConversations,
  fetchDocuments,
  fetchLocations,
  fetchProfile,
  type LanguageCode,
  updateProfile,
  updateProfileLocation,
} from "@/lib/api";
import { fetchOpportunityCategories, fetchSavedOpportunities, setOpportunitySaved } from "@/lib/opportunities-api";
import { OpportunityCard } from "@/components/opportunities/opportunity-card";
import { supabase } from "@/lib/supabase";

const deletionCapabilityKey = "dastak.account-deletion-capability";

function storedDeletionCapability(userId: string | undefined): string | null {
  if (typeof window === "undefined") return null;
  const raw = window.sessionStorage.getItem(deletionCapabilityKey);
  if (!raw) return null;
  try {
    const saved = JSON.parse(raw) as { userId?: string; token?: string };
    if ((userId && saved.userId !== userId) || typeof saved.userId !== "string" || typeof saved.token !== "string") {
      window.sessionStorage.removeItem(deletionCapabilityKey);
      return null;
    }
    return saved.token;
  } catch {
    window.sessionStorage.removeItem(deletionCapabilityKey);
    return null;
  }
}

const profileSchema = z.object({
  display_name: z.string().max(120).optional(),
  preferred_language: z.enum(["ur", "ps", "en"]),
  province_id: z.string().optional(),
  division_id: z.string().optional(),
  district_id: z.string().optional(),
  tehsil_id: z.string().optional(),
  city_locality: z.string().max(120).optional(),
  interest_category_ids: z.array(z.string()).optional(),
});

type ProfileFormValues = z.infer<typeof profileSchema>;

function DashboardContent() {
  const { isLoaded, isSignedIn, getToken, user } = useSupabaseAuth();
  const queryClient = useQueryClient();
  const router = useRouter();
  const [deleteConfirmation, setDeleteConfirmation] = useState("");
  const completionHandled = useRef(false);

  const meQuery = useQuery({
    queryKey: ["auth", "me"],
    enabled: Boolean(isLoaded && isSignedIn),
    queryFn: async () => {
      const token = await getToken();
      if (!token) throw new Error("Missing session token");
      return fetchProfile(token);
    },
  });

  const locationsQuery = useQuery({
    queryKey: ["locations"],
    queryFn: fetchLocations,
  });

  const categoriesQuery = useQuery({
    queryKey: ["opportunities", "categories"],
    queryFn: fetchOpportunityCategories,
  });

  const deletionStatusQuery = useQuery({
    queryKey: ["account-deletion"],
    enabled: Boolean(isLoaded && (isSignedIn || storedDeletionCapability(user?.id))),
    retry: false,
    queryFn: () => {
      const statusToken = storedDeletionCapability(user?.id);
      if (!statusToken) return null;
      return fetchAccountDeletionStatus(statusToken);
    },
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status === "pending" || status === "processing" ? 3000 : false;
    },
  });

  const docsQuery = useQuery({
    queryKey: ["documents"],
    enabled: Boolean(isLoaded && isSignedIn),
    queryFn: async () => {
      const token = await getToken();
      if (!token) throw new Error("Missing session token");
      return fetchDocuments(token);
    },
  });

  const conversationsQuery = useQuery({
    queryKey: ["conversations"],
    enabled: Boolean(isLoaded && isSignedIn),
    queryFn: async () => {
      const token = await getToken();
      if (!token) throw new Error("Missing session token");
      return fetchConversations(token);
    },
  });

  const savedOpportunitiesQuery = useQuery({
    queryKey: ["opportunities", "saved"],
    enabled: Boolean(isLoaded && isSignedIn),
    queryFn: async () => {
      const token = await getToken();
      if (!token) throw new Error("Missing session token");
      return fetchSavedOpportunities(token);
    },
  });

  const form = useForm<ProfileFormValues>({
    resolver: zodResolver(profileSchema),
    defaultValues: {
      display_name: "",
      preferred_language: "ur",
      province_id: "",
      division_id: "",
      district_id: "",
      tehsil_id: "",
      city_locality: "",
      interest_category_ids: [],
    },
  });

  useEffect(() => {
    if (meQuery.data && locationsQuery.data) {
      const locationById = new Map(locationsQuery.data.map((location) => [location.id, location]));
      const ancestry = [];
      let location = meQuery.data.location_id ? locationById.get(meQuery.data.location_id) : undefined;
      while (location) {
        ancestry.unshift(location);
        location = location.parent_id ? locationById.get(location.parent_id) : undefined;
      }
      const province = ancestry.find((item) => ["province", "territory", "federal"].includes(item.kind));
      form.reset({
        display_name: meQuery.data.display_name || "",
        preferred_language: (meQuery.data.preferred_language as LanguageCode) || "ur",
        province_id: province?.id || "",
        division_id: ancestry.find((item) => item.kind === "division")?.id || "",
        district_id: ancestry.find((item) => item.kind === "district")?.id || "",
        tehsil_id: ancestry.find((item) => item.kind === "tehsil")?.id || "",
        city_locality: meQuery.data.city_locality || "",
        interest_category_ids: meQuery.data.interest_category_ids || [],
      });
    }
  }, [meQuery.data, locationsQuery.data, form]);

  const selectedProvinceId = useWatch({ control: form.control, name: "province_id" }) || "";
  const selectedDivisionId = useWatch({ control: form.control, name: "division_id" }) || "";
  const selectedDistrictId = useWatch({ control: form.control, name: "district_id" }) || "";
  const selectedInterests = useWatch({ control: form.control, name: "interest_category_ids" }) || [];
  const hasInactiveInterests = Boolean(categoriesQuery.data && selectedInterests.some(
    (id) => !categoriesQuery.data?.some((category) => category.id === id)
  ));
  const allLocations = locationsQuery.data || [];
  const provinceOptions = allLocations.filter((location) =>
    ["province", "territory", "federal"].includes(location.kind)
  );
  const divisionOptions = allLocations.filter(
    (location) => location.kind === "division" && location.parent_id === selectedProvinceId
  );
  const districtParentId = selectedDivisionId || selectedProvinceId;
  const districtOptions = allLocations.filter(
    (location) => location.kind === "district" && location.parent_id === districtParentId
  );
  const tehsilOptions = allLocations.filter(
    (location) => location.kind === "tehsil" && location.parent_id === selectedDistrictId
  );

  const saveProfileMutation = useMutation({
    mutationFn: async (values: ProfileFormValues) => {
      const token = await getToken();
      if (!token) throw new Error("Missing session token");
      await updateProfile(token, {
        display_name: values.display_name?.trim() || null,
        preferred_language: values.preferred_language,
        city_locality: values.city_locality?.trim() || null,
        ...(categoriesQuery.data
          ? { interest_category_ids: values.interest_category_ids ?? [] }
          : {}),
      });
      const locationId = values.tehsil_id || values.district_id || values.division_id || values.province_id;
      if (locationId) {
        await updateProfileLocation(token, locationId);
      }
      return fetchProfile(token);
    },
    onSuccess: (updated) => {
      queryClient.setQueryData(["auth", "me"], updated);
    },
  });

  const deleteDocMutation = useMutation({
    mutationFn: async (docId: string) => {
      const token = await getToken();
      if (!token) throw new Error("Missing session token");
      return deleteDocument(token, docId);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["documents"] });
    },
  });

  const unsaveOpportunityMutation = useMutation({
    mutationFn: async (opportunityId: string) => {
      const token = await getToken();
      if (!token) throw new Error("Missing session token");
      return setOpportunitySaved(token, opportunityId, false);
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["opportunities", "saved"] }),
  });

  const deleteAccountMutation = useMutation({
    mutationFn: async () => {
      if (deleteConfirmation !== "DELETE MY ACCOUNT") {
        throw new Error("Type DELETE MY ACCOUNT exactly to confirm.");
      }
      const token = await getToken();
      if (!token) throw new Error("Your session has expired. Sign in again.");
      return deleteAccount(token);
    },
    onSuccess: (request) => {
      if (request.status_token && user?.id && typeof window !== "undefined") {
        window.sessionStorage.setItem(deletionCapabilityKey, JSON.stringify({ userId: user.id, token: request.status_token }));
      }
      const { request_id, status, requested_at, completed_at, error_code } = request;
      queryClient.setQueryData(["account-deletion"], { request_id, status, requested_at, completed_at, error_code });
      void deletionStatusQuery.refetch();
    },
  });

  useEffect(() => {
    if (deletionStatusQuery.data?.status !== "completed" || completionHandled.current) return;
    completionHandled.current = true;
    void (async () => {
      try {
        await supabase?.auth.signOut({ scope: "local" });
      } finally {
        if (typeof window !== "undefined" && storedDeletionCapability(user?.id)) {
          window.sessionStorage.removeItem(deletionCapabilityKey);
        }
        queryClient.clear();
        router.replace("/");
      }
    })();
  }, [deletionStatusQuery.data?.status, queryClient, router, user?.id]);

  if (!isLoaded) {
    return (
      <main className="container py-16">
        <div className="flex items-center gap-2 text-sm text-[#52606d]">
          <Loader2 className="h-4 w-4 animate-spin" /> Loading your session...
        </div>
      </main>
    );
  }

  const hasDeletionCapability = Boolean(storedDeletionCapability(user?.id));

  if (!isSignedIn && hasDeletionCapability) {
    const deletionStatus = deletionStatusQuery.data?.status;
    return (
      <main className="container py-16">
        <Card className="mx-auto max-w-xl">
          <CardHeader>
            <CardTitle>Account deletion status</CardTitle>
            <CardDescription>The backend is processing your account deletion request.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {deletionStatusQuery.isError ? (
              <Alert variant="destructive">Unable to check the current status: {(deletionStatusQuery.error as Error).message}</Alert>
            ) : deletionStatus === "pending" ? (
              <Alert>Your request is queued. This page will continue checking for updates.</Alert>
            ) : deletionStatus === "processing" ? (
              <Alert>Deletion is in progress. The session capability will continue checking until completion.</Alert>
            ) : deletionStatus === "failed" ? (
              <Alert variant="destructive">The deletion workflow reported a failure. You may sign in again to review or retry the request.</Alert>
            ) : (
              <div className="flex items-center gap-2 text-sm text-[#52606d]"><Loader2 className="h-4 w-4 animate-spin" />Checking deletion status…</div>
            )}
            {deletionStatusQuery.isError && <Button type="button" variant="secondary" onClick={() => void deletionStatusQuery.refetch()}>Retry status check</Button>}
            {deletionStatus === "failed" && <Button asChild variant="secondary"><Link href="/login">Sign in</Link></Button>}
          </CardContent>
        </Card>
      </main>
    );
  }

  if (!isSignedIn) {
    return (
      <main className="container py-16">
        <Card className="mx-auto max-w-lg">
          <CardHeader>
            <CardTitle>Sign in required</CardTitle>
            <CardDescription>
              Please sign in with your Supabase account to access your Dastak dashboard.
            </CardDescription>
          </CardHeader>
          <CardContent className="flex gap-3">
            <Button asChild>
              <Link href="/login">Sign in</Link>
            </Button>
            <Button asChild variant="secondary">
              <Link href="/register">Create account</Link>
            </Button>
          </CardContent>
        </Card>
      </main>
    );
  }

  return (
    <main className="container space-y-8 py-12">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="eyebrow">Your Dastak</div>
          <h1 className="mt-2 text-3xl font-bold tracking-tight text-[#102a43] md:text-4xl">
            Welcome, {meQuery.data?.display_name || (typeof user?.user_metadata?.display_name === "string" ? user.user_metadata.display_name : null) || "Citizen"}
          </h1>
          <p className="mt-1 text-sm text-[#52606d]">
            Manage your language, region, uploaded documents, and Ask Dastak history.
          </p>
        </div>
        <Button asChild size="lg">
          <Link href="/ask-dastak">Open Ask Dastak</Link>
        </Button>
        {(meQuery.data?.role === "admin" || meQuery.data?.role === "super_admin") && (
          <Button asChild variant="secondary" size="lg"><Link href="/admin/opportunities">Review opportunities</Link></Button>
        )}
      </div>

      {meQuery.isError && (
        <Alert variant="destructive">
          Unable to synchronize your backend profile: {(meQuery.error as Error).message}
        </Alert>
      )}

      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-1">
          <CardHeader>
            <div className="flex items-center justify-between">
              <CardTitle className="flex items-center gap-2">
                <UserCheck className="h-5 w-5 text-[#0f766e]" /> Profile & Region
              </CardTitle>
              {meQuery.data?.role && <Badge variant="secondary">{meQuery.data.role}</Badge>}
            </div>
            <CardDescription>
              Saved directly in PostgreSQL and linked to your Supabase account.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form
              className="space-y-4"
              onSubmit={form.handleSubmit((values) => saveProfileMutation.mutate(values))}
            >
              <div>
                <label className="mb-1.5 block text-xs font-semibold uppercase tracking-wide text-[#52606d]">
                  Display name
                </label>
                <Input {...form.register("display_name")} placeholder="Your name" />
              </div>

              <div>
                <label className="mb-1.5 block text-xs font-semibold uppercase tracking-wide text-[#52606d]">
                  Preferred language
                </label>
                <select
                  {...form.register("preferred_language")}
                  className="flex h-10 w-full rounded-xl border border-[#b9d6d1] bg-white px-3 text-sm text-[#102a43]"
                >
                  <option value="ur">Urdu (اردو)</option>
                  <option value="ps">Pashto (پښتو)</option>
                  <option value="en">English</option>
                </select>
              </div>

              <div className="space-y-3 rounded-xl border border-[#d9e8e5] p-3">
                <label className="flex items-center gap-1 text-xs font-semibold uppercase tracking-wide text-[#52606d]">
                  <MapPin className="h-3.5 w-3.5 text-[#0f766e]" /> Region
                </label>
                <select
                  {...form.register("province_id", {
                    onChange: () => {
                      form.setValue("division_id", "");
                      form.setValue("district_id", "");
                      form.setValue("tehsil_id", "");
                    },
                  })}
                  className="flex h-10 w-full rounded-xl border border-[#b9d6d1] bg-white px-3 text-sm text-[#102a43]"
                  aria-label="Province or region"
                >
                  <option value="">Select province or region...</option>
                  {provinceOptions.map((location) => (
                    <option key={location.id} value={location.id}>{location.name}</option>
                  ))}
                </select>
                <select
                  {...form.register("division_id", {
                    onChange: () => {
                      form.setValue("district_id", "");
                      form.setValue("tehsil_id", "");
                    },
                  })}
                  className="flex h-10 w-full rounded-xl border border-[#b9d6d1] bg-white px-3 text-sm text-[#102a43] disabled:bg-[#f0f4f3]"
                  aria-label="Division"
                  disabled={!selectedProvinceId || divisionOptions.length === 0}
                >
                  <option value="">{divisionOptions.length ? "Select division..." : "No division level for this region"}</option>
                  {divisionOptions.map((location) => (
                    <option key={location.id} value={location.id}>{location.name}</option>
                  ))}
                </select>
                <select
                  {...form.register("district_id", {
                    onChange: () => form.setValue("tehsil_id", ""),
                  })}
                  className="flex h-10 w-full rounded-xl border border-[#b9d6d1] bg-white px-3 text-sm text-[#102a43] disabled:bg-[#f0f4f3]"
                  aria-label="District"
                  disabled={!districtParentId || districtOptions.length === 0}
                >
                  <option value="">{districtParentId ? "Select district..." : "Select a region first"}</option>
                  {districtOptions.map((location) => (
                    <option key={location.id} value={location.id}>{location.name}</option>
                  ))}
                </select>
                <select
                  {...form.register("tehsil_id")}
                  className="flex h-10 w-full rounded-xl border border-[#b9d6d1] bg-white px-3 text-sm text-[#102a43] disabled:bg-[#f0f4f3]"
                  aria-label="Tehsil"
                  disabled={!selectedDistrictId || tehsilOptions.length === 0}
                >
                  <option value="">{selectedDistrictId ? "Select tehsil (optional)..." : "Select a district first"}</option>
                  {tehsilOptions.map((location) => (
                    <option key={location.id} value={location.id}>{location.name}</option>
                  ))}
                </select>
                {locationsQuery.isError && (
                  <p className="m-0 text-xs text-red-700">Unable to load regions: {(locationsQuery.error as Error).message}</p>
                )}
              </div>

              <div>
                <label className="mb-1.5 block text-xs font-semibold uppercase tracking-wide text-[#52606d]">
                  City / locality
                </label>
                <Input {...form.register("city_locality")} maxLength={120} placeholder="Optional city or locality" />
              </div>

              <fieldset className="space-y-2">
                <legend className="mb-1 block text-xs font-semibold uppercase tracking-wide text-[#52606d]">
                  Opportunity interests
                </legend>
                {categoriesQuery.isLoading ? (
                  <p className="m-0 text-sm text-[#52606d]">Loading categories…</p>
                ) : categoriesQuery.isError ? (
                  <p className="m-0 text-sm text-red-700">Categories could not be loaded, so interest preferences will not be updated.</p>
                ) : (categoriesQuery.data || []).length === 0 ? (
                  <p className="m-0 text-sm text-[#52606d]">No active opportunity categories are available.</p>
                ) : (
                  <div className="max-h-48 space-y-2 overflow-y-auto rounded-xl border border-[#d9e8e5] p-3">
                    {(categoriesQuery.data ?? []).map((category) => (
                      <label key={category.id} className="flex items-start gap-2 text-sm text-[#334e68]">
                        <input
                          type="checkbox"
                          className="mt-1 accent-[#0f766e]"
                          checked={selectedInterests.includes(category.id)}
                          onChange={(event) => {
                            const next = event.target.checked
                              ? [...new Set([...selectedInterests, category.id])]
                              : selectedInterests.filter((id) => id !== category.id);
                            form.setValue("interest_category_ids", next, { shouldDirty: true });
                          }}
                        />
                        <span>{category.name}</span>
                      </label>
                    ))}
                  </div>
                )}
                {categoriesQuery.data && selectedInterests.some((id) => !categoriesQuery.data?.some((category) => category.id === id)) && (
                  <div className="space-y-2">
                    <p className="m-0 text-xs text-[#7b8794]">Some saved categories are no longer active. Remove those selections before saving.</p>
                    <Button
                      type="button"
                      variant="secondary"
                      size="sm"
                      onClick={() => form.setValue(
                        "interest_category_ids",
                        selectedInterests.filter((id) => categoriesQuery.data?.some((category) => category.id === id)),
                        { shouldDirty: true }
                      )}
                    >
                      Remove inactive interests
                    </Button>
                  </div>
                )}
              </fieldset>

              {saveProfileMutation.isError && (
                <Alert variant="destructive">
                  {(saveProfileMutation.error as Error).message}
                </Alert>
              )}
              {saveProfileMutation.isSuccess && (
                <Alert variant="success">Preferences saved.</Alert>
              )}

              <Button type="submit" className="w-full" disabled={saveProfileMutation.isPending || hasInactiveInterests}>
                {saveProfileMutation.isPending ? "Saving..." : "Save preferences"}
              </Button>
            </form>
          </CardContent>
        </Card>

        <Card className="lg:col-span-1">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <FileText className="h-5 w-5 text-[#0f766e]" /> Private Documents
            </CardTitle>
            <CardDescription>
              Stored in a private bucket isolated to your account.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {docsQuery.isLoading ? (
              <p className="text-sm text-[#52606d]">Loading documents...</p>
            ) : (docsQuery.data || []).length === 0 ? (
              <div className="rounded-xl border border-dashed border-[#b9d6d1] p-4 text-sm text-[#52606d]">
                No uploaded documents yet. Upload an image or PDF in{" "}
                <Link href="/ask-dastak" className="font-semibold text-[#0f766e] underline">
                  Ask Dastak
                </Link>
                .
              </div>
            ) : (
              (docsQuery.data || []).slice(0, 6).map((doc) => (
                <div
                  key={doc.id}
                  className="flex items-center justify-between gap-2 rounded-xl border border-[#d9e8e5] p-3"
                >
                  <div className="min-w-0">
                    <p className="truncate text-sm font-semibold text-[#102a43]">
                      {doc.original_filename}
                    </p>
                    <p className="text-xs text-[#52606d]">
                      {doc.processing_status} · {doc.ocr_engine || "pending"}
                    </p>
                  </div>
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon"
                    aria-label={`Delete ${doc.original_filename}`}
                    onClick={() => deleteDocMutation.mutate(doc.id)}
                    disabled={deleteDocMutation.isPending}
                  >
                    <Trash2 className="h-4 w-4 text-red-600" />
                  </Button>
                </div>
              ))
            )}
          </CardContent>
        </Card>

        <Card className="lg:col-span-1">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <MessageSquare className="h-5 w-5 text-[#0f766e]" /> Recent Inquiries
            </CardTitle>
            <CardDescription>Resume any past Ask Dastak conversation.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {conversationsQuery.isLoading ? (
              <p className="text-sm text-[#52606d]">Loading conversations...</p>
            ) : (conversationsQuery.data || []).length === 0 ? (
              <div className="rounded-xl border border-dashed border-[#b9d6d1] p-4 text-sm text-[#52606d]">
                No conversations yet. Start your first inquiry in Ask Dastak.
              </div>
            ) : (
              (conversationsQuery.data || []).slice(0, 6).map((conv) => (
                <Link
                  key={conv.id}
                  href={`/ask-dastak?conversation=${conv.id}`}
                  className="block rounded-xl border border-[#d9e8e5] p-3 transition-colors hover:bg-[#e7f5f3]/50"
                >
                  <p className="truncate text-sm font-semibold text-[#102a43]">{conv.title}</p>
                  <p className="text-xs text-[#52606d]">
                    Language: {conv.preferred_language.toUpperCase()} ·{" "}
                    {new Date(conv.updated_at).toLocaleDateString()}
                  </p>
                </Link>
              ))
            )}
          </CardContent>
        </Card>
      </div>

      <section className="space-y-4">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <div className="eyebrow">Your shortlist</div>
            <h2 className="mb-0 mt-1 flex items-center gap-2 text-2xl font-bold text-[#102a43]"><BookmarkCheck className="h-5 w-5 text-[#0f766e]" />Saved opportunities</h2>
          </div>
          <Button asChild variant="secondary" size="sm"><Link href="/discover">Discover more</Link></Button>
        </div>
        {savedOpportunitiesQuery.isError && <Alert variant="destructive">Unable to load saved opportunities: {(savedOpportunitiesQuery.error as Error).message}</Alert>}
        {unsaveOpportunityMutation.isError && <Alert variant="destructive">Unable to remove this saved opportunity: {(unsaveOpportunityMutation.error as Error).message}</Alert>}
        {savedOpportunitiesQuery.isLoading ? (
          <p className="text-sm text-[#52606d]">Loading saved opportunities…</p>
        ) : (savedOpportunitiesQuery.data?.items.length ?? 0) === 0 ? (
          <Card className="border-dashed bg-white/80">
            <CardContent className="p-5 text-sm text-[#52606d]">No saved opportunities yet. Browse the verified directory and save listings you want to revisit.</CardContent>
          </Card>
        ) : (
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {savedOpportunitiesQuery.data?.items.map((opportunity) => (
              <OpportunityCard
                key={opportunity.id}
                opportunity={opportunity}
                isSaved
                showSave
                savePending={unsaveOpportunityMutation.isPending && unsaveOpportunityMutation.variables === opportunity.id}
                onToggleSave={(item) => unsaveOpportunityMutation.mutate(item.id)}
              />
            ))}
          </div>
        )}
      </section>

      <section aria-labelledby="delete-account-title">
        <Card className="border-red-200">
          <CardHeader>
            <CardTitle id="delete-account-title" className="text-lg text-red-800">Delete your Dastak account</CardTitle>
            <CardDescription>Request account deletion. Dastak will sign you out only after the backend confirms that deletion is complete.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <label htmlFor="delete-account-confirmation" className="block text-sm font-semibold text-[#334e68]">Type <code>DELETE MY ACCOUNT</code> to confirm</label>
            <div className="flex flex-col gap-3 sm:flex-row">
              <Input id="delete-account-confirmation" value={deleteConfirmation} onChange={(event) => setDeleteConfirmation(event.target.value)} autoComplete="off" aria-describedby="delete-account-help" />
              <Button
                type="button"
                variant="destructive"
                disabled={deleteConfirmation !== "DELETE MY ACCOUNT" || deleteAccountMutation.isPending || ["pending", "processing", "completed"].includes(deletionStatusQuery.data?.status || "")}
                onClick={() => deleteAccountMutation.mutate()}
              >
                {deleteAccountMutation.isPending ? "Submitting request…" : deletionStatusQuery.data?.status === "failed" ? "Retry deletion request" : "Request account deletion"}
              </Button>
            </div>
            <p id="delete-account-help" className="m-0 text-xs text-[#7b8794]">Your request is processed asynchronously. You will remain signed in while it is pending or processing.</p>
            {deleteAccountMutation.isError && <Alert variant="destructive">Account deletion failed: {(deleteAccountMutation.error as Error).message}</Alert>}
            {deletionStatusQuery.isError && (
              <Alert variant="destructive">
                Unable to check deletion status: {(deletionStatusQuery.error as Error).message}
                <Button type="button" variant="secondary" size="sm" className="ml-3" onClick={() => void deletionStatusQuery.refetch()}>Retry status check</Button>
              </Alert>
            )}
            {deletionStatusQuery.data?.status === "pending" && (
              <Alert variant="default">Your request is queued. This page will check for updates while you stay signed in.</Alert>
            )}
            {deletionStatusQuery.data?.status === "processing" && (
              <Alert variant="default">Deletion is being processed. You remain signed in until the backend confirms completion.</Alert>
            )}
            {deletionStatusQuery.data?.status === "failed" && (
              <Alert variant="destructive">The deletion workflow reported a failure. You are still signed in. Review the message and retry the request when ready.</Alert>
            )}
            {deletionStatusQuery.data?.status === "completed" && (
              <Alert variant="success">The backend confirmed deletion is complete. Signing out…</Alert>
            )}
          </CardContent>
        </Card>
      </section>
    </main>
  );
}

export default function DashboardPage() {
  return <DashboardContent />;
}
