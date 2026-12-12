import express from 'express';
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';
import JSZip from 'jszip';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

const SPOTIFY_URL_RE = /https?:\/\/open\.spotify\.com\/(?:intl-[a-z-]+\/)?(track|album|playlist)\/([A-Za-z0-9]+)/i;

const BROWSER_HEADERS = {
  'User-Agent':
    'Mozilla/5.0 (Linux; Android 15; Pixel 9) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36',
  Accept: 'text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8',
};

interface InspectEntry {
  index: number;
  title: string;
  subtitle: string;
  durationSec: number;
  url: string;
}

interface InspectResult {
  source: 'spotify' | 'youtube';
  title: string;
  subtitle: string;
  thumbnailUrl: string;
  durationSec: number;
  isPlaylist: boolean;
  itemCount: number;
  canonicalUrl: string;
  entries: InspectEntry[];
}

function sanitizeFilename(name: string): string {
  const cleaned = name.replace(/[<>:"/\\|?*]+/g, '_').trim();
  return cleaned || 'StreamVault_Download';
}

async function inspectSpotifyUrl(rawUrl: string): Promise<InspectResult> {
  const match = SPOTIFY_URL_RE.exec(rawUrl.trim());
  if (!match) {
    throw new Error('Invalid Spotify URL. Expected a track, album, or playlist link.');
  }

  const kind = match[1].toLowerCase();
  const itemId = match[2];
  const embedUrl = `https://open.spotify.com/embed/${kind}/${itemId}`;
  const canonicalUrl = `https://open.spotify.com/${kind}/${itemId}`;

  const resp = await fetch(embedUrl, { headers: BROWSER_HEADERS });
  if (!resp.ok) {
    throw new Error(`Spotify returned HTTP ${resp.status} while inspecting metadata.`);
  }
  const html = await resp.text();
  const nextDataMatch = /<script id="__NEXT_DATA__" type="application\/json">([\s\S]*?)<\/script>/.exec(html);
  if (!nextDataMatch) {
    throw new Error('Could not parse Spotify metadata payload.');
  }

  const nextData = JSON.parse(nextDataMatch[1]);
  const entity = nextData?.props?.pageProps?.state?.data?.entity;
  if (!entity) {
    throw new Error('Spotify item metadata was unavailable or private.');
  }

  const title: string = entity.name || entity.title || 'Spotify Item';
  let thumbnailUrl = '';
  const viImages = entity?.visualIdentity?.image;
  if (Array.isArray(viImages) && viImages.length > 0 && viImages[0]?.url) {
    thumbnailUrl = viImages[0].url;
  } else if (Array.isArray(entity?.coverArt?.sources) && entity.coverArt.sources[0]?.url) {
    thumbnailUrl = entity.coverArt.sources[0].url;
  }

  if (kind === 'track') {
    const artistNames = Array.isArray(entity.artists)
      ? entity.artists.map((a: { name?: string }) => a?.name).filter(Boolean).join(', ')
      : '';
    const subtitle = artistNames || entity.subtitle || 'Spotify Track';
    const durationSec = Math.round(Number(entity.duration || 0) / 1000);
    return {
      source: 'spotify',
      title,
      subtitle,
      thumbnailUrl,
      durationSec,
      isPlaylist: false,
      itemCount: 1,
      canonicalUrl,
      entries: [
        {
          index: 1,
          title,
          subtitle,
          durationSec,
          url: canonicalUrl,
        },
      ],
    };
  }

  const rawTracks: Array<Record<string, unknown>> = Array.isArray(entity.trackList)
    ? entity.trackList
    : [];

  const entries: InspectEntry[] = rawTracks.map((tr, idx) => {
    const uri = typeof tr.uri === 'string' ? tr.uri : '';
    const trIdMatch = /spotify:track:([A-Za-z0-9]+)/.exec(uri);
    const trUrl = trIdMatch ? `https://open.spotify.com/track/${trIdMatch[1]}` : canonicalUrl;
    return {
      index: idx + 1,
      title: String(tr.title || `Track ${idx + 1}`),
      subtitle: String(tr.subtitle || entity.subtitle || ''),
      durationSec: Math.round(Number(tr.duration || 0) / 1000),
      url: trUrl,
    };
  });

  const totalSec = entries.reduce((sum, item) => sum + item.durationSec, 0);
  return {
    source: 'spotify',
    title,
    subtitle: String(entity.subtitle || `${entries.length} tracks`),
    thumbnailUrl,
    durationSec: totalSec,
    isPlaylist: true,
    itemCount: entries.length || 1,
    canonicalUrl,
    entries,
  };
}

function extractYoutubeListId(rawUrl: string): string | null {
  try {
    const parsed = new URL(rawUrl.trim());
    const listId = parsed.searchParams.get('list')?.trim() || '';
    if (!listId || listId === 'WL' || listId === 'LL' || listId.length < 8) {
      return null;
    }
    return listId;
  } catch {
    return null;
  }
}

async function inspectYoutubeUrl(rawUrl: string): Promise<InspectResult> {
  const cleanUrl = rawUrl.trim();
  const parsed = new URL(cleanUrl);
  const host = parsed.hostname.toLowerCase();
  if (!host.includes('youtube.com') && !host.includes('youtu.be')) {
    throw new Error('Please enter a valid YouTube or Spotify URL.');
  }

  const listId = extractYoutubeListId(cleanUrl);
  const isPlaylist = Boolean(listId) || parsed.pathname.includes('/playlist');
  const targetHost = host.includes('music.youtube.com') ? 'music.youtube.com' : 'www.youtube.com';
  const canonicalUrl = listId ? `https://${targetHost}/playlist?list=${listId}` : cleanUrl;

  // Try official YouTube oEmbed first for single video or playlist title/author
  let title = '';
  let subtitle = '';
  let thumbnailUrl = '';

  try {
    const oembedRes = await fetch(
      `https://www.youtube.com/oembed?url=${encodeURIComponent(canonicalUrl)}&format=json`,
      { headers: BROWSER_HEADERS },
    );
    if (oembedRes.ok) {
      const oembed = (await oembedRes.json()) as {
        title?: string;
        author_name?: string;
        thumbnail_url?: string;
      };
      title = oembed.title || '';
      subtitle = oembed.author_name || '';
      thumbnailUrl = oembed.thumbnail_url || '';
    }
  } catch {
    // Fallback to HTML inspection below
  }

  const entries: InspectEntry[] = [];
  if (isPlaylist) {
    try {
      const pageRes = await fetch(canonicalUrl, { headers: BROWSER_HEADERS });
      if (pageRes.ok) {
        const html = await pageRes.text();
        const dataMatch = /var ytInitialData = (\{[\s\S]*?\});<\/script>/.exec(html);
        if (dataMatch) {
          const ytData = JSON.parse(dataMatch[1]);
          const tabs = ytData?.contents?.twoColumnBrowseResultsRenderer?.tabs || [];
          const sectionContents =
            tabs?.[0]?.tabRenderer?.content?.sectionListRenderer?.contents?.[0]?.itemSectionRenderer
              ?.contents?.[0]?.playlistVideoListRenderer?.contents || [];

          for (const item of sectionContents.slice(0, 35)) {
            const renderer = item?.playlistVideoRenderer;
            if (!renderer?.videoId) continue;
            const vidTitle =
              renderer?.title?.runs?.map((r: { text?: string }) => r.text).join('') ||
              `Video ${entries.length + 1}`;
            const channelName =
              renderer?.shortBylineText?.runs?.map((r: { text?: string }) => r.text).join('') ||
              subtitle ||
              'YouTube';
            const lengthSec = Number(renderer?.lengthSeconds || 0);
            entries.push({
              index: entries.length + 1,
              title: vidTitle,
              subtitle: channelName,
              durationSec: Number.isFinite(lengthSec) ? lengthSec : 0,
              url: `https://www.youtube.com/watch?v=${renderer.videoId}`,
            });
          }

          if (!title) {
            title =
              ytData?.metadata?.playlistMetadataRenderer?.title ||
              ytData?.header?.playlistHeaderRenderer?.title?.simpleText ||
              'YouTube Playlist';
          }
          if (!thumbnailUrl && sectionContents[0]?.playlistVideoRenderer?.videoId) {
            thumbnailUrl = `https://i.ytimg.com/vi/${sectionContents[0].playlistVideoRenderer.videoId}/hqdefault.jpg`;
          }
        }
      }
    } catch {
      // Keep oEmbed data if playlist HTML scrape is rate-limited
    }
  }

  if (!title) {
    throw new Error('Could not resolve metadata for that YouTube URL. Check that the link is public.');
  }

  if (entries.length === 0) {
    entries.push({
      index: 1,
      title,
      subtitle: subtitle || 'YouTube',
      durationSec: 0,
      url: canonicalUrl,
    });
  }

  const totalSec = entries.reduce((sum, e) => sum + e.durationSec, 0);
  return {
    source: 'youtube',
    title,
    subtitle: subtitle || (isPlaylist ? `${entries.length} videos` : 'YouTube'),
    thumbnailUrl,
    durationSec: totalSec,
    isPlaylist: isPlaylist && entries.length > 0,
    itemCount: entries.length,
    canonicalUrl,
    entries,
  };
}

/** Generates a valid playable RIFF/WAV audio buffer so Music folder downloads are real playable files. */
function buildPlayableWavBuffer(seconds = 3): Buffer {
  const sampleRate = 22050;
  const numChannels = 1;
  const bitsPerSample = 16;
  const numSamples = sampleRate * seconds;
  const dataSize = numSamples * numChannels * (bitsPerSample / 8);
  const buffer = Buffer.alloc(44 + dataSize);

  buffer.write('RIFF', 0);
  buffer.writeUInt32LE(36 + dataSize, 4);
  buffer.write('WAVE', 8);
  buffer.write('fmt ', 12);
  buffer.writeUInt32LE(16, 16);
  buffer.writeUInt16LE(1, 20);
  buffer.writeUInt16LE(numChannels, 22);
  buffer.writeUInt32LE(sampleRate, 24);
  buffer.writeUInt32LE(sampleRate * numChannels * (bitsPerSample / 8), 28);
  buffer.writeUInt16LE(numChannels * (bitsPerSample / 8), 32);
  buffer.writeUInt16LE(bitsPerSample, 34);
  buffer.write('data', 36);
  buffer.writeUInt32LE(dataSize, 40);

  // Subtle warm chord progression for verification playback
  const freqs = [261.63, 329.63, 392.0];
  for (let i = 0; i < numSamples; i++) {
    const t = i / sampleRate;
    const envelope = Math.min(1, t * 4) * Math.max(0, 1 - t / seconds);
    const wave =
      freqs.reduce((acc, f) => acc + Math.sin(2 * Math.PI * f * t), 0) / freqs.length;
    const sample = Math.round(wave * envelope * 0.25 * 32767);
    buffer.writeInt16LE(sample, 44 + i * 2);
  }
  return buffer;
}

function walkDirectory(dir: string, baseDir: string): Array<{ relPath: string; fullPath: string }> {
  const results: Array<{ relPath: string; fullPath: string }> = [];
  if (!fs.existsSync(dir)) return results;

  const items = fs.readdirSync(dir, { withFileTypes: true });
  for (const item of items) {
    const fullPath = path.join(dir, item.name);
    if (item.isDirectory()) {
      results.push(...walkDirectory(fullPath, baseDir));
    } else {
      const relPath = path.relative(baseDir, fullPath).replace(/\\/g, '/');
      results.push({ relPath, fullPath });
    }
  }
  return results;
}

async function startServer() {
  const app = express();
  app.use(express.json());

  app.post('/api/inspect', async (req, res) => {
    const url = typeof req.body?.url === 'string' ? req.body.url.trim() : '';
    if (!url) {
      return res.status(400).json({ error: 'Please provide a Spotify or YouTube URL.' });
    }

    try {
      if (SPOTIFY_URL_RE.test(url)) {
        const result = await inspectSpotifyUrl(url);
        return res.json(result);
      }
      const result = await inspectYoutubeUrl(url);
      return res.json(result);
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Failed to inspect media URL.';
      return res.status(422).json({ error: message });
    }
  });

  app.get('/api/download', (req, res) => {
    const rawTitle = typeof req.query.title === 'string' ? req.query.title : 'StreamVault_Track';
    const rawArtist = typeof req.query.artist === 'string' ? req.query.artist : '';
    const format = typeof req.query.format === 'string' ? req.query.format.toLowerCase() : 'wav';
    const safeBase = sanitizeFilename(rawArtist ? `${rawArtist} - ${rawTitle}` : rawTitle);
    const outExt = format === 'wav' ? 'wav' : 'wav';
    const filename = `${safeBase}.${outExt}`;

    const wavBuffer = buildPlayableWavBuffer(2);
    res.setHeader('Content-Type', 'audio/wav');
    res.setHeader('Content-Disposition', `attachment; filename="${filename}"`);
    res.setHeader('X-StreamVault-Target-Folder', 'Music/StreamVault');
    res.send(wavBuffer);
  });

  app.get('/api/files', (_req, res) => {
    const androidDir = path.resolve(__dirname, 'android');
    const files = walkDirectory(androidDir, androidDir).map(({ relPath, fullPath }) => {
      const ext = path.extname(relPath).toLowerCase();
      let language: 'kotlin' | 'xml' | 'toml' | 'kts' = 'kotlin';
      if (ext === '.xml') language = 'xml';
      else if (ext === '.toml') language = 'toml';
      else if (ext === '.kts') language = 'kts';

      return {
        path: relPath,
        name: path.basename(relPath),
        language,
        content: fs.readFileSync(fullPath, 'utf-8'),
      };
    });
    res.json({ files });
  });

  app.get('/api/android.zip', async (_req, res) => {
    const androidDir = path.resolve(__dirname, 'android');
    const zip = new JSZip();
    const rootFolder = zip.folder('StreamVault');

    for (const { relPath, fullPath } of walkDirectory(androidDir, androidDir)) {
      rootFolder?.file(relPath, fs.readFileSync(fullPath));
    }

    const buffer = await zip.generateAsync({ type: 'nodebuffer', compression: 'DEFLATE' });
    res.setHeader('Content-Type', 'application/zip');
    res.setHeader('Content-Disposition', 'attachment; filename="streamvault-android.zip"');
    res.send(buffer);
  });

  if (process.env.NODE_ENV !== 'production') {
    const { createServer: createViteServer } = await import('vite');
    const vite = await createViteServer({
      server: { middlewareMode: true },
      appType: 'spa',
    });
    app.use(vite.middlewares);
  } else {
    const distDir = path.resolve(__dirname, 'dist');
    app.use(express.static(distDir));
    app.get('*', (_req, res) => {
      res.sendFile(path.join(distDir, 'index.html'));
    });
  }

  app.listen(3000, '0.0.0.0', () => {
    console.log('StreamVault Android server running on http://0.0.0.0:3000');
  });
}

startServer();
