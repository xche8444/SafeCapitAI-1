import { useState } from 'react';
import type { FormEvent } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import MarketingShell from '../components/MarketingShell';
import { demoAuth } from '../services/authDemo';
import { auth } from '../services/auth';
import { useTranslation } from 'react-i18next';

const Login = () => {
  const navigate = useNavigate();
  const { t } = useTranslation();
  const [email, setEmail] = useState('demo@safeguard.local');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    setLoading(true);
    try {
      await auth.signIn(email, password);
      navigate('/app');
    } catch (err: any) {
      setError(err?.response?.data?.error ?? t('Sign in failed.'));
    } finally {
      setLoading(false);
    }
  };

  const createDevToken = async () => {
    setError(null);
    setLoading(true);
    try {
      await auth.createDevToken(email);
      navigate('/app');
    } catch (err: any) {
      setError(err?.response?.data?.error ?? t('Dev token login failed.'));
    } finally {
      setLoading(false);
    }
  };

  return (
    <MarketingShell>
      <section className="mx-auto flex min-h-[calc(100vh-92px)] max-w-7xl items-center justify-center px-6 py-16">
        <div className="grid w-full max-w-5xl grid-cols-1 overflow-hidden rounded-[28px] border border-white/10 bg-white/[0.055] shadow-2xl shadow-black/40 backdrop-blur-xl lg:grid-cols-[0.9fr_1.1fr]">
          <div className="border-b border-white/10 bg-[#0D1324]/80 p-8 lg:border-b-0 lg:border-r">
            <div className="text-xs font-bold uppercase tracking-[0.24em] text-cyan-200">{t('Welcome back')}</div>
            <h1 className="mt-5 text-4xl font-bold tracking-normal text-white">{t('Sign in to Safeguard AI')}</h1>
            <p className="mt-4 text-base leading-7 text-slate-300">
              {t('Continue to your market dashboard, saved preferences, Pro access, and credit-based deep analysis.')}
            </p>
            <div className="mt-10 rounded-2xl border border-cyan-300/15 bg-cyan-300/10 p-5 text-sm leading-6 text-slate-300">
              {t('This is a demo auth flow. The form is structured so production auth can replace it without changing the dashboard routing.')}
            </div>
          </div>

          <form onSubmit={submit} className="p-8">
            <label className="block text-sm font-semibold text-slate-300" htmlFor="email">{t('Email')}</label>
            <input
              id="email"
              type="email"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              className="mt-2 w-full rounded-xl border border-white/10 bg-black/25 px-4 py-3 text-white outline-none transition placeholder:text-slate-600 focus:border-cyan-300/50"
              placeholder={t('you@example.com')}
            />

            <label className="mt-6 block text-sm font-semibold text-slate-300" htmlFor="password">{t('Password')}</label>
            <input
              id="password"
              type="password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              className="mt-2 w-full rounded-xl border border-white/10 bg-black/25 px-4 py-3 text-white outline-none transition placeholder:text-slate-600 focus:border-cyan-300/50"
              placeholder={t('Password')}
            />

            {error && (
              <div className="mt-5 rounded-xl border border-red-400/20 bg-red-400/10 px-4 py-3 text-sm text-red-200">
                {error}
              </div>
            )}

            <button
              disabled={loading}
              className="mt-8 w-full rounded-xl bg-gradient-to-r from-[#ff7a2f] to-[#ff3d20] px-5 py-3 font-bold text-white shadow-xl shadow-orange-950/40 transition hover:brightness-110 disabled:opacity-60"
            >
              {loading ? t('Signing in...') : t('Sign in')}
            </button>

            <button
              type="button"
              onClick={() => {
                demoAuth.continueAsGuest();
                navigate('/app');
              }}
              className="mt-3 w-full rounded-xl border border-white/12 bg-white/[0.08] px-5 py-3 font-bold text-white transition hover:bg-white/[0.13]"
            >
              {t('Explore without account')}
            </button>

            {import.meta.env.DEV && (
              <div className="mt-6 rounded-2xl border border-cyan-300/15 bg-cyan-300/10 p-4">
                <div className="text-xs font-bold uppercase tracking-[0.2em] text-cyan-200">{t('Developer token login')}</div>
                <p className="mt-2 text-xs leading-5 text-cyan-100/75">
                  {t('For local testing only. This creates a developer JWT for the email above without using the registration flow.')}
                </p>
                <button
                  type="button"
                  onClick={createDevToken}
                  className="mt-4 w-full rounded-xl border border-white/10 bg-white/[0.08] px-4 py-2 text-sm font-bold text-white transition hover:bg-white/[0.13]"
                >
                  {t('Create dev token for this email')}
                </button>
              </div>
            )}

            <p className="mt-6 text-center text-sm text-slate-400">
              {t('New to Safeguard AI?')}{' '}
              <Link to="/register" className="font-semibold text-cyan-200 hover:text-white">{t('Create account')}</Link>
            </p>
          </form>
        </div>
      </section>
    </MarketingShell>
  );
};

export default Login;
