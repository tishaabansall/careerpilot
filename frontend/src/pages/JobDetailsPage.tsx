import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  AlertTriangle,
  ArrowLeft,
  Bookmark,
  BookmarkCheck,
  CheckCircle2,
  ClipboardCheck,
  Sparkles,
  Target,
} from 'lucide-react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { Badge, Button, Card, formatCompensation } from '@/components/ui';
import { apiRequest } from '@/services/api';
import type { JobDetail, JobRecommendation } from '@/types';

interface JobDetailResponse {
  job: JobDetail;
  match_analysis: JobRecommendation | null;
}

interface AppPrep {
  readiness_score: number;
  matching_skills: string[];
  missing_skills: string[];
  relevant_projects: Array<{ title: string; description: string; matching_technologies: string[] }>;
  skills_to_emphasize: string[];
  potential_interview_topics: string[];
  technical_prep_checklist: string[];
  behavioral_questions: string[];
  application_checklist: string[];
  resume_tailoring_suggestions: Array<{
    section: string;
    suggestion: string;
    requires_approval: boolean;
    factual_basis: string;
  }>;
}

export function JobDetailsPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [showPrep, setShowPrep] = useState(false);

  const jobQ = useQuery({
    queryKey: ['job-detail', id],
    queryFn: () => apiRequest<JobDetailResponse>(`/jobs/${id}`),
    enabled: Boolean(id),
  });

  const prepQ = useQuery({
    queryKey: ['job-prep', id],
    queryFn: () => apiRequest<AppPrep>(`/applications/${id}/prepare`),
    enabled: Boolean(id) && showPrep,
  });

  const saveMut = useMutation({
    mutationFn: async (isSaved: boolean) => {
      if (isSaved) return apiRequest(`/saved-jobs/${id}`, { method: 'DELETE' });
      return apiRequest('/saved-jobs', { method: 'POST', body: JSON.stringify({ job_id: id }) });
    },
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['job-detail', id] }),
  });

  const trackMut = useMutation({
    mutationFn: () =>
      apiRequest('/applications', {
        method: 'POST',
        body: JSON.stringify({ job_id: id, status: 'Preparing' }),
      }),
    onSuccess: () => navigate('/app/applications'),
  });

  const roadmapMut = useMutation({
    mutationFn: () =>
      apiRequest('/skill-gaps/analyze', {
        method: 'POST',
        body: JSON.stringify({ job_id: id, create_roadmap: true }),
      }),
    onSuccess: () => navigate('/app/roadmap'),
  });

  if (jobQ.isLoading) {
    return <Card className="p-10 text-center text-sm text-slate-500">Loading job analysis...</Card>;
  }
  if (jobQ.isError || !jobQ.data) {
    return <Card className="p-8 text-sm text-rose-600">Unable to load job details.</Card>;
  }

  const { job, match_analysis: match } = jobQ.data;

  return (
    <div className="space-y-6">
      <Link to="/app/discover" className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-500 hover:text-slate-900">
        <ArrowLeft className="h-3.5 w-3.5" /> Back to Discover Jobs
      </Link>

      <div className="grid gap-6 lg:grid-cols-3">
        {/* Main JD */}
        <div className="lg:col-span-2 space-y-6">
          <Card className="space-y-4">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h1 className="text-2xl font-bold">{job.title}</h1>
                  {job.is_synthetic && <Badge variant="default">Synthetic Benchmark</Badge>}
                </div>
                <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
                  {job.company} · {job.location} ({job.work_mode}) · {job.industry}
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                {match && (
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() => saveMut.mutate(match.is_saved)}
                  >
                    {match.is_saved ? (
                      <>
                        <BookmarkCheck className="h-4 w-4 text-indigo-600" /> Saved
                      </>
                    ) : (
                      <>
                        <Bookmark className="h-4 w-4" /> Save Job
                      </>
                    )}
                  </Button>
                )}
                <Button size="sm" onClick={() => trackMut.mutate()}>
                  Track Application
                </Button>
              </div>
            </div>

            <div className="flex flex-wrap gap-2 text-xs">
              <Badge>{job.job_type}</Badge>
              <Badge>{job.experience_level}</Badge>
              <Badge>
                {formatCompensation(
                  job.compensation_min,
                  job.compensation_max,
                  job.compensation_currency,
                  job.compensation_period,
                  job.is_unpaid
                )}
              </Badge>
              <Badge variant={job.freshness_status === 'verified_active' ? 'success' : 'warning'}>
                Status: {job.freshness_status}
              </Badge>
            </div>

            <div className="space-y-2 border-t border-slate-100 pt-4 dark:border-slate-800">
              <h2 className="text-sm font-semibold">About the Role</h2>
              <p className="text-sm leading-relaxed text-slate-700 dark:text-slate-300">
                {job.description}
              </p>
              {job.company_description && (
                <p className="text-xs text-slate-500 pt-1">
                  <strong>About {job.company}:</strong> {job.company_description}
                </p>
              )}
            </div>

            {job.responsibilities.length > 0 && (
              <div className="space-y-2">
                <h2 className="text-sm font-semibold">Responsibilities</h2>
                <ul className="list-disc pl-5 space-y-1 text-sm text-slate-700 dark:text-slate-300">
                  {job.responsibilities.map((r) => (
                    <li key={r}>{r}</li>
                  ))}
                </ul>
              </div>
            )}

            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500 mb-2">
                  Required Skills
                </h3>
                <div className="flex flex-wrap gap-1.5">
                  {job.required_skills.map((s) => (
                    <Badge key={s} variant="indigo">{s}</Badge>
                  ))}
                </div>
              </div>
              <div>
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500 mb-2">
                  Preferred Skills
                </h3>
                <div className="flex flex-wrap gap-1.5">
                  {job.preferred_skills.length > 0 ? (
                    job.preferred_skills.map((s) => <Badge key={s}>{s}</Badge>)
                  ) : (
                    <span className="text-xs text-slate-400">None specified</span>
                  )}
                </div>
              </div>
            </div>
          </Card>

          {/* Application Preparation Panel */}
          <Card className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-base font-semibold flex items-center gap-2">
                  <ClipboardCheck className="h-4 w-4 text-indigo-600" /> Application Preparation Assistant
                </h2>
                <p className="text-xs text-slate-500">
                  Tailored checklist, interview topics, and factual resume suggestions (requires your approval).
                </p>
              </div>
              <Button size="sm" variant="secondary" onClick={() => setShowPrep((v) => !v)}>
                {showPrep ? 'Hide Preparation Kit' : 'Start Application Preparation'}
              </Button>
            </div>

            {showPrep && prepQ.data && (
              <div className="space-y-4 border-t border-slate-100 pt-4 dark:border-slate-800 text-xs">
                <div className="grid gap-4 sm:grid-cols-2">
                  <div>
                    <h4 className="font-semibold mb-1.5">Technical Preparation Checklist</h4>
                    <ul className="space-y-1 list-disc pl-4 text-slate-600 dark:text-slate-300">
                      {prepQ.data.technical_prep_checklist.map((item) => (
                        <li key={item}>{item}</li>
                      ))}
                    </ul>
                  </div>
                  <div>
                    <h4 className="font-semibold mb-1.5">Behavioral Interview Questions</h4>
                    <ul className="space-y-1 list-disc pl-4 text-slate-600 dark:text-slate-300">
                      {prepQ.data.behavioral_questions.map((q) => (
                        <li key={q}>{q}</li>
                      ))}
                    </ul>
                  </div>
                </div>
                <div>
                  <h4 className="font-semibold mb-1.5">Suggested Resume Emphasis (Factual Only)</h4>
                  <div className="space-y-2">
                    {prepQ.data.resume_tailoring_suggestions.map((sug, i) => (
                      <div key={i} className="rounded-lg border border-slate-200 p-3 dark:border-slate-700">
                        <p className="font-medium">{sug.section}</p>
                        <p className="mt-0.5 text-slate-600 dark:text-slate-300">{sug.suggestion}</p>
                        <p className="mt-1 text-[11px] text-slate-400">{sug.factual_basis}</p>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            )}
          </Card>
        </div>

        {/* Compatibility Sidebar */}
        <div className="space-y-4">
          {match && (
            <Card className="space-y-4">
              <div className="flex items-center justify-between">
                <h2 className="text-base font-semibold flex items-center gap-1.5">
                  <Sparkles className="h-4 w-4 text-indigo-600" /> Your Match Analysis
                </h2>
                <Badge variant="success" className="text-sm px-2.5 py-0.5">
                  {match.scores.overall_score}%
                </Badge>
              </div>

              <div className="space-y-2.5 text-xs">
                {[
                  ['Skills Match (35%)', match.scores.skills_match],
                  ['Semantic Relevance (25%)', match.scores.semantic_relevance],
                  ['Experience Fit (15%)', match.scores.experience_compatibility],
                  ['Location Fit (10%)', match.scores.location_preference],
                  ['Role Fit (10%)', match.scores.role_preference],
                  ['Stipend Fit (5%)', match.scores.stipend_preference],
                ].map(([label, val]) => (
                  <div key={String(label)}>
                    <div className="flex justify-between mb-1">
                      <span className="text-slate-600 dark:text-slate-400">{label}</span>
                      <span className="font-semibold">{val}%</span>
                    </div>
                    <div className="h-1.5 rounded-full bg-slate-100 dark:bg-slate-800">
                      <div
                        className="h-1.5 rounded-full bg-indigo-600"
                        style={{ width: `${Number(val)}%` }}
                      />
                    </div>
                  </div>
                ))}
              </div>

              <div className="border-t border-slate-100 pt-3 dark:border-slate-800 space-y-2">
                <h3 className="text-xs font-semibold text-emerald-700 dark:text-emerald-400">
                  Why this job matches you
                </h3>
                <ul className="space-y-1.5 text-xs text-slate-600 dark:text-slate-300">
                  {match.why_matches.map((w) => (
                    <li key={w} className="flex items-start gap-1.5">
                      <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600 mt-0.5 shrink-0" />
                      <span>{w}</span>
                    </li>
                  ))}
                </ul>
              </div>

              {match.what_could_reduce_chances.length > 0 && (
                <div className="border-t border-slate-100 pt-3 dark:border-slate-800 space-y-2">
                  <h3 className="text-xs font-semibold text-amber-700 dark:text-amber-400">
                    What could reduce your chances
                  </h3>
                  <ul className="space-y-1.5 text-xs text-slate-600 dark:text-slate-300">
                    {match.what_could_reduce_chances.map((c) => (
                      <li key={c} className="flex items-start gap-1.5">
                        <AlertTriangle className="h-3.5 w-3.5 text-amber-600 mt-0.5 shrink-0" />
                        <span>{c}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              <Button
                className="w-full"
                variant="secondary"
                onClick={() => roadmapMut.mutate()}
                disabled={roadmapMut.isPending}
              >
                <Target className="h-4 w-4" />
                {roadmapMut.isPending ? 'Generating Roadmap...' : 'Generate Skill-Gap Roadmap'}
              </Button>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
