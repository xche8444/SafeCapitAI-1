import { useState, useEffect, useRef } from 'react';
import { Link, Outlet } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { fetchBillingStatus, addDemoCredits, setDemoPlan, type BillingStatus } from '../services/api';
import { changeLanguage as changeAppLanguage } from '../i18n';

const Layout = () => {
  // Theme state: true for dark mode, false for light mode
  const [isDark, setIsDark] = useState(true);
  const { t, i18n } = useTranslation();

  const [billingStatus, setBillingStatus] = useState<BillingStatus | null>(null);
  const [billingLoading, setBillingLoading] = useState(true);
  const [userMenuOpen, setUserMenuOpen] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const dropdownRef = useRef<HTMLDivElement>(null);

  const refreshBillingStatus = () => {
    setBillingLoading(true);
    fetchBillingStatus()
      .then(setBillingStatus)
      .catch(err => console.error("Billing status error:", err))
      .finally(() => setBillingLoading(false));
  };

  const toggleUserMenu = () => {
    setUserMenuOpen(!userMenuOpen);
  };

  useEffect(() => {
    refreshBillingStatus();
  }, []);

  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (!mobileMenuOpen && dropdownRef.current && !dropdownRef.current.contains(event.target as Node)) {
        setUserMenuOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, [mobileMenuOpen]);

  // Toggle theme effect
  useEffect(() => {
    if (isDark) {
      document.documentElement.classList.add('dark');
    } else {
      document.documentElement.classList.remove('dark');
    }
  }, [isDark]);

  return (
    <div className={`min-h-screen font-sans transition-colors duration-300 ${isDark ? 'bg-[#0E111C] text-white' : 'bg-[#F3F4F6] text-[#111827]'}`}>
      {/* Top Navigation */}
      <nav className={`border-b transition-colors duration-300 sticky top-0 z-50 backdrop-blur-md ${isDark ? 'border-blue-900/30 bg-[#0E111C]/80' : 'border-gray-300 bg-white/80 shadow-sm'}`}>
        <div className="max-w-[1920px] mx-auto px-6 h-16 flex items-center justify-between">
          
          {/* LEFT: Logo & Brand */}
          <div className="flex items-center">
            <img
              src={`${import.meta.env.BASE_URL}safecapitai-logo-combo-transparent.png`}
              alt="SafeCapitAI Logo"
              className="h-12 w-auto object-contain drop-shadow-[0_0_10px_rgba(45,212,191,0.22)]"
            />
          </div>

          {/* RIGHT: User & Theme Toggle */}
          <div className="flex items-center gap-2 md:hidden">
            <button
              type="button"
              onClick={() => setIsDark(!isDark)}
              className={`rounded-full p-2 transition-colors ${isDark ? 'text-gray-400 hover:bg-[#1C2039] hover:text-yellow-300' : 'text-gray-500 hover:bg-gray-100 hover:text-blue-600'}`}
              title={isDark ? 'Switch to light mode' : 'Switch to dark mode'}
              aria-label={isDark ? 'Switch to light mode' : 'Switch to dark mode'}
            >
              {isDark ? (
                <svg className="h-6 w-6" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M20.354 15.354A9 9 0 018.646 3.646 9.003 9.003 0 0012 21a9.003 9.003 0 008.354-5.646z" /></svg>
              ) : (
                <svg className="h-6 w-6" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 3v1m0 16v1m9-9h-1M4 12H3m15.364 6.364l-.707-.707M6.343 6.343l-.707-.707m12.728 0l-.707.707M6.343 17.657l-.707.707M16 12a4 4 0 11-8 0 4 4 0 018 0z" /></svg>
              )}
            </button>
            <button
              type="button"
              aria-label={mobileMenuOpen ? 'Close navigation' : 'Open navigation'}
              aria-expanded={mobileMenuOpen}
              onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
              className={`rounded-lg p-2 transition-colors ${isDark ? 'text-white hover:bg-[#1E2545]' : 'text-blue-800 hover:bg-blue-50'}`}
            >
              {mobileMenuOpen ? (
                <svg className="h-7 w-7" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5"><path strokeLinecap="round" d="M6 6l12 12M18 6L6 18" /></svg>
              ) : (
                <svg className="h-7 w-7" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5"><path strokeLinecap="round" d="M4 6h16M4 12h16M4 18h16" /></svg>
              )}
            </button>
          </div>

          <div className="hidden items-center gap-2 md:flex lg:gap-3">
            {/* Home Link */}
            <Link
              to="/"
              className={`flex items-center gap-2 px-4 py-1.5 rounded-lg text-sm font-bold transition-all ${
                isDark ? 'bg-[#1E2545] text-white border border-[#2A3150] hover:bg-[#2A3150]' : 'bg-blue-50 text-blue-700 border border-blue-200 hover:bg-blue-100'
              }`}
            >
              <div className={`w-5 h-5 rounded-full flex items-center justify-center ${isDark ? 'bg-[#5a4fcf] text-white' : 'bg-blue-600 text-white'}`}>
                <svg xmlns="http://www.w3.org/2000/svg" className="h-3.5 w-3.5" viewBox="0 0 20 20" fill="currentColor">
                  <path d="M10.707 2.293a1 1 0 00-1.414 0l-7 7a1 1 0 001.414 1.414L4 10.414V17a1 1 0 001 1h2a1 1 0 001-1v-2a1 1 0 011-1h2a1 1 0 011 1v2a1 1 0 001 1h2a1 1 0 001-1v-6.586l.293.293a1 1 0 001.414-1.414l-7-7z" />
                </svg>
              </div>
              <span>{t('Home')}</span>
            </Link>

            {/* User Profile dropdown */}
            <div className="relative" ref={dropdownRef}>
              <button 
                onClick={toggleUserMenu}
                className={`flex items-center gap-2 px-4 py-1.5 rounded-lg text-sm font-bold transition-all ${
                isDark ? 'bg-[#1E2545] text-white border border-[#2A3150] hover:bg-[#2A3150]' : 'bg-blue-50 text-blue-700 border border-blue-200 hover:bg-blue-100'
              }`}>
                <div className={`w-5 h-5 rounded-full flex items-center justify-center ${isDark ? 'bg-[#5a4fcf] text-white' : 'bg-blue-600 text-white'}`}>
                  <svg xmlns="http://www.w3.org/2000/svg" className="h-3.5 w-3.5" viewBox="0 0 20 20" fill="currentColor">
                    <path fillRule="evenodd" d="M10 9a3 3 0 100-6 3 3 0 000 6zm-7 9a7 7 0 1114 0H3z" clipRule="evenodd" />
                  </svg>
                </div>
                <span>{t('User')}</span>
                <svg xmlns="http://www.w3.org/2000/svg" className={`h-3 w-3 opacity-70 transition-transform ${userMenuOpen ? 'rotate-180' : ''}`} viewBox="0 0 20 20" fill="currentColor">
                  <path fillRule="evenodd" d="M5.293 7.293a1 1 0 011.414 0L10 10.586l3.293-3.293a1 1 0 111.414 1.414l-4 4a1 1 0 01-1.414 0l-4-4a1 1 0 010-1.414z" clipRule="evenodd" />
                </svg>
              </button>

              {userMenuOpen && (
                 <div className={`absolute right-0 mt-2 w-72 rounded-lg shadow-lg border p-4 z-50 ${isDark ? 'bg-[#141A2D] border-[#2A3150] text-gray-200' : 'bg-white border-gray-200 text-gray-800'}`}>
                    <div className="flex flex-col gap-3 text-sm">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className={`text-xs font-bold uppercase tracking-wider ${isDark ? 'text-gray-400' : 'text-gray-500'}`}>{t('BILLING')}</span>
                        <span className={`border rounded-md px-2 py-1 text-xs font-semibold ${isDark ? 'bg-[#1A1F35] border-[#2A3150]/70' : 'bg-gray-50 border-gray-200'}`}>
                          {billingLoading ? 'Loading' : billingStatus?.is_pro ? t('Safeguard Pro active') : t('Free plan')}
                        </span>
                        {billingStatus?.demo_mode && (
                          <span className={`border rounded-md px-2 py-1 text-xs ${isDark ? 'bg-[#1A1F35] border-[#2A3150]/70 text-gray-400' : 'bg-gray-50 border-gray-200 text-gray-500'}`}>{t('Demo user')}</span>
                        )}
                      </div>
                      
                      {billingStatus?.is_pro ? (
                        <>
                          <div className={`flex justify-between border-b pb-2 ${isDark ? 'border-gray-700' : 'border-gray-200'}`}>
                            <span>{t('Technical free')}:</span>
                            <strong>{billingStatus.free_usage.technical.remaining}/{billingStatus.free_usage.technical.limit}</strong>
                          </div>
                          <div className={`flex justify-between border-b pb-2 ${isDark ? 'border-gray-700' : 'border-gray-200'}`}>
                            <span>{t('Balance Sheet free')}:</span>
                            <strong>{billingStatus.free_usage.balance_sheet.remaining}/{billingStatus.free_usage.balance_sheet.limit}</strong>
                          </div>
                          <div className={`flex justify-between border-b pb-2 ${isDark ? 'border-gray-700' : 'border-gray-200'}`}>
                            <span>{t('Credits')}:</span>
                            <strong>{billingStatus.credits}</strong>
                          </div>
                          <button 
                            onClick={() => { addDemoCredits(10).then(setBillingStatus); setUserMenuOpen(false); }}
                            className={`mt-1 rounded-md px-2.5 py-1.5 font-semibold transition-colors ${isDark ? 'bg-blue-600 text-white hover:bg-blue-500' : 'bg-blue-600 text-white hover:bg-blue-700'}`}
                          >
                            {t('Add demo credits')}
                          </button>
                          <button
                            onClick={() => { setDemoPlan('free').then(setBillingStatus); setUserMenuOpen(false); }}
                            className={`mt-1 rounded-md px-2.5 py-1.5 font-semibold transition-colors border ${isDark ? 'border-[#2A3150]/70 text-gray-400 hover:bg-[#1A1F35]' : 'border-gray-200 text-gray-500 hover:bg-gray-50'}`}
                          >
                            {t('View free demo')}
                          </button>
                        </>
                      ) : (
                        <div className={`text-xs mt-2 mb-2 ${isDark ? 'text-gray-400' : 'text-gray-500'}`}>
                          {t('Upgrade to unlock technical analysis and monthly free usage')}
                        </div>
                      )}
                    </div>
                 </div>
              )}
            </div>

            {/* Language Selector dropdown */}
            <div className={`flex items-center gap-2 px-3 py-1.5 rounded-lg text-sm font-bold transition-all ${
              isDark ? 'bg-[#1E2545] text-white border border-[#2A3150] hover:bg-[#2A3150]' : 'bg-blue-50 text-blue-700 border border-blue-200 hover:bg-blue-100'
            }`}>
              <div className={`w-5 h-5 rounded-full flex items-center justify-center ${isDark ? 'bg-[#5a4fcf] text-white' : 'bg-blue-600 text-white'}`}>
                {/* Globe Icon */}
                <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" strokeWidth={2} stroke="currentColor" className="w-3.5 h-3.5">
                  <path strokeLinecap="round" strokeLinejoin="round" d="M12 21a9.004 9.004 0 008.716-6.747M12 21a9.004 9.004 0 01-8.716-6.747M12 21c2.485 0 4.5-4.03 4.5-9S14.485 3 12 3m0 18c-2.485 0-4.5-4.03-4.5-9S9.515 3 12 3m0 0a8.997 8.997 0 017.843 4.582M12 3a8.997 8.997 0 00-7.843 4.582m15.686 0A11.953 11.953 0 0112 10.5c-2.998 0-5.74-1.1-7.843-2.918m15.686 0A8.959 8.959 0 0121 12c0 .778-.099 1.533-.284 2.253m0 0A17.919 17.919 0 0112 16.5c-3.162 0-6.133-.815-8.716-2.247m0 0A9.015 9.015 0 013 12c0-1.605.42-3.113 1.157-4.418" />
                </svg>
              </div>
              <select 
                className={`bg-transparent outline-none cursor-pointer appearance-none text-center pr-1 ${isDark ? 'text-white' : 'text-blue-700'}`} 
                value={i18n.language}
                onChange={(e) => changeAppLanguage(e.target.value)}
              >
                 <option className={isDark ? "bg-[#1E2545]" : "bg-white"} value="en">English</option>
                 <option className={isDark ? "bg-[#1E2545]" : "bg-white"} value="tr">Turkish</option>
                 <option className={isDark ? "bg-[#1E2545]" : "bg-white"} value="zh">Chinese</option>
                 <option className={isDark ? "bg-[#1E2545]" : "bg-white"} value="ar">Arabic</option>
                 <option className={isDark ? "bg-[#1E2545]" : "bg-white"} value="ru">Russian</option>
                 <option className={isDark ? "bg-[#1E2545]" : "bg-white"} value="de">German</option>
                 <option className={isDark ? "bg-[#1E2545]" : "bg-white"} value="es">Spanish</option>
                 <option className={isDark ? "bg-[#1E2545]" : "bg-white"} value="pt">Portuguese</option>
              </select>
              <svg xmlns="http://www.w3.org/2000/svg" className="h-3 w-3 opacity-70 ml-[-4px]" viewBox="0 0 20 20" fill="currentColor">
                <path fillRule="evenodd" d="M5.293 7.293a1 1 0 011.414 0L10 10.586l3.293-3.293a1 1 0 111.414 1.414l-4 4a1 1 0 01-1.414 0l-4-4a1 1 0 010-1.414z" clipRule="evenodd" />
              </svg>
            </div>
            {/* Theme Toggle Button */}
            <button 
              onClick={() => setIsDark(!isDark)}
              className={`p-1.5 rounded-full transition-colors ml-1 ${
                isDark 
                  ? 'text-gray-400 hover:text-yellow-300 hover:bg-[#1C2039]' 
                  : 'text-gray-500 hover:text-blue-600 hover:bg-gray-100'
              }`}
              title="Toggle Theme"
            >
              {isDark ? (
                // Moon Icon
                <svg xmlns="http://www.w3.org/2000/svg" className="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M20.354 15.354A9 9 0 018.646 3.646 9.003 9.003 0 0012 21a9.003 9.003 0 008.354-5.646z" />
                </svg>
              ) : (
                // Sun Icon
                <svg xmlns="http://www.w3.org/2000/svg" className="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 3v1m0 16v1m9-9h-1M4 12H3m15.364 6.364l-.707-.707M6.343 6.343l-.707-.707m12.728 0l-.707.707M6.343 17.657l-.707.707M16 12a4 4 0 11-8 0 4 4 0 018 0z" />
                </svg>
              )}
            </button>
          </div>
        </div>

        {mobileMenuOpen && (
          <div className={`absolute left-0 right-0 top-full z-40 h-[calc(100vh-4rem)] md:hidden ${isDark ? 'bg-[#050914]/95' : 'bg-gray-900/35'} backdrop-blur-sm`} onClick={() => setMobileMenuOpen(false)}>
            <aside
              className={`ml-auto h-full w-[min(88vw,390px)] overflow-y-auto border-l p-6 shadow-2xl ${isDark ? 'border-[#24304a] bg-[#08101f] text-white' : 'border-gray-200 bg-white text-gray-900'}`}
              onClick={(event) => event.stopPropagation()}
            >
              <h2 className="mb-8 text-2xl font-bold">{t('Navigation')}</h2>
              <div className="space-y-4">
                <Link to="/" onClick={() => setMobileMenuOpen(false)} className={`flex w-full items-center gap-3 rounded-xl border px-5 py-4 font-bold ${isDark ? 'border-[#24304a] hover:border-cyan-500' : 'border-gray-200 hover:border-blue-500'}`}>
                  <svg className="h-5 w-5" viewBox="0 0 20 20" fill="currentColor"><path d="M10.707 2.293a1 1 0 00-1.414 0l-7 7a1 1 0 001.414 1.414L4 10.414V17a1 1 0 001 1h2a1 1 0 001-1v-2a1 1 0 011-1h2a1 1 0 011 1v2a1 1 0 001 1h2a1 1 0 001-1v-6.586l.293.293a1 1 0 001.414-1.414l-7-7z" /></svg>
                  {t('Home')}
                </Link>

                <button type="button" onClick={toggleUserMenu} className={`flex w-full items-center justify-between rounded-xl border px-5 py-4 font-bold ${isDark ? 'border-[#24304a] hover:border-cyan-500' : 'border-gray-200 hover:border-blue-500'}`}>
                  <span className="flex items-center gap-3">
                    <svg className="h-5 w-5" viewBox="0 0 20 20" fill="currentColor"><path fillRule="evenodd" d="M10 9a3 3 0 100-6 3 3 0 000 6zm-7 9a7 7 0 1114 0H3z" clipRule="evenodd" /></svg>
                    {t('User')}
                  </span>
                  <svg className={`h-4 w-4 transition-transform ${userMenuOpen ? 'rotate-180' : ''}`} viewBox="0 0 20 20" fill="currentColor"><path fillRule="evenodd" d="M5.293 7.293a1 1 0 011.414 0L10 10.586l3.293-3.293a1 1 0 111.414 1.414l-4 4a1 1 0 01-1.414 0l-4-4a1 1 0 010-1.414z" clipRule="evenodd" /></svg>
                </button>
                {userMenuOpen && (
                  <div className={`w-72 rounded-lg shadow-lg border p-4 ${isDark ? 'bg-[#141A2D] border-[#2A3150] text-gray-200' : 'bg-white border-gray-200 text-gray-800'}`}>
                    <div className="flex flex-col gap-3 text-sm">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className={`text-xs font-bold uppercase tracking-wider ${isDark ? 'text-gray-400' : 'text-gray-500'}`}>{t('BILLING')}</span>
                        <span className={`border rounded-md px-2 py-1 text-xs font-semibold ${isDark ? 'bg-[#1A1F35] border-[#2A3150]/70' : 'bg-gray-50 border-gray-200'}`}>
                          {billingLoading ? 'Loading' : billingStatus?.is_pro ? t('Safeguard Pro active') : t('Free plan')}
                        </span>
                        {billingStatus?.demo_mode && (
                          <span className={`border rounded-md px-2 py-1 text-xs ${isDark ? 'bg-[#1A1F35] border-[#2A3150]/70 text-gray-400' : 'bg-gray-50 border-gray-200 text-gray-500'}`}>{t('Demo user')}</span>
                        )}
                      </div>
                    {billingStatus?.is_pro ? (
                      <>
                        <div className={`flex justify-between border-b pb-2 ${isDark ? 'border-gray-700' : 'border-gray-200'}`}><span>{t('Technical free')}:</span><strong>{billingStatus.free_usage.technical.remaining}/{billingStatus.free_usage.technical.limit}</strong></div>
                        <div className={`flex justify-between border-b pb-2 ${isDark ? 'border-gray-700' : 'border-gray-200'}`}><span>{t('Balance Sheet free')}:</span><strong>{billingStatus.free_usage.balance_sheet.remaining}/{billingStatus.free_usage.balance_sheet.limit}</strong></div>
                        <div className={`flex justify-between border-b pb-2 ${isDark ? 'border-gray-700' : 'border-gray-200'}`}><span>{t('Credits')}:</span><strong>{billingStatus.credits}</strong></div>
                        <button onClick={() => addDemoCredits(10).then(setBillingStatus)} className={`mt-1 rounded-md px-2.5 py-1.5 font-semibold transition-colors ${isDark ? 'bg-blue-600 text-white hover:bg-blue-500' : 'bg-blue-600 text-white hover:bg-blue-700'}`}>{t('Add demo credits')}</button>
                        <button onClick={() => setDemoPlan('free').then(setBillingStatus)} className={`mt-1 rounded-md px-2.5 py-1.5 font-semibold transition-colors border ${isDark ? 'border-[#2A3150]/70 text-gray-400 hover:bg-[#1A1F35]' : 'border-gray-200 text-gray-500 hover:bg-gray-50'}`}>{t('View free demo')}</button>
                      </>
                    ) : (
                      <div className={`text-xs mt-2 mb-2 ${isDark ? 'text-gray-400' : 'text-gray-500'}`}>{t('Upgrade to unlock technical analysis and monthly free usage')}</div>
                    )}
                    </div>
                  </div>
                )}

                <label className={`flex items-center gap-3 rounded-xl border px-5 py-4 font-bold ${isDark ? 'border-[#24304a]' : 'border-gray-200'}`}>
                  <svg className="h-5 w-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a15 15 0 010 18M12 3a15 15 0 000 18"/></svg>
                  <span>{t('Language')}</span>
                  <select className={`ml-auto min-w-0 bg-transparent text-right outline-none ${isDark ? 'text-white' : 'text-gray-900'}`} value={i18n.language} onChange={(event) => changeAppLanguage(event.target.value)}>
                    <option className={isDark ? 'bg-[#111a2d]' : 'bg-white'} value="en">English</option><option className={isDark ? 'bg-[#111a2d]' : 'bg-white'} value="tr">Turkish</option><option className={isDark ? 'bg-[#111a2d]' : 'bg-white'} value="zh">Chinese</option><option className={isDark ? 'bg-[#111a2d]' : 'bg-white'} value="ar">Arabic</option><option className={isDark ? 'bg-[#111a2d]' : 'bg-white'} value="ru">Russian</option><option className={isDark ? 'bg-[#111a2d]' : 'bg-white'} value="de">German</option><option className={isDark ? 'bg-[#111a2d]' : 'bg-white'} value="es">Spanish</option><option className={isDark ? 'bg-[#111a2d]' : 'bg-white'} value="pt">Portuguese</option>
                  </select>
                </label>
              </div>
            </aside>
          </div>
        )}
      </nav>

      {/* Main Content Area */}
      <main className="max-w-[1920px] mx-auto p-6 transition-colors duration-300">
        <Outlet context={{ isDark, billingStatus, setBillingStatus, billingLoading, refreshBillingStatus }} />
      </main>
    </div>
  );
};

export default Layout;
