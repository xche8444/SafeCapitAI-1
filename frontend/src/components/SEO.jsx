import React from 'react';
import { Helmet } from 'react-helmet-async';

/**
 * Reusable SEO component for per-page meta tags.
 *
 * Usage:
 *   <SEO
 *     title="Page Title"
 *     description="Page description for search results"
 *     path="/pricing"
 *   />
 */
const SEO = ({
  title,
  description,
  path = '',
  image = 'https://www.safecapitai.com/favicon-shield-48.png',
  noindex = false,
}) => {
  const baseUrl = 'https://www.safecapitai.com';
  const fullUrl = `${baseUrl}${path}`;
  const fullTitle = title || 'SafeCapitAI — AI-Powered Financial Risk Intelligence';
  const fullDescription =
    description ||
    'Detect hidden financial risks with AI-powered analysis of markets, news, and behavioral data.';

  return (
    <Helmet>
      {/* Basic */}
      <title>{fullTitle}</title>
      <meta name="description" content={fullDescription} />
      <link rel="canonical" href={fullUrl} />

      {noindex && <meta name="robots" content="noindex, nofollow" />}

      {/* Open Graph */}
      <meta property="og:type" content="website" />
      <meta property="og:title" content={fullTitle} />
      <meta property="og:description" content={fullDescription} />
      <meta property="og:url" content={fullUrl} />
      <meta property="og:site_name" content="SafeCapitAI" />
      <meta property="og:image" content={image} />

      {/* Twitter */}
      <meta name="twitter:card" content="summary_large_image" />
      <meta name="twitter:title" content={fullTitle} />
      <meta name="twitter:description" content={fullDescription} />
      <meta name="twitter:image" content={image} />
    </Helmet>
  );
};

export default SEO;
