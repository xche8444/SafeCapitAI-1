import { apiService } from './api';

const toQuery = (params = {}) => {
  const search = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== '') {
      search.set(key, value);
    }
  });
  return search.toString();
};

export const messageIntelligenceService = {
  async searchAssets(params) {
    const query = toQuery(params);
    return apiService.makeRequest(`/assets/search?${query}`, { method: 'GET' }, '/api');
  },

  async getNewsPage(params) {
    const query = toQuery(params);
    return apiService.makeRequest(`/messages/news/page?${query}`, { method: 'GET' }, '/api');
  },

  async getNewsSummary(params) {
    const query = toQuery(params);
    return apiService.makeRequest(`/messages/news/summary?${query}`, { method: 'GET' }, '/api');
  },

  async getNewsFeed(params) {
    const query = toQuery(params);
    return apiService.makeRequest(`/messages/news/feed?${query}`, { method: 'GET' }, '/api');
  },

  async getNewsCoverage(params) {
    const query = toQuery(params);
    return apiService.makeRequest(`/messages/news/coverage?${query}`, { method: 'GET' }, '/api');
  },

  async refreshNews(params) {
    const query = toQuery(params);
    return apiService.makeRequest(`/messages/news/refresh?${query}`, { method: 'POST' }, '/api');
  },

  async getNewsRefreshStatus(params) {
    const query = toQuery(params);
    return apiService.makeRequest(`/messages/news/refresh-status?${query}`, { method: 'GET' }, '/api');
  },

  async getNewsPipelineStatus(params = {}) {
    const query = toQuery(params);
    return apiService.makeRequest(`/messages/news/pipeline-status?${query}`, { method: 'GET' }, '/api');
  },

  async getGovernmentSummary(params = {}) {
    const query = toQuery(params);
    return apiService.makeRequest(`/messages/government/summary?${query}`, { method: 'GET' }, '/api');
  },

  async getGovernmentPage(params) {
    const query = toQuery(params);
    return apiService.makeRequest(`/messages/government/page?${query}`, { method: 'GET' }, '/api');
  },

  async refreshGovernment(params) {
    const query = toQuery(params);
    return apiService.makeRequest(`/messages/government/refresh?${query}`, { method: 'POST' }, '/api');
  },

  async getGovernmentRefreshStatus(params) {
    const query = toQuery(params);
    return apiService.makeRequest(`/messages/government/refresh-status?${query}`, { method: 'GET' }, '/api');
  },

  async getSocialSummary(params) {
    const query = toQuery(params);
    return apiService.makeRequest(`/messages/social/summary?${query}`, { method: 'GET' }, '/api');
  },

  async getSocialFeed(params) {
    const query = toQuery(params);
    return apiService.makeRequest(`/messages/social/feed?${query}`, { method: 'GET' }, '/api');
  },

  async getSocialPage(params) {
    const query = toQuery(params);
    return apiService.makeRequest(`/messages/social/page?${query}`, { method: 'GET' }, '/api');
  },

  async refreshSocial(params) {
    const query = toQuery(params);
    return apiService.makeRequest(`/messages/social/refresh?${query}`, { method: 'POST' }, '/api');
  },

  async getSocialRefreshStatus(params) {
    const query = toQuery(params);
    return apiService.makeRequest(`/messages/social/refresh-status?${query}`, { method: 'GET' }, '/api');
  },
};
