# Profile Mosaic Zoom

A resource-efficient Remotion animation that begins inside a video tile,
smoothly zooms through a 51 × 51 image mosaic, and dissolves into the exact
target profile picture.

The project was built through an iterative conversation with Codex. The full
user-authored build prompts are preserved below so the creative process is as
open as the code.

## Watch the result

[![Animated preview of the profile mosaic zoom](media/profile-mosaic-zoom-preview.gif)](media/profile-mosaic-zoom.mp4)

**[Watch the repository MP4 →](media/profile-mosaic-zoom.mp4)** ·
**[Download the release MP4 with audio →](https://github.com/adamholter/profile-mosaic-zoom/releases/download/v1.0.0/profile-mosaic-zoom.mp4)**

GitHub README playback for repository-relative MP4 files is inconsistent, so
the animated preview links to the full video. The MP4 is also attached to the
latest GitHub Release.

## What happens

- **0–2.8 seconds:** the opening video remains dominant and its audio stays full.
- **2.8–7.7 seconds:** one continuous zoom reveals the center images, then the
  full 2,601-tile portrait; audio follows a long cosine-squared fade.
- **4.2–7.1 seconds:** the high-resolution center tiles gradually yield to the
  prebuilt mosaic atlas.
- **7.0–7.7 seconds:** a light profile reinforcement helps the completed mosaic
  read at normal viewing size.
- **7.7–10.7 seconds:** the collage dissolves into the exact profile picture.
- **10.7–13.0 seconds:** the final profile picture holds completely still.

## How it works

```mermaid
flowchart LR
    S["Up to 1,600 source images"] --> F["Signature filtering<br/>SHA-256 deduplication"]
    F --> T["Square 64 px thumbnails<br/>average luminance"]
    P["Black-and-white profile image"] --> B["51 × 51 target<br/>brightness map"]
    T --> M["Nearest-brightness matching<br/>and tonal correction"]
    B --> M
    M --> A["3,264 × 3,264<br/>mosaic atlas"]
    C["Eight hand-picked images"] --> O["High-resolution<br/>center overlay"]
    V["Opening video and audio"] --> R["Remotion composition"]
    A --> R
    O --> R
    P --> R
    R --> Z["Single C² zoom curve<br/>long audio fade<br/>three-second dissolve"]
    Z --> X["1080 × 1080<br/>H.264 and AAC MP4"]
```

The main performance decision is to bake all 2,601 cells into one atlas before
rendering. Remotion animates only the atlas, one transparent center overlay,
the center video, and the target profile image. It never mounts thousands of
individual browser image elements.

The zoom is interpolated in log space with one C²-continuous polynomial, so it
has one acceleration/deceleration arc instead of several separately eased
stages. The audio intentionally prioritizes feel over literal inverse-square
physics: it remains natural at the start and fades smoothly to zero over 4.9
seconds.

## Prompt history

These are the user-authored prompts that created and refined the project,
verbatim. System instructions, private machine configuration, hidden reasoning,
and unrelated session metadata are intentionally excluded.

<details>
<summary><strong>1. Original build prompt</strong></summary>

```text
I have an idea for a cool animation we could make. 

The concept is a 10-second zoom-out video that starts fully zoomed in on a single image and gradually pulls back to reveal a massive grid of images. As the zoom-out finishes, the entire collage composes my profile picture (mypfp.png, all lowercase, which is in my downloads and serves as my profile picture for X and other platforms). 

The final couple of seconds of the video will just show the completed profile picture.

Here is how we can build this:

1. Image Selection and Processing:
   • Since my profile picture is black and white, we can simplify the composition by evaluating the average brightness of the source images. The darkest ones (like dark-mode charts) will form the black parts of the profile picture, the lightest ones will form the background, and the mid-tones will fill in the edges.
   • We don't need to overcomplicate the filtering. Almost everything in my downloads is already an AI test, a chart, a screenshot of a tweet, or an AI-related meme.
   • Grab the top 1600 images from my downloads, crop them square, and evaluate their average brightness. 
   • We don't need 1600 unique images. Once you zoom out to the point where 2,500 images are on screen, the individual details are too small to see clearly anyway. We can just reuse the existing images that are the closest match in color/brightness.
   • If we want to focus on charts, we can check if they have descriptions from an image model. If they don't, we can bulk-process the filenames to determine if they are charts.

2. The Starting Sequence:
   • The first nine images are highly important because the video starts zoomed in on them. I am going to hand-pick these first nine.
   • The very first image that the video starts fully zoomed in on will actually be a video file that I have.

3. Performance Requirements:
   • You need to write the code for this in an extremely performant, resource-efficient way. 
   • My machine is a 16GB Mac Mini (not high-end hardware), and I will be running other tasks at the same time. We cannot have this guzzle resources or crash the machine.
   • To keep it computationally lightweight, process the composition at a lower resolution. 
   • Please think through the most efficient implementation and optimize the code fully before running it.

So it's going to start with that video. For the first three seconds or so, it's going to zoom out really slowly so it just looks like a slight effect on the video—mostly, you just think you're watching the video. 

That's firstvid.mp4

So for the audio on that, the first three seconds are going to be pretty normal, but as you zoom out, it should get quieter and quieter. Once you can no longer really see the video itself, we can just bring the volume to zero and have it cut off. 

It should be similar to the physical properties of sound: it decreases with the square of the distance. Since we're basically making it feel like the camera is moving further away, we want the audio to fade out accordingly.
Then, after those three seconds, it speeds up a little bit so you start seeing the ones around it. These can be eight charts that you pick out just by looking at my downloads, and they can include some memes. In fact, I'll just copy some of their IDs to you.

aw0l7u.jpg
linkedin-gpt-56-sol.jpg
1735810840998.jpeg
HLwV_VoaMAAYc6s.png
pelican_bicycle_cat_preview.png
5b83531ed53040d18b96390452858c08.png
8b0ad55c-10db-4892-9a77-a853879f23d2.png
download (2).webp

Needless to say, these are going to be a lot higher resolution than what we're going to be working with for most of them, since they're only going to be on screen for a short period of time before they're too small to notice. 

Though for the ones that are going to be in the first nine, we're going to get a little higher quality than the rest of them. You don't want to be using images in higher quality than you have to.

Also note that since you're putting these in the center, and I picked these images for their meaning and not their brightness values, it's probably not going to match up perfectly. But you can handle that by just doing some clever transition work, I'm sure, to make it look seamless and sell the effect.
```

</details>

<details>
<summary><strong>2. Execution and resource constraints</strong></summary>

```text
I don't like these plans. I didn't ask you to plan it, and I didn't turn on plan mode. If I wanted you to just give me a plan, I would have. I wanted you to execute and work around any problems.

Estimate how long it's going to take to render and how many resources it's going to be using. You need to optimize it within these constraints:

1. If it's going to be using enough resources for me to notice my computer is slowing down (such that I'll notice stuff actually slowing down when I'm trying to go give tasks to Codex and stuff), then I don't want the render to take more than five minutes.

2. If it's not using enough resources to noticeably slow down my computer, then it can run in the background for up to half an hour.

Anyway, figure out the best solution and get me my video.
```

</details>

<details>
<summary><strong>3. Creative revision</strong></summary>

```text
Looks like the zooms happen in stages, and the final image doesn't actually look like my profile picture that much. This is pretty good, given what you were working with, but it sounds like the audio goes out too quickly. Maybe it doesn't need to be perfectly realistic, because it's pretty sudden how quickly the audio goes out. 

I was thinking, because you do it in kind of like two humps of speed (or at least it feels like that), if you could smooth this out a little bit more so it follows a more natural speed curve and the audio doesn't suddenly disappear so quickly. 

I don't know if you can do higher resolution for this or something to make the final look better, or, even better idea, just add another 3 seconds on top to transition from the collage version to the full normal profile picture.

Anyway, pretty decent. But there's just some vibes that are off, if you know what I mean. I trust your judgment. Do your best to make this feel right.
```

</details>

## Run it yourself

### Requirements

- Node.js 20 or newer
- Python 3.11 or newer
- FFmpeg and FFprobe
- The Python packages in `requirements.txt`

```bash
npm ci

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Create an ignored `input/` directory containing:

- `mypfp.png`
- `firstvid.mp4`
- The eight specifically named center images in the original prompt
- At least 1,600 additional JPG, JPEG, PNG, or WebP images

Then build and render:

```bash
python3 scripts/build_assets.py --downloads "$PWD/input"
npm run typecheck
npm run render
npm run contact-sheet
```

The completed render is written to:

```text
out/profile-mosaic-zoom-v2.mp4
```

### Adapting the inputs

The target and center filenames are constants near the top of
`scripts/build_assets.py`. Change `PROFILE_FILENAME`, `VIDEO_FILENAME`, and
`CENTER_FILENAMES` to use your own media.

The preprocessing pass:

1. scans only the top level of the input directory;
2. validates raster files by signature rather than extension;
3. excludes animated, tiny, extreme-aspect, and duplicate images;
4. selects up to 1,600 recent eligible images;
5. square-crops and reduces each source to a 64 px tile;
6. matches cells by target luminance and performs local tonal correction;
7. writes a 3,264 × 3,264 atlas and transparent center overlay.

Generated assets, input media, source filenames, and local file paths remain
ignored. The generated manifest intentionally omits local paths, filenames,
hashes, and timestamps.

## Measured performance

Measurements from the 16 GB Apple Silicon Mac Mini used for the demo:

| Stage | Wall time | Peak memory | Resource controls |
| --- | ---: | ---: | --- |
| Asset preprocessing | 55.6 seconds | ~1.23 GB | Sequential decode, low process priority, memory-mapped tile cache |
| Final 13-second render | 49.6 seconds | ~2.24 GB | One Remotion worker, low process priority, hardware acceleration when available |

No swap was used. These are measurements from one machine, not guarantees.

## Privacy and release scope

This repository contains the source code, documentation, prompt history,
animated preview, and finished demonstration MP4. It deliberately excludes:

- the original Downloads image corpus;
- the raw 80-second opening video;
- the generated source-image manifest;
- individual source filenames, hashes, timestamps, and absolute paths;
- API keys, credentials, environment files, system prompts, hidden reasoning,
  and private machine configuration.

No API keys or credentials are required by the project. See [ASSETS.md](ASSETS.md)
for the media-rights boundary and [LICENSE](LICENSE) for the code license.

## Project structure

```text
src/
  MosaicZoom.tsx        Remotion composition and layer orchestration
  timing.ts             Continuous zoom, audio fade, and profile dissolve
  Root.tsx              Composition dimensions and duration
scripts/
  build_assets.py       Low-memory atlas and center-overlay generator
  make_contact_sheet.cjs
media/
  profile-mosaic-zoom.mp4
  profile-mosaic-zoom-preview.gif
```

## License

Original code and documentation are released under the MIT License. Included
media is not relicensed under MIT; see [ASSETS.md](ASSETS.md). Remotion has its
own license terms, which may require a company license for some commercial use.
