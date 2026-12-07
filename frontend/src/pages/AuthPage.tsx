import { useState } from 'react';
import { Sparkles } from 'lucide-react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { Button, Card, Input } from '@/components/ui';
import { useAuth } from '@/context/AuthContext';
import { apiRequest } from '@/services/api';

type AuthMode = 'login' | 'register' | 'forgot';

export function AuthPage() {
  const [params] = useSearchParams();
  const initialMode = (params.get('mode') as AuthMode) || 'login';
  const [mode, setMode] = useState<AuthMode>(initialMode);
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [fullName, setFullName] = useState('');
  const [resetToken, setResetToken] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [resetRequested, setResetRequested] = useState(false);
  const [info, setInfo] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const { login, register } = useAuth();
  const navigate = useNavigate();

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setInfo(null);
    setSubmitting(true);

    try {
      if (mode === 'login') {
        const user = await login(email, password);
        navigate(user.onboarding_completed ? '/app' : '/onboarding');
      } else if (mode === 'register') {
        if (password.length < 8) {
          throw new Error('Password must be at least 8 characters.');
        }
        await register(email, password, fullName);
        navigate('/onboarding');
      } else {
        if (!resetRequested) {
          const res = await apiRequest<{ message: string; dev_reset_token?: string }>(
            '/auth/password-reset/request',
            { method: 'POST', body: JSON.stringify({ email }) }
          );
          setResetRequested(true);
          setInfo(
            res.dev_reset_token
              ? `${res.message} Dev reset token: ${res.dev_reset_token}`
              : res.message
          );
          if (res.dev_reset_token) setResetToken(res.dev_reset_token);
        } else {
          await apiRequest('/auth/password-reset/confirm', {
            method: 'POST',
            body: JSON.stringify({ email, reset_token: resetToken, new_password: newPassword }),
          });
          setInfo('Password updated! You can now sign in.');
          setMode('login');
          setResetRequested(false);
        }
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Authentication failed.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 p-4 dark:bg-slate-950">
      <div className="w-full max-w-md space-y-6">
        <Link to="/" className="flex items-center justify-center gap-2 font-semibold text-lg">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-600 text-white">
            <Sparkles className="h-4 w-4" />
          </div>
          <span>CareerPilot AI</span>
        </Link>

        <Card className="p-6">
          <h1 className="text-xl font-semibold">
            {mode === 'login'
              ? 'Welcome back'
              : mode === 'register'
              ? 'Create your account'
              : 'Reset your password'}
          </h1>
          <p className="mt-1 text-xs text-slate-500">
            {mode === 'login'
              ? 'Sign in to access your career recommendations and AI assistant.'
              : mode === 'register'
              ? 'Set up your profile in under 2 minutes.'
              : 'Request a reset token and choose a new password.'}
          </p>

          {error && (
            <div className="mt-4 rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-700 dark:border-rose-900 dark:bg-rose-950/60 dark:text-rose-300">
              {error}
            </div>
          )}
          {info && (
            <div className="mt-4 rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950/60 dark:text-emerald-300 break-all">
              {info}
            </div>
          )}

          <form onSubmit={handleSubmit} className="mt-5 space-y-4">
            {mode === 'register' && (
              <div>
                <label className="mb-1 block text-xs font-medium">Full Name</label>
                <Input
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Aarav Sharma"
                />
              </div>
            )}

            <div>
              <label className="mb-1 block text-xs font-medium">Email</label>
              <Input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@university.edu"
              />
            </div>

            {mode !== 'forgot' && (
              <div>
                <label className="mb-1 block text-xs font-medium">Password</label>
                <Input
                  type="password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Minimum 8 characters"
                />
              </div>
            )}

            {mode === 'forgot' && resetRequested && (
              <>
                <div>
                  <label className="mb-1 block text-xs font-medium">Reset Token</label>
                  <Input
                    required
                    value={resetToken}
                    onChange={(e) => setResetToken(e.target.value)}
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium">New Password</label>
                  <Input
                    type="password"
                    required
                    value={newPassword}
                    onChange={(e) => setNewPassword(e.target.value)}
                    placeholder="Minimum 8 characters"
                  />
                </div>
              </>
            )}

            <Button type="submit" className="w-full" disabled={submitting}>
              {submitting
                ? 'Processing...'
                : mode === 'login'
                ? 'Sign In'
                : mode === 'register'
                ? 'Create Account'
                : resetRequested
                ? 'Confirm New Password'
                : 'Request Reset Token'}
            </Button>
          </form>

          <div className="mt-5 flex items-center justify-between border-t border-slate-100 pt-4 text-xs dark:border-slate-800">
            {mode === 'login' ? (
              <>
                <button
                  type="button"
                  onClick={() => setMode('forgot')}
                  className="text-slate-500 hover:text-indigo-600 cursor-pointer"
                >
                  Forgot password?
                </button>
                <button
                  type="button"
                  onClick={() => setMode('register')}
                  className="font-medium text-indigo-600 hover:underline cursor-pointer"
                >
                  Create account
                </button>
              </>
            ) : (
              <button
                type="button"
                onClick={() => setMode('login')}
                className="font-medium text-indigo-600 hover:underline cursor-pointer"
              >
                Back to Sign In
              </button>
            )}
          </div>
        </Card>
      </div>
    </div>
  );
}
