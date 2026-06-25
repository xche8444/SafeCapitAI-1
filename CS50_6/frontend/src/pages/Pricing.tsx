import { Link } from 'react-router-dom';
import MarketingShell from '../components/MarketingShell';
import { useTranslation } from 'react-i18next';

const Pricing = () => {
  const { t } = useTranslation();
  return (
    <MarketingShell>
      <section className="mx-auto max-w-7xl px-6 py-16 lg:px-8">
        <div className="max-w-3xl">
          <div className="text-xs font-bold uppercase tracking-[0.24em] text-cyan-200">{t('Pricing')}</div>
          <h1 className="mt-5 text-5xl font-semibold tracking-normal text-white sm:text-6xl">{t('Simple access. Controlled heavy analysis.')}</h1>
          <p className="mt-6 text-xl leading-8 text-slate-300">
            {t('Safeguard Pro opens the core dashboard. Intelligence credits control expensive live compute and deep AI analysis.')}
          </p>
        </div>

        <div className="mt-12 grid grid-cols-1 gap-6 lg:grid-cols-[0.95fr_1.05fr]">
          <div className="rounded-[28px] border border-white/10 bg-white/[0.055] p-8 shadow-2xl shadow-black/30 backdrop-blur-xl">
            <div className="text-sm font-bold uppercase tracking-[0.2em] text-cyan-200">{t('Safeguard Pro')}</div>
            <div className="mt-5 flex items-end gap-2">
              <span className="text-6xl font-black">$19.99</span>
              <span className="pb-2 text-slate-400">{t('/ month')}</span>
            </div>
            <p className="mt-5 text-slate-300">
              {t('Access dashboard, news, social, macro, Smart Copilot, portfolio, and cached intelligence modules.')}
            </p>
            <Link to="/register" className="mt-8 inline-flex w-full justify-center rounded-xl bg-gradient-to-r from-[#ff7a2f] to-[#ff3d20] px-5 py-3 font-bold text-white shadow-xl shadow-orange-950/40 transition hover:brightness-110">
              Get Started
            </Link>
          </div>

          <div className="rounded-[28px] border border-white/10 bg-[#0D1324]/80 p-8 shadow-2xl shadow-black/30">
            <div className="text-sm font-bold uppercase tracking-[0.2em] text-cyan-200">{t('Monthly free heavy usage')}</div>
            <div className="mt-6 grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div className="rounded-2xl border border-white/10 bg-black/20 p-5">
                <div className="text-3xl font-black">3</div>
                <div className="mt-2 font-bold text-white">{t('Technical Analyses')}</div>
                <div className="mt-2 text-sm text-slate-400">{t('Live technical context refreshes before paid credits are used.')}</div>
              </div>
              <div className="rounded-2xl border border-white/10 bg-black/20 p-5">
                <div className="text-3xl font-black">3</div>
                <div className="mt-2 font-bold text-white">{t('Balance Sheet Analyses')}</div>
                <div className="mt-2 text-sm text-slate-400">{t('Reserved for the formal deep financial statement analysis module.')}</div>
              </div>
            </div>
          </div>
        </div>

        <div className="mt-6 rounded-[28px] border border-white/10 bg-white/[0.055] p-8 shadow-2xl shadow-black/30 backdrop-blur-xl">
          <div className="text-sm font-bold uppercase tracking-[0.2em] text-cyan-200">{t('Credit packages')}</div>
          <div className="mt-6 grid grid-cols-1 gap-4 md:grid-cols-3">
            {[
              [10, '$9.99'],
              [25, '$19.99'],
              [50, '$34.99'],
            ].map(([credits, price]) => (
              <div key={credits} className="rounded-2xl border border-white/10 bg-black/20 p-5">
                <div className="text-2xl font-black text-white">{credits} {t('credits')}</div>
                <div className="mt-2 text-lg font-bold text-cyan-200">{price}</div>
              </div>
            ))}
          </div>
        </div>
      </section>
    </MarketingShell>
  );
};

export default Pricing;
