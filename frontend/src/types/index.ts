export interface User {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
  onboarding_completed: boolean;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export interface SkillInput {
  name: string;
  category: string;
  proficiency: string;
  confidence: number;
  is_inferred: boolean;
}

export interface EducationInput {
  degree: string;
  field_of_study?: string | null;
  institution: string;
  graduation_year?: number | null;
  gpa?: string | null;
}

export interface ProjectInput {
  title: string;
  description: string;
  technologies: string[];
  url?: string | null;
}

export interface ExperienceInput {
  title: string;
  company: string;
  duration?: string | null;
  description: string;
  is_internship: boolean;
}

export interface CandidateProfile {
  id: string;
  user_id: string;
  full_name: string;
  headline?: string | null;
  summary?: string | null;
  current_status?: string | null;
  experience_years: number;
  experience_level: string;
  skills: SkillInput[];
  education: EducationInput[];
  projects: ProjectInput[];
  experiences: ExperienceInput[];
  achievements: string[];
  certifications: string[];
  relevant_coursework: string[];
  missing_information: string[];
  extraction_confidence?: number | null;
  completion_percentage: number;
}

export interface Preferences {
  id: string;
  user_id: string;
  preferred_roles: string[];
  preferred_locations: string[];
  work_arrangements: string[];
  job_types: string[];
  min_compensation?: number | null;
  compensation_currency: string;
  preferred_industries: string[];
  career_interests: string[];
  excluded_companies: string[];
  target_skills_to_develop: string[];
  exclude_unpaid: boolean;
  updated_at: string;
}

export interface JobSummary {
  id: string;
  title: string;
  company: string;
  location: string;
  work_mode: string;
  job_type: string;
  experience_level: string;
  min_experience_years: number;
  max_experience_years?: number | null;
  compensation_min?: number | null;
  compensation_max?: number | null;
  compensation_currency: string;
  compensation_period: string;
  is_unpaid: boolean;
  industry: string;
  job_family: string;
  freshness_status: string;
  is_synthetic: boolean;
  source: string;
  posted_at: string;
  required_skills: string[];
  preferred_skills: string[];
}

export interface JobDetail extends JobSummary {
  company_description?: string | null;
  description: string;
  responsibilities: string[];
  required_qualifications: string[];
  preferred_qualifications: string[];
  application_url?: string | null;
  application_deadline?: string | null;
}

export interface ScoreBreakdown {
  overall_score: number;
  skills_match: number;
  semantic_relevance: number;
  experience_compatibility: number;
  location_preference: number;
  role_preference: number;
  stipend_preference: number;
}

export interface RetrievalMetadata {
  dense_score: number;
  dense_rank?: number | null;
  sparse_score: number;
  sparse_rank?: number | null;
  rrf_score: number;
  rerank_score?: number | null;
  latency_ms: number;
}

export interface JobRecommendation {
  job: JobSummary;
  scores: ScoreBreakdown;
  matching_skills: string[];
  missing_required_skills: string[];
  missing_preferred_skills: string[];
  matching_preferences: string[];
  potential_concerns: string[];
  why_matches: string[];
  what_could_reduce_chances: string[];
  explanation: string;
  retrieval_metadata: RetrievalMetadata;
  is_saved: boolean;
}

export interface JobSearchResponse {
  items: JobRecommendation[];
  total: number;
  page: number;
  page_size: number;
  latency_ms: number;
  retrieval_stats: Record<string, unknown>;
}

export interface SavedJobItem {
  id: string;
  job_id: string;
  notes?: string | null;
  created_at: string;
  job: JobSummary;
  match_score?: number | null;
}

export interface ApplicationItem {
  id: string;
  job_id: string;
  status: string;
  applied_at?: string | null;
  interview_at?: string | null;
  follow_up_at?: string | null;
  notes?: string | null;
  prep_checklist: Record<string, unknown>[];
  history: Record<string, unknown>[];
  created_at: string;
  updated_at: string;
  job: JobSummary;
}

export interface ToolActivity {
  tool_name: string;
  label: string;
  status: string;
  latency_ms: number;
  args_summary: Record<string, unknown>;
}

export interface AgentChatResponse {
  conversation_id: string;
  message_id: string;
  reply: string;
  tool_activities: ToolActivity[];
  recommended_jobs: JobRecommendation[];
  memory_updates: string[];
  latency_ms: number;
  provider_mode: string;
}

export interface ConversationSummary {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface MessageItem {
  id: string;
  role: string;
  content: string;
  tool_calls: ToolActivity[];
  recommended_jobs: JobRecommendation[];
  latency_ms?: number | null;
  created_at: string;
}

export interface MemoryItem {
  id: string;
  category: string;
  memory_key: string;
  content: string;
  structured_value?: Record<string, unknown> | null;
  is_explicit: boolean;
  confidence: number;
  source: string;
  created_at: string;
  updated_at: string;
}

export interface SkillGapItem {
  skill_name: string;
  requirement_type: string;
  priority_tier: string;
  importance_score: number;
  estimated_hours: number;
  why_it_matters: string;
  prerequisites: string[];
  practical_exercises: string[];
  project_suggestion: string;
}

export interface SkillGapAnalysisResponse {
  job_id: string;
  job_title: string;
  company: string;
  readiness_score: number;
  matching_skills: string[];
  missing_required: SkillGapItem[];
  missing_preferred: SkillGapItem[];
  roadmap_id?: string | null;
}

export interface MilestoneItem {
  id: string;
  skill_name: string;
  priority_tier: string;
  sequence_order: number;
  why_it_matters: string;
  prerequisites: string[];
  practical_exercises: string[];
  project_suggestion: string;
  estimated_hours: number;
  is_completed: boolean;
  completed_at?: string | null;
}

export interface RoadmapItem {
  id: string;
  job_id?: string | null;
  title: string;
  target_role: string;
  readiness_score: number;
  summary: string;
  created_at: string;
  milestones: MilestoneItem[];
}

export interface EvaluationRun {
  id: string;
  run_type: string;
  dataset_name: string;
  metrics: Record<string, number>;
  details: Record<string, unknown>;
  duration_ms: number;
  created_at: string;
}
