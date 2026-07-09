export const OUTPUT_SIZE = 1080;
export const FPS = 30;
export const DURATION_IN_FRAMES = 390;
export const GRID_SIZE = 51;

export const ZOOM_END = 231; // 7.7s
export const AUDIO_FADE_START = 84; // 2.8s
export const AUDIO_FADE_END = ZOOM_END;

const CENTER_FADE_START = 126; // 4.2s
const CENTER_FADE_END = 213; // 7.1s
const COLLAGE_REINFORCE_START = 210; // 7.0s
const COLLAGE_PROFILE_OPACITY = 0.24;
const PROFILE_MORPH_END = 321; // 10.7s

const clamp01 = (value: number) => Math.min(1, Math.max(0, value));

// Quintic smoothstep: zero velocity and acceleration at both ends.
const smootherstep = (value: number) => {
  const t = clamp01(value);
  return t * t * t * (t * (t * 6 - 15) + 10);
};

/** One C2-continuous camera move with exactly one speed peak. */
export const getZoomProgress = (frame: number) => {
  const u = clamp01(frame / ZOOM_END);
  return 28 * u ** 6 - 48 * u ** 7 + 21 * u ** 8;
};

/** Log-space interpolation makes the apparent movement consistent across 51x. */
export const getMosaicScale = (frame: number) =>
  Math.exp(Math.log(GRID_SIZE) * (1 - getZoomProgress(frame)));

/**
 * Stay natural through the opening, then use one long cosine-squared fade with
 * zero slope at both ends and no threshold cut.
 */
export const getVideoVolume = (frame: number) => {
  if (frame <= AUDIO_FADE_START) return 1;
  if (frame >= AUDIO_FADE_END) return 0;
  const x = clamp01(
    (frame - AUDIO_FADE_START) / (AUDIO_FADE_END - AUDIO_FADE_START),
  );
  return Math.cos((Math.PI / 2) * x) ** 2;
};

/** Fade the faithful center tiles only after the wider collage is established. */
export const getCenterDetailOpacity = (frame: number) =>
  1 - smootherstep((frame - CENTER_FADE_START) / (CENTER_FADE_END - CENTER_FADE_START));

/**
 * After the zoom fully settles, spend three seconds dissolving the collage
 * into the real profile image, then hold the exact image for 2.3 seconds.
 */
export const getProfileReinforcementOpacity = (frame: number) => {
  if (frame < COLLAGE_REINFORCE_START) return 0;
  if (frame <= ZOOM_END) {
    return (
      COLLAGE_PROFILE_OPACITY *
      smootherstep(
        (frame - COLLAGE_REINFORCE_START) /
          (ZOOM_END - COLLAGE_REINFORCE_START),
      )
    );
  }
  if (frame >= PROFILE_MORPH_END) return 1;
  return (
    COLLAGE_PROFILE_OPACITY +
    (1 - COLLAGE_PROFILE_OPACITY) *
      smootherstep(
        (frame - ZOOM_END) / (PROFILE_MORPH_END - ZOOM_END),
      )
  );
};
