import React from 'react';
import { BrowserRouter as Router, Routes, Route, Navigate, useLocation } from 'react-router-dom';
import { AuthProvider, useAuth } from './context/AuthContext';
import { CryptoDataProvider } from './context/CryptoDataContext'; 
import { ThemeProvider } from './components/theme-provider';
import Navbar from './components/Navbar';
import Footer from './components/Footer';
import CryptoTable from './components/CryptoTable';
import Login from './pages/Login';
import Signup from './pages/Signup';
import Dashboard from './pages/Dashboard';
import DashboardRedesign from './pages/DashboardRedesign';
import Preferences from './pages/Preferences';
import Pricing from './pages/Pricing';
import Checkout from './pages/Checkout';
import ProtectedRoute from './components/ProtectedRoute';
import AIChatOllama from './pages/AIChatOllama';
import AIChatbot from './components/AIchatbot';
import ComprehensiveTable from './components/ComprehensiveTable';
import FuturesAnalyze from './pages/Analysis/FuturesAnalyze';
import TickerAnalyze from './pages/Analysis/TickerAnalyze';
import MarketShakePage from './pages/Analysis/MarketShakePage';
import FragilityMonitorPage from './pages/Analysis/FragilityMonitorPage';
import MessageIntelPage from './pages/Analysis/MessageIntelPage';
import MessagePipelinePage from './pages/Analysis/MessagePipelinePage';
import CalendarPage from './pages/CalendarPage';
import Userguide from './pages/Userguide';
import CopilotChat from './pages/CopilotChat';
import LandingChat_new from './pages/LandingChat_new';
import PaymentSuccess from './pages/PaymentSuccess.jsx';
import PaymentCancel from './pages/PaymentCancel.jsx';
import AdminPanel from './pages/AdminPanel.jsx';
import ProfileSection from './pages/ProfileSection';
import GovernmentPage from './pages/GovernmentPage';
import PortfolioPage from './pages/PortfolioPage';
import PortfolioNeoPage from './pages/PortfolioNeoPage';
import LegalAccessGate from "./components/LegalAccessGate";
import ScrollToTop from './components/ScrollToTop';
import LegalCenterPage from './pages/LegalCenterPage';
import FAQPage from './pages/FAQPage';
import PrivacyPolicy from './pages/PrivacyPolicy';
import ContactUs from './pages/ContactUs';
import SEORouter from './components/SEORouter';
import InsightsPage from './pages/InsightsPage';
import InsightArticlePage from './pages/InsightArticlePage';
import { I18nProvider } from './i18n/I18nProvider.jsx';

function LegacyMessageIntelligenceRedirect() {
  const location = useLocation();
  return <Navigate to={`/message-intel${location.search || ''}`} replace />;
}

function LegacyMessagePipelineRedirect() {
  return <Navigate to="/admin/message-pipeline" replace />;
}

// Copilot split: logged-out visitors get the guided (rule-based) landing chat;
// signed-in users get the smart Market Copilot.
function CopilotGate() {
  const { user, loading } = useAuth();
  if (loading) {
    // Visible loading state — a bare dark div reads as a "black screen" if the
    // session-restore request is slow.
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#05060a]">
        <div className="flex items-center gap-3 text-sm text-slate-400">
          <span className="h-4 w-4 animate-spin rounded-full border-2 border-slate-600 border-t-cyan-400" />
          Loading workspace…
        </div>
      </div>
    );
  }
  return user ? <CopilotChat /> : <LandingChat_new />;
}

