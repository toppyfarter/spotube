import { MediaAlert } from '../types';

export const APP_ICON = '/src/assets/images/streamvault_app_icon_1797050076630.jpg';
export const COVER_SYNTH = '/src/assets/images/cover_synth_album_1797050078456.jpg';
export const COVER_LOFI = '/src/assets/images/cover_lofi_playlist_1797050077826.jpg';

export interface MediaSample {
  id: string;
  label: string;
  subtitle: string;
  appPackage: MediaAlert['appPackage'];
  appName: MediaAlert['appName'];
  source: 'spotify' | 'youtube';
  isPlaylist: boolean;
  preview: MediaAlert['preview'];
}

export const MEDIA_SAMPLES: MediaSample[] = [
  {
    id: 'spotify-playlist',
    label: 'Midnight Glass Essentials',
    subtitle: 'Spotify Playlist · 4 tracks',
    appPackage: 'com.spotify.music',
    appName: 'Spotify',
    source: 'spotify',
    isPlaylist: true,
    preview: {
      source: 'spotify',
      title: 'Midnight Glass Essentials',
      subtitle: 'Spotify Playlist · 4 tracks',
      thumbnailUrl: COVER_SYNTH,
      durationSec: 842,
      isPlaylist: true,
      itemCount: 4,
      canonicalUrl: 'https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M',
      entries: [
        {
          index: 1,
          title: 'Refraction Echoes',
          subtitle: 'Kiasmos',
          durationSec: 234,
          url: 'https://open.spotify.com/track/4uLU6hMCjMI75M1A2tKUQC',
        },
        {
          index: 2,
          title: 'Cobalt Horizon',
          subtitle: 'Tycho',
          durationSec: 198,
          url: 'https://open.spotify.com/track/0VjIjW4GlUZAMYd2vXMi3b',
        },
        {
          index: 3,
          title: 'Amber Fluted Light',
          subtitle: 'Rival Consoles',
          durationSec: 215,
          url: 'https://open.spotify.com/track/7qiZfU4dY1lWllzX7mPBI3',
        },
        {
          index: 4,
          title: 'Analog Dusk',
          subtitle: 'Nils Frahm',
          durationSec: 195,
          url: 'https://open.spotify.com/track/1BxfuPKGuaTgP7aM0Bbdwr',
        },
      ],
    },
  },
  {
    id: 'youtube-playlist',
    label: 'Rainy Tokyo Turntable Mix',
    subtitle: 'YouTube Playlist · 3 tracks',
    appPackage: 'com.google.android.youtube',
    appName: 'YouTube',
    source: 'youtube',
    isPlaylist: true,
    preview: {
      source: 'youtube',
      title: 'Rainy Tokyo Turntable Mix',
      subtitle: 'YouTube Playlist · 3 videos',
      thumbnailUrl: COVER_LOFI,
      durationSec: 690,
      isPlaylist: true,
      itemCount: 3,
      canonicalUrl: 'https://www.youtube.com/playlist?list=PLFgquLnL59alCl_2TQvOiD5Vgm1hCaGSI',
      entries: [
        {
          index: 1,
          title: 'Shibuya Rain Study Beats',
          subtitle: 'Kudasaibeats',
          durationSec: 210,
          url: 'https://www.youtube.com/watch?v=5qap5aO4i9A',
        },
        {
          index: 2,
          title: 'Tungsten Window Loops',
          subtitle: 'Jinsang',
          durationSec: 228,
          url: 'https://www.youtube.com/watch?v=DWcJFNfaw9c',
        },
        {
          index: 3,
          title: 'Late Train Vinyl Session',
          subtitle: 'eevee',
          durationSec: 252,
          url: 'https://www.youtube.com/watch?v=lTRiuFIWV54',
        },
      ],
    },
  },
  {
    id: 'spotify-song',
    label: 'Signal in the Glass',
    subtitle: 'Spotify Song · Single',
    appPackage: 'com.spotify.music',
    appName: 'Spotify',
    source: 'spotify',
    isPlaylist: false,
    preview: {
      source: 'spotify',
      title: 'Signal in the Glass',
      subtitle: 'Bicep',
      thumbnailUrl: COVER_SYNTH,
      durationSec: 248,
      isPlaylist: false,
      itemCount: 1,
      canonicalUrl: 'https://open.spotify.com/track/3n3Ppam7vgaVa1iaRUc9Lp',
      entries: [
        {
          index: 1,
          title: 'Signal in the Glass',
          subtitle: 'Bicep',
          durationSec: 248,
          url: 'https://open.spotify.com/track/3n3Ppam7vgaVa1iaRUc9Lp',
        },
      ],
    },
  },
  {
    id: 'ytm-song',
    label: 'Midnight Vinyl Session (Live)',
    subtitle: 'YouTube Music · Single',
    appPackage: 'com.google.android.apps.youtube.music',
    appName: 'YouTube Music',
    source: 'youtube',
    isPlaylist: false,
    preview: {
      source: 'youtube',
      title: 'Midnight Vinyl Session (Live)',
      subtitle: 'Nujabes Tribute Ensemble',
      thumbnailUrl: COVER_LOFI,
      durationSec: 274,
      isPlaylist: false,
      itemCount: 1,
      canonicalUrl: 'https://music.youtube.com/watch?v=jfKfPfyJRdk',
      entries: [
        {
          index: 1,
          title: 'Midnight Vinyl Session (Live)',
          subtitle: 'Nujabes Tribute Ensemble',
          durationSec: 274,
          url: 'https://music.youtube.com/watch?v=jfKfPfyJRdk',
        },
      ],
    },
  },
];

export function formatDuration(seconds: number): string {
  if (!seconds || seconds <= 0) return '0:00';
  const hrs = Math.floor(seconds / 3600);
  const mins = Math.floor((seconds % 3600) / 60);
  const secs = Math.floor(seconds % 60);
  if (hrs > 0) {
    return `${hrs}:${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
  }
  return `${mins}:${String(secs).padStart(2, '0')}`;
}
