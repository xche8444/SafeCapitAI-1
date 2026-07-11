import React from 'react';
import { useLocation } from 'react-router-dom';
import { Helmet } from '@dr.pogodin/react-helmet';

// Per-URL SEO configuration
const SEO_CONFIG = {
  '/': {
    title: 'SafeCapitAI — AI-Powered Financial Risk Intelligence for Investors',
    description:
      'Detect hidden financial risks in real-time with AI, NLP, and machine learning. SafeCapitAI analyzes markets, news, and behavioral data for smarter investment decisions.',
  },
  '/chat': {
    title: 'SafeCapitAI Market Copilot — Ask the Market, Get Evidence',
    description:
      'Ask any market question and get a sourced answer assembled from live prices, FinBERT news & social sentiment, whale activity, and central-bank signals.',
  },
  '/landing-chat': {
    title: 'SafeCapitAI — AI-Powered Financial Risk Intelligence for Investors',
    description:
      'Detect hidden financial risks in real-time with AI, NLP, and machine learning. SafeCapitAI analyzes markets, news, and behavioral data for smarter investment decisions.',
  },
  '/pricing': {
    title: 'SafeCapitAI Pricing — Plans for Every Investor | AI Risk Intelligence',
    description:
      'Choose the SafeCapitAI plan that fits your investing needs. Transparent pricing for AI-powered financial risk detection, from individual investors to professionals.',
  },
  '/signup': {
    title: 'Sign Up for SafeCapitAI — Start Detecting Hidden Financial Risks Today',
    description:
      'Create your free SafeCapitAI account and start detecting hidden risks in your portfolio with AI-powered analysis of markets, news, and macroeconomic data.',
  },
  '/login': {
    title: 'Log In to SafeCapitAI — Access Your AI Risk Intelligence Dashboard',
    description:
      'Sign in to your SafeCapitAI account to view your portfolio risk analysis, market insights, and AI-detected financial signals.',
  },
  '/faq': {
    title: 'SafeCapitAI FAQ — Common Questions About AI Financial Risk Detection',
    description:
      'Get answers to common questions about SafeCapitAI. Learn how our AI detects financial risks, supported markets, pricing, security, and getting started.',
  },
  '/contact': {
    title: 'Contact SafeCapitAI — Get in Touch with Our Team',
    description:
      'Reach the SafeCapitAI team for support, sales inquiries, partnerships, or media questions. We respond to all inquiries within one business day.',
  },
  '/userguide': {
    title: 'SafeCapitAI User Guide — How to Use the AI Risk Intelligence Platform',
    description:
      'Step-by-step guide to using SafeCapitAI. Learn how to set up your portfolio, configure risk alerts, interpret AI insights, and get the most from the platform.',
  },
  '/legal': {
    title: 'SafeCapitAI Legal Center — Terms, Policies & Compliance',
    description:
      "Review SafeCapitAI's terms of service, user agreements, compliance information, and regulatory disclosures.",
  },
  '/privacy-policy': {
    title: 'Privacy Policy — How SafeCapitAI Protects Your Data',
    description:
      'Learn how SafeCapitAI collects, uses, and protects your personal and financial information. Our privacy policy explains your rights and our commitments.',
  },
  '/insights': {
    title: 'SafeCapitAI Insights — Financial Risk Intelligence Blog',
    description:
      'Expert analysis on financial markets, risk management, and AI-driven investment strategies from the SafeCapitAI team.',
  },
};

// Default SEO (used for any URL not explicitly listed)
const DEFAULT_SEO = {
  title: 'SafeCapitAI — AI-Powered Financial Risk Intelligence',
  description:
    'Detect hidden financial risks with AI-powered analysis of markets, news, and behavioral data.',
};

// URLs that should NOT be indexed (private/authenticated)
const NO_INDEX_PATHS = [
  '/dashboard',
  '/dashboard-table',
  '/portfolio',
  '/portfolio-neo',
  '/preferences',
  '/checkout',
  '/payment/success',
  '/payment/cancel',
  '/admin',
  '/ai-chat',
  '/analysis',
  '/message-intel',
  '/market-shake',
  '/government',
  '/calendar',
];

const SEORouter = () => {
  const location = useLocation();
  const path = location.pathname;

  // Find matching SEO config
  const seo = SEO_CONFIG[path] || DEFAULT_SEO;

  // Determine if this path should be no-indexed
  const shouldNoIndex = NO_INDEX_PATHS.some(
    (noIndexPath) => path === noIndexPath || path.startsWith(noIndexPath + '/')
  );

  const baseUrl = 'https://www.safecapitai.com';
  const canonicalUrl = `${baseUrl}${path}`;
  const ogImage = `${baseUrl}/favicon-shield-48.png`;

  return (
    <Helmet>
      <title>{seo.title}</title>
      <meta name="description" content={seo.description} />
      <link rel="canonical" href={canonicalUrl} />

      {shouldNoIndex && <meta name="robots" content="noindex, nofollow" />}

      {/* Open Graph */}
      <meta property="og:type" content="website" />
      <meta property="og:title" content={seo.title} />
      <meta property="og:description" content={seo.description} />
      <meta property="og:url" content={canonicalUrl} />
      <meta property="og:site_name" content="SafeCapitAI" />
      <meta property="og:image" content={ogImage} />

      {/* Twitter */}
      <meta name="twitter:card" content="summary_large_image" />
      <meta name="twitter:title" content={seo.title} />
      <meta name="twitter:description" content={seo.description} />
      <meta name="twitter:image" content={ogImage} />
    </Helmet>
  );
};

export default SEORouter;
