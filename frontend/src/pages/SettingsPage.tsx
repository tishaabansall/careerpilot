import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { BarChart3, Brain, Download, Play, Settings, Trash2 } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { Badge, Button, Card, Input } from '@/components/ui';
import { useAuth } from '@/context/AuthContext';
import { apiRequest } from '@/services/api';
import type { EvaluationRun, MemoryItem, Preferences } from '@/types';

export function SettingsPage() {
  const { darkMode, toggleDarkMode, logout } = useAuth();
  const navigate = useNavigate();
  const qc = useQueryClient();

  const prefsQ = useQuery({
    queryKey: ['preferences'],
    queryFn: () => apiRequest<Preferences>('/preferences'),
  });

  const memQ = useQuery({
    queryKey: ['memories'],
    queryFn: () => apiRequest<MemoryItem[]>('/memory'),
  });

  const evalQ = useQuery({
    queryKey: ['evaluation-metrics'],
    queryFn: () => apiRequest<EvaluationRun[]>('/evaluation/metrics'),
  });

  const [rolesInput, setRolesInput] = useState<string | null>(null);
  const [locsInput, setLocsInput] = useState<string | null>(null);
  const [minCompInput, setMinCompInput] = useState<string | null>(null);
  const [newMemKey, setNewMemKey] = useState('');
  const [newMemContent, setNewMemContent] = useState('');

  const updatePrefsMut = useMutation({
    mutationFn: (payload: Record<string, unknown>) =>
      apiRequest('/preferences', { method: 'PUT', body: JSON.stringify(payload) }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['preferences'] });
      void qc.invalidateQueries({ queryKey: ['memories'] });
      setRolesInput(null);
      setLocsInput(null);
      setMinCompInput(null);
    },
  });

  const addMemMut = useMutation({
    mutationFn: () =>
      apiRequest('/memory', {
        method: 'POST',
        body: JSON.stringify({
          category: 'explicit_preference',
          memory_key: newMemKey.trim() || 'custom_note',
          content: newMemContent.trim(),
        }),
      }),
    onSuccess: () => {
      setNewMemKey('');
      setNewMemContent('');
      void qc.invalidateQueries({ queryKey: ['memories'] });
    },
  });

  const delMemMut = useMutation({
    mutationFn: (id: string) => apiRequest(`/memory/${id}`, { method: 'DELETE' }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['memories'] }),
  });

  const runEvalMut = useMutation({
    mutationFn: () => apiRequest<EvaluationRun>('/evaluation/run', { method: 'POST' }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['evaluation-metrics'] }),
  });

  const handleExport = async () => {
    const data = await apiRequest<Record<string, unknown>>('/account/export');
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'careerpilot_user_export.json';
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleDeleteAccount = async () => {
    if (!window.confirm('Permanently delete your CareerPilot account and all stored memory?')) return;
    await apiRequest('/account', { method: 'DELETE' });
    await logout();
    navigate('/');
  };

  const prefs = prefsQ.data;
  const latestEval = evalQ.data?.[0];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
          <Settings className="h-6 w-6 text-indigo-600" /> Settings, Persistent Memory & Evaluation
        </h1>
        <p className="text-sm text-slate-600 dark:text-slate-400">
          Manage your explicit career preferences, inspect or delete stored memory, and run live retrieval benchmarks.
        </p>
      </div>

      {/* Career Preferences */}
      {prefs && (
        <Card className="space-y-4">
          <h2 className="text-base font-semibold">Career Preferences</h2>
          <div className="grid gap-4 md:grid-cols-3 text-xs">
            <div>
              <label className="mb-1 block font-medium">Preferred Roles (CSV)</label>
              <Input
                value={rolesInput ?? prefs.preferred_roles.join(', ')}
                onChange={(e) => setRolesInput(e.target.value)}
              />
            </div>
            <div>
              <label className="mb-1 block font-medium">Preferred Locations (CSV)</label>
              <Input
                value={locsInput ?? prefs.preferred_locations.join(', ')}
                onChange={(e) => setLocsInput(e.target.value)}
              />
            </div>
            <div>
              <label className="mb-1 block font-medium">Minimum Compensation ({prefs.compensation_currency})</label>
              <Input
                type="number"
                value={minCompInput ?? String(prefs.min_compensation ?? '')}
                onChange={(e) => setMinCompInput(e.target.value)}
              />
            </div>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <label className="flex items-center gap-2 text-xs cursor-pointer">
              <input
                type="checkbox"
                checked={prefs.exclude_unpaid}
                onChange={(e) => updatePrefsMut.mutate({ exclude_unpaid: e.target.checked })}
              />
              Exclude unpaid internships from search & recommendations
            </label>
            <Button
              size="sm"
              onClick={() =>
                updatePrefsMut.mutate({
                  preferred_roles: (rolesInput ?? prefs.preferred_roles.join(', '))
                    .split(',')
                    .map((s) => s.trim())
                    .filter(Boolean),
                  preferred_locations: (locsInput ?? prefs.preferred_locations.join(', '))
                    .split(',')
                    .map((s) => s.trim())
                    .filter(Boolean),
                  min_compensation: (minCompInput ?? String(prefs.min_compensation ?? ''))
                    ? Number(minCompInput ?? prefs.min_compensation)
                    : null,
                })
              }
            >
              Save Preferences
            </Button>
          </div>
        </Card>
      )}

      {/* Persistent Memory */}
      <Card className="space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-semibold flex items-center gap-2">
            <Brain className="h-4 w-4 text-indigo-600" /> Persistent Memory ({memQ.data?.length ?? 0})
          </h2>
        </div>

        <div className="flex flex-wrap gap-2">
          <Input
            value={newMemKey}
            onChange={(e) => setNewMemKey(e.target.value)}
            placeholder="Memory key (e.g. target_domain)"
            className="max-w-xs"
          />
          <Input
            value={newMemContent}
            onChange={(e) => setNewMemContent(e.target.value)}
            placeholder="Explicit preference or career fact..."
            className="flex-1 min-w-[240px]"
          />
          <Button
            size="sm"
            disabled={!newMemContent.trim()}
            onClick={() => addMemMut.mutate()}
          >
            Save Memory
          </Button>
        </div>

        <div className="space-y-2">
          {memQ.data?.map((m) => (
            <div
              key={m.id}
              className="flex items-center justify-between gap-3 rounded-lg border border-slate-200 px-3 py-2 text-xs dark:border-slate-800"
            >
              <div>
                <div className="flex items-center gap-2">
                  <Badge variant={m.is_explicit ? 'indigo' : 'default'}>{m.category}</Badge>
                  <span className="font-semibold">{m.memory_key}</span>
                  <span className="text-slate-400">({m.source})</span>
                </div>
                <p className="mt-1 text-slate-600 dark:text-slate-300">{m.content}</p>
              </div>
              <Button size="sm" variant="ghost" onClick={() => delMemMut.mutate(m.id)}>
                <Trash2 className="h-3.5 w-3.5 text-rose-500" />
              </Button>
            </div>
          ))}
        </div>
      </Card>

      {/* Live Evaluation Benchmark Dashboard */}
      <Card className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-semibold flex items-center gap-2">
              <BarChart3 className="h-4 w-4 text-indigo-600" /> Evaluation & Benchmark Metrics
            </h2>
            <p className="text-xs text-slate-500">
              Real metrics computed by running labeled retrieval, ranking, resume, and agent evaluations against the live database.
            </p>
          </div>
          <Button size="sm" onClick={() => runEvalMut.mutate()} disabled={runEvalMut.isPending}>
            <Play className="h-3.5 w-3.5" /> {runEvalMut.isPending ? 'Running Suite...' : 'Run Benchmark Suite'}
          </Button>
        </div>

        {latestEval ? (
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4 text-xs">
            {[
              ['Precision@5', latestEval.metrics.precision_at_k],
              ['Recall@5', latestEval.metrics.recall_at_k],
              ['MRR', latestEval.metrics.mrr],
              ['NDCG@5', latestEval.metrics.ndcg_at_k],
              ['Avg Search Latency (ms)', latestEval.metrics.avg_search_latency_ms],
              ['Resume Skill Precision', latestEval.metrics.resume_skill_precision],
              ['Agent Tool Accuracy', latestEval.metrics.agent_tool_selection_accuracy],
              ['Diversity Ratio', latestEval.metrics.diversity_ratio],
            ].map(([label, val]) => (
              <div key={String(label)} className="rounded-lg border border-slate-200 p-3 dark:border-slate-800">
                <p className="text-slate-500">{label}</p>
                <p className="mt-1 text-lg font-bold">{val ?? 0}</p>
              </div>
            ))}
          </div>
        ) : (
          <p className="text-xs text-slate-500">No evaluation runs recorded yet. Click "Run Benchmark Suite" to compute real metrics.</p>
        )}
      </Card>

      {/* Theme, Data Export & Privacy */}
      <Card className="flex flex-wrap items-center justify-between gap-4">
        <div className="space-y-1">
          <h2 className="text-sm font-semibold">Theme & Privacy Controls</h2>
          <p className="text-xs text-slate-500">Export your data as JSON or delete your account permanently.</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" size="sm" onClick={toggleDarkMode}>
            Theme: {darkMode ? 'Dark' : 'Light'}
          </Button>
          <Button variant="secondary" size="sm" onClick={handleExport}>
            <Download className="h-3.5 w-3.5" /> Export Data
          </Button>
          <Button variant="danger" size="sm" onClick={handleDeleteAccount}>
            Delete Account
          </Button>
        </div>
      </Card>
    </div>
  );
}
