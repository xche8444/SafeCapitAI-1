import { useState } from 'react';
import type { FormEvent } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import MarketingShell from '../components/MarketingShell';
import { auth } from '../services/auth';
import { useTranslation } from 'react-i18next';

const Register = () => {
  const navigate = useNavigate();
  const { t } = useTranslation();
  const [name, setName] = useState('');
  const [email, setEmail] = useState('new-user@safeguard.local');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    setLoading(true);
    try {
      await auth.signUp(name, email, password);
      navigate('/app');
    } catch (err: any) {
      setError(err?.response?.data?.error ?? t('Registration failed.'));
    } finally {
      setLoading(false);
    }
  };

  return (
    <MarketingShell>
      <section className="mx-auto flex min-h-[calc(100vh-92px)] max-w-7xl items-center justify-center px-6 py-16">
        <div className="grid w-full max-w-5xl grid-cols-1 overflow-hidden rounded-[28px] border border-white/10 bg-white/[0.055] shadow-2xl shadow-black/40 backdrop-blur-xl lg:grid-cols-[1.05fr_0.95fr]">
          <form onSubmit={submit} className="p-8">
            <div className="text-xs font-bold uppercase tracking-[0.24em] text-cyan-200">{t('Create free account')}</div>
            <h1 className="mt-5 text-4xl font-bold tracking-normal text-white">{t('Start with the free dashboard')}</h1>

            <label className="mt-8 block text-sm font-semibold text-slate-300" htmlFor="name">{t('Name')}</label>
            <input
              id="name"
              value={name}
              onChange={(event) => setName(event.target.value)}
              className="mt-2 w-full rounded-xl border border-white/10 bg-black/25 px-4 py-3 text-white outline-none transition placeholder:text-slate-600 focus:border-cyan-300/50"
              placeholder={t('Your name')}
            />

            <label className="mt-5 block text-sm font-semibold text-slate-300" htmlFor="email">{t('Email')}</label>
            <input
              id="email"
              type="email"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              className="mt-2 w-full rounded-xl border border-white/10 bg-black/25 px-4 py-3 text-white outline-none transition placeholder:text-slate-600 focus:border-cyan-300/50"
              placeholder={t('you@example.com')}
            />

            <label className="mt-5 block text-sm font-semibold text-slate-300" htmlFor="password">{t('Password')}</label>
            <input
              id="password"
              type="password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              className="mt-2 w-full rounded-xl border border-white/10 bg-black/25 px-4 py-3 text-white outline-none transition placeholder:text-slate-600 focus:border-cyan-300/50"
              placeholder={t('At least 8 characters')}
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
              {loading ? t('Creating account...') : t('Create account')}
            </button>

            <p className="mt-6 text-center text-sm text-slate-400">
              {t('Already have an account?')}{' '}
              <Link to="/login" className="font-semibold text-cyan-200 hover:text-white">{t('Sign in')}</Link>
            </p>
          </form>

          <div className="border-t border-white/10 bg-[#0D1324]/80 p-8 lg:border-l lg:border-t-0">
            <div className="rounded-2xl border border-white/10 bg-black/20 p-5">
              <div className="text-sm font-bold text-white">{t('Free account includes')}</div>
              <div className="mt-5 space-y-4 text-sm text-slate-300">
                <div className="flex gap-3"><span className="text-cyan-200">01</span> {t('Market dashboard access')}</div>
                <div className="flex gap-3"><span className="text-cyan-200">02</span> {t('Free module preview and saved identity')}</div>
                <div className="flex gap-3"><span className="text-cyan-200">03</span> {t('Upgrade path to Pro and credits')}</div>
              </div>
            </div>
            <div className="mt-5 rounded-2xl border border-amber-300/15 bg-amber-300/10 p-5 text-sm leading-6 text-amber-100">
              {t('Live analysis, deep AI reports, and credit purchases stay gated until the user upgrades.')}
            </div>
          </div>
        </div>
      </section>
    </MarketingShell>
  );
};

export default Register;
