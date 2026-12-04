import type { PipelinePreferences, UserProfile } from '../types';

const AUTH_LOCAL_KEY = 'lecture_seg_mock_user_v1';
const AUTH_SESSION_KEY = 'lecture_seg_mock_user_session_v1';
const PREFS_KEY = 'lecture_seg_pipeline_prefs_v1';

export const DEFAULT_MOCK_USER: UserProfile = {
  id: 'usr_sterling',
  name: 'Prof. Alexander Sterling',
  email: 'sterling@cs.stanford.edu',
  initials: 'AS',
};

export const DEFAULT_PIPELINE_PREFERENCES: PipelinePreferences = {
  enableVerification: true,
  aiProvider: 'gemini',
  maxResults: 10,
};

const MAX_RESULTS_CHOICES: PipelinePreferences['maxResults'][] = [5, 10, 20];

function deriveProfileFromIdentifier(identifier: string): UserProfile {
  const trimmed = identifier.trim();
  if (!trimmed || trimmed.toLowerCase() === DEFAULT_MOCK_USER.email.toLowerCase()) {
    return DEFAULT_MOCK_USER;
  }

  const localPart = trimmed.includes('@') ? trimmed.split('@')[0] : trimmed;
  const words = localPart
    .split(/[._\-\s]+/)
    .filter(Boolean)
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1));

  const name = words.length > 0 ? words.join(' ') : 'Workspace User';
  const initials =
    words.length >= 2
      ? `${words[0][0]}${words[words.length - 1][0]}`.toUpperCase()
      : name.slice(0, 2).toUpperCase();

  return {
    id: `usr_${localPart.toLowerCase().replace(/[^a-z0-9]/g, '') || 'user'}`,
    name,
    email: trimmed.includes('@') ? trimmed : `${localPart}@institution.edu`,
    initials,
  };
}

export const mockAuthService = {
  getCurrentUser(): UserProfile | null {
    try {
      const raw =
        window.localStorage.getItem(AUTH_LOCAL_KEY) ||
        window.sessionStorage.getItem(AUTH_SESSION_KEY);
      if (!raw) return null;
      const parsed = JSON.parse(raw) as UserProfile;
      if (parsed && parsed.email && parsed.name) {
        return parsed;
      }
      return null;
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
      throw new Error('Please enter your institutional email or username.');
    }
    if (!password || password.length < 4) {
      throw new Error('Please enter a valid password (at least 4 characters).');
    }

    // Mock delay to simulate an async authentication request until backend /auth/login exists.
    await new Promise((resolve) => window.setTimeout(resolve, 250));

    const user = deriveProfileFromIdentifier(cleanId);
    window.localStorage.removeItem(AUTH_LOCAL_KEY);
    window.sessionStorage.removeItem(AUTH_SESSION_KEY);

    if (rememberSession) {
      window.localStorage.setItem(AUTH_LOCAL_KEY, JSON.stringify(user));
    } else {
      window.sessionStorage.setItem(AUTH_SESSION_KEY, JSON.stringify(user));
    }

    return user;
  },

  logout(): void {
    window.localStorage.removeItem(AUTH_LOCAL_KEY);
    window.sessionStorage.removeItem(AUTH_SESSION_KEY);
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
