import { useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { CheckCircle2, Target } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { Badge, Button, Card } from '@/components/ui';
import { apiRequest } from '@/services/api';
import type { JobRecommendation, SkillGapAnalysisResponse } from '@/types';

export function SkillGapPage() {
  const navigate = useNavigate();
  const [selectedJobId, setSelectedJobId] = useState<string>('');
  const [analysis, setAnalysis] = useState<SkillGapAnalysisResponse | null>(null);

  const recsQ = useQuery({
    queryKey: ['recommended-jobs-for-gap'],
    queryFn: () => apiRequest<JobRecommendation[]>('/jobs/recommended?limit=15'),
  });

  const analyzeMut = useMutation({
    mutationFn: ({ jobId, createRoadmap }: { jobId: string; createRoadmap: boolean }) =>
      apiRequest<SkillGapAnalysisResponse>('/skill-gaps/analyze', {
        method: 'POST',
        body: JSON.stringify({ job_id: jobId, create_roadmap: createRoadmap }),
      }),
    onSuccess: (res, vars) => {
      setAnalysis(res);
      if (vars.createRoadmap && res.roadmap_id) {
        navigate('/app/roadmap');
      }
    },
  });

  const chartData = analysis
    ? [
        { name: 'Matched', count: analysis.matching_skills.length },
        { name: 'Missing Required', count: analysis.missing_required.length },
        { name: 'Missing Preferred', count: analysis.missing_preferred.length },
      ]
    : [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
          <Target className="h-6 w-6 text-indigo-600" /> Skill Gap Analysis
        </h1>
        <p className="text-sm text-slate-600 dark:text-slate-400">
          Select a target opportunity to measure your skill coverage, prioritize missing competencies, and generate a roadmap.
        </p>
      </div>

      <Card className="flex flex-wrap items-end gap-3">
        <div className="flex-1 min-w-[260px]">
          <label className="mb-1 block text-xs font-medium">Target Role</label>
          <select
            value={selectedJobId}
            onChange={(e) => setSelectedJobId(e.target.value)}
            className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-900"
          >
            <option value="">Select a recommended job...</option>
            {recsQ.data?.map((r) => (
              <option key={r.job.id} value={r.job.id}>
                {r.job.title} — {r.job.company} ({r.scores.overall_score}% match)
              </option>
            ))}
          </select>
        </div>
        <Button
          disabled={!selectedJobId || analyzeMut.isPending}
          onClick={() => analyzeMut.mutate({ jobId: selectedJobId, createRoadmap: false })}
        >
          Analyze Skill Gaps
        </Button>
        <Button
          variant="secondary"
          disabled={!selectedJobId || analyzeMut.isPending}
          onClick={() => analyzeMut.mutate({ jobId: selectedJobId, createRoadmap: true })}
        >
          Save Roadmap
        </Button>
      </Card>

      {analysis && (
        <div className="grid gap-6 lg:grid-cols-3">
          <Card className="space-y-4">
            <h2 className="text-base font-semibold">Readiness Coverage</h2>
            <p className="text-3xl font-bold text-indigo-600">{analysis.readiness_score}%</p>
            <p className="text-xs text-slate-500">
              For <strong>{analysis.job_title}</strong> at {analysis.company}
            </p>
            <div className="h-52">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chartData}>
                  <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                  <XAxis dataKey="name" tick={{ fontSize: 11 }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Bar dataKey="count" fill="#4f46e5" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </Card>

          <div className="lg:col-span-2 space-y-4">
            <Card className="space-y-3">
              <h3 className="text-sm font-semibold">Matched Skills ({analysis.matching_skills.length})</h3>
              <div className="flex flex-wrap gap-1.5">
                {analysis.matching_skills.map((s) => (
                  <Badge key={s} variant="success">
                    <CheckCircle2 className="h-3 w-3 mr-1" /> {s}
                  </Badge>
                ))}
              </div>
            </Card>

            <Card className="space-y-3">
              <h3 className="text-sm font-semibold">
                Prioritized Missing Skills ({analysis.missing_required.length + analysis.missing_preferred.length})
              </h3>
              <div className="space-y-3">
                {[...analysis.missing_required, ...analysis.missing_preferred].map((gap) => (
                  <div
                    key={gap.skill_name}
                    className="rounded-lg border border-slate-200 p-3 text-xs space-y-1.5 dark:border-slate-800"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold text-sm">{gap.skill_name}</span>
                      <div className="flex gap-1.5">
                        <Badge variant={gap.requirement_type === 'required' ? 'danger' : 'warning'}>
                          {gap.requirement_type}
                        </Badge>
                        <Badge variant="indigo">{gap.priority_tier.replace('_', ' ')}</Badge>
                        <Badge>~{gap.estimated_hours}h</Badge>
                      </div>
                    </div>
                    <p className="text-slate-600 dark:text-slate-300">{gap.why_it_matters}</p>
                    <p className="text-slate-500">
                      <strong>Suggested Project:</strong> {gap.project_suggestion}
                    </p>
                  </div>
                ))}
              </div>
            </Card>
          </div>
        </div>
      )}
    </div>
  );
}
