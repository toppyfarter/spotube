export type MediaSource = 'spotify' | 'youtube';
export type DownloadMode = 'audio' | 'video';
export type SettingsTier = 'default' | 'advanced';
export type SearchStyle = 'simple' | 'strict';
export type ThemeMode = 'dark' | 'light';

export interface TrackItem {
  index: number;
  title: string;
  subtitle: string;
  durationSec: number;
  url: string;
}

export interface MediaInfo {
  source: MediaSource;
  title: string;
  subtitle: string;
  thumbnailUrl: string;
  durationSec: number;
  isPlaylist: boolean;
  itemCount: number;
  canonicalUrl: string;
  entries: TrackItem[];
}

export interface PermissionState {
  storage: boolean;
  notifications: boolean;
  listener: boolean;
}

export interface AppConfig {
  theme: ThemeMode;
  downloadDir: string;
  tier: SettingsTier;
  autoDetect: boolean;
  mode: DownloadMode;
  videoFormat: 'mp4' | 'mkv' | 'webm';
  audioFormat: 'mp3' | 'm4a' | 'flac' | 'opus' | 'wav';
  searchStyle: SearchStyle;
}

export interface HistoryItem {
  id: string;
  title: string;
  subtitle: string;
  source: MediaSource;
  mode: DownloadMode;
  format: string;
  savedPath: string;
  timestamp: string;
  thumbnailUrl: string;
  trackCount: number;
}

export interface MediaAlert {
  id: string;
  appPackage: 'com.spotify.music' | 'com.google.android.youtube' | 'com.google.android.apps.youtube.music';
  appName: 'Spotify' | 'YouTube' | 'YouTube Music';
  source: MediaSource;
  isPlaylist: boolean;
  preview: MediaInfo;
  detectedAt: string;
}

export interface SourceFile {
  path: string;
  name: string;
  language: 'kotlin' | 'xml' | 'toml' | 'kts';
  content: string;
}
