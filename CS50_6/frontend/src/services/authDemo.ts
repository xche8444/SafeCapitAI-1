export type DemoUserMode = 'guest' | 'authenticated_free';

const DEMO_EMAIL_KEY = 'safeguardDemoUserEmail';
const DEMO_MODE_KEY = 'safeguardDemoUserMode';

export const demoAuth = {
  continueAsGuest() {
    localStorage.setItem(DEMO_EMAIL_KEY, 'guest@safeguard.local');
    localStorage.setItem(DEMO_MODE_KEY, 'guest');
  },

  signIn(email: string) {
    const normalized = email.trim().toLowerCase() || 'demo@safeguard.local';
    localStorage.setItem(DEMO_EMAIL_KEY, normalized);
    localStorage.setItem(DEMO_MODE_KEY, 'authenticated_free');
  },

  register(email: string) {
    const normalized = email.trim().toLowerCase() || 'new-user@safeguard.local';
    localStorage.setItem(DEMO_EMAIL_KEY, normalized);
    localStorage.setItem(DEMO_MODE_KEY, 'authenticated_free');
  },

  getMode(): DemoUserMode {
    return (localStorage.getItem(DEMO_MODE_KEY) as DemoUserMode | null) ?? 'authenticated_free';
  },
};
