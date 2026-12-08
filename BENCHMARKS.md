# Stage 00-B multimedia benchmark

**VERIFIED** One controlled synthetic run on 2026-12-07, using the Stage 00-A laptop and installed FFmpeg/FFprobe 9.1. Scratch was created in a separate system temp directory outside the configured OneDrive root. No footage, external service, extra tool installation or production code was used.

## Fixture and method

- 1920×1080 progressive, 30 fps, 180 frames, 6 seconds, 8-bit 4:2:0. Three lavfi scenes were built from `testsrc2=s=1920x1080:r=30:d=2.3`, `testsrc2=s=1600x900:r=30:d=2.5` and `smptehdbars=s=1920x1080:r=30:d=2`. Trim scene 1 from 0.2 s for 2 s. Crop scene 2 to 1440×810 at (80,45), scale to 1080p, apply saturation 1.15 and contrast 1.05. Reduce scene 3 saturation to 0.78. Crossfade scenes 2 and 3 for 0.5 s at offset 2.0 s. Hard-cut scene 1 into that result. Burn a title and a sample caption shown from 2.5 to 4.5 s using Arial.
- Mix 220 Hz at gain 0.7 with 440 Hz at gain 0.4. Add a 1600 Hz 120 ms audio marker at 1.0 s and a white flash at the same start time. Use 48 kHz input. The caption was synthetic text. No transcription accuracy was measured.
- Render effects and audio once to a common lossless FFV1 level 3, GOP 1, yuv420p/PCM s16le Matroska master. Use two complex-filter threads and four FFV1 threads. Master creation took **3.431 s**, used **234.21 MiB** peak process working set and produced a **20.12 MiB** reference. Individual encode timings include master read/decode, encode, audio encode and MP4 mux.
- Encode sequentially with preset medium, target/max 5/6 Mb/s, buffer 10 Mb, GOP 60, AAC 128 kb/s and MP4 faststart. QSV inputs used NV12. CPU H.264 used yuv420p and six encoder threads. HEVC used the hvc1 MP4 tag. Measure elapsed wall time, Windows FFmpeg peak working set, process CPU time divided by elapsed time × 18 logical processors, and scratch file bytes. FPS is 180 divided by encode-pass wall time. Each codec made its own rate-control decisions, so achieved bitrates differ.

## Comparative results

| Encoder | Encode pass | Master + encode | Effective fps | MP4 MiB | Video Mb/s | Peak FFmpeg MiB | Avg host CPU | SSIM vs master |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Intel H.264 QSV | 3.436 s | 6.867 s | 52.4 | 2.884 | 3.893 | 275.46 | 9.67% | 0.983873 |
| Intel HEVC QSV | 2.625 s | 6.056 s | 68.6 | 3.372 | 4.575 | 336.29 | 13.26% | 0.985749 |
| Intel AV1 QSV | 2.717 s | 6.148 s | 66.2 | 2.739 | 3.693 | 353.07 | 12.65% | 0.984928 |
| CPU libx264 | 5.127 s | 8.558 s | 35.1 | 2.748 | 3.703 | 567.28 | 19.25% | 0.985185 |

Peak output-stage directory footprint was **32.86 MiB** with the master and all four MP4s retained. Before GPU diagnostics, sampled frames and measurement files brought the recorded fixture directory to **33.20 MiB**. This is a per-directory logical size, including the retained outputs and fixtures. It excludes OS caches, allocation granularity and any driver allocation. Master + encode sums the two timed stages, excluding validation. A one-pass graph could have different characteristics.

## Integrity, sync and visual checks

