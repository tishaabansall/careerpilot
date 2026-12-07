import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ArrowRightLeft, Bookmark, Trash2 } from 'lucide-react';
import { Link } from 'react-router-dom';
import { Badge, Button, Card, Input, formatCompensation } from '@/components/ui';
import { apiRequest } from '@/services/api';
import type { JobRecommendation, SavedJobItem } from '@/types';

export function SavedJobsPage() {
  const qc = useQueryClient();
  const [filterText, setFilterText] = useState('');
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [compared, setCompared] = useState<JobRecommendation[] | null>(null);

  const savedQ = useQuery({
    queryKey: ['saved-jobs'],
    queryFn: () => apiRequest<SavedJobItem[]>('/saved-jobs'),
  });

  const removeMut = useMutation({
    mutationFn: (jobId: string) => apiRequest(`/saved-jobs/${jobId}`, { method: 'DELETE' }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['saved-jobs'] }),
  });

  const trackMut = useMutation({
    mutationFn: (jobId: string) =>
      apiRequest('/applications', {
        method: 'POST',
        body: JSON.stringify({ job_id: jobId, status: 'Interested' }),
      }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['applications'] }),
  });

  const compareMut = useMutation({
    mutationFn: (ids: string[]) =>
      apiRequest<JobRecommendation[]>('/jobs/compare', {
        method: 'POST',
        body: JSON.stringify(ids),
      }),
    onSuccess: (data) => setCompared(data),
  });

  const toggleSelect = (id: string) => {
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : prev.length < 3 ? [...prev, id] : prev
    );
  };

  const items = (savedQ.data || []).filter((item) => {
    if (!filterText.trim()) return true;
    const q = filterText.toLowerCase();
    return (
      item.job.title.toLowerCase().includes(q) || item.job.company.toLowerCase().includes(q)
    );
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Saved Jobs</h1>
          <p className="text-sm text-slate-600 dark:text-slate-400">
            Compare shortlisted opportunities side-by-side or move them to your Application Tracker.
          </p>
        </div>
        {selectedIds.length >= 2 && (
          <Button onClick={() => compareMut.mutate(selectedIds)}>
            <ArrowRightLeft className="h-4 w-4" /> Compare Selected ({selectedIds.length})
          </Button>
        )}
      </div>

      <Input
        value={filterText}
        onChange={(e) => setFilterText(e.target.value)}
        placeholder="Filter saved jobs by title or company..."
        className="max-w-md"
      />

      {compared && (
        <Card className="space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold">Side-by-Side Comparison</h2>
            <Button variant="ghost" size="sm" onClick={() => setCompared(null)}>
              Close
            </Button>
          </div>
          <div className="grid gap-4 md:grid-cols-3">
            {compared.map((c) => (
              <div key={c.job.id} className="rounded-lg border border-slate-200 p-3 text-xs space-y-2 dark:border-slate-700">
                <p className="font-semibold text-sm">{c.job.title}</p>
                <p className="text-slate-500">{c.job.company}</p>
                <Badge variant="success">Overall {c.scores.overall_score}%</Badge>
                <p>Skills: {c.scores.skills_match}% · Location: {c.scores.location_preference}%</p>
                <p><strong>Matched:</strong> {c.matching_skills.join(', ') || 'None'}</p>
                <p><strong>Missing:</strong> {c.missing_required_skills.join(', ') || 'None'}</p>
              </div>
            ))}
          </div>
        </Card>
      )}

      {savedQ.isLoading ? (
        <Card className="p-8 text-center text-sm text-slate-500">Loading saved jobs...</Card>
      ) : items.length === 0 ? (
        <Card className="p-10 text-center space-y-3">
          <Bookmark className="h-8 w-8 text-slate-400 mx-auto" />
          <p className="text-sm text-slate-500">No saved jobs yet.</p>
          <Link to="/app/discover">
            <Button size="sm">Browse Opportunities</Button>
          </Link>
        </Card>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {items.map((item) => (
            <Card key={item.id} className="flex flex-col justify-between gap-4">
              <div className="space-y-2">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <Link
                      to={`/app/jobs/${item.job.id}`}
                      className="text-base font-semibold hover:text-indigo-600"
                    >
                      {item.job.title}
                    </Link>
                    <p className="text-xs text-slate-500">
                      {item.job.company} · {item.job.location}
                    </p>
                  </div>
                  {item.match_score != null && (
                    <Badge variant="success">{item.match_score}% Match</Badge>
                  )}
                </div>
                <div className="flex flex-wrap gap-1.5 text-xs">
                  <Badge>{item.job.job_type}</Badge>
                  <Badge>
                    {formatCompensation(
                      item.job.compensation_min,
                      item.job.compensation_max,
                      item.job.compensation_currency,
                      item.job.compensation_period,
                      item.job.is_unpaid
                    )}
                  </Badge>
                </div>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-3 dark:border-slate-800">
                <label className="flex items-center gap-1.5 text-xs cursor-pointer">
                  <input
                    type="checkbox"
                    checked={selectedIds.includes(item.job_id)}
                    onChange={() => toggleSelect(item.job_id)}
                  />
                  Compare
                </label>
                <div className="flex gap-2">
                  <Button size="sm" variant="secondary" onClick={() => trackMut.mutate(item.job_id)}>
                    Track Application
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() => removeMut.mutate(item.job_id)}
                  >
                    <Trash2 className="h-3.5 w-3.5 text-rose-500" />
                  </Button>
                </div>
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
