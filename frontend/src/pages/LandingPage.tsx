import { ArrowRight, Bot, CheckCircle2, Compass, Layers, ShieldCheck, Sparkles, Target } from 'lucide-react';
import { Link } from 'react-router-dom';
import { Badge, Button, Card } from '@/components/ui';

export function LandingPage() {
  return (
    <div className="min-h-screen bg-white text-slate-900 dark:bg-slate-950 dark:text-slate-100">
      {/* Header */}
      <header className="border-b border-slate-200 bg-white/80 backdrop-blur-md dark:border-slate-800 dark:bg-slate-950/80 sticky top-0 z-20">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 sm:px-6">
          <div className="flex items-center gap-2 font-semibold text-lg">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-600 text-white">
              <Sparkles className="h-4 w-4" />
            </div>
            <span>CareerPilot AI</span>
          </div>
          <div className="flex items-center gap-3">
            <Link to="/auth?mode=login">
              <Button variant="ghost">Sign In</Button>
            </Link>
            <Link to="/auth?mode=register">
              <Button>Get Started</Button>
            </Link>
          </div>
        </div>
      </header>

      {/* Hero */}
      <section className="mx-auto max-w-6xl px-4 py-20 sm:px-6 lg:py-28">
        <div className="mx-auto max-w-3xl text-center space-y-6">
          <Badge variant="indigo">Hybrid Semantic Retrieval · LangGraph Agent · Persistent Memory</Badge>
          <h1 className="text-4xl font-bold tracking-tight text-slate-900 dark:text-white sm:text-5xl">
            Your Career, Intelligently Matched.
          </h1>
          <p className="text-lg leading-relaxed text-slate-600 dark:text-slate-300">
            An AI-powered career assistant that understands your skills, discovers opportunities,
            and helps you get application-ready.
          </p>
          <div className="flex flex-wrap items-center justify-center gap-3 pt-2">
            <Link to="/auth?mode=register">
              <Button size="lg">
                Get Started <ArrowRight className="h-4 w-4" />
              </Button>
            </Link>
            <a href="#features">
              <Button size="lg" variant="secondary">
                Explore Features
              </Button>
            </a>
          </div>
        </div>

        {/* Example Recommendation Preview */}
        <div className="mt-16 mx-auto max-w-4xl">
          <Card className="border-slate-200/80 bg-slate-50/70 p-6 dark:border-slate-800 dark:bg-slate-900/70">
            <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-200 pb-4 dark:border-slate-800">
              <div>
                <p className="text-xs font-medium uppercase tracking-wider text-indigo-600 dark:text-indigo-400">
                  Explainable Recommendation Preview
                </p>
                <h3 className="mt-1 text-lg font-semibold">AI Engineering Intern · Apex Neural Labs</h3>
                <p className="text-xs text-slate-500">Bangalore, India (Hybrid) · ₹50,000–60,000/month</p>
              </div>
              <Badge variant="success" className="text-sm px-3 py-1">89.4% Match</Badge>
            </div>
            <div className="mt-4 grid gap-4 md:grid-cols-2">
              <div className="space-y-2">
                <p className="text-xs font-semibold text-slate-700 dark:text-slate-200">Why this job matches you</p>
                <ul className="space-y-1.5 text-xs text-slate-600 dark:text-slate-300">
                  <li className="flex items-start gap-2">
                    <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600 mt-0.5 shrink-0" />
                    Strong alignment in Python, FastAPI, RAG, and SQL.
                  </li>
                  <li className="flex items-start gap-2">
                    <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600 mt-0.5 shrink-0" />
                    Internship experience level and Bangalore hybrid preference match.
                  </li>
                </ul>
              </div>
              <div className="space-y-2">
                <p className="text-xs font-semibold text-slate-700 dark:text-slate-200">Deterministic Score Breakdown</p>
                <div className="grid grid-cols-2 gap-2 text-xs">
                  <div className="rounded-lg bg-white p-2 border border-slate-200 dark:bg-slate-800 dark:border-slate-700">Skills Match: <strong>92%</strong></div>
                  <div className="rounded-lg bg-white p-2 border border-slate-200 dark:bg-slate-800 dark:border-slate-700">Semantic Fit: <strong>86%</strong></div>
                  <div className="rounded-lg bg-white p-2 border border-slate-200 dark:bg-slate-800 dark:border-slate-700">Experience: <strong>95%</strong></div>
                  <div className="rounded-lg bg-white p-2 border border-slate-200 dark:bg-slate-800 dark:border-slate-700">Location: <strong>100%</strong></div>
                </div>
              </div>
            </div>
          </Card>
        </div>
      </section>

      {/* How It Works */}
      <section id="features" className="border-t border-slate-200 bg-slate-50/50 py-20 dark:border-slate-800 dark:bg-slate-900/30">
        <div className="mx-auto max-w-6xl px-4 sm:px-6">
          <div className="text-center max-w-2xl mx-auto mb-12">
            <h2 className="text-2xl font-bold sm:text-3xl">Built on Real Retrieval, Ranking & Agent Tools</h2>
            <p className="mt-2 text-sm text-slate-600 dark:text-slate-400">
              Every recommendation is backed by pgvector embeddings, BM25 fusion, deterministic scoring, and structured memory.
            </p>
          </div>
          <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-4">
            <Card>
              <Compass className="h-6 w-6 text-indigo-600 mb-3" />
              <h3 className="font-semibold text-sm">Hybrid Semantic Search</h3>
              <p className="mt-1.5 text-xs text-slate-600 dark:text-slate-400 leading-relaxed">
                Combines dense vector cosine similarity with BM25 lexical matching, RRF fusion, and cross-reranking across 5,000+ jobs.
              </p>
            </Card>
            <Card>
              <Bot className="h-6 w-6 text-indigo-600 mb-3" />
              <h3 className="font-semibold text-sm">LangGraph Career Agent</h3>
              <p className="mt-1.5 text-xs text-slate-600 dark:text-slate-400 leading-relaxed">
                Autonomous tool-calling agent that queries your profile, compares opportunities, updates preferences, and explains every match.
              </p>
            </Card>
            <Card>
              <Target className="h-6 w-6 text-indigo-600 mb-3" />
              <h3 className="font-semibold text-sm">Skill Gap & Roadmaps</h3>
              <p className="mt-1.5 text-xs text-slate-600 dark:text-slate-400 leading-relaxed">
                Identifies missing required skills, estimates learning effort, and generates trackable project-based learning milestones.
              </p>
            </Card>
            <Card>
              <ShieldCheck className="h-6 w-6 text-indigo-600 mb-3" />
              <h3 className="font-semibold text-sm">Zero-Hallucination Integrity</h3>
              <p className="mt-1.5 text-xs text-slate-600 dark:text-slate-400 leading-relaxed">
                Distinguishes explicit vs. inferred resume skills, never fabricates qualifications, and tracks evaluation metrics openly.
              </p>
            </Card>
          </div>
        </div>
      </section>

      {/* CTA */}
      <section className="py-16 px-4 text-center">
        <div className="mx-auto max-w-2xl space-y-4">
          <Layers className="h-8 w-8 text-indigo-600 mx-auto" />
          <h2 className="text-2xl font-bold">Ready to navigate your next role with precision?</h2>
          <p className="text-sm text-slate-600 dark:text-slate-400">
            Upload your PDF resume, configure career preferences, and let CareerPilot AI guide your search.
          </p>
          <Link to="/auth?mode=register" className="inline-block pt-2">
            <Button size="lg">Create Your Free Profile</Button>
          </Link>
        </div>
      </section>

      {/* Footer */}
      <footer className="border-t border-slate-200 py-8 text-center text-xs text-slate-500 dark:border-slate-800">
        <p>CareerPilot AI · Intelligent Career Recommendation Platform</p>
      </footer>
    </div>
  );
}