function AppShell() {
  const location = useLocation();
  const path = location?.pathname || '/';
  const hideGate =
  path.startsWith('/admin') ||
  path.startsWith('/legal') ||
  path.startsWith('/faq') ||
  path.startsWith('/privacy-policy') ||
  path.startsWith('/contact') ||
  path.startsWith('/insights');
  const isLandingChatPage = path === '/' || path === '/chat' || path === '/landing-chat' || path === '/landing-chat-smart';
  const isAuthPage = path === '/login';
  const isPortfolioNeoPage = path === '/portfolio-neo';
  const isMessageIntelPage = path === '/message-intel';
  const isFragilityMonitorPage = path === '/analysis/balance-sheet' || path === '/analysis/fragility-monitor';
  const isFullBleedPage = isLandingChatPage || isAuthPage || isPortfolioNeoPage || isMessageIntelPage || isFragilityMonitorPage;
  
  // Logic to hide AI Chatbot button on certain pages
  //const hideAI = path.startsWith('/research') || path.startsWith('/ai-chat');
  const hideAI = isLandingChatPage || path.startsWith('/ai-chat') || isPortfolioNeoPage || isMessageIntelPage || isFragilityMonitorPage;

  // Logic to hide Footer on full-screen chat pages
  //const hideFooter = path === '/landing-chat' || path === '/ai-chat';
  const hideFooter = isLandingChatPage || path === '/ai-chat' || isPortfolioNeoPage || isMessageIntelPage || isFragilityMonitorPage;


  return (
    <div className="min-h-screen bg-background font-sans antialiased flex flex-col">
      <ScrollToTop />
      {!hideGate && <LegalAccessGate />}
      <Navbar />
      <main className={`flex-1 ${isFullBleedPage ? 'p-0' : 'px-4 pt-32 pb-8'} ${isPortfolioNeoPage || isMessageIntelPage ? 'bg-[#07080a]' : ''}`}>
        <Routes>
          {/* Copilot — logged-out: guided landing chat; logged-in: smart Market Copilot */}
          <Route path="/" element={<CopilotGate />} />
          <Route path="/chat" element={<CopilotGate />} />
          {/* Guided (rule-based) chat, always reachable at its legacy URL */}
          <Route path="/landing-chat" element={<LandingChat_new />} />
          <Route path="/landing-chat-smart" element={<Navigate to="/chat" replace />} />
          <Route path="/chat-next" element={<Navigate to="/" replace />} />
          {/* <Route path="/" element={<ComprehensiveTable isLandingPage={true} />} /> */}
          <Route path="/dashboard-table" element={<ComprehensiveTable />} />
          <Route path="/login" element={<Login />} />
          <Route path="/signup" element={<Signup />} />
          <Route path="/pricing" element={<Pricing />} />
          <Route path="/checkout" element={<Checkout />} />
          {/* Open to anonymous visitors — only the smart chat ("/", "/chat" when
              logged in) and account/admin pages stay behind login. */}
          <Route path="/dashboard" element={<Navigate to="/dashboard-redesign" replace />} />
          <Route path="/dashboard-redesign" element={<DashboardRedesign />} />
          <Route path="/dashboard-legacy" element={<Dashboard />} />
          <Route path="/portfolio" element={<PortfolioPage />} />
          <Route path="/portfolio-neo" element={<PortfolioNeoPage />} />
          <Route
            path="/preferences"
            element={
              <ProtectedRoute>
                <Preferences />
              </ProtectedRoute>
            }
          />
          <Route path="/ai-chat" element={<AIChatOllama />} />
          <Route path="/analysis/ticker" element={<TickerAnalyze />} />
          <Route path="/analysis/futures" element={<FuturesAnalyze />} />
          <Route path="/analysis/balance-sheet" element={<FragilityMonitorPage />} />
          <Route path="/analysis/fragility-monitor" element={<Navigate to="/analysis/balance-sheet" replace />} />
          <Route path="/analysis/market-shake" element={<MarketShakePage />} />
          <Route
            path="/analysis/messages"
            element={<LegacyMessageIntelligenceRedirect />}
          />
          <Route
            path="/message-intel"
            element={
              <ProtectedRoute>
                <MessageIntelPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/analysis/messages/pipeline"
            element={<LegacyMessagePipelineRedirect />}
          />
          <Route
            path="/admin/message-pipeline"
            element={
              <ProtectedRoute>
                <MessagePipelinePage />
              </ProtectedRoute>
            }
          />
          <Route path="/market-shake" element={<MarketShakePage />} />
          <Route path="/government" element={<GovernmentPage />} />
          <Route path="/calendar" element={<CalendarPage />} />
          <Route path="/userguide" element={<Userguide />} />
          <Route path="/payment/success" element={<PaymentSuccess />} />
          <Route path="/payment/cancel" element={<PaymentCancel />} />
          <Route
            path="/admin"
            element={
              <ProtectedRoute>
                <AdminPanel />
              </ProtectedRoute>
            }
          />
          <Route path="/legal" element={<LegalCenterPage />} />
          <Route path="/faq" element={<FAQPage />} />
          <Route path="/privacy-policy" element={<PrivacyPolicy />} />
          <Route path="/contact" element={<ContactUs />} />
          <Route path="/insights" element={<InsightsPage />} />
          <Route path="/insights/:slug" element={<InsightArticlePage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>
      
      {!hideAI && <AIChatbot />}
      
      {/* Conditionally render Footer */}
      {!hideFooter && <Footer />}
    </div>
  );
}

function App() {
  return (
    <ThemeProvider defaultTheme="dark" storageKey="crypto-ui-theme">
      <I18nProvider>
        <AuthProvider>
          <Router>
            <SEORouter />
            <AppShell />
          </Router>
        </AuthProvider>
      </I18nProvider>
    </ThemeProvider>
  );
}

export default App;
