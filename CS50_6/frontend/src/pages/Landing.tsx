import { Link, useNavigate } from 'react-router-dom';
import MarketingShell from '../components/MarketingShell';
import { demoAuth } from '../services/authDemo';
import { useTranslation } from 'react-i18next';

const Landing = () => {
  const navigate = useNavigate();
  const { t } = useTranslation();

  const exploreFree = () => {
    demoAuth.continueAsGuest();
    navigate('/app');
  };

  return (
    <MarketingShell>
      <section className="mx-auto grid min-h-[calc(100vh-92px)] max-w-7xl grid-cols-1 items-center gap-12 px-6 py-16 lg:grid-cols-[1fr_0.92fr] lg:px-8">
        <div className="max-w-3xl">
          <div className="mb-6 inline-flex items-center gap-2 rounded-full border border-cyan-300/20 bg-cyan-300/10 px-3 py-1 text-xs font-semibold uppercase tracking-[0.22em] text-cyan-200">
            {t('Market intelligence terminal')}
          </div>

          <h1 className="max-w-4xl text-6xl font-semibold leading-[0.95] tracking-normal text-white sm:text-7xl lg:text-8xl">
            Safeguard AI
          </h1>

          <p className="mt-7 max-w-2xl text-xl leading-8 text-slate-300">
            {t('Real-time market intelligence across technical signals, fundamentals, news, social sentiment, and AI-powered risk commentary in one focused dashboard.')}
          </p>

          <div className="mt-9 flex flex-col gap-3 sm:flex-row">
            <button
              onClick={exploreFree}
              className="rounded-xl bg-gradient-to-r from-[#ff7a2f] to-[#ff3d20] px-6 py-3 text-base font-bold text-white shadow-xl shadow-orange-950/40 transition hover:brightness-110"
            >
              {t('Explore Free Dashboard')}
            </button>
            <Link
              to="/register"
              className="rounded-xl border border-white/12 bg-white/[0.08] px-6 py-3 text-center text-base font-bold text-white transition hover:bg-white/[0.13]"
            >
              {t('Create account')}
            </Link>
            <Link
              to="/login"
              className="rounded-xl px-6 py-3 text-center text-base font-bold text-slate-200 transition hover:bg-white/[0.08] hover:text-white"
            >
              {t('Sign in')}
            </Link>
          </div>

          <div className="mt-16 grid max-w-2xl grid-cols-3 gap-5 border-t border-white/10 pt-7 text-sm text-slate-400">
            <div>
              <div className="text-2xl font-bold text-white">12h</div>
              {t('Cached market context')}
            </div>
            <div>
              <div className="text-2xl font-bold text-white">3 + 3</div>
              {t('Monthly free heavy analyses')}
            </div>
            <div>
              <div className="text-2xl font-bold text-white">AI</div>
              {t('Integrated market reports')}
            </div>
          </div>
        </div>

        <div className="relative min-h-[560px]">
          <div className="absolute right-0 top-4 h-[520px] w-[430px] rotate-3 rounded-[36px] border border-white/10 bg-gradient-to-br from-white/12 to-white/[0.03] p-4 shadow-2xl shadow-black/50 backdrop-blur-xl sm:w-[500px]">
            <div className="h-full overflow-hidden rounded-[26px] border border-cyan-300/15 bg-[#0D1324]">
              <div className="flex items-center justify-between border-b border-white/10 px-5 py-4">
                <div>
                  <div className="text-xs uppercase tracking-[0.24em] text-slate-500">{t('Safeguard Terminal')}</div>
                  <div className="mt-1 text-xl font-bold">{t('AAPL Market Context')}</div>
                </div>
                <div className="rounded-lg border border-emerald-400/20 bg-emerald-400/10 px-3 py-1 text-sm font-bold text-emerald-300">
                  {t('Live')}
                </div>
              </div>

              <div className="grid grid-cols-12 gap-3 p-5">
                <div className="col-span-8 rounded-2xl border border-white/10 bg-[#11182B] p-4">
                  <div className="mb-4 flex items-end justify-between">
                    <div>
                      <div className="text-xs uppercase tracking-[0.2em] text-slate-500">{t('Technical trend')}</div>
                      <div className="mt-2 text-4xl font-black">72</div>
                    </div>
                    <div className="text-sm font-bold text-emerald-300">{t('Positive')}</div>
                  </div>
                  <div className="flex h-44 items-end gap-2">
                    {[48, 64, 52, 88, 76, 98, 70, 84, 112, 94, 128, 104, 142, 118].map((height, index) => (
                      <div key={index} className="flex flex-1 items-end justify-center">
                        <div
                          className={`w-full rounded-t ${index % 3 === 0 ? 'bg-red-400' : 'bg-emerald-400'}`}
                          style={{ height }}
                        />
                      </div>
                    ))}
                  </div>
                </div>

                <div className="col-span-4 space-y-3">
                  {[
                    ['News', '0.73'],
                    ['Social', '0.81'],
                    ['Macro', '0.58'],
                  ].map(([label, value]) => (
                    <div key={t(label)} className="rounded-2xl border border-white/10 bg-[#11182B] p-4">
                      <div className="text-xs uppercase tracking-[0.2em] text-slate-500">{t(label)}</div>
                      <div className="mt-3 text-2xl font-black">{value}</div>
                      <div className="mt-3 h-1.5 rounded-full bg-slate-700">
                        <div className="h-1.5 w-2/3 rounded-full bg-gradient-to-r from-amber-300 to-emerald-300" />
                      </div>
                    </div>
                  ))}
                </div>

                <div className="col-span-12 rounded-2xl border border-cyan-300/15 bg-cyan-300/10 p-4">
                  <div className="mb-2 text-xs font-bold uppercase tracking-[0.2em] text-cyan-200">{t('AI Commentary')}</div>
                  <p className="text-sm leading-6 text-slate-300">
                    {t('Multi-source risk is constructive, with technical strength supported by positive social sentiment. Deep reports unlock the full integrated reasoning layer.')}
                  </p>
                </div>
              </div>
            </div>
          </div>

          <div className="absolute bottom-10 left-4 rounded-3xl border border-white/10 bg-black/30 px-5 py-4 text-sm text-slate-300 shadow-2xl backdrop-blur-xl">
            <div className="font-bold text-white">{t('Free dashboard preview')}</div>
            <div className="mt-1 max-w-64">{t('No account required. Upgrade only when you need live analysis and deep AI reports.')}</div>
          </div>
        </div>
      </section>
    </MarketingShell>
  );
};

export default Landing;
