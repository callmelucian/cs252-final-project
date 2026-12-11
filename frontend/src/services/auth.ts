import { authApi, type BackendAuthConfig, type BackendUser } from './api';
import type { PipelinePreferences, UserProfile } from '../types';

const AUTH_LOCAL_KEY = 'lecture_seg_mock_user_v1';
const AUTH_SESSION_KEY = 'lecture_seg_mock_user_session_v1';
const PREFS_KEY = 'lecture_seg_pipeline_prefs_v1';
const USE_MOCK = import.meta.env.VITE_USE_MOCK === '1';

export const DEFAULT_MOCK_USER: UserProfile = {
  id: 'usr_sterling',
  username: 'sterling@cs.stanford.edu',
  name: 'Prof. Alexander Sterling',
  email: 'sterling@cs.stanford.edu',
  initials: 'AS',
  role: 'admin',
};

export const DEFAULT_PIPELINE_PREFERENCES: PipelinePreferences = {
  enableVerification: true,
  aiProvider: 'gemini',
  maxResults: 10,
};

const MAX_RESULTS_CHOICES: PipelinePreferences['maxResults'][] = [5, 10, 20];

function mapBackendUser(user: BackendUser): UserProfile {
  return {
    id: user.user_id,
    username: user.username,
    name: user.display_name,
    email: user.username,
    initials: user.initials,
    role: user.role,
  };
}

function extractAuthErrorMessage(err: unknown, fallback: string): string {
  const res = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
  if (res && typeof res === 'object' && 'message' in res && typeof (res as { message?: unknown }).message === 'string') {
    return (res as { message: string }).message;
  }
  if (typeof res === 'string') return res;
  if (Array.isArray(res) && res.length > 0 && typeof res[0]?.msg === 'string') {
    return res[0].msg;
  }
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

export const authService = {
  async fetchConfig(): Promise<BackendAuthConfig> {
    if (USE_MOCK) {
      return { allow_registration: true, allow_user_uploads: true };
    }
    try {
      return await authApi.getConfig();
    } catch {
      return { allow_registration: true, allow_user_uploads: true };
    }
  },

  async fetchCurrentUser(): Promise<UserProfile | null> {
    if (USE_MOCK) {
      try {
        const raw =
          window.localStorage.getItem(AUTH_LOCAL_KEY) ||
          window.sessionStorage.getItem(AUTH_SESSION_KEY);
        if (!raw) return null;
        return JSON.parse(raw) as UserProfile;
      } catch {
        return null;
      }
    }
    try {
      const user = await authApi.me();
      return mapBackendUser(user);
    } catch {
      return null;
    }
  },

  async loginWithPassword(
    identifier: string,
    password: string,
    rememberSession: boolean
  ): Promise<UserProfile> {
    const cleanId = identifier.trim();
    if (!cleanId) {
      throw new Error('Please enter your username or institutional email.');
    }
    if (!password) {
      throw new Error('Please enter your password.');
    }

    if (USE_MOCK) {
      const user = { ...DEFAULT_MOCK_USER, username: cleanId.toLowerCase(), email: cleanId };
      if (rememberSession) window.localStorage.setItem(AUTH_LOCAL_KEY, JSON.stringify(user));
      else window.sessionStorage.setItem(AUTH_SESSION_KEY, JSON.stringify(user));
      return user;
    }

    try {
      const user = await authApi.login(cleanId, password, rememberSession);
      return mapBackendUser(user);
    } catch (err) {
      throw new Error(extractAuthErrorMessage(err, 'Invalid username or password.'));
    }
  },

  async registerAccount(
    username: string,
    password: string,
    displayName: string | undefined,
    rememberSession: boolean
  ): Promise<UserProfile> {
    const cleanUsername = username.trim();
    if (cleanUsername.length < 3) {
      throw new Error('Username must be at least 3 characters.');
    }
    if (/\s/.test(cleanUsername)) {
      throw new Error('Username must not contain spaces.');
    }
    if (password.length < 8) {
      throw new Error('Password must be at least 8 characters.');
    }

    if (USE_MOCK) {
      const user = {
        ...DEFAULT_MOCK_USER,
        username: cleanUsername.toLowerCase(),
        email: cleanUsername,
        name: displayName?.trim() || cleanUsername,
        role: 'user' as const,
      };
      if (rememberSession) window.localStorage.setItem(AUTH_LOCAL_KEY, JSON.stringify(user));
      else window.sessionStorage.setItem(AUTH_SESSION_KEY, JSON.stringify(user));
      return user;
    }

    try {
      const user = await authApi.register(cleanUsername, password, displayName?.trim(), rememberSession);
      return mapBackendUser(user);
    } catch (err) {
      throw new Error(extractAuthErrorMessage(err, 'Could not create account.'));
    }
  },

  async logout(): Promise<void> {
    if (USE_MOCK) {
      window.localStorage.removeItem(AUTH_LOCAL_KEY);
      window.sessionStorage.removeItem(AUTH_SESSION_KEY);
      return;
    }
    try {
      await authApi.logout();
    } catch {
      // Clear client state even if session already expired.
    }
  },

  async changePassword(currentPassword: string, newPassword: string): Promise<void> {
    try {
      await authApi.changePassword(currentPassword, newPassword);
    } catch (err) {
      throw new Error(extractAuthErrorMessage(err, 'Could not update password.'));
    }
  },

  async deleteAccount(password: string): Promise<void> {
    if (!password) {
      throw new Error('Please enter your password to confirm account removal.');
    }
    if (USE_MOCK) {
      window.localStorage.removeItem(AUTH_LOCAL_KEY);
      window.sessionStorage.removeItem(AUTH_SESSION_KEY);
      return;
    }
    try {
      await authApi.deleteAccount(password);
    } catch (err) {
      throw new Error(extractAuthErrorMessage(err, 'Could not remove account.'));
    }
  },

  getPreferences(): PipelinePreferences {
    try {
      const raw = window.localStorage.getItem(PREFS_KEY);
      if (!raw) return DEFAULT_PIPELINE_PREFERENCES;
      // Keep only known, valid fields (older versions stored options that did nothing).
      const stored = JSON.parse(raw) as Partial<PipelinePreferences>;
      return {
        enableVerification:
          typeof stored.enableVerification === 'boolean'
            ? stored.enableVerification
            : DEFAULT_PIPELINE_PREFERENCES.enableVerification,
        aiProvider: ['gemini', 'claude', 'hf_local', 'none'].includes(stored.aiProvider as string)
          ? (stored.aiProvider as PipelinePreferences['aiProvider'])
          : DEFAULT_PIPELINE_PREFERENCES.aiProvider,
        maxResults: MAX_RESULTS_CHOICES.includes(stored.maxResults as PipelinePreferences['maxResults'])
          ? (stored.maxResults as PipelinePreferences['maxResults'])
          : DEFAULT_PIPELINE_PREFERENCES.maxResults,
      };
    } catch {
      return DEFAULT_PIPELINE_PREFERENCES;
    }
  },

  savePreferences(prefs: PipelinePreferences): PipelinePreferences {
    try {
      window.localStorage.setItem(PREFS_KEY, JSON.stringify(prefs));
    } catch {
      // Ignore storage quota errors
    }
    return prefs;
  },
};

export const mockAuthService = authService;
