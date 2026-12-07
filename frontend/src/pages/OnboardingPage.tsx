import { useState } from 'react';
import { ArrowLeft, ArrowRight, Check, Upload } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { Badge, Button, Card, Input } from '@/components/ui';
import { useAuth } from '@/context/AuthContext';
import { apiRequest } from '@/services/api';

const STEPS = [
  'Basic Info',
  'Education & Experience',
  'Skills',
  'Career Interests',
  'Job Preferences',
  'Resume Upload',
];

export function OnboardingPage() {
  const { user, refreshUser } = useAuth();
  const navigate = useNavigate();
  const [step, setStep] = useState(0);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [fullName, setFullName] = useState(user?.full_name || '');
  const [currentStatus, setCurrentStatus] = useState('Undergraduate Student');
  const [degree, setDegree] = useState('');
  const [fieldOfStudy, setFieldOfStudy] = useState('');
  const [university, setUniversity] = useState('');
  const [graduationYear, setGraduationYear] = useState('2027');
  const [experienceYears, setExperienceYears] = useState('0');
  const [experienceLevel, setExperienceLevel] = useState('Internship');

  const [skillsText, setSkillsText] = useState('Python, SQL, FastAPI');
  const [preferredRolesText, setPreferredRolesText] = useState('AI Engineer, Backend Engineer');
  const [careerInterestsText, setCareerInterestsText] = useState('LLM Engineering, Semantic Search');
  const [preferredIndustriesText, setPreferredIndustriesText] = useState('Artificial Intelligence, Cloud & SaaS');

  const [preferredLocationsText, setPreferredLocationsText] = useState('Bangalore, Remote');
  const [workArrangements, setWorkArrangements] = useState<string[]>(['Hybrid', 'Remote']);
  const [jobTypes, setJobTypes] = useState<string[]>(['Internship']);
  const [minComp, setMinComp] = useState('30000');

  const [resumeFile, setResumeFile] = useState<File | null>(null);

  const toggleItem = (list: string[], setList: (v: string[]) => void, val: string) => {
    setList(list.includes(val) ? list.filter((x) => x !== val) : [...list, val]);
  };

  const splitCsv = (val: string) =>
    val
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean);

  const handleFinish = async () => {
    setSaving(true);
    setError(null);
    try {
      await apiRequest('/auth/onboarding', {
        method: 'POST',
        body: JSON.stringify({
          full_name: fullName || undefined,
          current_status: currentStatus || undefined,
          degree: degree || undefined,
          field_of_study: fieldOfStudy || undefined,
          university: university || undefined,
          graduation_year: graduationYear ? Number(graduationYear) : undefined,
          experience_years: Number(experienceYears) || 0,
          experience_level: experienceLevel,
          skills: splitCsv(skillsText),
          preferred_roles: splitCsv(preferredRolesText),
          career_interests: splitCsv(careerInterestsText),
          preferred_industries: splitCsv(preferredIndustriesText),
          preferred_locations: splitCsv(preferredLocationsText),
          work_arrangements: workArrangements,
          job_types: jobTypes,
          min_compensation: minComp ? Number(minComp) : undefined,
        }),
      });

      if (resumeFile) {
        const fd = new FormData();
        fd.append('file', resumeFile);
        await apiRequest('/resumes/upload?auto_analyze=true', { method: 'POST', body: fd });
      }

      await refreshUser();
      navigate('/app');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save onboarding.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-50 py-10 px-4 dark:bg-slate-950">
      <div className="mx-auto max-w-2xl space-y-6">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-bold">Candidate Onboarding</h1>
            <p className="text-xs text-slate-500">
              Step {step + 1} of {STEPS.length}: {STEPS[step]} (Optional fields can be skipped)
            </p>
          </div>
          <Button variant="ghost" size="sm" onClick={() => navigate('/app')}>
            Skip for now
          </Button>
        </div>

        {/* Progress Bar */}
        <div className="grid grid-cols-6 gap-2">
          {STEPS.map((label, idx) => (
            <div key={label} className="space-y-1">
              <div
                className={`h-1.5 rounded-full transition-colors ${
                  idx <= step ? 'bg-indigo-600' : 'bg-slate-200 dark:bg-slate-800'
                }`}
              />
              <p className="hidden sm:block text-[10px] text-slate-500 truncate">{label}</p>
            </div>
          ))}
        </div>

        {error && (
          <div className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-700">
            {error}
          </div>
        )}

        <Card className="p-6 space-y-5">
          {step === 0 && (
            <div className="space-y-4">
              <div>
                <label className="mb-1 block text-xs font-medium">Full Name</label>
                <Input value={fullName} onChange={(e) => setFullName(e.target.value)} />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium">Current Academic Year or Role</label>
                <Input
                  value={currentStatus}
                  onChange={(e) => setCurrentStatus(e.target.value)}
                  placeholder="e.g., 3rd Year B.Tech Student / Junior Software Engineer"
                />
              </div>
            </div>
          )}

          {step === 1 && (
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs font-medium">Degree</label>
                <Input value={degree} onChange={(e) => setDegree(e.target.value)} placeholder="B.Tech" />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium">Field of Study</label>
                <Input
                  value={fieldOfStudy}
                  onChange={(e) => setFieldOfStudy(e.target.value)}
                  placeholder="Mathematics and Computing"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium">University</label>
                <Input
                  value={university}
                  onChange={(e) => setUniversity(e.target.value)}
                  placeholder="IIT / NIT / State University"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium">Graduation Year</label>
                <Input
                  type="number"
                  value={graduationYear}
                  onChange={(e) => setGraduationYear(e.target.value)}
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium">Years of Experience</label>
                <Input
                  type="number"
                  step="0.5"
                  value={experienceYears}
                  onChange={(e) => setExperienceYears(e.target.value)}
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium">Experience Level</label>
                <select
                  value={experienceLevel}
                  onChange={(e) => setExperienceLevel(e.target.value)}
                  className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-900"
                >
                  <option>Internship</option>
                  <option>Entry Level</option>
                  <option>Junior / Mid</option>
                  <option>Senior</option>
                </select>
              </div>
            </div>
          )}

          {step === 2 && (
            <div className="space-y-3">
              <label className="block text-xs font-medium">Technical Skills (comma-separated)</label>
              <Input
                value={skillsText}
                onChange={(e) => setSkillsText(e.target.value)}
                placeholder="Python, SQL, FastAPI, PyTorch, React"
              />
              <div className="flex flex-wrap gap-1.5 pt-1">
                {splitCsv(skillsText).map((s) => (
                  <Badge key={s} variant="indigo">
                    {s}
                  </Badge>
                ))}
              </div>
            </div>
          )}

          {step === 3 && (
            <div className="space-y-4">
              <div>
                <label className="mb-1 block text-xs font-medium">Preferred Job Roles</label>
                <Input
                  value={preferredRolesText}
                  onChange={(e) => setPreferredRolesText(e.target.value)}
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium">Career Interests</label>
                <Input
                  value={careerInterestsText}
                  onChange={(e) => setCareerInterestsText(e.target.value)}
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium">Preferred Industries</label>
                <Input
                  value={preferredIndustriesText}
                  onChange={(e) => setPreferredIndustriesText(e.target.value)}
                />
              </div>
            </div>
          )}

          {step === 4 && (
            <div className="space-y-4">
              <div>
                <label className="mb-1 block text-xs font-medium">Preferred Locations</label>
                <Input
                  value={preferredLocationsText}
                  onChange={(e) => setPreferredLocationsText(e.target.value)}
                />
              </div>
              <div>
                <label className="mb-1.5 block text-xs font-medium">Work Arrangement</label>
                <div className="flex flex-wrap gap-2">
                  {['Remote', 'Hybrid', 'Onsite'].map((mode) => (
                    <Button
                      key={mode}
                      type="button"
                      size="sm"
                      variant={workArrangements.includes(mode) ? 'primary' : 'secondary'}
                      onClick={() => toggleItem(workArrangements, setWorkArrangements, mode)}
                    >
                      {mode}
                    </Button>
                  ))}
                </div>
              </div>
              <div>
                <label className="mb-1.5 block text-xs font-medium">Job Type</label>
                <div className="flex flex-wrap gap-2">
                  {['Internship', 'Full-time', 'Contract'].map((jt) => (
                    <Button
                      key={jt}
                      type="button"
                      size="sm"
                      variant={jobTypes.includes(jt) ? 'primary' : 'secondary'}
                      onClick={() => toggleItem(jobTypes, setJobTypes, jt)}
                    >
                      {jt}
                    </Button>
                  ))}
                </div>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium">Minimum Monthly Stipend / Salary (INR)</label>
                <Input
                  type="number"
                  value={minComp}
                  onChange={(e) => setMinComp(e.target.value)}
                />
              </div>
            </div>
          )}

          {step === 5 && (
            <div className="space-y-4 text-center py-4">
              <Upload className="h-8 w-8 text-indigo-600 mx-auto" />
              <div>
                <h3 className="text-sm font-semibold">Upload Your Resume (PDF, optional)</h3>
                <p className="text-xs text-slate-500 mt-1">
                  CareerPilot AI will extract your skills, education, and projects without fabricating missing facts.
                </p>
              </div>
              <input
                type="file"
                accept=".pdf"
                onChange={(e) => setResumeFile(e.target.files?.[0] || null)}
                className="mx-auto block text-xs"
              />
              {resumeFile && (
                <Badge variant="success">Selected: {resumeFile.name}</Badge>
              )}
            </div>
          )}

          <div className="flex items-center justify-between border-t border-slate-100 pt-4 dark:border-slate-800">
            <Button
              type="button"
              variant="secondary"
              disabled={step === 0}
              onClick={() => setStep((s) => Math.max(s - 1, 0))}
            >
              <ArrowLeft className="h-4 w-4" /> Back
            </Button>

            {step < STEPS.length - 1 ? (
              <Button type="button" onClick={() => setStep((s) => s + 1)}>
                Next <ArrowRight className="h-4 w-4" />
              </Button>
            ) : (
              <Button type="button" onClick={handleFinish} disabled={saving}>
                <Check className="h-4 w-4" /> {saving ? 'Saving Profile...' : 'Complete Setup'}
              </Button>
            )}
          </div>
        </Card>
      </div>
    </div>
  );
}
