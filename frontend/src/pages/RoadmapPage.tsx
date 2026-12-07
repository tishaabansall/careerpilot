import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CheckCircle2, Circle, Map } from 'lucide-react';
import { Link } from 'react-router-dom';
import { Badge, Button, Card } from '@/components/ui';
import { apiRequest } from '@/services/api';
import type { RoadmapItem } from '@/types';

export function RoadmapPage() {
  const qc = useQueryClient();

  const roadmapsQ = useQuery({
    queryKey: ['learning-roadmaps'],
    queryFn: () => apiRequest<RoadmapItem[]>('/learning-roadmaps'),
  });

  const toggleMut = useMutation({
    mutationFn: ({ milestoneId, isCompleted }: { milestoneId: string; isCompleted: boolean }) =>
      apiRequest(`/learning-roadmaps/milestones/${milestoneId}`, {
        method: 'PATCH',
        body: JSON.stringify({ is_completed: isCompleted }),
      }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['learning-roadmaps'] }),
  });

  const roadmaps = roadmapsQ.data || [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <Map className="h-6 w-6 text-indigo-600" /> Learning Roadmap
          </h1>
          <p className="text-sm text-slate-600 dark:text-slate-400">
            Track prioritized milestones, prerequisites, and practical projects tailored to your target roles.
          </p>
        </div>
        <Link to="/app/skill-gaps">
          <Button variant="secondary" size="sm">Create New Roadmap</Button>
        </Link>
      </div>

      {roadmapsQ.isLoading ? (
        <Card className="p-8 text-center text-sm text-slate-500">Loading roadmaps...</Card>
      ) : roadmaps.length === 0 ? (
        <Card className="p-10 text-center space-y-3">
          <p className="text-sm text-slate-500">No learning roadmaps generated yet.</p>
          <Link to="/app/skill-gaps">
            <Button size="sm">Analyze a Job & Generate Roadmap</Button>
          </Link>
        </Card>
      ) : (
        <div className="space-y-6">
          {roadmaps.map((rm) => {
            const doneCount = rm.milestones.filter((m) => m.is_completed).length;
            const totalCount = rm.milestones.length;
            return (
              <Card key={rm.id} className="space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-3 dark:border-slate-800">
                  <div>
                    <h2 className="text-lg font-semibold">{rm.title}</h2>
                    <p className="text-xs text-slate-500">{rm.summary}</p>
                  </div>
                  <div className="flex items-center gap-2">
                    <Badge variant="indigo">Initial Readiness: {rm.readiness_score}%</Badge>
                    <Badge variant="success">
                      {doneCount}/{totalCount} Completed
                    </Badge>
                  </div>
                </div>

                <div className="space-y-3">
                  {rm.milestones.map((ms) => (
                    <div
                      key={ms.id}
                      className={`rounded-lg border p-4 transition-colors ${
                        ms.is_completed
                          ? 'border-emerald-200 bg-emerald-50/40 dark:border-emerald-900 dark:bg-emerald-950/20'
                          : 'border-slate-200 dark:border-slate-800'
                      }`}
                    >
                      <div className="flex items-start justify-between gap-3">
                        <button
                          type="button"
                          onClick={() =>
                            toggleMut.mutate({ milestoneId: ms.id, isCompleted: !ms.is_completed })
                          }
                          className="flex items-start gap-2.5 text-left cursor-pointer"
                        >
                          {ms.is_completed ? (
                            <CheckCircle2 className="h-5 w-5 text-emerald-600 shrink-0 mt-0.5" />
                          ) : (
                            <Circle className="h-5 w-5 text-slate-400 shrink-0 mt-0.5" />
                          )}
                          <div>
                            <div className="flex flex-wrap items-center gap-2">
                              <span className="font-semibold text-sm">{ms.skill_name}</span>
                              <Badge variant="indigo">{ms.priority_tier.replace('_', ' ')}</Badge>
                              <Badge>~{ms.estimated_hours} hrs</Badge>
                            </div>
                            <p className="mt-1 text-xs text-slate-600 dark:text-slate-300">
                              {ms.why_it_matters}
                            </p>
                          </div>
                        </button>
                      </div>

                      <div className="mt-3 pl-7 space-y-1.5 text-xs text-slate-600 dark:text-slate-400">
                        {ms.prerequisites.length > 0 && (
                          <p>
                            <strong>Prerequisites:</strong> {ms.prerequisites.join(', ')}
                          </p>
                        )}
                        <p>
                          <strong>Project:</strong> {ms.project_suggestion}
                        </p>
                        <ul className="list-disc pl-4">
                          {ms.practical_exercises.map((ex) => (
                            <li key={ex}>{ex}</li>
                          ))}
                        </ul>
                      </div>
                    </div>
                  ))}
                </div>
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
