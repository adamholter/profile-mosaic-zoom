import React from 'react';
import {Composition} from 'remotion';
import {MosaicZoom} from './MosaicZoom';
import {DURATION_IN_FRAMES, FPS, OUTPUT_SIZE} from './timing';

export const RemotionRoot: React.FC = () => {
  return (
    <Composition
      id="MosaicZoom"
      component={MosaicZoom}
      durationInFrames={DURATION_IN_FRAMES}
      fps={FPS}
      width={OUTPUT_SIZE}
      height={OUTPUT_SIZE}
    />
  );
};
