import { Bookmark, BookmarkCheck, Building2, Calendar, ExternalLink, MapPin } from 'lucide-react';
import { Link } from 'react-router-dom';
import { Badge, Button, Card, formatCompensation } from '@/components/ui';
import type { JobRecommendation } from '@/types';

interface JobCardProps {
  recommendation: JobRecommendation;
  onToggleSave?: (jobId: string, isSaved: boolean) => void;
  compact?: boolean;
}

export function JobCard({ recommendation, onToggleSave, compact = false }: JobCardProps) {
  const { job, scores, matching_skills, missing_required_skills, why_matches, is_saved } =
    recommendation;

  const scoreVariant =
    scores.overall_score >= 75 ? 'success' : scores.overall_score >= 55 ? 'indigo' : 'warning';

  return (
    <Card className="flex flex-col justify-between gap-4 hover:border-slate-300 dark:hover:border-slate-700">
      <div className="space-y-3">
        <div className="flex items-start justify-between gap-3">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <Link
                to={`/app/jobs/${job.id}`}
                className="text-base font-semibold text-slate-900 hover:text-indigo-600 dark:text-slate-100 dark:hover:text-indigo-400"
              >
                {job.title}
              </Link>
              <Badge variant={scoreVariant}>{scores.overall_score}% Match</Badge>
              {job.is_synthetic && <Badge variant="default">Benchmark Dataset</Badge>}
            </div>
            <div className="mt-1 flex flex-wrap items-center gap-3 text-xs text-slate-500 dark:text-slate-400">
              <span className="inline-flex items-center gap-1">
                <Building2 className="h-3.5 w-3.5" />
                {job.company}
              </span>
              <span className="inline-flex items-center gap-1">
                <MapPin className="h-3.5 w-3.5" />
                {job.location} ({job.work_mode})
              </span>
              <span className="inline-flex items-center gap-1">
                <Calendar className="h-3.5 w-3.5" />
                {new Date(job.posted_at).toLocaleDateString()}
              </span>
            </div>
          </div>

          {onToggleSave && (
            <Button
              variant="ghost"
              size="sm"
              aria-label={is_saved ? 'Remove saved job' : 'Save job'}
              onClick={() => onToggleSave(job.id, is_saved)}
            >
              {is_saved ? (
                <BookmarkCheck className="h-4 w-4 text-indigo-600" />
              ) : (
                <Bookmark className="h-4 w-4" />
              )}
            </Button>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <Badge variant="default">{job.job_type}</Badge>
          <Badge variant="default">{job.experience_level}</Badge>
          <Badge variant="default">
            {formatCompensation(
              job.compensation_min,
              job.compensation_max,
              job.compensation_currency,
              job.compensation_period,
              job.is_unpaid
            )}
          </Badge>
        </div>

        {!compact && why_matches.length > 0 && (
          <p className="text-xs leading-relaxed text-slate-600 dark:text-slate-300">
            {why_matches[0]}
          </p>
        )}

        <div className="flex flex-wrap gap-1.5">
          {matching_skills.slice(0, 4).map((skill) => (
            <Badge key={skill} variant="success">
              ✓ {skill}
            </Badge>
          ))}
          {missing_required_skills.slice(0, 3).map((skill) => (
            <Badge key={skill} variant="warning">
              Gap: {skill}
            </Badge>
          ))}
        </div>
      </div>

      <div className="flex items-center justify-between border-t border-slate-100 pt-3 dark:border-slate-800">
        <span className="text-xs text-slate-500 dark:text-slate-400">
          Skills {scores.skills_match}% · Semantic {scores.semantic_relevance}%
        </span>
        <Link to={`/app/jobs/${job.id}`}>
          <Button variant="secondary" size="sm">
            View Details <ExternalLink className="h-3.5 w-3.5" />
          </Button>
        </Link>
      </div>
    </Card>
  );
}
