import { describe, expect, it, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import { LandingPage } from '@/pages/LandingPage';
import { AuthPage } from '@/pages/AuthPage';
import { JobCard } from '@/components/JobCard';
import { AuthProvider } from '@/context/AuthContext';
import type { JobRecommendation } from '@/types';

describe('CareerPilot Frontend Tests', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    localStorage.clear();
  });

  it('renders LandingPage headline and CTAs', () => {
    render(
      <MemoryRouter>
        <LandingPage />
      </MemoryRouter>
    );
    expect(screen.getByText('Your Career, Intelligently Matched.')).toBeInTheDocument();
    expect(screen.getAllByText('Get Started').length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText('Explore Features')).toBeInTheDocument();
  });

  it('validates AuthPage short password on register', async () => {
    const qc = new QueryClient();
    render(
      <QueryClientProvider client={qc}>
        <AuthProvider>
          <MemoryRouter initialEntries={['/auth?mode=register']}>
            <AuthPage />
          </MemoryRouter>
        </AuthProvider>
      </QueryClientProvider>
    );
    fireEvent.change(screen.getByPlaceholderText('Aarav Sharma'), { target: { value: 'Test User' } });
    fireEvent.change(screen.getByPlaceholderText('you@university.edu'), { target: { value: 'test@example.com' } });
    fireEvent.change(screen.getByPlaceholderText('Minimum 8 characters'), { target: { value: 'short' } });
    fireEvent.click(screen.getByRole('button', { name: 'Create Account' }));

    expect(await screen.findByText('Password must be at least 8 characters.')).toBeInTheDocument();
  });

  it('renders JobCard with deterministic scores, skills, and save callback', () => {
    const mockRec: JobRecommendation = {
      job: {
        id: 'job-1',
        title: 'AI Engineering Intern',
        company: 'Apex Neural Labs (Synthetic)',
        location: 'Bangalore, India',
        work_mode: 'Hybrid',
        job_type: 'Internship',
        experience_level: 'Internship',
        min_experience_years: 0,
        max_experience_years: 1,
        compensation_min: 50000,
        compensation_max: 60000,
        compensation_currency: 'INR',
        compensation_period: 'month',
        is_unpaid: false,
        industry: 'Artificial Intelligence',
        job_family: 'Ai Engineering',
        freshness_status: 'unverified',
        is_synthetic: true,
        source: 'synthetic_benchmark',
        posted_at: '2026-12-01T00:00:00Z',
        required_skills: ['Python', 'RAG'],
        preferred_skills: ['Docker'],
      },
      scores: {
        overall_score: 88.5,
        skills_match: 90,
        semantic_relevance: 85,
        experience_compatibility: 95,
        location_preference: 100,
        role_preference: 100,
        stipend_preference: 100,
      },
      matching_skills: ['Python', 'RAG'],
      missing_required_skills: ['Docker'],
      missing_preferred_skills: [],
      matching_preferences: ['Location'],
      potential_concerns: [],
      why_matches: ['Strong alignment in Python and RAG.'],
      what_could_reduce_chances: [],
      explanation: 'Strong alignment in Python and RAG.',
      retrieval_metadata: {
        dense_score: 0.85,
        sparse_score: 0.8,
        rrf_score: 0.03,
        latency_ms: 12,
      },
      is_saved: false,
    };

    const onSave = vi.fn();
    render(
      <MemoryRouter>
        <JobCard recommendation={mockRec} onToggleSave={onSave} />
      </MemoryRouter>
    );

    expect(screen.getByText('AI Engineering Intern')).toBeInTheDocument();
    expect(screen.getByText('88.5% Match')).toBeInTheDocument();
    expect(screen.getByText('✓ Python')).toBeInTheDocument();
    expect(screen.getByText('Gap: Docker')).toBeInTheDocument();

    fireEvent.click(screen.getByLabelText('Save job'));
    expect(onSave).toHaveBeenCalledWith('job-1', false);
  });
});
