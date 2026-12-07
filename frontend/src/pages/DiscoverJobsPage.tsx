import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Filter, Search, SlidersHorizontal } from 'lucide-react';
import { useSearchParams } from 'react-router-dom';
import { JobCard } from '@/components/JobCard';
import { Badge, Button, Card, Input } from '@/components/ui';
import { apiRequest } from '@/services/api';
import type { JobSearchResponse } from '@/types';

export function DiscoverJobsPage() {
  const [params] = useSearchParams();
  const qc = useQueryClient();

  const [query, setQuery] = useState(params.get('q') || '');
  const [submittedQuery, setSubmittedQuery] = useState(params.get('q') || '');
  const [location, setLocation] = useState('');
  const [jobType, setJobType] = useState('');
  const [workMode, setWorkMode] = useState('');
  const [experienceLevel, setExperienceLevel] = useState('');
  const [minComp, setMinComp] = useState('');
  const [company, setCompany] = useState('');
  const [industry, setIndustry] = useState('');
  const [skillsInput, setSkillsInput] = useState('');
  const [postedDays, setPostedDays] = useState('');
  const [retrievalMethod, setRetrievalMethod] = useState('hybrid_reranked');
  const [sortBy, setSortBy] = useState('best_match');
  const [page, setPage] = useState(1);

  const searchPayload = {
    query: submittedQuery,
    filters: {
      location: location || null,
      job_type: jobType || null,
      work_mode: workMode || null,
      experience_level: experienceLevel || null,
      min_compensation: minComp ? Number(minComp) : null,
      company: company || null,
      industry: industry || null,
      required_skills: skillsInput
        .split(',')
        .map((s) => s.trim())
        .filter(Boolean),
      posted_within_days: postedDays ? Number(postedDays) : null,
    },
    retrieval_method: retrievalMethod,
    sort_by: sortBy,
    page,
    page_size: 12,
    personalize: true,
  };

  const searchQ = useQuery({
    queryKey: ['job-search', searchPayload],
    queryFn: () =>
      apiRequest<JobSearchResponse>('/jobs/search', {
        method: 'POST',
        body: JSON.stringify(searchPayload),
      }),
  });

  const toggleSave = useMutation({
    mutationFn: async ({ jobId, isSaved }: { jobId: string; isSaved: boolean }) => {
      if (isSaved) return apiRequest(`/saved-jobs/${jobId}`, { method: 'DELETE' });
      return apiRequest('/saved-jobs', { method: 'POST', body: JSON.stringify({ job_id: jobId }) });
    },
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['job-search'] }),
  });

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    setPage(1);
    setSubmittedQuery(query);
  };

  const resetFilters = () => {
    setLocation('');
    setJobType('');
    setWorkMode('');
    setExperienceLevel('');
    setMinComp('');
    setCompany('');
    setIndustry('');
    setSkillsInput('');
    setPostedDays('');
    setPage(1);
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Discover Jobs</h1>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          Hybrid vector + BM25 search with Reciprocal Rank Fusion and personalized scoring.
        </p>
      </div>

      {/* Search & Sort Bar */}
      <form onSubmit={handleSearch} className="flex flex-wrap gap-3">
        <div className="relative flex-1 min-w-[240px]">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <Input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search semantically (e.g., LLM RAG generative AI internship Bangalore)..."
            className="pl-9"
          />
        </div>
        <select
          value={retrievalMethod}
          onChange={(e) => {
            setRetrievalMethod(e.target.value);
            setPage(1);
          }}
          className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-900"
        >
          <option value="hybrid_reranked">Mode: Hybrid + Rerank</option>
          <option value="hybrid">Mode: Hybrid (RRF)</option>
          <option value="semantic">Mode: Semantic</option>
          <option value="keyword">Mode: Keyword (BM25)</option>
        </select>
        <select
          value={sortBy}
          onChange={(e) => {
            setSortBy(e.target.value);
            setPage(1);
          }}
          className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-900"
        >
          <option value="best_match">Sort: Best Match</option>
          <option value="relevance">Sort: Most Relevant (RRF)</option>
          <option value="recent">Sort: Recently Posted</option>
          <option value="highest_stipend">Sort: Highest Stipend</option>
        </select>
        <Button type="submit">Search</Button>
      </form>

      <div className="grid gap-6 lg:grid-cols-4">
        {/* Filter Sidebar */}
        <Card className="h-fit space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold flex items-center gap-1.5">
              <SlidersHorizontal className="h-4 w-4" /> Filters
            </h2>
            <button
              type="button"
              onClick={resetFilters}
              className="text-xs text-indigo-600 hover:underline cursor-pointer"
            >
              Reset
            </button>
          </div>

          <div className="space-y-3 text-xs">
            <div>
              <label className="mb-1 block font-medium">Location</label>
              <Input
                value={location}
                onChange={(e) => {
                  setLocation(e.target.value);
                  setPage(1);
                }}
                placeholder="Bangalore, Hyderabad, Remote..."
              />
            </div>

            <div>
              <label className="mb-1 block font-medium">Job Type</label>
              <select
                value={jobType}
                onChange={(e) => {
                  setJobType(e.target.value);
                  setPage(1);
                }}
                className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-900"
              >
                <option value="">All Types</option>
                <option value="Internship">Internship</option>
                <option value="Full-time">Full-time</option>
                <option value="Contract">Contract</option>
              </select>
            </div>

            <div>
              <label className="mb-1 block font-medium">Work Mode</label>
              <select
                value={workMode}
                onChange={(e) => {
                  setWorkMode(e.target.value);
                  setPage(1);
                }}
                className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-900"
              >
                <option value="">Any</option>
                <option value="Remote">Remote</option>
                <option value="Hybrid">Hybrid</option>
                <option value="Onsite">Onsite</option>
              </select>
            </div>

            <div>
              <label className="mb-1 block font-medium">Experience Level</label>
              <select
                value={experienceLevel}
                onChange={(e) => {
                  setExperienceLevel(e.target.value);
                  setPage(1);
                }}
                className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-900"
              >
                <option value="">Any</option>
                <option value="Internship">Internship</option>
                <option value="Entry Level">Entry Level</option>
                <option value="Junior / Mid">Junior / Mid</option>
                <option value="Senior">Senior</option>
              </select>
            </div>

            <div>
              <label className="mb-1 block font-medium">Min Stipend / Salary</label>
              <Input
                type="number"
                value={minComp}
                onChange={(e) => {
                  setMinComp(e.target.value);
                  setPage(1);
                }}
                placeholder="e.g. 40000"
              />
            </div>

            <div>
              <label className="mb-1 block font-medium">Required Skills (CSV)</label>
              <Input
                value={skillsInput}
                onChange={(e) => {
                  setSkillsInput(e.target.value);
                  setPage(1);
                }}
                placeholder="Python, RAG, FastAPI"
              />
            </div>

            <div>
              <label className="mb-1 block font-medium">Company</label>
              <Input
                value={company}
                onChange={(e) => {
                  setCompany(e.target.value);
                  setPage(1);
                }}
                placeholder="Company name..."
              />
            </div>

            <div>
              <label className="mb-1 block font-medium">Industry</label>
              <Input
                value={industry}
                onChange={(e) => {
                  setIndustry(e.target.value);
                  setPage(1);
                }}
                placeholder="Artificial Intelligence, FinTech..."
              />
            </div>

            <div>
              <label className="mb-1 block font-medium">Posting Date</label>
              <select
                value={postedDays}
                onChange={(e) => {
                  setPostedDays(e.target.value);
                  setPage(1);
                }}
                className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-900"
              >
                <option value="">Any time</option>
                <option value="7">Last 7 days</option>
                <option value="14">Last 14 days</option>
                <option value="30">Last 30 days</option>
              </select>
            </div>
          </div>
        </Card>

        {/* Results */}
        <div className="lg:col-span-3 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
            <span className="flex items-center gap-1.5">
              <Filter className="h-3.5 w-3.5" />
              Showing {searchQ.data?.items.length ?? 0} of {searchQ.data?.total ?? 0} ranked results
              {searchQ.data?.latency_ms ? ` (${searchQ.data.latency_ms}ms)` : ''}
            </span>
            {searchQ.data?.retrieval_stats?.dense_provider ? (
              <Badge variant="default">
                Engine: {String(searchQ.data.retrieval_stats.dense_provider)} + BM25 + RRF
              </Badge>
            ) : null}
          </div>

          {searchQ.isLoading ? (
            <Card className="p-10 text-center text-sm text-slate-500">
              Retrieving and ranking matching jobs...
            </Card>
          ) : searchQ.isError ? (
            <Card className="p-6 text-sm text-rose-600">
              {(searchQ.error as Error).message}
            </Card>
          ) : searchQ.data && searchQ.data.items.length > 0 ? (
            <>
              <div className="grid gap-4 md:grid-cols-2">
                {searchQ.data.items.map((rec) => (
                  <JobCard
                    key={rec.job.id}
                    recommendation={rec}
                    onToggleSave={(jobId, isSaved) => toggleSave.mutate({ jobId, isSaved })}
                  />
                ))}
              </div>

              {/* Pagination */}
              <div className="flex items-center justify-between pt-2">
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => Math.max(p - 1, 1))}
                >
                  Previous
                </Button>
                <span className="text-xs text-slate-500">
                  Page {page} of {Math.max(Math.ceil(searchQ.data.total / 12), 1)}
                </span>
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={page * 12 >= searchQ.data.total}
                  onClick={() => setPage((p) => p + 1)}
                >
                  Next
                </Button>
              </div>
            </>
          ) : (
            <Card className="p-10 text-center text-sm text-slate-500">
              No matching jobs found. Try broadening your query or resetting filters.
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
