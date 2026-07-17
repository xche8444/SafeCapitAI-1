import React, { useState, useEffect } from 'react';
import { motion } from 'framer-motion';
import { Link, useNavigate, useLocation } from 'react-router-dom';
import logoCombo from '../picture/safecapitai-logo-combo-transparent.png';
import {
  FaBars,
  FaTimes,
  FaSignOutAlt,
  FaUser,
  FaCog,
  FaUserCircle,
  FaCreditCard,
  FaChartLine,
  FaChartBar,
  FaUserShield,
  FaBook,
  FaChevronDown,
  FaComments,
  FaCalendarAlt,
  FaBriefcase,
  FaTachometerAlt,
  FaBolt,
  FaEnvelopeOpenText,
  FaLandmark,
  FaCompass,
  FaRocket,
} from 'react-icons/fa';
import { useAuth } from '../context/AuthContext';
import { apiService } from '../services/api';
import { Button } from './ui/button';
import LanguageSelector from './LanguageSelector';
import { ModeToggle } from './mode-toggle';
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from './ui/dropdown-menu';
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
  SheetTrigger,
} from './ui/sheet';

// Location of the CS50_6 "Chart Pattern" technical-analysis module.
// Defaults to the same-origin gateway path `/chart/` (served live behind the
// main nginx), so it works in deployed environments with no localhost dependency.
// For the local 3-terminal dev flow, set VITE_CHART_PATTERN_URL=http://localhost:3100/chart/.
const CHART_PATTERN_URL =
  import.meta.env.VITE_CHART_PATTERN_URL || '/chart/';

