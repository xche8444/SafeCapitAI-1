import React, { useEffect, useState, useCallback } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { Helmet } from '@dr.pogodin/react-helmet';
import { Clock, Tag, ChevronLeft, ChevronRight } from 'lucide-react';
import { getApiBaseUrl, joinUrl } from '../services/apiBaseUrl';

const CATEGORIES = [
  { value: '', label: 'All' },
  { value: 'market-analysis', label: 'Market Analysis' },
  { value: 'risk-management', label: 'Risk Management' },
  { value: 'crypto', label: 'Crypto' },
  { value: 'macro', label: 'Macro' },
  { value: 'ai-technology', label: 'AI Technology' },
  { value: 'portfolio-strategy', label: 'Portfolio Strategy' },
  { value: 'regulation', label: 'Regulation' },
  { value: 'general', label: 'General' },
];

export default function InsightsPage() {
  const apiBase = getApiBaseUrl();
  const [searchParams, setSearchParams] = useSearchParams();
  const page = parseInt(searchParams.get('page') || '1', 10);
  const category = searchParams.get('category') || '';

  const [articles, setArticles] = useState([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const perPage = 12;

  const fetchArticles = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams({ page, per_page: perPage });
      if (category) params.append('category', category);
      const res = await fetch(joinUrl(apiBase, `/v1/articles?${params}`));
      if (!res.ok) throw new Error('Failed to load articles');
      const data = await res.json();
      setArticles(data.articles || []);
      setTotal(data.total || 0);
    } catch (err) {
      console.error('Failed to fetch articles:', err);
    } finally {
      setLoading(false);
    }
  }, [page, category, apiBase]);

  useEffect(() => { fetchArticles(); }, [fetchArticles]);

  const totalPages = Math.max(1, Math.ceil(total / perPage));

  const setPage = (p) => {
    const params = new URLSearchParams(searchParams);
    params.set('page', p);
    setSearchParams(params);
    window.scrollTo(0, 0);
  };

  const setCategory = (cat) => {
    const params = new URLSearchParams();
    if (cat) params.set('category', cat);
    params.set('page', '1');
    setSearchParams(params);
  };

  return (
    <>
      <Helmet>
        <title>SafeCapitAI Insights - Financial Risk Intelligence Blog</title>
        <meta name="description" content="Expert analysis on financial markets, risk management, and AI-driven investment strategies from the SafeCapitAI team." />
      </Helmet>

      <div className="max-w-6xl mx-auto">
        {/* Header */}
        <div className="mb-8">
          <h1 className="text-3xl font-bold text-white mb-2">Insights</h1>
          <p className="text-gray-400">
            Expert analysis on financial markets, risk management, and AI-driven investment strategies.
          </p>
        </div>

        {/* Category Filter */}
        <div className="flex flex-wrap gap-2 mb-8">
          {CATEGORIES.map(cat => (
            <button
              key={cat.value}
              onClick={() => setCategory(cat.value)}
              className={`px-3 py-1.5 rounded-lg text-sm transition-colors ${
                category === cat.value
                  ? 'bg-cyan-600 text-white'
                  : 'bg-gray-800 text-gray-400 hover:text-white hover:bg-gray-700'
              }`}
            >
              {cat.label}
            </button>
          ))}
        </div>

        {/* Articles Grid */}
        {loading ? (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            {[...Array(6)].map((_, i) => (
              <div key={i} className="bg-gray-800/50 rounded-xl h-72 animate-pulse" />
            ))}
          </div>
        ) : articles.length === 0 ? (
          <div className="text-center py-16">
            <p className="text-gray-500 text-lg">No articles found.</p>
            {category && (
              <button onClick={() => setCategory('')} className="text-cyan-400 text-sm mt-2 hover:underline">
                Clear filter
              </button>
            )}
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            {articles.map(article => (
              <Link
                key={article.article_id}
                to={`/insights/${article.slug}`}
                className="group block bg-gray-900/50 rounded-xl overflow-hidden border border-gray-800 hover:border-cyan-500/40 transition-all duration-200"
              >
                {article.cover_image ? (
                  <img
                    src={article.cover_image}
                    alt={article.title}
                    className="w-full h-48 object-cover group-hover:scale-[1.02] transition-transform duration-300"
                  />
                ) : (
                  <div className="w-full h-48 bg-gradient-to-br from-gray-800 to-gray-900 flex items-center justify-center">
                    <span className="text-gray-600 text-sm">SafeCapitAI</span>
                  </div>
                )}
                <div className="p-5">
                  <div className="flex items-center gap-2 mb-2">
                    <span className="text-xs bg-cyan-500/20 text-cyan-400 px-2 py-0.5 rounded">
                      {(article.category || '').replace(/-/g, ' ')}
                    </span>
                    <span className="text-xs text-gray-500 flex items-center gap-1">
                      <Clock size={12} />
                      {article.published_at ? new Date(article.published_at).toLocaleDateString() : ''}
                    </span>
                  </div>
                  <h2 className="text-lg font-semibold text-white mb-2 group-hover:text-cyan-400 transition-colors line-clamp-2">
                    {article.title}
                  </h2>
                  <p className="text-sm text-gray-400 line-clamp-3">
                    {article.excerpt}
                  </p>
                  {article.tags?.length > 0 && (
                    <div className="flex items-center gap-1 mt-3 text-xs text-gray-500">
                      <Tag size={12} />
                      {article.tags.slice(0, 3).join(', ')}
                    </div>
                  )}
                </div>
              </Link>
            ))}
          </div>
        )}

        {/* Pagination */}
        {totalPages > 1 && (
          <div className="flex justify-center items-center gap-3 mt-10">
            <button
              onClick={() => setPage(page - 1)}
              disabled={page <= 1}
              className="flex items-center gap-1 px-3 py-1.5 bg-gray-800 rounded-lg text-sm text-gray-300 hover:bg-gray-700 disabled:opacity-30 disabled:cursor-not-allowed transition-colors"
            >
              <ChevronLeft size={16} /> Prev
            </button>
            <span className="text-gray-400 text-sm">
              Page {page} of {totalPages}
            </span>
            <button
              onClick={() => setPage(page + 1)}
              disabled={page >= totalPages}
              className="flex items-center gap-1 px-3 py-1.5 bg-gray-800 rounded-lg text-sm text-gray-300 hover:bg-gray-700 disabled:opacity-30 disabled:cursor-not-allowed transition-colors"
            >
              Next <ChevronRight size={16} />
            </button>
          </div>
        )}
      </div>

      <style>{`
        .line-clamp-2 { display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
        .line-clamp-3 { display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; }
      `}</style>
    </>
  );
}
