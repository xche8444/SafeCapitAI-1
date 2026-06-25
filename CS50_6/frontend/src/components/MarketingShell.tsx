import { Link } from 'react-router-dom';
import { useState, useRef, useEffect, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';

interface MarketingShellProps {
  children: ReactNode;
}

const LANGUAGES = [
  { code: 'en', name: 'English' },
  { code: 'tr', name: 'Turkish' },
  { code: 'zh', name: 'Chinese' },
  { code: 'ar', name: 'Arabic' },
  { code: 'ru', name: 'Russian' },
  { code: 'de', name: 'German' },
  { code: 'es', name: 'Spanish' },
  { code: 'pt', name: 'Portuguese' },
];

const MarketingShell = ({ children }: MarketingShellProps) => {
  const { t, i18n } = useTranslation();
  const [langOpen, setLangOpen] = useState(false);
  const langRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (langRef.current && !langRef.current.contains(event.target as Node)) {
        setLangOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);
  return (
    <div className="min-h-screen overflow-hidden bg-[#070914] text-white">
      <div className="pointer-events-none fixed inset-0">
        <div className="absolute inset-0 bg-[radial-gradient(circle_at_70%_10%,rgba(31,154,255,0.22),transparent_34%),radial-gradient(circle_at_45%_85%,rgba(255,78,33,0.16),transparent_34%),linear-gradient(180deg,#090B18_0%,#070914_58%,#050610_100%)]" />
        <div className="absolute inset-0 opacity-[0.08] [background-image:linear-gradient(rgba(255,255,255,.4)_1px,transparent_1px),linear-gradient(90deg,rgba(255,255,255,.4)_1px,transparent_1px)] [background-size:72px_72px]" />
      </div>

      <header className="relative z-50 px-4 pt-4 sm:px-6 lg:px-8">
        <nav className="mx-auto flex max-w-7xl items-center justify-between rounded-2xl border border-white/10 bg-white/[0.055] px-4 py-3 shadow-2xl shadow-black/30 backdrop-blur-xl">
          <Link to="/" className="flex items-center gap-3">
            <img src="/logo.png" alt="Safeguard AI" className="h-9 w-9 object-contain" />
            <span className="text-lg font-bold tracking-wide">Safeguard AI</span>
          </Link>

          <div className="hidden items-center gap-8 text-sm font-medium text-slate-300 md:flex">
            <Link to="/pricing" className="transition hover:text-white">{t('Pricing')}</Link>
          </div>

          <div className="flex items-center gap-2 sm:gap-3">
            <Link to="/login" className="rounded-xl px-3 py-2 text-sm font-semibold text-slate-200 transition hover:bg-white/10 hover:text-white">
              {t('Sign in')}
            </Link>
            <Link to="/register" className="rounded-xl bg-gradient-to-r from-[#ff7a2f] to-[#ff3d20] px-4 py-2 text-sm font-bold text-white shadow-lg shadow-orange-950/40 transition hover:brightness-110">
              {t('Get Started')}
            </Link>
            
            <div className="relative" ref={langRef}>
              <button 
                onClick={() => setLangOpen(!langOpen)}
                className="flex items-center gap-1 rounded-xl bg-gradient-to-r from-[#ff7a2f] to-[#ff3d20] px-4 py-2 text-sm font-bold text-white shadow-lg shadow-orange-950/40 transition hover:brightness-110"
              >
                {LANGUAGES.find(l => l.code === i18n.language)?.name || 'Language'}
                <svg xmlns="http://www.w3.org/2000/svg" className={`h-3.5 w-3.5 transition-transform ${langOpen ? 'rotate-180' : ''}`} viewBox="0 0 20 20" fill="currentColor">
                  <path fillRule="evenodd" d="M5.293 7.293a1 1 0 011.414 0L10 10.586l3.293-3.293a1 1 0 111.414 1.414l-4 4a1 1 0 01-1.414 0l-4-4a1 1 0 010-1.414z" clipRule="evenodd" />
                </svg>
              </button>
              
              {langOpen && (
                <div className="absolute right-0 mt-2 w-32 rounded-xl border border-[#2A3150] bg-[#141A2D] py-2 shadow-2xl z-50 text-white">
                  {LANGUAGES.map(lang => (
                    <button
                      key={lang.code}
                      onClick={() => {
                        i18n.changeLanguage(lang.code);
                        setLangOpen(false);
                      }}
                      className="w-full text-left px-4 py-1.5 text-sm hover:bg-[#1E2545] flex items-center gap-2"
                    >
                      <span className="w-4 flex-shrink-0">
                        {i18n.language === lang.code && '✓'}
                      </span>
                      {lang.name}
                    </button>
                  ))}
                </div>
              )}
            </div>
          </div>
        </nav>
      </header>

      <main className="relative z-10">{children}</main>
    </div>
  );
};

export default MarketingShell;
