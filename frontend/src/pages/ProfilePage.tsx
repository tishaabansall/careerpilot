import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AlertCircle, FileText, Plus, RefreshCw, Trash2, Upload } from 'lucide-react';
import { Badge, Button, Card, Input } from '@/components/ui';
import { apiRequest } from '@/services/api';
import type { CandidateProfile } from '@/types';

interface ResumeItem {
  id: string;
  filename: string;
  file_size_bytes: number;
  extraction_method: string;
  analysis_status: string;
  created_at: string;
}

export function ProfilePage() {
  const qc = useQueryClient();
  const [newSkill, setNewSkill] = useState('');
  const [summaryDraft, setSummaryDraft] = useState<string | null>(null);
  const [uploadMsg, setUploadMsg] = useState<string | null>(null);

  const profileQ = useQuery({
    queryKey: ['profile'],
    queryFn: () => apiRequest<CandidateProfile>('/profile'),
  });

  const resumesQ = useQuery({
    queryKey: ['resumes'],
    queryFn: () => apiRequest<ResumeItem[]>('/resumes'),
  });

  const updateMut = useMutation({
    mutationFn: (payload: Record<string, unknown>) =>
      apiRequest<CandidateProfile>('/profile', {
        method: 'PUT',
        body: JSON.stringify(payload),
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['profile'] });
      void qc.invalidateQueries({ queryKey: ['dashboard-summary'] });
      setSummaryDraft(null);
    },
  });

  const uploadMut = useMutation({
    mutationFn: async (file: File) => {
      const fd = new FormData();
      fd.append('file', file);
      return apiRequest<ResumeItem>('/resumes/upload?auto_analyze=true', {
        method: 'POST',
        body: fd,
      });
    },
    onSuccess: (res) => {
      setUploadMsg(`Analyzed "${res.filename}" (${res.extraction_method}) and updated profile.`);
      void qc.invalidateQueries({ queryKey: ['profile'] });
      void qc.invalidateQueries({ queryKey: ['resumes'] });
    },
    onError: (err) => setUploadMsg((err as Error).message),
  });

  const reanalyzeMut = useMutation({
    mutationFn: (resumeId: string) =>
      apiRequest(`/resumes/${resumeId}/analyze`, { method: 'POST' }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['profile'] });
      void qc.invalidateQueries({ queryKey: ['resumes'] });
    },
  });

  const profile = profileQ.data;

  const addSkill = () => {
    if (!profile || !newSkill.trim()) return;
    const updated = [
      ...profile.skills,
      { name: newSkill.trim(), category: 'Technical', proficiency: 'Intermediate', confidence: 1.0, is_inferred: false },
    ];
    setNewSkill('');
    updateMut.mutate({ skills: updated });
  };

  const removeSkill = (name: string) => {
    if (!profile) return;
    updateMut.mutate({ skills: profile.skills.filter((s) => s.name !== name) });
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
          <FileText className="h-6 w-6 text-indigo-600" /> Profile & Resume Intelligence
        </h1>
        <p className="text-sm text-slate-600 dark:text-slate-400">
          Upload a PDF resume for structured extraction, review confidence scores, and edit your career profile.
        </p>
      </div>

      {/* Resume Upload Card */}
      <Card className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 className="text-base font-semibold">Resume PDF Upload & Analysis</h2>
            <p className="text-xs text-slate-500">
              PDFs are stored privately and parsed strictly for explicit facts without fabricating missing qualifications.
            </p>
          </div>
          <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg bg-slate-900 px-3.5 py-2 text-xs font-medium text-white hover:bg-slate-800 dark:bg-indigo-600">
            <Upload className="h-4 w-4" />
            {uploadMut.isPending ? 'Analyzing PDF...' : 'Upload PDF Resume'}
            <input
              type="file"
              accept=".pdf"
              className="hidden"
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (file) uploadMut.mutate(file);
              }}
            />
          </label>
        </div>

        {uploadMsg && (
          <div className="rounded-lg border border-indigo-200 bg-indigo-50 p-3 text-xs text-indigo-700 dark:border-indigo-900 dark:bg-indigo-950/50 dark:text-indigo-300">
            {uploadMsg}
          </div>
        )}

        {resumesQ.data && resumesQ.data.length > 0 && (
          <div className="space-y-2">
            {resumesQ.data.map((r) => (
              <div
                key={r.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 px-3 py-2 text-xs dark:border-slate-800"
              >
                <div>
                  <span className="font-medium">{r.filename}</span> ·{' '}
                  <span className="text-slate-500">{(r.file_size_bytes / 1024).toFixed(1)} KB</span> ·{' '}
                  <Badge variant={r.analysis_status === 'completed' ? 'success' : 'warning'}>
                    {r.analysis_status}
                  </Badge>
                </div>
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={() => reanalyzeMut.mutate(r.id)}
                  disabled={reanalyzeMut.isPending}
                >
                  <RefreshCw className="h-3.5 w-3.5" /> Reanalyze
                </Button>
              </div>
            ))}
          </div>
        )}
      </Card>

      {profile && (
        <div className="grid gap-6 lg:grid-cols-3">
          {/* Summary & Missing Info */}
          <Card className="lg:col-span-2 space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold">Candidate Summary</h2>
              {profile.extraction_confidence != null && (
                <Badge variant="indigo">
                  Extraction Confidence: {Math.round(profile.extraction_confidence * 100)}%
                </Badge>
              )}
            </div>

            <textarea
              rows={3}
              value={summaryDraft ?? profile.summary ?? ''}
              onChange={(e) => setSummaryDraft(e.target.value)}
              className="w-full rounded-lg border border-slate-200 bg-white p-3 text-sm dark:border-slate-700 dark:bg-slate-900"
            />
            {summaryDraft !== null && (
              <Button size="sm" onClick={() => updateMut.mutate({ summary: summaryDraft })}>
                Save Summary
              </Button>
            )}

            {/* Skills */}
            <div className="space-y-3 pt-2 border-t border-slate-100 dark:border-slate-800">
              <h3 className="text-sm font-semibold">Technical Skills ({profile.skills.length})</h3>
              <div className="flex gap-2">
                <Input
                  value={newSkill}
                  onChange={(e) => setNewSkill(e.target.value)}
                  placeholder="Add skill (e.g., Docker, LangGraph)..."
                />
                <Button size="sm" onClick={addSkill}>
                  <Plus className="h-4 w-4" /> Add
                </Button>
              </div>
              <div className="flex flex-wrap gap-2">
                {profile.skills.map((s) => (
                  <span
                    key={s.name}
                    className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs dark:border-slate-700 dark:bg-slate-800"
                  >
                    {s.name}
                    <span className="text-[10px] text-slate-400">
                      {Math.round(s.confidence * 100)}%{s.is_inferred ? ' inferred' : ''}
                    </span>
                    <button
                      type="button"
                      onClick={() => removeSkill(s.name)}
                      className="text-slate-400 hover:text-rose-500 cursor-pointer"
                    >
                      <Trash2 className="h-3 w-3" />
                    </button>
                  </span>
                ))}
              </div>
            </div>

            {/* Education & Projects */}
            <div className="grid gap-4 sm:grid-cols-2 pt-2 border-t border-slate-100 dark:border-slate-800">
              <div>
                <h3 className="text-sm font-semibold mb-2">Education</h3>
                {profile.education.length ? (
                  profile.education.map((ed, idx) => (
                    <div key={idx} className="text-xs space-y-0.5 mb-2">
                      <p className="font-medium">
                        {ed.degree} {ed.field_of_study ? `in ${ed.field_of_study}` : ''}
                      </p>
                      <p className="text-slate-500">
                        {ed.institution} {ed.graduation_year ? `(${ed.graduation_year})` : ''}
                      </p>
                    </div>
                  ))
                ) : (
                  <p className="text-xs text-slate-400">No education records yet.</p>
                )}
              </div>

              <div>
                <h3 className="text-sm font-semibold mb-2">Projects ({profile.projects.length})</h3>
                {profile.projects.length ? (
                  profile.projects.map((p, idx) => (
                    <div key={idx} className="text-xs space-y-0.5 mb-2">
                      <p className="font-medium">{p.title}</p>
                      <p className="text-slate-500 line-clamp-2">{p.description}</p>
                    </div>
                  ))
                ) : (
                  <p className="text-xs text-slate-400">No projects extracted yet.</p>
                )}
              </div>
            </div>
          </Card>

          {/* Missing Information Alerts */}
          <Card className="space-y-3 h-fit">
            <h3 className="text-sm font-semibold flex items-center gap-1.5">
              <AlertCircle className="h-4 w-4 text-amber-600" /> Missing Information
            </h3>
            {profile.missing_information.length > 0 ? (
              <ul className="space-y-2 text-xs text-slate-600 dark:text-slate-300 list-disc pl-4">
                {profile.missing_information.map((m) => (
                  <li key={m}>{m}</li>
                ))}
              </ul>
            ) : (
              <p className="text-xs text-emerald-600">All core profile sections detected.</p>
            )}
          </Card>
        </div>
      )}
    </div>
  );
}
