import {Video} from '@remotion/media';
import React from 'react';
import {
  AbsoluteFill,
  Img,
  staticFile,
  useCurrentFrame,
} from 'remotion';
import {
  getCenterDetailOpacity,
  getMosaicScale,
  getProfileReinforcementOpacity,
  getVideoVolume,
  AUDIO_FADE_END,
  GRID_SIZE,
  OUTPUT_SIZE,
} from './timing';

const TILE_SIZE = OUTPUT_SIZE / GRID_SIZE;
const CENTER_TILE_INDEX = Math.floor(GRID_SIZE / 2);
const CENTER_TILE_OFFSET = CENTER_TILE_INDEX * TILE_SIZE;
const CENTER_GRID_OFFSET = (CENTER_TILE_INDEX - 1) * TILE_SIZE;
const CENTER_GRID_SIZE = TILE_SIZE * 3;

const fillStage: React.CSSProperties = {
  position: 'absolute',
  inset: 0,
  width: OUTPUT_SIZE,
  height: OUTPUT_SIZE,
};

export const MosaicZoom: React.FC = () => {
  const frame = useCurrentFrame();
  const scale = getMosaicScale(frame);
  const centerDetailOpacity = getCenterDetailOpacity(frame);
  const profileOpacity = getProfileReinforcementOpacity(frame);
  const showMosaic = profileOpacity < 1;
  const showVideo = frame < AUDIO_FADE_END || centerDetailOpacity > 0;

  return (
    <AbsoluteFill
      style={{
        backgroundColor: '#000',
        overflow: 'hidden',
      }}
    >
      {showMosaic ? (
        <div
          style={{
            ...fillStage,
            transform: `scale(${scale})`,
            transformOrigin: '50% 50%',
            willChange: 'transform',
          }}
        >
        <Img
          src={staticFile('assets/generated/mosaic-atlas.jpg')}
          style={{
            ...fillStage,
            objectFit: 'fill',
          }}
        />

        {centerDetailOpacity > 0 ? (
            <Img
              src={staticFile('assets/generated/center-overlay.png')}
              style={{
                position: 'absolute',
                left: CENTER_GRID_OFFSET,
                top: CENTER_GRID_OFFSET,
                width: CENTER_GRID_SIZE,
                height: CENTER_GRID_SIZE,
                objectFit: 'fill',
                opacity: centerDetailOpacity,
              }}
            />

        ) : null}

        {showVideo ? (
            <div
              style={{
                position: 'absolute',
                left: CENTER_TILE_OFFSET,
                top: CENTER_TILE_OFFSET,
                width: TILE_SIZE,
                height: TILE_SIZE,
                overflow: 'hidden',
                opacity: centerDetailOpacity,
              }}
            >
              <Video
                src={staticFile('assets/firstvid.mp4')}
                loop
                loopVolumeCurveBehavior="extend"
                volume={(videoFrame) => getVideoVolume(videoFrame)}
                objectFit="fill"
                style={{
                  position: 'absolute',
                  left: '50%',
                  top: 0,
                  width: `${(16 / 9) * 100}%`,
                  height: '100%',
                  maxWidth: 'none',
                  transform: 'translateX(-56%)',
                }}
              />
            </div>
        ) : null}
        </div>
      ) : null}

      <Img
        src={staticFile('assets/generated/profile-original.jpg')}
        style={{
          ...fillStage,
          objectFit: 'cover',
          opacity: profileOpacity,
          pointerEvents: 'none',
        }}
      />
    </AbsoluteFill>
  );
};
