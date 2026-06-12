import React, { useEffect, useState, useCallback } from 'react';
import {
  Plus, Edit3, Trash2, Eye, EyeOff, Save, X, ChevronLeft,
  FileText, Globe, Clock, Tag,
} from 'lucide-react';
import ArticleEditor from './ArticleEditor';
import { getApiBaseUrl, joinUrl } from '../../services/apiBaseUrl';

const CATEGORIES = [
  'general', 'market-analysis', 'risk-management', 'crypto',
  'macro', 'ai-technology', 'portfolio-strategy', 'regulation',
];

export default function ArticleManager() {
  const apiBase = getApiBaseUrl();
  const token = localStorage.getItem('cryptoai_access_token') || localStorage.getItem('access_token');
  const headers = {
    'Content-Type': 'application/json',
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  };

  const [articles, setArticles] = useState([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  // Editor state
  const [editing, setEditing] = useState(null); // null = list view, 'new' = create, article object = edit
  const [form, setForm] = useState({
    title: '',
    slug: '',
    excerpt: '',
    body_html: '',
    cover_image: '',
    author_name: 'SafeCapitAI Team',
    meta_title: '',
    meta_desc: '',
    keywords: '',
    category: 'general',
    tags: '',
    status: 'draft',
  });

  const [showSeoFields, setShowSeoFields] = useState(false);
  const [statusFilter, setStatusFilter] = useState('');

  // Fetch articles
  const fetchArticles = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const params = new URLSearchParams({ page, per_page: 20 });
      if (statusFilter) params.append('status', statusFilter);
      const res = await fetch(joinUrl(apiBase, `/v1/admin/articles?${params}`), { headers });
      if (!res.ok) throw new Error(`Failed to fetch articles: ${res.status}`);
      const data = await res.json();
      setArticles(data.articles || []);
      setTotal(data.total || 0);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [page, statusFilter]);

  useEffect(() => { fetchArticles(); }, [fetchArticles]);

  // Reset form for new article
  const startNew = () => {
    setForm({
      title: '', slug: '', excerpt: '', body_html: '',
      cover_image: '', author_name: 'SafeCapitAI Team',
      meta_title: '', meta_desc: '', keywords: '',
      category: 'general', tags: '', status: 'draft',
    });
    setEditing('new');
    setShowSeoFields(false);
  };

  // Load article into form for editing
  const startEdit = (article) => {
    setForm({
      title: article.title || '',
      slug: article.slug || '',
      excerpt: article.excerpt || '',
      body_html: article.body_html || '',
      cover_image: article.cover_image || '',
      author_name: article.author_name || 'SafeCapitAI Team',
      meta_title: article.meta_title || '',
      meta_desc: article.meta_desc || '',
      keywords: (article.keywords || []).join(', '),
      category: article.category || 'general',
      tags: (article.tags || []).join(', '),
      status: article.status || 'draft',
    });
    setEditing(article);
    setShowSeoFields(false);
  };

  // Auto-generate slug from title
  const handleTitleChange = (title) => {
    setForm(prev => ({
      ...prev,
      title,
      slug: editing === 'new'
        ? title.toLowerCase().replace(/[^\w\s-]/g, '').replace(/[\s_]+/g, '-').replace(/-+/g, '-').trim().replace(/^-|-$/g, '')
        : prev.slug,
    }));
  };

  // Save (create or update)
  const handleSave = async (status) => {
    setError('');
    setSuccess('');
    if (!form.title.trim()) { setError('Title is required'); return; }
    if (!form.body_html.trim()) { setError('Article body is required'); return; }

    const payload = {
      title: form.title,
      slug: form.slug || undefined,
      excerpt: form.excerpt || undefined,
      body_html: form.body_html,
      cover_image: form.cover_image || undefined,
      author_name: form.author_name,
      meta_title: form.meta_title || undefined,
      meta_desc: form.meta_desc || undefined,
      keywords: form.keywords ? form.keywords.split(',').map(k => k.trim()).filter(Boolean) : [],
      category: form.category,
      tags: form.tags ? form.tags.split(',').map(t => t.trim()).filter(Boolean) : [],
      status: status || form.status,
    };

    try {
      let res;
      if (editing === 'new') {
        res = await fetch(joinUrl(apiBase, '/v1/admin/articles'), {
          method: 'POST', headers, body: JSON.stringify(payload),
        });
      } else {
        res = await fetch(joinUrl(apiBase, `/v1/admin/articles/${editing.article_id}`), {
          method: 'PUT', headers, body: JSON.stringify(payload),
        });
      }
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || `Failed: ${res.status}`);
      }
      setSuccess(editing === 'new' ? 'Article created!' : 'Article updated!');
      setEditing(null);
      fetchArticles();
    } catch (err) {
      setError(err.message);
    }
  };

  // Publish / Unpublish
  const togglePublish = async (article) => {
    try {
      const action = article.status === 'published' ? 'unpublish' : 'publish';
      const res = await fetch(joinUrl(apiBase, `/v1/admin/articles/${article.article_id}/${action}`), {
        method: 'POST', headers,
      });
      if (!res.ok) throw new Error(`Failed to ${action}`);
      setSuccess(`Article ${action}ed!`);
      fetchArticles();
    } catch (err) {
      setError(err.message);
    }
  };

  // Delete
  const handleDelete = async (article) => {
    if (!window.confirm(`Delete "${article.title}"? This cannot be undone.`)) return;
    try {
      const res = await fetch(joinUrl(apiBase, `/v1/admin/articles/${article.article_id}`), {
        method: 'DELETE', headers,
      });
      if (!res.ok) throw new Error('Failed to delete');
      setSuccess('Article deleted');
      fetchArticles();
    } catch (err) {
      setError(err.message);
    }
  };

  // Image upload handler for the editor
  const handleImageUpload = async (file) => {
    const formData = new FormData();
    formData.append('file', file);
    const res = await fetch(joinUrl(apiBase, '/v1/admin/articles/upload-image'), {
      method: 'POST',
      headers: { ...(token ? { Authorization: `Bearer ${token}` } : {}) },
      body: formData,
    });
    if (!res.ok) throw new Error('Upload failed');
    const data = await res.json();
    return data.url;
  };

  // Clear messages after 4 seconds
  useEffect(() => {
    if (success || error) {
      const t = setTimeout(() => { setSuccess(''); setError(''); }, 4000);
      return () => clearTimeout(t);
    }
  }, [success, error]);

  // ── Editor View ──
  if (editing !== null) {
    return (
      <div className="space-y-4">
        <div className="flex items-center gap-3">
          <button onClick={() => setEditing(null)} className="text-gray-400 hover:text-white p-1">
            <ChevronLeft size={20} />
          </button>
          <h3 className="text-lg font-semibold text-white">
            {editing === 'new' ? 'New Article' : 'Edit Article'}
          </h3>
        </div>

        {error && <div className="bg-red-500/10 border border-red-500/30 text-red-400 px-3 py-2 rounded text-sm">{error}</div>}
        {success && <div className="bg-green-500/10 border border-green-500/30 text-green-400 px-3 py-2 rounded text-sm">{success}</div>}

        {/* Title */}
        <div>
          <label className="text-sm text-gray-400 mb-1 block">Title *</label>
          <input
            type="text"
            value={form.title}
            onChange={e => handleTitleChange(e.target.value)}
            className="w-full bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-white focus:outline-none focus:border-cyan-500"
            placeholder="Article title"
          />
        </div>

        {/* Slug */}
        <div>
          <label className="text-sm text-gray-400 mb-1 block">Slug</label>
          <input
            type="text"
            value={form.slug}
            onChange={e => setForm(prev => ({ ...prev, slug: e.target.value }))}
            className="w-full bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-white focus:outline-none focus:border-cyan-500"
            placeholder="url-friendly-slug (auto-generated from title)"
          />
        </div>

        {/* Category & Author */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label className="text-sm text-gray-400 mb-1 block">Category</label>
            <select
              value={form.category}
              onChange={e => setForm(prev => ({ ...prev, category: e.target.value }))}
              className="w-full bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-white focus:outline-none focus:border-cyan-500"
            >
              {CATEGORIES.map(c => (
                <option key={c} value={c}>{c.replace(/-/g, ' ').replace(/^\w/, ch => ch.toUpperCase())}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="text-sm text-gray-400 mb-1 block">Author</label>
            <input
              type="text"
              value={form.author_name}
              onChange={e => setForm(prev => ({ ...prev, author_name: e.target.value }))}
              className="w-full bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-white focus:outline-none focus:border-cyan-500"
            />
          </div>
        </div>

        {/* Excerpt */}
        <div>
          <label className="text-sm text-gray-400 mb-1 block">Excerpt (short summary for listing cards)</label>
          <textarea
            value={form.excerpt}
            onChange={e => setForm(prev => ({ ...prev, excerpt: e.target.value }))}
            rows={2}
            className="w-full bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-white focus:outline-none focus:border-cyan-500"
            placeholder="1-2 sentence summary"
          />
        </div>

        {/* Cover Image URL */}
        <div>
          <label className="text-sm text-gray-400 mb-1 block">Cover Image URL</label>
          <div className="flex gap-2">
            <input
              type="text"
              value={form.cover_image}
              onChange={e => setForm(prev => ({ ...prev, cover_image: e.target.value }))}
              className="flex-1 bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-white focus:outline-none focus:border-cyan-500"
              placeholder="/uploads/blog/image.jpg or external URL"
            />
            <label className="bg-gray-700 hover:bg-gray-600 text-white px-3 py-2 rounded-lg cursor-pointer text-sm flex items-center gap-1 transition-colors">
              Upload
              <input
                type="file"
                accept="image/*"
                className="hidden"
                onChange={async (e) => {
                  const file = e.target.files[0];
                  if (!file) return;
                  try {
                    const url = await handleImageUpload(file);
                    setForm(prev => ({ ...prev, cover_image: url }));
                  } catch {
                    setError('Cover image upload failed');
                  }
                }}
              />
            </label>
          </div>
          {form.cover_image && (
            <img src={form.cover_image} alt="Cover preview" className="mt-2 h-32 rounded-lg object-cover" />
          )}
        </div>

        {/* Tags */}
        <div>
          <label className="text-sm text-gray-400 mb-1 block">Tags (comma-separated)</label>
          <input
            type="text"
            value={form.tags}
            onChange={e => setForm(prev => ({ ...prev, tags: e.target.value }))}
            className="w-full bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-white focus:outline-none focus:border-cyan-500"
            placeholder="bitcoin, risk, defi"
          />
        </div>

        {/* SEO Fields (collapsible) */}
        <div>
          <button
            type="button"
            onClick={() => setShowSeoFields(!showSeoFields)}
            className="text-sm text-cyan-400 hover:text-cyan-300 flex items-center gap-1"
          >
            <Globe size={14} />
            {showSeoFields ? 'Hide' : 'Show'} SEO Fields
          </button>
          {showSeoFields && (
            <div className="mt-3 space-y-3 pl-4 border-l-2 border-cyan-500/30">
              <div>
                <label className="text-sm text-gray-400 mb-1 block">Meta Title (overrides title in search results)</label>
                <input
                  type="text"
                  value={form.meta_title}
                  onChange={e => setForm(prev => ({ ...prev, meta_title: e.target.value }))}
                  className="w-full bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-white focus:outline-none focus:border-cyan-500"
                />
              </div>
              <div>
                <label className="text-sm text-gray-400 mb-1 block">Meta Description</label>
                <textarea
                  value={form.meta_desc}
                  onChange={e => setForm(prev => ({ ...prev, meta_desc: e.target.value }))}
                  rows={2}
                  className="w-full bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-white focus:outline-none focus:border-cyan-500"
                />
              </div>
              <div>
                <label className="text-sm text-gray-400 mb-1 block">Keywords (comma-separated, for meta tag)</label>
                <input
                  type="text"
                  value={form.keywords}
                  onChange={e => setForm(prev => ({ ...prev, keywords: e.target.value }))}
                  className="w-full bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-white focus:outline-none focus:border-cyan-500"
                  placeholder="financial risk, AI investing, portfolio analysis"
                />
              </div>
            </div>
          )}
        </div>

        {/* Article Body (WYSIWYG) */}
        <div>
          <label className="text-sm text-gray-400 mb-1 block">Article Body *</label>
          <ArticleEditor
            content={form.body_html}
            onChange={html => setForm(prev => ({ ...prev, body_html: html }))}
            onImageUpload={handleImageUpload}
          />
        </div>

        {/* Action Buttons */}
        <div className="flex items-center gap-3 pt-2">
          <button
            onClick={() => handleSave('draft')}
            className="flex items-center gap-1.5 bg-gray-700 hover:bg-gray-600 text-white px-4 py-2 rounded-lg text-sm transition-colors"
          >
            <Save size={16} />
            Save Draft
          </button>
          <button
            onClick={() => handleSave('published')}
            className="flex items-center gap-1.5 bg-cyan-600 hover:bg-cyan-500 text-white px-4 py-2 rounded-lg text-sm transition-colors"
          >
            <Globe size={16} />
            Publish
          </button>
          <button
            onClick={() => setEditing(null)}
            className="flex items-center gap-1.5 text-gray-400 hover:text-white px-4 py-2 text-sm transition-colors"
          >
            <X size={16} />
            Cancel
          </button>
        </div>
      </div>
    );
  }

  // ── List View ──
  const totalPages = Math.max(1, Math.ceil(total / 20));

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <h3 className="text-lg font-semibold text-white flex items-center gap-2">
            <FileText size={20} className="text-cyan-400" />
            Articles ({total})
          </h3>
          <select
            value={statusFilter}
            onChange={e => { setStatusFilter(e.target.value); setPage(1); }}
            className="bg-gray-800 border border-gray-700 rounded px-2 py-1 text-sm text-gray-300"
          >
            <option value="">All</option>
            <option value="draft">Drafts</option>
            <option value="published">Published</option>
            <option value="archived">Archived</option>
          </select>
        </div>
        <button
          onClick={startNew}
          className="flex items-center gap-1.5 bg-cyan-600 hover:bg-cyan-500 text-white px-3 py-1.5 rounded-lg text-sm transition-colors"
        >
          <Plus size={16} />
          New Article
        </button>
      </div>

      {error && <div className="bg-red-500/10 border border-red-500/30 text-red-400 px-3 py-2 rounded text-sm">{error}</div>}
      {success && <div className="bg-green-500/10 border border-green-500/30 text-green-400 px-3 py-2 rounded text-sm">{success}</div>}

      {loading ? (
        <div className="text-center text-gray-500 py-8">Loading articles...</div>
      ) : articles.length === 0 ? (
        <div className="text-center text-gray-500 py-8">
          No articles yet. Click "New Article" to create your first one.
        </div>
      ) : (
        <div className="space-y-2">
          {articles.map(article => (
            <div
              key={article.article_id}
              className="flex items-center justify-between bg-gray-800/50 border border-gray-700 rounded-lg px-4 py-3 hover:border-gray-600 transition-colors"
            >
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2">
                  <span className="text-white font-medium truncate">{article.title}</span>
                  <span className={`text-xs px-1.5 py-0.5 rounded ${
                    article.status === 'published'
                      ? 'bg-green-500/20 text-green-400'
                      : article.status === 'archived'
                      ? 'bg-gray-500/20 text-gray-400'
                      : 'bg-yellow-500/20 text-yellow-400'
                  }`}>
                    {article.status}
                  </span>
                  <span className="text-xs text-gray-500 bg-gray-700/50 px-1.5 py-0.5 rounded">
                    {article.category}
                  </span>
                </div>
                <div className="flex items-center gap-3 mt-1 text-xs text-gray-500">
                  <span className="flex items-center gap-1">
                    <Clock size={12} />
                    {article.published_at ? new Date(article.published_at).toLocaleDateString() : 'Not published'}
                  </span>
                  <span>by {article.author_name}</span>
                  {article.tags?.length > 0 && (
                    <span className="flex items-center gap-1">
                      <Tag size={12} />
                      {article.tags.slice(0, 3).join(', ')}
                    </span>
                  )}
                </div>
              </div>
              <div className="flex items-center gap-1 ml-3">
                <button
                  onClick={() => togglePublish(article)}
                  title={article.status === 'published' ? 'Unpublish' : 'Publish'}
                  className="p-1.5 text-gray-400 hover:text-white transition-colors"
                >
                  {article.status === 'published' ? <EyeOff size={16} /> : <Eye size={16} />}
                </button>
                <button
                  onClick={() => startEdit(article)}
                  title="Edit"
                  className="p-1.5 text-gray-400 hover:text-cyan-400 transition-colors"
                >
                  <Edit3 size={16} />
                </button>
                <button
                  onClick={() => handleDelete(article)}
                  title="Delete"
                  className="p-1.5 text-gray-400 hover:text-red-400 transition-colors"
                >
                  <Trash2 size={16} />
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Pagination */}
      {totalPages > 1 && (
        <div className="flex justify-center gap-2 pt-2">
          {page > 1 && (
            <button onClick={() => setPage(page - 1)} className="px-3 py-1 bg-gray-800 rounded text-gray-300 hover:bg-gray-700 text-sm">Prev</button>
          )}
          <span className="px-3 py-1 text-gray-400 text-sm">Page {page} of {totalPages}</span>
          {page < totalPages && (
            <button onClick={() => setPage(page + 1)} className="px-3 py-1 bg-gray-800 rounded text-gray-300 hover:bg-gray-700 text-sm">Next</button>
          )}
        </div>
      )}
    </div>
  );
}