const Navbar = () => {
  const [isOpen, setIsOpen] = useState(false);
  const [marketSentiment, setMarketSentiment] = useState(null);
  const [sentimentLoading, setSentimentLoading] = useState(true);
  const [usingMockData, setUsingMockData] = useState(false);
  const [hasAdminAccess, setHasAdminAccess] = useState(false);
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const currentPath = location.pathname;

  const isRouteActive = (...routes) =>
    routes.some((route) => {
      if (route === '/') {
        return currentPath === '/';
      }
      return currentPath === route || currentPath.startsWith(`${route}/`);
    });

  const navActiveState = {
    chat: isRouteActive('/', '/chat'),
    guide: isRouteActive('/userguide'),
    pricing: isRouteActive('/pricing', '/checkout', '/payment/success', '/payment/cancel'),
    calendar: isRouteActive('/calendar'),
    dashboard: isRouteActive('/dashboard', '/dashboard-redesign'),
    portfolio: isRouteActive('/portfolio', '/portfolio-neo'),
    fragilityMonitor: isRouteActive('/analysis/balance-sheet', '/analysis/fragility-monitor'),
    marketShake: isRouteActive('/analysis/market-shake', '/market-shake'),
    messages: isRouteActive('/message-intel', '/analysis/messages'),
    government: isRouteActive('/government'),
    login: isRouteActive('/login'),
    signup: isRouteActive('/signup'),
    admin: isRouteActive('/admin'),
    insights: isRouteActive('/insights'),
  };

  const intelligenceActive =
    navActiveState.marketShake ||
    navActiveState.government ||
    navActiveState.calendar;

  const settingsActive =
    navActiveState.guide ||
    navActiveState.pricing ||
    navActiveState.admin;

  const navButtonClass = (active = false, tone = 'quiet') =>
    [
      'group relative inline-flex h-10 items-center justify-center gap-2 whitespace-nowrap rounded-lg px-3 text-sm font-semibold transition-all duration-200',
      'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-400/45',
      active
        ? 'border border-teal-300/45 bg-teal-300/14 text-foreground shadow-[0_10px_28px_rgba(13,148,136,0.16)]'
        : 'border border-transparent text-muted-foreground hover:border-border/80 hover:bg-muted/70 hover:text-foreground',
      tone === 'primary'
        ? 'border-teal-300/40 bg-gradient-to-r from-teal-400/20 to-amber-300/18 text-foreground hover:border-teal-300/60 hover:from-teal-400/26 hover:to-amber-300/24'
        : '',
    ]
      .filter(Boolean)
      .join(' ');

  const mobileButtonClass = (active = false) =>
    [
      'h-11 w-full justify-start rounded-lg px-3 text-sm font-semibold',
      active
        ? 'border-teal-300/45 bg-teal-300/14 text-foreground'
        : 'border-border/70 bg-card/40 text-muted-foreground hover:bg-muted/70 hover:text-foreground',
    ]
      .join(' ');

  const routeTo = (path) => {
    navigate(path);
  };

  const closeAndRouteTo = (path) => {
    navigate(path);
    setIsOpen(false);
  };

  const handleLogout = () => {
    logout();
    navigate('/');
  };

  const roleIsAdmin = String(user?.role || '').toLowerCase() === 'admin';
  const isAdmin = roleIsAdmin || hasAdminAccess;

  const intelligenceItems = [
    {
      label: 'Market Stress',
      path: '/analysis/market-shake',
      icon: FaBolt,
      active: navActiveState.marketShake,
      description: 'Stress moves and shock radar',
    },
    {
      label: 'Policy Radar',
      path: '/government',
      icon: FaLandmark,
      active: navActiveState.government,
      description: 'Policy and macro pulse',
    },
    {
      label: 'Event Calendar',
      path: '/calendar',
      icon: FaCalendarAlt,
      active: navActiveState.calendar,
      description: 'Events and scheduled catalysts',
    },
  ];

  useEffect(() => {
    const checkMockMode = async () => {
      try {
        const response = await apiService.makeRequest('/mock/scenarios', {
          method: 'GET',
        }, '/api');
        if (response.success && response.using_mock_data) {
          setUsingMockData(true);
          sessionStorage.setItem('usingMockData', 'true');
        } else {
          sessionStorage.setItem('usingMockData', 'false');
        }
      } catch (error) {
        console.error('Error checking mock mode:', error);
        sessionStorage.setItem('usingMockData', 'false');
      }
    };

    checkMockMode();
  }, []);

  useEffect(() => {
    if (location.pathname === '/research') {
      const fetchMarketSentiment = async () => {
        try {
          setSentimentLoading(true);
          const response = await apiService.makeRequest('/sentiment', {
            method: 'GET',
          });

          if (response && response.market_sentiment && Array.isArray(response.market_sentiment)) {
            setMarketSentiment({
              score: response.market_sentiment[0],
              label: response.market_sentiment[1],
            });
          }
        } catch (error) {
          console.error('Error fetching market sentiment:', error);
        } finally {
          setSentimentLoading(false);
        }
      };

      fetchMarketSentiment();
    } else {
      setMarketSentiment(null);
      setSentimentLoading(true);
    }
  }, [location.pathname]);

  useEffect(() => {
    let mounted = true;
    const probeAdminAccess = async () => {
      if (roleIsAdmin) {
        if (mounted) setHasAdminAccess(true);
        return;
      }
      try {
        const token =
          localStorage.getItem('cryptoai_access_token') ||
          localStorage.getItem('access_token');
        await apiService.makeRequest('/admin/users?limit=1&offset=0', {
          method: 'GET',
          ...(token
            ? {
                headers: {
                  Authorization: `Bearer ${token}`,
                },
              }
            : {}),
        });
        if (mounted) setHasAdminAccess(true);
      } catch (_) {
        if (mounted) setHasAdminAccess(false);
      }
    };
    probeAdminAccess();
    return () => {
      mounted = false;
    };
  }, [user, roleIsAdmin]);

  const NavButton = ({ active, children, icon: Icon, path, tone }) => (
    <motion.button
      type="button"
      whileHover={{ y: -1 }}
      whileTap={{ scale: 0.98 }}
      onClick={() => routeTo(path)}
      aria-current={active ? 'page' : undefined}
      className={navButtonClass(active, tone)}
    >
      {Icon ? <Icon className="text-[13px]" /> : null}
      {children}
      {active ? (
        <span className="absolute inset-x-3 -bottom-[9px] h-[2px] rounded-full bg-gradient-to-r from-teal-300 to-amber-300" />
      ) : null}
    </motion.button>
  );

  // Opens the CS50_6 technical-analysis module in a new tab (separate app).
  const ChartPatternButton = () => (
    <motion.a
      href={CHART_PATTERN_URL}
      target="_blank"
      rel="noopener noreferrer"
      whileHover={{ y: -1 }}
      whileTap={{ scale: 0.98 }}
      className={navButtonClass(false, 'primary')}
    >
      <FaChartBar className="text-[13px]" />
      Chart Pattern
    </motion.a>
  );

  const MenuRouteItem = ({ item, onSelect = routeTo }) => {
    const Icon = item.icon;
    return (
      <DropdownMenuItem
        onClick={() => onSelect(item.path)}
        className={[
          'items-start gap-3 rounded-lg px-3 py-3',
          item.active ? 'bg-teal-400/10 text-foreground' : '',
        ].join(' ')}
      >
        <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-border/70 bg-muted/50 text-teal-400">
          <Icon className="text-sm" />
        </span>
        <span className="min-w-0">
          <span className="block text-sm font-semibold">{item.label}</span>
          <span className="mt-0.5 block text-xs leading-5 text-muted-foreground">
            {item.description}
          </span>
        </span>
      </DropdownMenuItem>
    );
  };

  return (
    <motion.nav
      className="fixed left-0 right-0 top-0 z-50 border-b border-border/65 bg-background/86 shadow-[0_18px_60px_rgba(2,6,23,0.08)] backdrop-blur-2xl"
      initial={{ y: -100 }}
      animate={{ y: 0 }}
      transition={{ duration: 0.6, ease: 'easeOut' }}
    >
      <div className="mx-auto px-4 py-3 sm:px-6">
        <div className="flex items-center justify-between gap-4">
          <div className="flex min-w-0 items-center gap-3">
            <motion.div whileHover={{ scale: 1.02 }} whileTap={{ scale: 0.98 }}>
              <Link to="/" className="flex items-center">
                <img
                  src={logoCombo}
                  alt="SafeCapitAI Logo"
                  className="h-12 w-auto object-contain drop-shadow-[0_0_10px_rgba(45,212,191,0.22)]"
                />
              </Link>
            </motion.div>

            {usingMockData && (
              <motion.div
                className="hidden rounded-full border border-amber-400/35 bg-amber-400/12 px-3 py-1 text-xs font-bold text-amber-600 dark:text-amber-300 lg:inline-flex"
                initial={{ opacity: 0, scale: 0.9 }}
                animate={{ opacity: 1, scale: 1 }}
                transition={{ duration: 0.3 }}
              >
                Demo Mode
              </motion.div>
            )}

            {location.pathname === '/research' && !sentimentLoading && marketSentiment && (
              <motion.div
                className="hidden min-w-[280px] items-center gap-2 rounded-lg border border-border/70 bg-card/55 px-3 py-2 lg:flex"
                initial={{ opacity: 0, x: -14 }}
                animate={{ opacity: 1, x: 0 }}
                transition={{ duration: 0.35, delay: 0.1 }}
              >
                <FaChartLine className="text-sm text-teal-400" />
                <span className="text-xs text-muted-foreground">Market Sentiment</span>
                <span className="text-xs font-bold text-teal-400">
                  {marketSentiment.label.charAt(0).toUpperCase() + marketSentiment.label.slice(1)}
                </span>
                <span className={`text-xs font-semibold ${
                  marketSentiment.score > 0.1 ? 'text-green-500' :
                  marketSentiment.score < -0.1 ? 'text-red-500' :
                  'text-amber-500'
                }`}>
                  ({marketSentiment.score > 0 ? '+' : ''}{marketSentiment.score.toFixed(4)})
                </span>
              </motion.div>
            )}
          </div>

          <div className="hidden items-center gap-2 md:flex">
            <div className="flex items-center gap-1 rounded-xl border border-border/70 bg-card/55 p-1 shadow-sm">
              {user ? (
                <>
                  <NavButton active={navActiveState.chat} icon={FaComments} path="/" tone="primary">
                    Copilot
                  </NavButton>
                  <NavButton active={navActiveState.dashboard} icon={FaTachometerAlt} path="/dashboard-redesign">
                    Dashboard
                  </NavButton>
                  <ChartPatternButton />
                  {/* Message Intelligence temporarily hidden from the UI (route/code kept)
                  <NavButton active={navActiveState.messages} icon={FaEnvelopeOpenText} path="/message-intel" tone="primary">
                    Message Intelligence
                  </NavButton> */}
                  <NavButton active={navActiveState.portfolio} icon={FaBriefcase} path="/portfolio-neo">
                    Portfolio Lab
                  </NavButton>
                  <NavButton active={navActiveState.fragilityMonitor} icon={FaCompass} path="/analysis/balance-sheet">
                    Balance Sheet
                  </NavButton>
                  <NavButton active={navActiveState.pricing} icon={FaCreditCard} path="/pricing" tone="primary">
                    Pricing
                  </NavButton>
                  <NavButton active={navActiveState.insights} icon={FaBook} path="/insights">
                    Insights
                  </NavButton>
                </>
              ) : (
                <>
                  <NavButton active={navActiveState.chat} icon={FaComments} path="/" tone="primary">
                    Copilot
                  </NavButton>
                  <NavButton active={navActiveState.dashboard} icon={FaTachometerAlt} path="/dashboard-redesign">
                    Dashboard
                  </NavButton>
                  <ChartPatternButton />
                  {/* Message Intelligence temporarily hidden from the UI (route/code kept)
                  <NavButton active={navActiveState.messages} icon={FaEnvelopeOpenText} path="/message-intel" tone="primary">
                    Message Intelligence
                  </NavButton> */}
                  <NavButton active={navActiveState.portfolio} icon={FaBriefcase} path="/portfolio-neo">
                    Portfolio Lab
                  </NavButton>
                  <NavButton active={navActiveState.fragilityMonitor} icon={FaCompass} path="/analysis/balance-sheet">
                    Balance Sheet
                  </NavButton>
                  <NavButton active={navActiveState.pricing} icon={FaCreditCard} path="/pricing" tone="primary">
                    Pricing
                  </NavButton>
                  <NavButton active={navActiveState.insights} icon={FaBook} path="/insights">
                    Insights
                  </NavButton>
                </>
              )}

              <DropdownMenu>
                <DropdownMenuTrigger asChild>
                  <motion.button
                    type="button"
                    whileHover={{ y: -1 }}
                    whileTap={{ scale: 0.98 }}
                    aria-current={intelligenceActive ? 'page' : undefined}
                    className={navButtonClass(intelligenceActive)}
                  >
                    <FaCompass className="text-[13px]" />
                    Market Hub
                    <FaChevronDown className="text-[11px] opacity-70 transition-transform group-data-[state=open]:rotate-180" />
                    {intelligenceActive ? (
                      <span className="absolute inset-x-3 -bottom-[9px] h-[2px] rounded-full bg-gradient-to-r from-teal-300 to-amber-300" />
                    ) : null}
                  </motion.button>
                </DropdownMenuTrigger>
                <DropdownMenuContent align="end" className="w-80 border-border/75 bg-background/96 p-2 shadow-2xl">
                  <DropdownMenuLabel className="px-3 py-2">
                    <span className="block text-xs font-bold uppercase text-muted-foreground">
                      Market Hub
                    </span>
                  </DropdownMenuLabel>
                  {intelligenceItems.map((item) => (
                    <MenuRouteItem key={item.path} item={item} />
                  ))}
                </DropdownMenuContent>
              </DropdownMenu>
            </div>

            {!user ? (
              <>
                <NavButton active={navActiveState.login} icon={FaUser} path="/login">
                  Log In
                </NavButton>
                <DropdownMenu>
                  <DropdownMenuTrigger asChild>
                    <motion.button
                      type="button"
                      whileHover={{ y: -1 }}
                      whileTap={{ scale: 0.98 }}
                      aria-current={navActiveState.signup || settingsActive ? 'page' : undefined}
                      className={navButtonClass(navActiveState.signup, 'primary')}
                    >
                      <FaRocket className="text-[13px]" />
                      Sign Up
                      <FaChevronDown className="text-[11px] opacity-70" />
                    </motion.button>
                  </DropdownMenuTrigger>
                  <DropdownMenuContent align="end" className="w-56 border-border/75 bg-background/96 p-2">
                    <DropdownMenuItem onClick={() => routeTo('/signup')}>
                      <FaUser className="text-base text-teal-400" />
                      <span>Sign Up</span>
                    </DropdownMenuItem>
                    <DropdownMenuItem onClick={() => routeTo('/userguide')}>
                      <FaBook className="text-base text-teal-400" />
                      <span>Guide</span>
                    </DropdownMenuItem>
                    <DropdownMenuItem onClick={() => routeTo('/pricing')}>
                      <FaCreditCard className="text-base text-teal-400" />
                      <span>Pricing</span>
                    </DropdownMenuItem>
                  </DropdownMenuContent>
                </DropdownMenu>
              </>
            ) : (
              <DropdownMenu>
                <DropdownMenuTrigger asChild>
                  <motion.button
                    type="button"
                    whileHover={{ y: -1 }}
                    whileTap={{ scale: 0.98 }}
                    className="flex h-11 items-center gap-2 rounded-xl border border-border/75 bg-card/65 py-1 pl-1.5 pr-3 text-sm font-semibold shadow-sm transition-all hover:bg-muted/65"
                  >
                    <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-teal-400 to-amber-300 text-slate-950">
                      <FaUser className="text-sm" />
                    </span>
                    <span className="max-w-[120px] truncate">{user.name}</span>
                    <FaChevronDown className="text-[11px] text-muted-foreground" />
                  </motion.button>
                </DropdownMenuTrigger>
                <DropdownMenuContent align="end" className="w-72 border-border/75 bg-background/96 p-2">
                  <DropdownMenuLabel>
                    <div className="flex items-center gap-3 py-2">
                      <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-gradient-to-br from-teal-400 to-amber-300 text-slate-950">
                        <FaUserCircle className="text-xl" />
                      </div>
                      <div className="min-w-0">
                        <span className="block truncate font-semibold text-foreground">{user.name}</span>
                        <span className="block truncate text-xs font-medium text-teal-500">@{user.username}</span>
                        <span className="block truncate text-xs text-muted-foreground">{user.email}</span>
                      </div>
                    </div>
                  </DropdownMenuLabel>
                  <DropdownMenuSeparator />
                  <DropdownMenuItem onClick={() => routeTo('/preferences')}>
                    <FaCog className="text-base text-teal-400" />
                    <span>Preferences</span>
                  </DropdownMenuItem>
                  <DropdownMenuItem onClick={() => routeTo('/userguide')}>
                    <FaBook className="text-base text-teal-400" />
                    <span>Guide</span>
                  </DropdownMenuItem>
                  <DropdownMenuItem onClick={() => routeTo('/pricing')}>
                    <FaCreditCard className="text-base text-teal-400" />
                    <span>Pricing</span>
                  </DropdownMenuItem>
                  {isAdmin ? (
                    <DropdownMenuItem onClick={() => routeTo('/admin')}>
                      <FaUserShield className="text-base text-teal-400" />
                      <span>Admin</span>
                    </DropdownMenuItem>
                  ) : null}
                  <DropdownMenuSeparator />
                  <DropdownMenuItem
                    onClick={handleLogout}
                    className="text-red-500 focus:bg-red-500/10 focus:text-red-500"
                  >
                    <FaSignOutAlt className="text-base" />
                    <span>Logout</span>
                  </DropdownMenuItem>
                </DropdownMenuContent>
              </DropdownMenu>
            )}
            <LanguageSelector />
            <ModeToggle />
          </div>

          <div className="md:hidden">
            <Sheet open={isOpen} onOpenChange={setIsOpen}>
              <SheetTrigger asChild>
                <Button variant="ghost" size="icon" aria-label="Open navigation menu">
                  {isOpen ? <FaTimes className="text-lg" /> : <FaBars className="text-lg" />}
                </Button>
              </SheetTrigger>
              <SheetContent side="right" className="w-[320px] border-border/75 sm:w-[400px]">
                <SheetHeader>
                  <SheetTitle className="text-left">Navigation</SheetTitle>
                </SheetHeader>

                <div className="mt-6 flex flex-col gap-5 pb-10">
                  {user ? (
                    <div className="flex items-center gap-3 rounded-xl border border-border bg-card/50 p-4">
                      <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-gradient-to-br from-teal-400 to-amber-300 text-slate-950">
                        <FaUser className="text-lg" />
                      </div>
                      <div className="min-w-0">
                        <span className="block truncate text-sm font-semibold text-foreground">{user.name}</span>
                        <span className="block truncate text-xs font-medium text-teal-500">@{user.username}</span>
                        <span className="block truncate text-xs text-muted-foreground">{user.email}</span>
                      </div>
                    </div>
                  ) : (
                    <div className="flex items-center justify-between rounded-xl border border-border bg-card/50 p-3">
                      <span className="text-sm font-semibold text-muted-foreground">Theme</span>
                      <ModeToggle />
                    </div>
                  )}

                  <LanguageSelector compact />

                  {location.pathname === '/research' && !sentimentLoading && marketSentiment && (
                    <div className="rounded-xl border border-border bg-card/50 p-4">
                      <div className="mb-2 flex items-center gap-2 text-teal-400">
                        <FaChartLine />
                        <span className="text-sm font-semibold">Market Sentiment</span>
                      </div>
                      <span className="block text-sm font-bold text-teal-400">
                        {marketSentiment.label.charAt(0).toUpperCase() + marketSentiment.label.slice(1)}
                      </span>
                      <span className={`text-xs font-semibold ${
                        marketSentiment.score > 0.1 ? 'text-green-500' :
                        marketSentiment.score < -0.1 ? 'text-red-500' :
                        'text-amber-500'
                      }`}>
                        ({marketSentiment.score > 0 ? '+' : ''}{marketSentiment.score.toFixed(4)})
                      </span>
                    </div>
                  )}

                  <div className="grid gap-2">
                    <span className="px-1 text-[11px] font-bold uppercase text-muted-foreground">Work</span>
                    <Button
                      variant="secondary"
                      onClick={() => closeAndRouteTo('/')}
                      aria-current={navActiveState.chat ? 'page' : undefined}
                      className={mobileButtonClass(navActiveState.chat)}
                    >
                      <FaComments /> Copilot
                    </Button>
                    <Button
                      variant="secondary"
                      onClick={() => closeAndRouteTo('/dashboard-redesign')}
                      aria-current={navActiveState.dashboard ? 'page' : undefined}
                      className={mobileButtonClass(navActiveState.dashboard)}
                    >
                      <FaTachometerAlt /> Dashboard
                    </Button>
                    <Button
                      variant="secondary"
                      onClick={() => {
                        window.open(CHART_PATTERN_URL, '_blank', 'noopener,noreferrer');
                        setIsOpen(false);
                      }}
                      className={mobileButtonClass(false)}
                    >
                      <FaChartBar /> Chart Pattern
                    </Button>
                    {/* Message Intelligence temporarily hidden from the UI (route/code kept)
                    <Button
                      variant="secondary"
                      onClick={() => closeAndRouteTo('/message-intel')}
                      aria-current={navActiveState.messages ? 'page' : undefined}
                      className={mobileButtonClass(navActiveState.messages)}
                    >
                      <FaEnvelopeOpenText /> Message Intelligence
                    </Button> */}
                    <Button
                      variant="secondary"
                      onClick={() => closeAndRouteTo('/portfolio-neo')}
                      aria-current={navActiveState.portfolio ? 'page' : undefined}
                      className={mobileButtonClass(navActiveState.portfolio)}
                    >
                      <FaBriefcase /> Portfolio Lab
                    </Button>
                    <Button
                      variant="secondary"
                      onClick={() => closeAndRouteTo('/analysis/balance-sheet')}
                      aria-current={navActiveState.fragilityMonitor ? 'page' : undefined}
                      className={mobileButtonClass(navActiveState.fragilityMonitor)}
                    >
                      <FaCompass /> Balance Sheet
                    </Button>
                    <Button
                      variant="secondary"
                      onClick={() => closeAndRouteTo('/insights')}
                      aria-current={navActiveState.insights ? 'page' : undefined}
                      className={mobileButtonClass(navActiveState.insights)}
                    >
                      <FaBook /> Insights
                    </Button>
                  </div>

                  <div className="grid gap-2">
                    <span className="px-1 text-[11px] font-bold uppercase text-muted-foreground">Market Hub</span>
                    {intelligenceItems.map((item) => {
                      const Icon = item.icon;
                      return (
                        <Button
                          key={item.path}
                          variant="secondary"
                          onClick={() => closeAndRouteTo(item.path)}
                          aria-current={item.active ? 'page' : undefined}
                          className={mobileButtonClass(item.active)}
                        >
                          <Icon /> {item.label}
                        </Button>
                      );
                    })}
                  </div>

                  <div className="grid gap-2">
                    <span className="px-1 text-[11px] font-bold uppercase text-muted-foreground">Account</span>
                    {user ? (
                      <>
                        <Button
                          variant="secondary"
                          onClick={() => closeAndRouteTo('/preferences')}
                          className={mobileButtonClass(false)}
                        >
                          <FaCog /> Preferences
                        </Button>
                        <Button
                          variant="secondary"
                          onClick={() => closeAndRouteTo('/userguide')}
                          aria-current={navActiveState.guide ? 'page' : undefined}
                          className={mobileButtonClass(navActiveState.guide)}
                        >
                          <FaBook /> User Guide
                        </Button>
                        <Button
                          variant="secondary"
                          onClick={() => closeAndRouteTo('/pricing')}
                          aria-current={navActiveState.pricing ? 'page' : undefined}
                          className={mobileButtonClass(navActiveState.pricing)}
                        >
                          <FaCreditCard /> Pricing
                        </Button>
                        {isAdmin ? (
                          <Button
                            variant="secondary"
                            onClick={() => closeAndRouteTo('/admin')}
                            aria-current={navActiveState.admin ? 'page' : undefined}
                            className={mobileButtonClass(navActiveState.admin)}
                          >
                            <FaUserShield /> Admin
                          </Button>
                        ) : null}
                        <Button variant="destructive" onClick={() => { handleLogout(); setIsOpen(false); }} className="h-11 w-full justify-start rounded-lg">
                          <FaSignOutAlt /> Logout
                        </Button>
                      </>
                    ) : (
                      <>
                        <Button
                          variant="secondary"
                          onClick={() => closeAndRouteTo('/userguide')}
                          aria-current={navActiveState.guide ? 'page' : undefined}
                          className={mobileButtonClass(navActiveState.guide)}
                        >
                          <FaBook /> User Guide
                        </Button>
                        <Button
                          variant="secondary"
                          onClick={() => closeAndRouteTo('/pricing')}
                          aria-current={navActiveState.pricing ? 'page' : undefined}
                          className={mobileButtonClass(navActiveState.pricing)}
                        >
                          <FaCreditCard /> Pricing
                        </Button>
                        <Button
                          variant="secondary"
                          onClick={() => closeAndRouteTo('/login')}
                          aria-current={navActiveState.login ? 'page' : undefined}
                          className={mobileButtonClass(navActiveState.login)}
                        >
                          <FaUser /> Log In
                        </Button>
                        <Button
                          onClick={() => closeAndRouteTo('/signup')}
                          aria-current={navActiveState.signup ? 'page' : undefined}
                          className="h-11 w-full justify-start rounded-lg border border-teal-300/40 bg-gradient-to-r from-teal-300 to-amber-300 px-3 text-sm font-extrabold text-slate-950 hover:from-teal-200 hover:to-amber-200"
                        >
                          <FaRocket /> Sign Up
                        </Button>
                      </>
                    )}
                  </div>
                </div>
              </SheetContent>
            </Sheet>
          </div>
        </div>
      </div>
    </motion.nav>
  );
};

export default Navbar;
