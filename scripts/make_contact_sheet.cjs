#!/usr/bin/env node

const { spawnSync } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');

const projectRoot = path.resolve(__dirname, '..');
const inputPath = path.resolve(
  process.argv[2] || path.join(projectRoot, 'out', 'profile-mosaic-zoom-v2.mp4'),
);
const outputDir = path.resolve(
  process.argv[3] || path.join(projectRoot, 'out', 'qa'),
);
const sampleTimes = [0, 3, 5, 7, 7.7, 9.2, 10.7, 12.97];

function fail(message, details = '') {
  console.error(`\nQA contact sheet failed: ${message}`);
  if (details.trim()) console.error(details.trim());
  process.exit(1);
}

function run(command, args, label) {
  const result = spawnSync(command, args, {
    encoding: 'utf8',
    stdio: ['ignore', 'pipe', 'pipe'],
  });

  if (result.error) {
    if (result.error.code === 'ENOENT') {
      fail(`${command} is not installed or is not on PATH.`);
    }
    fail(`${label} could not start.`, result.error.message);
  }
  if (result.status !== 0) {
    fail(`${label} exited with status ${result.status}.`, result.stderr || result.stdout);
  }
  return result.stdout;
}

function assertNonemptyFile(filePath, label) {
  let stats;
  try {
    stats = fs.statSync(filePath);
  } catch (error) {
    fail(`${label} was not created at ${filePath}.`, error.message);
  }
  if (!stats.isFile() || stats.size === 0) {
    fail(`${label} is empty: ${filePath}`);
  }
}

if (!fs.existsSync(inputPath)) {
  fail(`input video does not exist: ${inputPath}`, 'Usage: node scripts/make_contact_sheet.cjs [input.mp4] [output-directory]');
}

run('ffmpeg', ['-version'], 'ffmpeg version check');
run('ffprobe', ['-version'], 'ffprobe version check');

let probe;
try {
  probe = JSON.parse(
    run(
      'ffprobe',
      ['-v', 'error', '-show_entries', 'format=duration', '-of', 'json', inputPath],
      'video duration probe',
    ),
  );
} catch (error) {
  fail('ffprobe returned invalid JSON.', error.message);
}

const duration = Number(probe?.format?.duration);
if (!Number.isFinite(duration)) {
  fail(`could not determine the duration of ${inputPath}.`);
}
if (duration + 0.001 < sampleTimes.at(-1)) {
  fail(
    `video is only ${duration.toFixed(3)} seconds, but the final QA frame is requested at ${sampleTimes.at(-1)} seconds.`,
  );
}

fs.mkdirSync(outputDir, { recursive: true });

const framePaths = sampleTimes.map((time, index) => {
  const timeLabel = time.toFixed(2).replace('.', 'p');
  const framePath = path.join(outputDir, `keyframe-${index + 1}-${timeLabel}s.png`);
  fs.rmSync(framePath, { force: true });

  run(
    'ffmpeg',
    [
      '-hide_banner',
      '-loglevel',
      'error',
      '-y',
      '-ss',
      String(time),
      '-i',
      inputPath,
      '-map',
      '0:v:0',
      '-frames:v',
      '1',
      '-vsync',
      '0',
      framePath,
    ],
    `frame extraction at ${time} seconds`,
  );

  // A 30 fps, exactly 10-second file commonly ends at timestamp 9.9667. When
  // asked for 9.97, ffmpeg exits successfully but writes no frame. Seek back
  // one nominal frame so it selects that nearest final frame instead.
  if (!fs.existsSync(framePath) || fs.statSync(framePath).size === 0) {
    const fallbackTime = Math.max(0, time - 1 / 30);
    run(
      'ffmpeg',
      [
        '-hide_banner',
        '-loglevel',
        'error',
        '-y',
        '-ss',
        fallbackTime.toFixed(6),
        '-i',
        inputPath,
        '-map',
        '0:v:0',
        '-frames:v',
        '1',
        '-vsync',
        '0',
        framePath,
      ],
      `nearest-frame fallback for ${time} seconds`,
    );
  }
  assertNonemptyFile(framePath, `frame at ${time} seconds`);
  return framePath;
});

const tileSize = 480;
const columns = 4;
const filters = framePaths.map(
  (_, index) =>
    `[${index}:v]scale=${tileSize}:${tileSize}:force_original_aspect_ratio=decrease:flags=lanczos,` +
    `pad=${tileSize}:${tileSize}:(ow-iw)/2:(oh-ih)/2:color=black[v${index}]`,
);
filters.push(
  `${framePaths.map((_, index) => `[v${index}]`).join('')}xstack=inputs=${framePaths.length}:` +
    `layout=${framePaths
      .map(
        (_, index) =>
          `${(index % columns) * tileSize}_${Math.floor(index / columns) * tileSize}`,
      )
      .join('|')}:` +
    'fill=black[out]',
);

const contactSheetPath = path.join(outputDir, 'contact-sheet.jpg');
run(
  'ffmpeg',
  [
    '-hide_banner',
    '-loglevel',
    'error',
    '-y',
    ...framePaths.flatMap((framePath) => ['-i', framePath]),
    '-filter_complex',
    filters.join(';'),
    '-map',
    '[out]',
    '-frames:v',
    '1',
    '-q:v',
    '2',
    contactSheetPath,
  ],
  'contact sheet generation',
);
assertNonemptyFile(contactSheetPath, 'contact sheet');

console.log(`QA contact sheet created: ${contactSheetPath}`);
console.log(`Source: ${inputPath} (${duration.toFixed(3)} seconds)`);
console.log(`Tiles, left-to-right then top-to-bottom: ${sampleTimes.map((time) => `${time.toFixed(2)}s`).join(', ')}`);
