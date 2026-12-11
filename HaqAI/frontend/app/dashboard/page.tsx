"use client";

import { useSupabaseAuth } from "@/components/auth/auth-provider";
import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BookmarkCheck, FileText, Loader2, MapPin, MessageSquare, Trash2, UserCheck } from "lucide-react";
import Link from "next/link";
import { useEffect } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  deleteDocument,
  fetchConversations,
  fetchDocuments,
  fetchLocations,
  fetchMe,
  type LanguageCode,
  updateProfile,
  updateProfileLocation,
} from "@/lib/api";
import { fetchSavedOpportunities, setOpportunitySaved } from "@/lib/opportunities-api";
import { OpportunityCard } from "@/components/opportunities/opportunity-card";

const profileSchema = z.object({
  display_name: z.string().max(120).optional(),
  preferred_language: z.enum(["ur", "ps", "en"]),
  location_id: z.string().optional(),
});

type ProfileFormValues = z.infer<typeof profileSchema>;

function DashboardContent() {
  const { isLoaded, isSignedIn, getToken, user } = useSupabaseAuth();
  const queryClient = useQueryClient();

  const meQuery = useQuery({
    queryKey: ["auth", "me"],
    enabled: Boolean(isLoaded && isSignedIn),
    queryFn: async () => {
      const token = await getToken();
      if (!token) throw new Error("Missing session token");
      return fetchMe(token);
    },
  });

  const locationsQuery = useQuery({
    queryKey: ["locations"],
    queryFn: fetchLocations,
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
      location_id: "",
    },
  });

  useEffect(() => {
    if (meQuery.data) {
      form.reset({
        display_name: meQuery.data.display_name || "",
        preferred_language: (meQuery.data.preferred_language as LanguageCode) || "ur",
        location_id: meQuery.data.location_id || "",
      });
    }
  }, [meQuery.data, form]);

  const saveProfileMutation = useMutation({
    mutationFn: async (values: ProfileFormValues) => {
      const token = await getToken();
      if (!token) throw new Error("Missing session token");
      await updateProfile(token, {
        display_name: values.display_name?.trim() || null,
        preferred_language: values.preferred_language,
      });
      if (values.location_id) {
        await updateProfileLocation(token, values.location_id);
      }
      return fetchMe(token);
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

  if (!isLoaded) {
    return (
      <main className="container py-16">
        <div className="flex items-center gap-2 text-sm text-[#52606d]">
          <Loader2 className="h-4 w-4 animate-spin" /> Loading your session...
        </div>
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

              <div>
                <label className="mb-1.5 flex items-center gap-1 text-xs font-semibold uppercase tracking-wide text-[#52606d]">
                  <MapPin className="h-3.5 w-3.5 text-[#0f766e]" /> Region / Province
                </label>
                <select
                  {...form.register("location_id")}
                  className="flex h-10 w-full rounded-xl border border-[#b9d6d1] bg-white px-3 text-sm text-[#102a43]"
                >
                  <option value="">Select region...</option>
                  {(locationsQuery.data || []).map((loc) => (
                    <option key={loc.id} value={loc.id}>
                      {loc.name}
                    </option>
                  ))}
                </select>
              </div>

              {saveProfileMutation.isError && (
                <Alert variant="destructive">
                  {(saveProfileMutation.error as Error).message}
                </Alert>
              )}
              {saveProfileMutation.isSuccess && (
                <Alert variant="success">Preferences saved.</Alert>
              )}

              <Button type="submit" className="w-full" disabled={saveProfileMutation.isPending}>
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
    </main>
  );
}

export default function DashboardPage() {
  return <DashboardContent />;
}
