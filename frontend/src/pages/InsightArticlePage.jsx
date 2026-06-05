import React, { useEffect, useState } from 'react';
import { useParams, Link } from 'react-router-dom';
import { Helmet } from '@dr.pogodin/react-helmet';
import { Clock, Tag, ChevronLeft, User } from 'lucide-react';
import { getApiBaseUrl, joinUrl } from '../services/apiBaseUrl';

export default function InsightArticlePage() {
  const { slug } = useParams();
  const apiBase = getApiBaseUrl();
  const [article, setArticle] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    const fetchArticle = async () => {
      setLoading(true);
      setError('');
      try {
        const res = await fetch(joinUrl(apiBase, `/v1/articles/${slug}`));
        if (res.status === 404) { setError('Article not found'); return; }
        if (!res.ok) throw new Error('Failed to load article');
        const data = await res.json();
        setArticle(data);
      } catch (err) {
        setError(err.message);
      } finally {
        setLoading(false);
      }
    };
    fetchArticle();
    window.scrollTo(0, 0);
  }, [slug, apiBase]);

  if (loading) {
    return (
      <div className="max-w-4xl mx-auto">
        <div className="animate-pulse space-y-4">
          <div className="h-6 bg-gray-800 rounded w-1/4" />
          <div className="h-64 bg-gray-800 rounded-xl" />
          <div className="h-8 bg-gray-800 rounded w-3/4" />
          <div className="h-4 bg-gray-800 rounded w-1/2" />
          <div className="space-y-2 mt-8">
            {[...Array(8)].map((_, i) => <div key={i} className="h-4 bg-gray-800 rounded" />)}
          </div>
        </div>
      </div>
    );
  }

  if (error || !article) {
    return (
      <div className="max-w-4xl mx-auto text-center py-16">
        <p className="text-gray-500 text-lg mb-4">{error || 'Article not found'}</p>
        <Link to="/insights" className="text-cyan-400 hover:underline">
          &larr; Back to Insights
        </Link>
      </div>
    );
  }

  const pubDate = article.published_at ? new Date(article.published_at).toLocaleDateString('en-US', {
    year: 'numeric', month: 'long', day: 'numeric',
  }) : '';
  const metaTitle = article.meta_title || article.title;
  const metaDesc = article.meta_desc || article.excerpt || '';
  const baseUrl = 'https://www.safecapitai.com';

  return (
    <>
      <Helmet>
        <title>{metaTitle} | SafeCapitAI Insights</title>
        <meta name="description" content={metaDesc} />
        <link rel="canonical" href={`${baseUrl}/insights/${article.slug}`} />
        <meta property="og:type" content="article" />
        <meta property="og:title" content={metaTitle} />
        <meta property="og:description" content={metaDesc} />
        <meta property="og:url" content={`${baseUrl}/insights/${article.slug}`} />
        {article.cover_image && <meta property="og:image" content={article.cover_image} />}
        <meta name="twitter:card" content="summary_large_image" />
        <meta name="twitter:title" content={metaTitle} />
        <meta name="twitter:description" content={metaDesc} />
        {article.keywords?.length > 0 && (
          <meta name="keywords" content={article.keywords.join(', ')} />
        )}
        <script type="application/ld+json">{JSON.stringify({
          "@context": "https://schema.org",
          "@type": "Article",
          headline: article.title,
          datePublished: article.published_at,
          dateModified: article.updated_at || article.published_at,
          author: { "@type": "Organization", name: article.author_name || "SafeCapitAI" },
          publisher: { "@type": "Organization", name: "SafeCapitAI", url: baseUrl },
          description: metaDesc,
          mainEntityOfPage: `${baseUrl}/insights/${article.slug}`,
          ...(article.cover_image ? { image: article.cover_image } : {}),
        })}</script>
      </Helmet>

      <div className="max-w-4xl mx-auto">
        {/* Back link */}
        <Link
          to="/insights"
          className="inline-flex items-center gap-1 text-cyan-400 text-sm hover:underline mb-6"
        >
          <ChevronLeft size={16} />
          Back to Insights
        </Link>

        {/* Cover image */}
        {article.cover_image && (
          <img
            src={article.cover_image}
            alt={article.title}
            className="w-full rounded-xl mb-8 max-h-96 object-cover"
          />
        )}

        {/* Meta info */}
        <div className="flex flex-wrap items-center gap-3 mb-4 text-sm">
          <span className="bg-cyan-500/20 text-cyan-400 px-2 py-0.5 rounded">
            {(article.category || '').replace(/-/g, ' ')}
          </span>
          {pubDate && (
            <span className="text-gray-500 flex items-center gap-1">
              <Clock size={14} />
              {pubDate}
            </span>
          )}
          <span className="text-gray-500 flex items-center gap-1">
            <User size={14} />
            {article.author_name || 'SafeCapitAI Team'}
          </span>
        </div>

        {/* Title */}
        <h1 className="text-3xl md:text-4xl font-bold text-white mb-6">
          {article.title}
        </h1>

        {/* Article body */}
        <div
          className="article-body"
          dangerouslySetInnerHTML={{ __html: article.body_html }}
        />

        {/* Tags */}
        {article.tags?.length > 0 && (
          <div className="flex flex-wrap items-center gap-2 mt-8 pt-6 border-t border-gray-800">
            <Tag size={14} className="text-gray-500" />
            {article.tags.map(tag => (
              <Link
                key={tag}
                to={`/insights?category=${encodeURIComponent(tag)}`}
                className="text-xs bg-gray-800 text-gray-400 px-2 py-1 rounded hover:bg-gray-700 transition-colors"
              >
                {tag}
              </Link>
            ))}
          </div>
        )}

        {/* Back to insights */}
        <div className="mt-10 pt-6 border-t border-gray-800">
          <Link
            to="/insights"
            className="text-cyan-400 hover:underline text-sm inline-flex items-center gap-1"
          >
            <ChevronLeft size={16} />
            More Insights
          </Link>
        </div>
      </div>

      <style>{`
        .article-body h2 { font-size: 1.5rem; font-weight: 700; margin-top: 2rem; margin-bottom: 0.75rem; color: #e5e7eb; }
        .article-body h3 { font-size: 1.25rem; font-weight: 600; margin-top: 1.5rem; margin-bottom: 0.5rem; color: #d1d5db; }
        .article-body h4 { font-size: 1.1rem; font-weight: 600; margin-top: 1.25rem; margin-bottom: 0.5rem; color: #d1d5db; }
        .article-body p { margin-bottom: 1rem; line-height: 1.75; color: #9ca3af; }
        .article-body ul, .article-body ol { margin-bottom: 1rem; padding-left: 1.5rem; color: #9ca3af; }
        .article-body ul { list-style-type: disc; }
        .article-body ol { list-style-type: decimal; }
        .article-body li { margin-bottom: 0.25rem; line-height: 1.7; }
        .article-body a { color: #22d3ee; text-decoration: underline; }
        .article-body blockquote { border-left: 3px solid #22d3ee; padding-left: 1rem; margin: 1.5rem 0; color: #6b7280; font-style: italic; }
        .article-body pre { background: #1f2937; padding: 1rem; border-radius: 0.5rem; margin: 1rem 0; overflow-x: auto; }
        .article-body code { font-family: monospace; font-size: 0.9em; }
        .article-body img { max-width: 100%; border-radius: 0.5rem; margin: 1.5rem 0; }
      `}</style>
    </>
  );
}
