import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { Bot, Briefcase, CheckCircle2, Compass, FileText, Sparkles, Target } from 'lucide-react';
import { Link } from 'react-router-dom';
import { JobCard } from '@/components/JobCard';
import { Badge, Button, Card } from '@/components/ui';
import { apiRequest } from '@/services/api';
import type { JobRecommendation } from '@/types';

interface DashboardSummary {
  user: { id: string; full_name: string; onboarding_completed: boolean };
  profile_completion_percentage: number;
  profile_summary?: string | null;
  skills_count: number;
  top_skills: string[];
  total_jobs_indexed: number;
  saved_jobs_count: number;
  applications_total: number;
  applications_by_status: Record<string, number>;
  roadmaps_count: number;
  recent_activity: Array<{
    id: string;
    action: string;
    status: string;
    latency_ms: number;
    created_at: string;
  }>;
}

export function DashboardPage() {
  const qc = useQueryClient();

  const summaryQ = useQuery({
    queryKey: ['dashboard-summary'],
    queryFn: () => apiRequest<DashboardSummary>('/dashboard/summary'),
  });

  const recsQ = useQuery({
    queryKey: ['recommended-jobs'],
    queryFn: () => apiRequest<JobRecommendation[]>('/jobs/recommended?limit=4'),
  });

  const toggleSave = useMutation({
    mutationFn: async ({ jobId, isSaved }: { jobId: string; isSaved: boolean }) => {
      if (isSaved) {
        return apiRequest(`/saved-jobs/${jobId}`, { method: 'DELETE' });
      }
      return apiRequest('/saved-jobs', { method: 'POST', body: JSON.stringify({ job_id: jobId }) });
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['recommended-jobs'] });
      void qc.invalidateQueries({ queryKey: ['dashboard-summary'] });
    },
  });

  const summary = summaryQ.data;

  return (
    <div className="space-y-6">
      {/* Greeting + Quick Actions */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">
            Welcome back, {summary?.user.full_name || 'Candidate'}
          </h1>
          <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
            {summary?.profile_summary ||
              'Complete your profile or upload a resume to sharpen your personalized matches.'}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link to="/app/assistant">
            <Button>
              <Bot className="h-4 w-4" /> Ask AI Assistant
            </Button>
          </Link>
          <Link to="/app/discover">
            <Button variant="secondary">
              <Compass className="h-4 w-4" /> Explore {summary?.total_jobs_indexed?.toLocaleString() || '0'} Jobs
            </Button>
          </Link>
        </div>
      </div>

      {/* Real API Stat Cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card>
          <p className="text-xs font-medium text-slate-500">Profile Completion</p>
          <p className="mt-2 text-2xl font-bold">{summary?.profile_completion_percentage ?? 0}%</p>
          <div className="mt-2 h-1.5 w-full rounded-full bg-slate-100 dark:bg-slate-800">
            <div
              className="h-1.5 rounded-full bg-indigo-600"
              style={{ width: `${summary?.profile_completion_percentage ?? 0}%` }}
            />
          </div>
        </Card>
        <Card>
          <p className="text-xs font-medium text-slate-500">Indexed Opportunities</p>
          <p className="mt-2 text-2xl font-bold">{summary?.total_jobs_indexed?.toLocaleString() ?? 0}</p>
          <p className="mt-1 text-xs text-slate-500">{summary?.saved_jobs_count ?? 0} saved to shortlist</p>
        </Card>
        <Card>
          <p className="text-xs font-medium text-slate-500">Active Applications</p>
          <p className="mt-2 text-2xl font-bold">{summary?.applications_total ?? 0}</p>
          <p className="mt-1 text-xs text-slate-500">
            {summary?.applications_by_status?.Interview ?? 0} interviews · {summary?.applications_by_status?.Applied ?? 0} applied
          </p>
        </Card>
        <Card>
          <p className="text-xs font-medium text-slate-500">Skills & Roadmaps</p>
          <p className="mt-2 text-2xl font-bold">{summary?.skills_count ?? 0} skills</p>
          <p className="mt-1 text-xs text-slate-500">{summary?.roadmaps_count ?? 0} active learning roadmaps</p>
        </Card>
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        {/* Top Personalized Recommendations */}
        <div className="lg:col-span-2 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-lg font-semibold flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-indigo-600" /> Top Personalized Opportunities
            </h2>
            <Link to="/app/discover" className="text-xs font-medium text-indigo-600 hover:underline">
              View all matches →
            </Link>
          </div>

          {recsQ.isLoading ? (
            <Card className="p-8 text-center text-sm text-slate-500">
              Computing hybrid retrieval & personalized rankings...
            </Card>
          ) : recsQ.data && recsQ.data.length > 0 ? (
            <div className="grid gap-4 md:grid-cols-2">
              {recsQ.data.map((rec) => (
                <JobCard
                  key={rec.job.id}
                  recommendation={rec}
                  compact
                  onToggleSave={(jobId, isSaved) => toggleSave.mutate({ jobId, isSaved })}
                />
              ))}
            </div>
          ) : (
            <Card className="p-8 text-center text-sm text-slate-500">
              No indexed jobs found yet. Seed the dataset or upload jobs via the API.
            </Card>
          )}
        </div>

        {/* Skills Overview + Recent Activity */}
        <div className="space-y-4">
          <Card className="space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold flex items-center gap-1.5">
                <Target className="h-4 w-4 text-indigo-600" /> Your Skills Overview
              </h3>
              <Link to="/app/profile" className="text-xs text-indigo-600 hover:underline">
                Edit
              </Link>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {summary?.top_skills?.length ? (
                summary.top_skills.map((s) => (
                  <Badge key={s} variant="indigo">
                    {s}
                  </Badge>
                ))
              ) : (
                <p className="text-xs text-slate-500">No skills added yet.</p>
              )}
            </div>
          </Card>

          <Card className="space-y-3">
            <h3 className="text-sm font-semibold flex items-center gap-1.5">
              <Briefcase className="h-4 w-4 text-indigo-600" /> Recent Agent & Tool Activity
            </h3>
            {summary?.recent_activity?.length ? (
              <ul className="space-y-2 text-xs">
                {summary.recent_activity.map((act) => (
                  <li
                    key={act.id}
                    className="flex items-center justify-between border-b border-slate-100 pb-2 last:border-0 dark:border-slate-800"
                  >
                    <span className="flex items-center gap-1.5 font-medium">
                      <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                      {act.action}
                    </span>
                    <span className="text-slate-400">{act.latency_ms}ms</span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-xs text-slate-500">
                No agent activity yet. Start a conversation with the AI Career Assistant.
              </p>
            )}
          </Card>

          <Card className="space-y-2">
            <h3 className="text-sm font-semibold flex items-center gap-1.5">
              <FileText className="h-4 w-4 text-indigo-600" /> Quick Actions
            </h3>
            <div className="grid gap-2">
              <Link to="/app/profile">
                <Button variant="secondary" size="sm" className="w-full justify-start">
                  Upload or Reanalyze Resume PDF
                </Button>
              </Link>
              <Link to="/app/skill-gaps">
                <Button variant="secondary" size="sm" className="w-full justify-start">
                  Run Skill Gap Analysis
                </Button>
              </Link>
              <Link to="/app/settings">
                <Button variant="secondary" size="sm" className="w-full justify-start">
                  Inspect Memory & Run Benchmarks
                </Button>
              </Link>
            </div>
          </Card>
        </div>
      </div>
    </div>
  );
}
