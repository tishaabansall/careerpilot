import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Calendar, Kanban, Trash2 } from 'lucide-react';
import { Link } from 'react-router-dom';
import { Badge, Button, Card, Input } from '@/components/ui';
import { apiRequest } from '@/services/api';
import type { ApplicationItem } from '@/types';

const COLUMNS = ['Interested', 'Preparing', 'Applied', 'OA', 'Interview', 'Offer', 'Rejected'];

export function ApplicationsPage() {
  const qc = useQueryClient();
  const [editingApp, setEditingApp] = useState<ApplicationItem | null>(null);
  const [notes, setNotes] = useState('');
  const [interviewAt, setInterviewAt] = useState('');

  const appsQ = useQuery({
    queryKey: ['applications'],
    queryFn: () => apiRequest<ApplicationItem[]>('/applications'),
  });

  const patchMut = useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: Record<string, unknown> }) =>
      apiRequest(`/applications/${id}`, {
        method: 'PATCH',
        body: JSON.stringify(payload),
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['applications'] });
      setEditingApp(null);
    },
  });

  const deleteMut = useMutation({
    mutationFn: (id: string) => apiRequest(`/applications/${id}`, { method: 'DELETE' }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['applications'] }),
  });

  const apps = appsQ.data || [];

  const handleDragStart = (e: React.DragEvent, appId: string) => {
    e.dataTransfer.setData('text/plain', appId);
  };

  const handleDrop = (e: React.DragEvent, targetStatus: string) => {
    e.preventDefault();
    const appId = e.dataTransfer.getData('text/plain');
    if (appId) {
      patchMut.mutate({ id: appId, payload: { status: targetStatus } });
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <Kanban className="h-6 w-6 text-indigo-600" /> Application Tracker
          </h1>
          <p className="text-sm text-slate-600 dark:text-slate-400">
            Drag and drop applications across stages or update notes and interview dates.
          </p>
        </div>
        <div className="flex flex-wrap gap-2 text-xs">
          <Badge variant="indigo">Total: {apps.length}</Badge>
          <Badge variant="success">
            Interviews: {apps.filter((a) => a.status === 'Interview').length}
          </Badge>
          <Badge variant="warning">
            Applied: {apps.filter((a) => a.status === 'Applied').length}
          </Badge>
        </div>
      </div>

      {editingApp && (
        <Card className="space-y-4 border-indigo-300 dark:border-indigo-700">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold">
              Update: {editingApp.job.title} at {editingApp.job.company}
            </h2>
            <Button variant="ghost" size="sm" onClick={() => setEditingApp(null)}>
              Close
            </Button>
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-medium">Notes</label>
              <Input value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="Recruiter contact, OA link, prep notes..." />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium">Interview Date</label>
              <Input
                type="datetime-local"
                value={interviewAt}
                onChange={(e) => setInterviewAt(e.target.value)}
              />
            </div>
          </div>
          <Button
            size="sm"
            onClick={() =>
              patchMut.mutate({
                id: editingApp.id,
                payload: {
                  notes,
                  interview_at: interviewAt ? new Date(interviewAt).toISOString() : null,
                },
              })
            }
          >
            Save Changes
          </Button>
        </Card>
      )}

      {/* Kanban Columns */}
      <div className="grid gap-4 overflow-x-auto pb-4 grid-cols-1 md:grid-cols-3 lg:grid-cols-7">
        {COLUMNS.map((col) => {
          const colApps = apps.filter((a) => a.status === col);
          return (
            <div
              key={col}
              onDragOver={(e) => e.preventDefault()}
              onDrop={(e) => handleDrop(e, col)}
              className="min-h-[320px] rounded-xl border border-slate-200 bg-slate-100/60 p-3 space-y-3 dark:border-slate-800 dark:bg-slate-900/60"
            >
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold uppercase tracking-wider text-slate-600 dark:text-slate-300">
                  {col}
                </span>
                <Badge>{colApps.length}</Badge>
              </div>

              {colApps.map((app) => (
                <div
                  key={app.id}
                  draggable
                  onDragStart={(e) => handleDragStart(e, app.id)}
                  className="rounded-lg border border-slate-200 bg-white p-3 shadow-xs space-y-2 cursor-grab active:cursor-grabbing dark:border-slate-700 dark:bg-slate-800"
                >
                  <Link
                    to={`/app/jobs/${app.job_id}`}
                    className="block text-xs font-semibold hover:text-indigo-600"
                  >
                    {app.job.title}
                  </Link>
                  <p className="text-[11px] text-slate-500 truncate">{app.job.company}</p>
                  {app.interview_at && (
                    <p className="flex items-center gap-1 text-[11px] text-indigo-600">
                      <Calendar className="h-3 w-3" />
                      {new Date(app.interview_at).toLocaleDateString()}
                    </p>
                  )}
                  <select
                    value={app.status}
                    onChange={(e) =>
                      patchMut.mutate({ id: app.id, payload: { status: e.target.value } })
                    }
                    className="w-full rounded border border-slate-200 bg-slate-50 px-1.5 py-1 text-[11px] dark:border-slate-600 dark:bg-slate-900"
                  >
                    {COLUMNS.map((st) => (
                      <option key={st} value={st}>
                        {st}
                      </option>
                    ))}
                  </select>
                  <div className="flex items-center justify-between pt-1">
                    <button
                      type="button"
                      onClick={() => {
                        setEditingApp(app);
                        setNotes(app.notes || '');
                        setInterviewAt(app.interview_at ? app.interview_at.slice(0, 16) : '');
                      }}
                      className="text-[11px] text-indigo-600 hover:underline cursor-pointer"
                    >
                      Notes
                    </button>
                    <button
                      type="button"
                      onClick={() => deleteMut.mutate(app.id)}
                      className="text-slate-400 hover:text-rose-600 cursor-pointer"
                    >
                      <Trash2 className="h-3 w-3" />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          );
        })}
      </div>
    </div>
  );
}
