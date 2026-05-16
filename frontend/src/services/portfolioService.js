import { apiService } from './api';

const getStoredToken = () =>
  localStorage.getItem('cryptoai_access_token') || localStorage.getItem('access_token');

const withAuthHeaders = () => {
  const token = getStoredToken();
  return token ? { Authorization: `Bearer ${token}` } : {};
};

class PortfolioService {
  async getPreferenceList(category = null) {
    return apiService.getPreferenceList(category);
  }

  async searchAssets(query, { limit = 12, market = null } = {}) {
    return apiService.searchWatchlistAssets(query, limit, market);
  }

  async getWatchlistAssets(username) {
    return apiService.getUserPreferenceAssets(username);
  }

  async addWatchlistAsset(username, asset) {
    return apiService.addWatchlistAsset(username, asset);
  }

  async getPortfolio(username) {
    return apiService.makeRequest(
      `/users/${username}/portfolio`,
      {
        method: 'GET',
        headers: withAuthHeaders(),
      },
      '/v1'
    );
  }

  async savePortfolio(username, portfolio) {
    return apiService.makeRequest(
      `/users/${username}/portfolio`,
      {
        method: 'PUT',
        headers: withAuthHeaders(),
        body: JSON.stringify(portfolio),
      },
      '/v1'
    );
  }

  async getPortfolioPage(username, lookbackDays = 400, { forceRefresh = false } = {}) {
    const params = new URLSearchParams({ lookback_days: String(lookbackDays) });
    if (forceRefresh) {
      params.set('refresh', 'true');
    }
    return apiService.makeRequest(
      `/users/${username}/portfolio/page?${params.toString()}`,
      {
        method: 'GET',
        headers: withAuthHeaders(),
      },
      '/v1'
    );
  }

  async getCustomStressScenarios(username) {
    return apiService.makeRequest(
      `/users/${username}/portfolio/stress/custom-scenarios`,
      {
        method: 'GET',
        headers: withAuthHeaders(),
      },
      '/v1'
    );
  }

  async getStressScenarioDetail(username, scenarioKey, lookbackDays = 400, { forceRefresh = false } = {}) {
    const params = new URLSearchParams({ lookback_days: String(lookbackDays) });
    if (forceRefresh) {
      params.set('refresh', 'true');
    }
    return apiService.makeRequest(
      `/users/${username}/portfolio/stress/scenarios/${encodeURIComponent(scenarioKey)}/detail?${params.toString()}`,
      {
        method: 'GET',
        headers: withAuthHeaders(),
      },
      '/v1'
    );
  }

  async previewCustomStressScenario(username, scenario) {
    return apiService.makeRequest(
      `/users/${username}/portfolio/stress/custom-scenarios/preview`,
      {
        method: 'POST',
        headers: withAuthHeaders(),
        body: JSON.stringify(scenario),
      },
      '/v1'
    );
  }

  async saveCustomStressScenario(username, scenario) {
    return apiService.makeRequest(
      `/users/${username}/portfolio/stress/custom-scenarios`,
      {
        method: 'PUT',
        headers: withAuthHeaders(),
        body: JSON.stringify(scenario),
      },
      '/v1'
    );
  }

  async deleteCustomStressScenario(username, scenarioId) {
    return apiService.makeRequest(
      `/users/${username}/portfolio/stress/custom-scenarios`,
      {
        method: 'DELETE',
        headers: withAuthHeaders(),
        body: JSON.stringify({ scenario_id: scenarioId }),
      },
      '/v1'
    );
  }
}

export const portfolioService = new PortfolioService();
export default portfolioService;
