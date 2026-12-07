import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Bot, CheckCircle2, Cpu, MessageSquarePlus, Send, Wrench } from 'lucide-react';
import { JobCard } from '@/components/JobCard';
import { Badge, Button, Card, Input } from '@/components/ui';
import { apiRequest } from '@/services/api';
import type { AgentChatResponse, ConversationSummary, MessageItem } from '@/types';

const STARTER_PROMPTS = [
  'Find AI internships matching my profile.',
  'Find AI engineering internships in Bangalore with a stipend above ₹40,000.',
  'Compare the best three jobs for me.',
  'Which skills should I learn next?',
  "Remember that I don't want unpaid internships.",
];

export function AssistantPage() {
  const qc = useQueryClient();
  const [activeConvId, setActiveConvId] = useState<string | null>(null);
  const [input, setInput] = useState('');

  const convsQ = useQuery({
    queryKey: ['conversations'],
    queryFn: () => apiRequest<ConversationSummary[]>('/agent/conversations'),
  });

  const convDetailQ = useQuery({
    queryKey: ['conversation', activeConvId],
    queryFn: () =>
      apiRequest<{ id: string; title: string; messages: MessageItem[] }>(
        `/agent/conversations/${activeConvId}`
      ),
    enabled: Boolean(activeConvId),
  });

  const sendMut = useMutation({
    mutationFn: (message: string) =>
      apiRequest<AgentChatResponse>('/agent/chat', {
        method: 'POST',
        body: JSON.stringify({ message, conversation_id: activeConvId }),
      }),
    onSuccess: (res) => {
      setActiveConvId(res.conversation_id);
      void qc.invalidateQueries({ queryKey: ['conversations'] });
      void qc.invalidateQueries({ queryKey: ['conversation', res.conversation_id] });
    },
  });

  const saveJobMut = useMutation({
    mutationFn: ({ jobId, isSaved }: { jobId: string; isSaved: boolean }) =>
      isSaved
        ? apiRequest(`/saved-jobs/${jobId}`, { method: 'DELETE' })
        : apiRequest('/saved-jobs', { method: 'POST', body: JSON.stringify({ job_id: jobId }) }),
  });

  const handleSend = (text: string) => {
    const trimmed = text.trim();
    if (!trimmed || sendMut.isPending) return;
    setInput('');
    sendMut.mutate(trimmed);
  };

  const messages = convDetailQ.data?.messages || [];

  return (
    <div className="grid gap-6 lg:grid-cols-4 h-[calc(100vh-8.5rem)]">
      {/* Conversation History Sidebar */}
      <Card className="flex flex-col gap-3 overflow-hidden">
        <Button
          variant="secondary"
          size="sm"
          className="w-full justify-start"
          onClick={() => setActiveConvId(null)}
        >
          <MessageSquarePlus className="h-4 w-4" /> New Conversation
        </Button>

        <div className="flex-1 space-y-1 overflow-y-auto">
          <p className="px-2 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
            History
          </p>
          {convsQ.data?.map((c) => (
            <button
              key={c.id}
              onClick={() => setActiveConvId(c.id)}
              className={`w-full rounded-lg px-3 py-2 text-left text-xs transition-colors truncate cursor-pointer ${
                activeConvId === c.id
                  ? 'bg-slate-900 text-white dark:bg-indigo-600'
                  : 'text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800'
              }`}
            >
              {c.title}
            </button>
          ))}
        </div>
      </Card>

      {/* Chat Workspace */}
      <Card className="lg:col-span-3 flex flex-col overflow-hidden p-0">
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3 dark:border-slate-800">
          <div className="flex items-center gap-2">
            <Bot className="h-5 w-5 text-indigo-600" />
            <div>
              <h1 className="text-sm font-semibold">CareerPilot LangGraph Agent</h1>
              <p className="text-[11px] text-slate-500">
                Real tool-calling over your profile, memory, hybrid job search, and roadmaps
              </p>
            </div>
          </div>
          {sendMut.data && (
            <Badge variant="default">
              Mode: {sendMut.data.provider_mode} · {sendMut.data.latency_ms}ms
            </Badge>
          )}
        </div>

        {/* Messages */}
        <div className="flex-1 overflow-y-auto p-5 space-y-5">
          {messages.length === 0 && !sendMut.isPending ? (
            <div className="mx-auto max-w-xl py-10 text-center space-y-4">
              <Cpu className="h-10 w-10 text-indigo-600 mx-auto" />
              <h2 className="text-lg font-semibold">Ask your AI Career Advisor</h2>
              <p className="text-xs text-slate-500">
                I retrieve your profile, run hybrid search across indexed opportunities, remember your preferences, and explain match scores.
              </p>
              <div className="flex flex-wrap justify-center gap-2 pt-2">
                {STARTER_PROMPTS.map((p) => (
                  <button
                    key={p}
                    onClick={() => handleSend(p)}
                    className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs text-slate-700 hover:border-indigo-400 hover:bg-indigo-50/40 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 cursor-pointer text-left"
                  >
                    {p}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            messages.map((m) => (
              <div
                key={m.id}
                className={`flex flex-col gap-2 ${
                  m.role === 'user' ? 'items-end' : 'items-start'
                }`}
              >
                {/* Real Tool Activities */}
                {m.role === 'assistant' && m.tool_calls && m.tool_calls.length > 0 && (
                  <div className="flex flex-wrap gap-1.5">
                    {m.tool_calls.map((tc, idx) => (
                      <Badge key={idx} variant={tc.status === 'success' ? 'indigo' : 'danger'}>
                        <Wrench className="h-3 w-3 mr-1" />
                        {tc.label} ({tc.latency_ms}ms)
                      </Badge>
                    ))}
                  </div>
                )}

                <div
                  className={`max-w-3xl rounded-xl px-4 py-3 text-sm whitespace-pre-wrap leading-relaxed ${
                    m.role === 'user'
                      ? 'bg-slate-900 text-white dark:bg-indigo-600'
                      : 'border border-slate-200 bg-slate-50 text-slate-800 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-200'
                  }`}
                >
                  {m.content}
                </div>

                {/* Interactive Job Recommendation Cards inside Chat */}
                {m.role === 'assistant' && m.recommended_jobs && m.recommended_jobs.length > 0 && (
                  <div className="grid w-full gap-3 pt-1 md:grid-cols-2">
                    {m.recommended_jobs.slice(0, 4).map((rec) => (
                      <JobCard
                        key={rec.job.id}
                        recommendation={rec}
                        compact
                        onToggleSave={(jobId, isSaved) => saveJobMut.mutate({ jobId, isSaved })}
                      />
                    ))}
                  </div>
                )}
              </div>
            ))
          )}

          {sendMut.isPending && (
            <div className="flex items-center gap-2 text-xs text-slate-500">
              <CheckCircle2 className="h-4 w-4 animate-pulse text-indigo-600" />
              Running LangGraph tools (profile retrieval, hybrid search, ranking)...
            </div>
          )}
          {sendMut.isError && (
            <div className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-700">
              {(sendMut.error as Error).message}
            </div>
          )}
        </div>

        {/* Input */}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            handleSend(input);
          }}
          className="flex items-center gap-2 border-t border-slate-200 p-4 dark:border-slate-800"
        >
          <Input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask for job matches, compare roles, analyze skill gaps, or update preferences..."
          />
          <Button type="submit" disabled={sendMut.isPending || !input.trim()}>
            <Send className="h-4 w-4" /> Send
          </Button>
        </form>
      </Card>
    </div>
  );
}