- **VERIFIED** All four outputs had 1920×1080 video, 180 frames, and audio/video stream start and duration of 0.000 s and 6.000 s. All streams decoded using FFmpeg with `-xerror`.
- **VERIFIED** Explicit QSV hardware-frame decoding succeeded for each QSV output using a D3D11 child device, named QSV decoder, forced QSV frames and download to NV12 before the null sink. H.264 took 1.693 s, HEVC 1.455 s and AV1 2.735 s in these short tests. These numbers include device startup and frame download.
- **VERIFIED** The flash and tone were detected at 1.000 s in the reference and all four exports. The video measurement was quantized to 33.3 ms frames and audio detection to 10 ms blocks. This checks one onset and stream timing. Sub-frame timing and long-run drift remain unverified.
- **VERIFIED** Inspected a side-by-side contact sheet at 1.50, 2.90, 4.23 and 5.27 s. Sampled frames showed matching title, caption interval, crossfade and final bars across the four encodes and reference, without obvious gross artifacts at 320×180. Interactive playback and full-resolution perceptual quality remain unverified.
- **VERIFIED** SSIM was computed against decoded frames of the same lossless 4:2:0 master, with matched duration and frame geometry. The rate-control limits match, while achieved rates and preset behavior differ. Use these values for fixture-specific observations. A fair codec ranking needs multiple clips and matched achieved rates or rate–distortion curves.
- **UNVERIFIED** GPU busy percentage and shared VRAM. A follow-up Windows Video Encode counter test established the counter set exists, but returned no valid per-FFmpeg encode-engine sample. QSV decoder verification is separate.
- **UNVERIFIED** Repeatability across load conditions, long-run throughput, thermal behavior, hardware playback outside FFmpeg, phone VFR, HEVC 10-bit/HDR, 4K, and audio drift. The first fixture attempt failed on drawtext drive-letter escaping and was corrected with a temp-local font path before the recorded run.

To repeat the encoder pass from the master, use the following patterns and substitute one encoder at a time. Analyze with FFprobe and FFmpeg's SSIM filter on corresponding decoded frames. [FFmpeg](https://ffmpeg.org/ffmpeg.html) · [FFmpeg filters](https://ffmpeg.org/ffmpeg-filters.html)

```powershell
ffmpeg -i reference.mkv -c:v h264_qsv -pix_fmt nv12 -preset medium -b:v 5M -maxrate 6M -bufsize 10M -g 60 -filter_threads 2 -c:a aac -b:a 128k -movflags +faststart h264_qsv.mp4
ffmpeg -i reference.mkv -c:v libx264 -threads:v 6 -pix_fmt yuv420p -preset medium -b:v 5M -maxrate 6M -bufsize 10M -g 60 -filter_threads 2 -c:a aac -b:a 128k -movflags +faststart libx264.mp4
ffmpeg -filter_complex_threads 2 -i h264_qsv.mp4 -i reference.mkv -lavfi ssim -an -f null -
ffmpeg -xerror -init_hw_device qsv=qs:hw,child_device_type=d3d11va -hwaccel qsv -hwaccel_device qs -hwaccel_output_format qsv -c:v h264_qsv -i h264_qsv.mp4 -vf hwdownload,format=nv12 -an -f null -
```

**Decision:** Use H.264 QSV for the first delivery profile with software H.264 fallback. In this fixture, QSV H.264 saved 1.69 s in the encode pass and used about half the process working set of CPU H.264. Keep HEVC and AV1 as optional exports once target playback compatibility is tested.

## Assignment 03 footage analysis, 2026-12-08

**VERIFIED** On the Windows LeafRay laptop, a 24 s 1920×1080 H.264 source at 30 fps with 48 kHz stereo AAC took 7.324 s of worker processing and 8.893 s through a fresh CLI process. It yielded 108 image samples. Peak FFmpeg job memory was 39.0 MiB and the Python CLI peaked at 46.2 MiB working set. Repeating the same request reused the receipt in 2.388 s of CLI wall time. The benchmark generated H.264 using FFmpeg `testsrc2=s=1920x1080:r=30:d=24`, `sine=f=440:r=48000:d=24`, AAC stereo and the `libx264` ultrafast preset, then used the standard analysis profile.

**VERIFIED** A 121 s 160×90 H.264 source at 4 fps was covered in a 120 s request and a separate 1 s request on the same source clock. Worker times were 6.932 s and 1.248 s, and FFmpeg peak job memory was 22.6 MiB and 21.9 MiB. The numbers are single-run synthetic observations. [Benchmark methods and results](ASSIGNMENT_03_REPORT.md#processing-benchmarks)
